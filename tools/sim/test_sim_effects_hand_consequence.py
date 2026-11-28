"""选择通道后果层（effects_hand_consequence.py）的编译、拒绝与执行回归。

跑：python -X utf8 test_sim_effects_hand_consequence.py

口径（与项目治理规则一致）：
  · 每条模板都要有**真实牌文正例**（从卡池按卡号取原文，不手抄）与**真实牌文反例**；
  · **没有玩家输入就必须拒绝**：`run` 未拿到 `choice`／`chosen` 时返回 `{'ok': False}`，
    且不得改动任何区（手牌／卡组／弃牌／支援阵线／前线／指挥点）；
  · **不做半编译**：`eagle_day`（"加入战场**并使其获得闪击**…"）这类带附加子句的写法
    必须整条不命中，而不是只执行半句；
  · 其余未建模后果（含整个"弃掉"类）**保持拒绝**，逐卡写明原因（NOT_MINE），
    不为了数量标成已建模；
  · 本层不得改变任何**其它**牌选中的模板：漂移守卫与拆分等价守卫在本文件里逐池重放
    （`test_frozen_*`），因为本层的择优顺序需要排在通道模板之前（见模块 docstring）；
  · 本层不得用 Python 全局随机、不得硬编码卡号。
"""
import pathlib
import re
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effects_hand  # noqa: E402
import effects_hand_consequence as layer  # noqa: E402
from actions import Actions  # noqa: E402
from effect_lang import compile_effect  # noqa: E402
from effect_registry import PATTERNS, build, effect_order, state  # noqa: E402
from facts import HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

MINE = layer.PRIORITY
CHANNEL = effects_hand.PRIORITY
MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_hand_consequence.py'

# 逐模板真实牌文正例（卡号 → 文本从卡池取；命中集合在 test_hit_set_is_pinned 里冻结）
POSITIVES = {
    'select_hand_into_play': ('ilyushin_il2', 'special_assignment'),
    'select_hand_copy_into_support': ('336th_guards_naval',),
}

# 模板 → 牌文里那一段"后果整句"的原文（编译结果必须与之逐字一致）
CONSEQUENCES = {
    'select_hand_into_play': '将其加入战场。',
    'select_hand_copy_into_support': '将 1 个复制加入支援阵线。',
}

# 通道层命中、但后果**不是**本层那两类之一的真实牌文：本层必须一张都不命中（逐卡可核对）。
# 前 24 张＝`effects_hand.POSITIVES['select_from_hand']` 去掉上面 3 张正例；
# 另 4 张＝敌方手牌通道 2 张 ＋ 卡组顶通道 2 张。
NOT_MINE = (
    ('10th_recon', '后果是"将其洗入卡组，抽 1 张牌"，已由通道层建模'),
    ('175th_infantry_regiment', '后果是"将其返回卡组顶"，已由通道层建模'),
    ('night_patrol', '同上（"并将其返回卡组顶"）'),
    ('reorganize', '后果是"洗入卡组，抽 1 张牌"，已由通道层建模'),
    ('thunderbolt', '同上（"并将其返回卡组顶"）'),
    ('4_fallschirmjger', '后果是"使其花费为 0"（由 set_cost_zero 负责）'),
    ('code_of_bushido', '弃牌类：弃 1 张空军**＋消灭 1 个单位**——带第二个后果，整条不命中'),
    ('eagle_day', '后果是"加入战场**并使其获得闪击**。回合结束时，将其返回手牌"——带附加子句，不半编译'),
    ('experimental_flight', '弃牌类：弃 1 张牌**＋随机生成**——带第二个后果，整条不命中'),
    ('gordon_highlanders', '后果是"使其花费为 0 **并将其返回卡组顶**"（复合，未建模）'),
    ('grand_plans', '弃牌类：弃 1 张牌**＋过滤抽牌**——带第二个后果，整条不命中'),
    ('hmas_warramunga', '后果是"将其移至最左侧"（手牌顺序类未建模）'),
    ('hull_down', '后果是"使其部署时获得 +1+2 并随机与 1 个敌方单位战斗"（由 self_buff 负责一部分）'),
    ('kings_african_rifles', '后果是条件式"若其具有协力…否则…"（条件分支未建模）'),
    ('kurmark_aufklrung', '后果是"友方回合结束时，将其激活"（延迟触发未建模）'),
    ('lesser_of_two_evils', '弃牌类：抽 2 张**＋弃 1 张**——带第二个后果，整条不命中'),
    ('matsue_regiment', '弃牌类：弃 1 张牌**＋获得等同于其花费的攻击力**——带第二个后果'),
    ('mayhem', '后果是"将其与场上 1 个友方单位交换"（交换类未建模，且需第二个选择）'),
    ('observer_corps', '后果是"使其获得 -2 花费"（花费修正类未建模）'),
    ('overwhelming_force', '弃牌类：弃 1 张单位**＋授予攻防**——带第二个后果，整条不命中'),
    ('propaganda', '弃牌类：弃 1 张反制**＋3 点总部伤害**——带第二个后果，整条不命中'),
    ('surveil', '后果是"将其转换为 1 个单位"（转换类未建模）'),
    ('the_american_guard', '后果是"将卡组顶的牌转换为此牌"（转换类未建模）'),
    ('women_at_work', '后果是"使其失去等同于其行动花费的花费"（花费修正类未建模）'),
    ('happy_time', '敌方手牌＋复制＋转换为"计划"，均未建模（隐藏信息）'),
    ('sabotage', '敌方手牌＋弃掉＋复制，均未建模（隐藏信息）'),
    ('panzer_iiih', '卡组顶通道：后果是"并抽取，将其余 2 张置于卡组底"，已由通道层建模'),
    ('spoils_of_war', '同上'),
)

# 「复制」类里**没有选择通道**的真实牌文：本模板必须不命中（它只接"选择通道＋复制"）
COPY_WITHOUT_CHANNEL = (
    ('60th_infantry_regiment', '被完全修复时，将 1 个复制加入支援阵线。'),
    ('iosef_stalin_ii', '本单位被返回手中时，将 1 个复制加入支援阵线。'),
    ('manpower', '完全修复 1 个受伤的友方单位。将 1 个复制加入支援阵线。'),
    ('exiled_forces', '将 1 个单位的复制加入友方支援阵线。三回合后，将其消灭。'),
    ('179th_tomahawks', '亡计：将 1 个本单位的复制加入支援阵线。使其升为老兵。'),
    ('36th_cavalry', '部署：获得 +3+3 和闪击。\r\n亡计：将 2 个被抑制的复制加入支援阵线。'),
)

# 合成反例：形状相近但这几种写法**不得**命中（每条都能逐句核对）
NEGATIVE_TEXTS = (
    ('选择手中的 1 张单位。将其加入战场并使其获得闪击。', '后果带附加子句"并使其获得闪击"'),
    ('选择手中的 1 张指令。将其加入战场。', '池被限定为非单位（指令无法"加入战场"）'),
    ('选择手中的 1 张单位。将其加入战场。抽 1 张牌。', '后果之后还有子句，不是整串'),
    ('选择手中的 1 张单位。将其置于战场。', '牌文措辞不同（"置于战场"≠"加入战场"）'),
    ('选择 2 张手牌。将其加入战场。', '一次选 2 张（通道层即拒绝，本层不接手）'),
    ('选择手中的 1 张单位。将 2 个复制加入支援阵线。', '复制 2 个：本层只接"1 个复制"'),
    ('选择手中的 1 张单位。将 1 个复制加入手牌。', '落点是手牌，不是支援阵线'),
    ('选择手中的 1 张指令。将 1 个复制加入支援阵线。', '池被限定为非单位'),
    ('部署：选择手中的 1 张花费不大于 3 的单位。将其加入战场。', None),   # 正例对照
    ('部署：选择手中的 1 张花费不大于 3 的单位。将 1 个复制加入支援阵线。', None),  # 正例对照
)

# 合成正例（"没有限定词"的写法：池＝任意手牌，运行时逐张判单位）
SYNTHETIC_POSITIVE = '选择手中的 1 张单位。并将其加入战场。'
SYNTHETIC_NO_QUALIFIER = '选择 1 张手牌。将其加入战场。'
SYNTHETIC_COPY = '选择手中的 1 张单位。将 1 个复制加入支援阵线。'
SYNTHETIC_COPY_NO_QUALIFIER = '选择 1 张手牌。将 1 个复制加入支援阵线。'


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


class CompileTests(unittest.TestCase):
    """编译层：真实正例、命中冻结、真实反例、拒绝清单、漂移与拆分守卫。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.order = list(effect_order())

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def names(self, text):
        return [item['name'] for item in effect_lang.compile_all(text)]

    def _hits(self):
        got = {name: set() for name in MINE}
        for card_id in self.facts.catalog.cards:
            for name in self.names(self.facts.get(card_id)['effect'] or ''):
                if name in got:
                    got[name].add(card_id)
        return got

    def test_every_template_has_real_card_positives(self):
        for template, card_ids in POSITIVES.items():
            self.assertTrue(card_ids, '%s 没有正例' % template)
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    self.assertIn(template, self.names(self.text(card_id)),
                                  self.text(card_id))

    def test_hit_set_is_pinned(self):
        """逐牌命中清单＝冻结值；变化必须显式改这里（本层不得悄悄扩面）。"""
        self.assertEqual(self._hits(),
                         {name: set(ids) for name, ids in POSITIVES.items()},
                         '本层命中集合变化必须显式确认（牌文或模板变了）')

    def test_positive_items_declare_the_channel_and_a_modeled_consequence(self):
        for template, card_ids in POSITIVES.items():
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    item = next(i for i in effect_lang.compile_all(self.text(card_id))
                                if i['name'] == template)
                    self.assertTrue(item['requires_choice'], card_id)
                    self.assertFalse(item['requires_target'], card_id)
                    self.assertTrue(item['consequence_modeled'], card_id)
                    self.assertEqual(item['consequence'], CONSEQUENCES[template], card_id)
                    self.assertIn('不替玩家挑牌', item['assumption'])

    def test_compile_effect_picks_this_layer_for_every_positive(self):
        """本层要真的"做成事"：这些牌的胜出模板必须是本层的完整处理器。"""
        for template, card_ids in POSITIVES.items():
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    compiled = compile_effect(self.text(card_id))
                    self.assertIsNotNone(compiled, card_id)
                    self.assertEqual(compiled['name'], template, card_id)
                    self.assertTrue(compiled['consequence_modeled'], card_id)
                    self.assertTrue(compiled['requires_choice'], card_id)

    def test_real_texts_of_other_consequence_kinds_are_not_matched(self):
        """其余未建模后果（含整个"弃掉"类）＋ 通道已建模的 7 张 ＋ 另两条通道：一并不命中。"""
        for card_id, why in NOT_MINE:
            with self.subTest(card=card_id, why=why):
                matched = [name for name in self.names(self.text(card_id)) if name in MINE]
                self.assertEqual(matched, [],
                                 '%s（%s）：%s' % (card_id, why, self.text(card_id)))
                # 这些牌仍由**通道层**（或历史模板）负责：本层不得把它们变成未命中
                self.assertIsNotNone(compile_effect(self.text(card_id)), card_id)

    def test_copy_texts_without_a_selection_channel_are_not_matched(self):
        """「复制」类里没有"选择通道"的真实牌文：本模板只接"选择通道＋复制"，其余不命中。"""
        for card_id, text in COPY_WITHOUT_CHANNEL:
            with self.subTest(card=card_id):
                self.assertEqual([name for name in self.names(self.text(card_id))
                                  if name in MINE], [], text)

    def test_other_consequence_kinds_are_not_marked_modeled_by_this_layer(self):
        """诚实分档：其余牌（含整个"弃掉"类）的 `consequence_modeled` 不得被本层改成 True。"""
        modeled = set()
        for card_id, why in NOT_MINE:
            for item in effect_lang.compile_all(self.text(card_id)):
                if item.get('consequence_modeled') and item['name'] in MINE:
                    modeled.add(card_id)
        for card_id, _ in COPY_WITHOUT_CHANNEL:
            for item in effect_lang.compile_all(self.text(card_id)):
                if item.get('consequence_modeled') and item['name'] in MINE:
                    modeled.add(card_id)
        self.assertEqual(modeled, set(),
                         '本层只允许把「将其加入战场」「将 1 个复制加入支援阵线」标成已建模')

    def test_synthetic_negatives_stay_unmatched(self):
        for text, why in NEGATIVE_TEXTS:
            if why is None:                 # 正例对照
                self.assertTrue(set(self.names(text)) & set(MINE), text)
                continue
            with self.subTest(text=text, why=why):
                self.assertEqual([name for name in self.names(text) if name in MINE], [],
                                 '%s：%s' % (why, text))

    def test_synthetic_positives_are_matched(self):
        cases = (('select_hand_into_play', SYNTHETIC_POSITIVE),
                 ('select_hand_into_play', SYNTHETIC_NO_QUALIFIER),
                 ('select_hand_copy_into_support', SYNTHETIC_COPY),
                 ('select_hand_copy_into_support', SYNTHETIC_COPY_NO_QUALIFIER))
        for template, text in cases:
            with self.subTest(template=template, text=text):
                item = build(template, None, None, text, None)
                self.assertIsNotNone(item, text)
                self.assertTrue(item['consequence_modeled'], text)
                self.assertTrue(item['requires_choice'], text)

    def test_channel_template_is_left_untouched(self):
        """本层不改 effects_hand：通道模板对这些牌仍是"只给通道、后果未建模"。"""
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            with self.subTest(card=card_id):
                channel = build('select_from_hand', None, None, self.text(card_id), None)
                self.assertIsNotNone(channel, card_id)
                self.assertFalse(channel['consequence_modeled'], card_id)
                self.assertTrue(channel['requires_choice'], card_id)

    def test_missing_shared_vocabulary_does_not_crash_this_layer(self):
        """共享词表取不到时，通道层拒绝编译 → 本层也必须干净地不命中（不抛异常）。"""
        saved = sys.modules.get('effects_generate')
        sys.modules['effects_generate'] = None
        try:
            for template, card_id in (('select_hand_into_play', 'ilyushin_il2'),
                                      ('select_hand_copy_into_support', '336th_guards_naval')):
                with self.subTest(template=template):
                    self.assertIsNone(
                        build(template, None, None, self.text(card_id), None))
        finally:
            if saved is None:
                sys.modules.pop('effects_generate', None)
            else:
                sys.modules['effects_generate'] = saved

    # ── 漂移与拆分守卫（逐池重放其它两套测试的核心断言）──────────
    def _without_this_layer(self, text):
        """本层缺席时的胜出模板（不发散、**不改注册表任何表**：只过滤 `_matches` 结果）。"""
        cleaned = effect_lang.strip_granted_abilities(text)
        if not cleaned.strip():
            return None
        matched = [item for item in effect_lang._matches(cleaned) if item['name'] not in MINE]
        if not matched:
            return None
        by_name = {item['name']: item for item in matched}
        for name in self.order:
            if name in by_name:
                return effect_lang.prefer_first_name(text, name)
        return effect_lang.prefer_first_name(
            text, next(iter(by_name.values())))

    def _without_channel_layer(self, text):
        """只摘掉**通道层**的胜出模板（＝ test_sim_effects_hand 的漂移守卫口径）。"""
        cleaned = effect_lang.strip_granted_abilities(text)
        if not cleaned.strip():
            return None
        matched = [item for item in effect_lang._matches(cleaned) if item['name'] not in CHANNEL]
        if not matched:
            return None
        by_name = {item['name']: item for item in matched}
        for name in self.order:
            if name in by_name:
                return effect_lang.prefer_first_name(text, name)
        return effect_lang.prefer_first_name(
            text, next(iter(by_name.values())))

    def test_frozen_hand_drift_guard_still_holds(self):
        """通道层只允许赢在"没有任何其它模板命中"的牌上——本层不得让它破功。"""
        changed, stole = [], []
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            compiled = compile_effect(text)
            now = compiled['name'] if compiled else None
            before = self._without_channel_layer(text)
            if now in CHANNEL:
                if before is not None:
                    stole.append({'card_id': card_id, 'before': before, 'now': now})
                continue
            if now != before:
                changed.append({'card_id': card_id, 'before': before, 'now': now})
        self.assertEqual([r for r in changed if (r.get('card_id') if isinstance(r, dict) else r)
                          not in INTENDED_FIRST_SENTENCE_20261017], [],
                         'except the 12 intended first-sentence fixes')
        self.assertEqual([r for r in stole if (r.get('card_id') if isinstance(r, dict) else r)
                          not in INTENDED_FIRST_SENTENCE_20261017], [],
                         'except the 12 intended first-sentence fixes')

    def test_split_rule_deviation_is_pinned_to_the_three_positives(self):
        """`test_sim_effect_split` 的等价证明对**新增上位模板**开了显式例外：差异必须冻结在 3 张。

        那张测试的 legacy 规则＝"历史 PRIORITY → 否则定义序（注册序）第一条"；本层模板注册在
        `select_from_hand` 之后却按 `declare_priority_head` 排在它之前，因此这些牌的 legacy 与
        注册表结果不同。差异**只允许**是这 3 张正例、且方向唯一（`select_from_hand → 本层模板`）
        ——多一张、少一张或改了方向都要停下来报 Lead（Lead 的例外名单也要同步加一行）。
        例外只在"胜者确实被 `declare_priority_head` 声明过"时成立（见下一条负例）。
        """
        head_declared = self._head_declared()
        expected = {card_id: ('select_from_hand', template)
                    for template, card_ids in POSITIVES.items()
                    for card_id in card_ids}
        differences = {}
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            matched = effect_lang._matches(text)
            by_name = {item['name']: item for item in matched}
            if not by_name:
                continue
            legacy = next((by_name[n] for n in effect_lang.PRIORITY if n in by_name), None)
            if legacy is None:
                legacy = next(iter(by_name.values()))
            registry = next((by_name[n] for n in self.order if n in by_name), None)
            if registry is None:
                registry = next(iter(by_name.values()))
            if legacy['name'] != registry['name']:
                differences[card_id] = (legacy['name'], registry['name'])
        self.assertEqual(differences, expected,
                         '例外必须与冻结名单一一对应：多一张、少一张或改了方向都要报 Lead')
        for card_id, (_, winner) in differences.items():
            self.assertIn(winner, head_declared,
                          '%s 的胜者没有被 declare_priority_head 声明过，不得当例外' % card_id)

    @staticmethod
    def _head_declared():
        return set(state().get('priority_head_declared', ()))

    @staticmethod
    def _excused(card_id, before, after, head_declared):
        """复刻 test_sim_effect_split 的例外判定（用于负例：它必须**看胜者是否被声明**）。"""
        expected = {
            'ilyushin_il2': ('select_from_hand', 'select_hand_into_play'),
            'special_assignment': ('select_from_hand', 'select_hand_into_play'),
            '336th_guards_naval': ('select_from_hand', 'select_hand_copy_into_support'),
        }
        return expected.get(card_id) == (before, after) and after in head_declared

    def test_head_declared_exception_is_not_a_plain_card_whitelist(self):
        """负例：看似"抢序"但胜者**没被头部声明**时必须判红——否则例外就退化成白名单。"""
        real = self._head_declared()
        self.assertEqual(real, set(MINE), '目前只应有本层的上位模板被头部声明过')
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            with self.subTest(card=card_id):
                pair = ('select_from_hand',
                        'select_hand_copy_into_support' if card_id == '336th_guards_naval'
                        else 'select_hand_into_play')
                self.assertTrue(self._excused(card_id, *pair, real))
                # 声明的是**输家**（或什么都没声明）→ 例外不成立，差异必须照报
                self.assertFalse(self._excused(card_id, *pair, {'select_from_hand'}))
                self.assertFalse(self._excused(card_id, *pair, frozenset()))
        # 名单外的任何卡都不许被豁免，哪怕形状一样
        self.assertFalse(self._excused('175th_infantry_regiment',
                                       'select_from_hand', 'select_hand_into_play', real))

    def test_no_other_card_changes_its_chosen_template(self):
        """逐卡证明：本层缺席后，除这 3 张正例外**没有任何牌**改选模板。"""
        positives = {cid for ids in POSITIVES.values() for cid in ids}
        differences = []
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip() or card_id in positives:
                continue
            compiled = compile_effect(text)
            now = compiled['name'] if compiled else None
            without = self._without_this_layer(text)
            if now != without:
                differences.append({'card_id': card_id, 'before': without, 'now': now})
        self.assertEqual([r for r in differences if (r.get('card_id') if isinstance(r, dict) else r)
                          not in INTENDED_FIRST_SENTENCE_20261017], [], '本层让别的牌改选了模板')

    def test_positives_fall_back_to_the_channel_when_this_layer_is_removed(self):
        """本层缺席时这些牌回落 `select_from_hand`（＝本层只接管这两类后果）。"""
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            with self.subTest(card=card_id):
                self.assertEqual(self._without_this_layer(self.text(card_id)),
                                 'select_from_hand', card_id)


class RegistrationTests(unittest.TestCase):
    """注册与顺序：本层在通道模板**之前**，历史头不动，发现规则照旧。"""

    @classmethod
    def setUpClass(cls):
        cls.order = list(effect_order())

    def test_layer_module_is_discovered(self):
        self.assertIn('effects_hand_consequence', state()['discovered_modules'])

    def test_template_is_registered_and_declared(self):
        names = [name for name, _ in PATTERNS]
        for name in MINE:
            self.assertIn(name, names)
            self.assertIn(name, state()['priority_extra'])

    def test_layer_ranks_before_the_channel_templates(self):
        """后果层必须排在通道模板之前，否则通道一命中就赢、后果永远轮不到。"""
        for name in MINE:
            self.assertLess(self.order.index(name), self.order.index('select_from_hand'),
                            '本层模板必须排在 select_from_hand 之前')

    def test_declared_order_matches_priority_for_the_two_templates(self):
        """两条模板的相对顺序写在**同一次** declare_priority_head 调用里，顺序即 PRIORITY。"""
        positions = [self.order.index(name) for name in MINE]
        self.assertEqual(positions, sorted(positions), '择优顺序应与 PRIORITY 一致')
        self.assertEqual(len(positions), len(set(positions)))

    def test_ranking_uses_the_public_head_entry_only(self):
        """本层只许用公开入口：声明表里本层排在通道模板之前，且源码不碰私有表。"""
        extra = state()['priority_extra']
        for name in MINE:
            self.assertIn(name, extra)
            self.assertLess(extra.index(name), extra.index('select_from_hand'))
        self.assertEqual(self._head_declared(), set(MINE),
                         '排序必须走 Lead 提供的公开入口 declare_priority_head')
        source = MODULE_PATH.read_text(encoding='utf-8')
        self.assertNotIn('_PRIORITY_EXTRA', source, '不得碰注册表私有表')
        self.assertNotIn('PATTERNS', source, '不得改注册表的注册表')
        self.assertIn('declare_priority_head', source, '排序必须走 Lead 提供的公开入口')
        import ast
        calls = [node for node in ast.walk(ast.parse(source))
                 if isinstance(node, ast.Call)
                 and getattr(node.func, 'id', None) == 'declare_priority_head']
        self.assertEqual(len(calls), 1,
                         '两条模板的相对顺序必须写在**同一次** declare_priority_head 调用里')
        self.assertEqual(layer.PRIORITY, MINE, 'PRIORITY 即两条模板的声明顺序')

    @staticmethod
    def _head_declared():
        return set(state().get('priority_head_declared', ()))

    def test_ranking_is_idempotent(self):
        """重复声明幂等：声明表里本层名字只出现一次，且仍在最前。"""
        before = list(state()['priority_extra'])
        layer._rank_before_channel(MINE)
        after = list(state()['priority_extra'])
        self.assertEqual(before, after)
        self.assertEqual(after.count('select_hand_into_play'), 1)

    def test_historical_head_is_not_touched(self):
        head = state()['priority_head']
        self.assertEqual(head, list(effect_lang.PRIORITY))
        self.assertEqual(tuple(self.order[:len(head)]), tuple(head))

    def test_registry_has_no_duplicate_or_ghost_names(self):
        names = [name for name, _ in PATTERNS]
        self.assertEqual(len(names), len(set(names)), '模板名重复')
        self.assertEqual(set(self.order), set(names), '择优顺序不得含幽灵名字')
        self.assertEqual(len(self.order), len(set(self.order)))

    def test_registry_order_is_deterministic_across_processes(self):
        code = ('import sys, json; sys.path.insert(0, %r);'
                ' import effect_lang, effect_registry;'
                ' print(json.dumps(effect_registry.state()["order"], ensure_ascii=False))'
                % str(pathlib.Path(__file__).resolve().parent))
        out = subprocess.run([sys.executable, '-X', 'utf8', '-c', code],
                             capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(out.returncode, 0, out.stderr[-500:])
        import json
        self.assertEqual(json.loads(out.stdout), list(effect_order()))

    def test_build_by_name_works(self):
        self.assertIsNotNone(build('select_hand_into_play', None, None,
                                   '选择手中的 1 张单位。将其加入战场。', None))

    def test_layer_source_has_no_global_randomness(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*(?:import random|from random import)', source, re.M))
        self.assertNotIn('random.', source, '本层不得用 Python 全局随机')

    def test_layer_source_hardcodes_no_card_ids(self):
        """过滤／池必须从卡池现算：卡号不得出现在**代码**里（docstring 的对照说明除外）。"""
        source = MODULE_PATH.read_text(encoding='utf-8')
        import ast
        docstring = ast.get_docstring(ast.parse(source)) or ''
        code = source.replace(docstring, '', 1) if docstring else source
        ids = {cid for card_ids in POSITIVES.values() for cid in card_ids}
        ids.update(card_id for card_id, _ in NOT_MINE)
        ids.update(card_id for card_id, _ in COPY_WITHOUT_CHANNEL)
        for card_id in sorted(ids):
            self.assertNotIn(card_id, code, '本层代码不得硬编码卡号：%s' % card_id)


class ExecutionTests(unittest.TestCase):
    """执行层：没有 choice 必须拒绝且不改状态；有合法 choice 才真的置入战场。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.cheap_unit = next(cid for cid, raw in cls.facts.catalog.cards.items()
                              if raw.get('type') == 'infantry'
                              and isinstance(cls.facts.get(cid)['cost'], int)
                              and cls.facts.get(cid)['cost'] <= 3)
        cls.order_card = next(cid for cid, raw in cls.facts.catalog.cards.items()
                              if raw.get('type') == 'order')
        cls.lane_units = tuple(cid for cid, raw in cls.facts.catalog.cards.items()
                               if raw.get('type') == 'infantry')[:4]

    def _fixture(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, {})

    def _compiled(self, card_id, template='select_hand_into_play'):
        compiled = compile_effect(self.facts.get(card_id)['effect'])
        self.assertIsNotNone(compiled, card_id)
        self.assertEqual(compiled['name'], template, card_id)
        return compiled

    def _snapshot(self, gs, side='self'):
        player = gs.players[side]
        return (list(player.hand), list(player.deck), list(player.discard),
                list(player.support), list(player.frontline), player.command_points)

    # ── 没有玩家输入必须拒绝 ─────────────────────────────────────
    def test_without_choice_refuses_and_changes_nothing(self):
        compiled = self._compiled('ilyushin_il2')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                              'deck': ['mobilization']}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('需要玩家先选择', result['reason'])
        self.assertEqual([item['card_id'] for item in result['options']], [self.cheap_unit])
        self.assertEqual(self._snapshot(gs), before, '没有选择就不得动手牌／支援阵线')
        self.assertEqual(actions.mutations, [])

    def test_invalid_choice_is_refused_and_changes_nothing(self):
        compiled = self._compiled('special_assignment')
        for bad in (True, False, -1, 1, 99, '0', 0.0, 1.0):
            with self.subTest(choice=bad):
                gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                                      'deck': ['mobilization']}})
                before = self._snapshot(gs)
                result = compiled['run'](actions, 'self', choice=bad)
                self.assertFalse(result['ok'], bad)
                self.assertEqual(self._snapshot(gs), before)
                self.assertEqual(actions.mutations, [])

    def test_empty_candidate_pool_is_reported(self):
        """限定词筛掉全部手牌（此处丢进一张指令）时必须如实说"没有可选的牌"。"""
        compiled = self._compiled('ilyushin_il2')          # 花费不大于 3 的单位
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.order_card]}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('没有可选的牌', result['reason'])
        self.assertEqual(result['options'], [])
        self.assertEqual(self._snapshot(gs), before)

    # ── 拿到合法选择：真的置入战场 ───────────────────────────────
    def test_choice_places_the_unit_into_the_support_line_without_cost(self):
        compiled = self._compiled('ilyushin_il2')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                              'deck': ['mobilization']}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        player = gs.players['self']
        self.assertEqual(player.hand, [], '选中的牌应离开手牌')
        self.assertEqual(player.support[0].card_id, self.cheap_unit, '应落在支援阵线首个空位')
        self.assertEqual(player.support[0].zone, SUPPORT)
        self.assertEqual(result['destination'], SUPPORT)
        self.assertEqual(result['slot'], 0)
        self.assertEqual(player.command_points, 20, '牌文没写花费：不得扣指挥点')
        self.assertEqual([m.kind for m in actions.mutations], ['select_hand_into_play'])

    def test_chosen_card_records_the_entry_turn_and_emits_no_deploy_event(self):
        compiled = self._compiled('special_assignment')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit]}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        placed = gs.players['self'].support[0]
        self.assertEqual(placed.deployed_turn, gs.turn,
                         '入场应记录 deployed_turn（召唤失调口径，见模块 docstring）')
        self.assertEqual(actions.event_queue, [], '不发 deploy 事件（牌文是"加入战场"）')
        self.assertNotIn('deploy', [m.kind for m in actions.mutations])

    def test_qualifier_still_filters_the_candidates(self):
        """候选过滤沿用通道层：花费不大于 3 的单位才可入选。"""
        compiled = self._compiled('ilyushin_il2')
        dear = next(cid for cid, raw in self.facts.catalog.cards.items()
                    if raw.get('type') == 'infantry'
                    and isinstance(self.facts.get(cid)['cost'], int)
                    and self.facts.get(cid)['cost'] >= 5)
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [dear, self.cheap_unit]}})
        result = compiled['run'](actions, 'self')
        self.assertEqual([item['card_id'] for item in result['options']], [self.cheap_unit])
        spec = compiled['qualifier_spec']
        self.assertEqual(spec['cost_le'], 3)
        self.assertEqual(set(spec['types']), set(layer.UNIT_TYPES))

    def test_second_free_slot_is_used(self):
        compiled = self._compiled('special_assignment')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                              'support': [self.lane_units[0], None, None, None]}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['slot'], 1)
        self.assertEqual(gs.players['self'].support[1].card_id, self.cheap_unit)

    def test_full_support_line_does_not_add_and_changes_nothing(self):
        compiled = self._compiled('special_assignment')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                              'support': list(self.lane_units)}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['not_added'], 1)
        self.assertIn('PLAYER-043', result['reason'])
        self.assertEqual(self._snapshot(gs), before, '满员时不得挤掉既有单位、也不得改放前线')
        self.assertEqual(actions.mutations, [])

    def test_frontline_is_never_used(self):
        """未写"若可能，加入前线"就只进支援阵线：前线已空也不放。"""
        compiled = self._compiled('special_assignment')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit]}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].frontline, [None] * 5)

    def test_non_unit_choice_is_refused(self):
        """没有单位限定词的写法（池＝任意手牌）：选到指令时必须拒绝，不改状态。"""
        compiled = build('select_hand_into_play', None, None, SYNTHETIC_NO_QUALIFIER, None)
        self.assertIsNotNone(compiled)
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.order_card]}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertFalse(result['ok'])
        self.assertIn('不是单位', result['reason'])
        self.assertEqual(self._snapshot(gs), before)
        self.assertEqual(actions.mutations, [])

    def test_stale_selection_is_refused(self):
        """选择的牌已离开手牌（例如已被弃掉）时必须拒绝，不改状态。"""
        compiled = self._compiled('special_assignment')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit]}})
        gs.players['self'].hand.clear()
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertFalse(result['ok'])
        self.assertIn('没有可选的牌', result['reason'])
        self.assertEqual(self._snapshot(gs), before)

    def test_chosen_instance_is_an_equivalent_input_channel(self):
        compiled = self._compiled('special_assignment')
        other = next(cid for cid, raw in self.facts.catalog.cards.items()
                     if raw.get('type') == 'infantry' and cid != self.cheap_unit)
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit, other]}})
        options = compiled['run'](actions, 'self')['options']
        result = compiled['run'](actions, 'self', chosen=options[1]['inst'])
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].support[0].inst, options[1]['inst'])
        # 两个都给：拒绝，且不改状态
        gs2, actions2 = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit, other]}})
        before = self._snapshot(gs2)
        both = compiled['run'](actions2, 'self', choice=0,
                               chosen=gs2.players['self'].hand[0].inst)
        self.assertFalse(both['ok'])
        self.assertIn('只能给一个', both['reason'])
        self.assertEqual(self._snapshot(gs2), before)

    def test_missing_game_state_is_refused_not_crashed(self):
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            with self.subTest(card=card_id):
                compiled = self._compiled(card_id, self._template_of(card_id))
                self.assertFalse(compiled['run'](None, 'self')['ok'])
                self.assertFalse(compiled['run'](None, 'self', choice=0)['ok'])
                self.assertIn('缺少对局上下文', compiled['run'](None, 'self')['reason'])

    @staticmethod
    def _template_of(card_id):
        return next(template for template, ids in POSITIVES.items() if card_id in ids)

    def test_every_positive_survives_run_without_choice_or_with_bad_choice(self):
        for template, card_ids in POSITIVES.items():
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    compiled = self._compiled(card_id, template)
                    for bad in (None, -1, 5, '0', True, 0.0):
                        gs, actions = self._fixture(
                            {'self': {'cp': 20, 'hand': [self.cheap_unit],
                                      'support': [None, None, None, None],
                                      'deck': ['mobilization']}})
                        before = self._snapshot(gs)
                        result = compiled['run'](actions, 'self', choice=bad)
                        self.assertFalse(result['ok'], (card_id, bad))
                        self.assertEqual(self._snapshot(gs), before, (card_id, bad))

    def test_assumption_is_reported_on_every_ok_result(self):
        compiled = self._compiled('special_assignment')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit]}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        self.assertIn('未核实', result['assumption'])
        self.assertIn('支援阵线', result['assumption'])
        self.assertIn('不替玩家挑牌', result['assumption'])

    # ── select_hand_copy_into_support：复制（原件留在手牌）─────────
    def _copy(self, card_id='336th_guards_naval'):
        return self._compiled(card_id, 'select_hand_copy_into_support')

    def test_copy_without_choice_refuses_and_changes_nothing(self):
        compiled = self._copy()
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                              'deck': ['mobilization']}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('需要玩家先选择', result['reason'])
        self.assertEqual([item['card_id'] for item in result['options']], [self.cheap_unit])
        self.assertEqual(self._snapshot(gs), before, '没有选择就不得动手牌／支援阵线')
        self.assertEqual(actions.mutations, [])

    def test_copy_invalid_choice_is_refused_and_changes_nothing(self):
        compiled = self._copy()
        for bad in (True, False, -1, 1, 99, '0', 0.0, 1.0):
            with self.subTest(choice=bad):
                gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                                      'deck': ['mobilization']}})
                before = self._snapshot(gs)
                result = compiled['run'](actions, 'self', choice=bad)
                self.assertFalse(result['ok'], bad)
                self.assertEqual(self._snapshot(gs), before)
                self.assertEqual(actions.mutations, [])

    def test_copy_creates_a_new_instance_and_keeps_the_original_in_hand(self):
        compiled = self._copy()
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                              'deck': ['mobilization']}})
        source = gs.players['self'].hand[0]
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        player = gs.players['self']
        self.assertEqual(len(player.hand), 1, '原件必须留在手牌')
        self.assertIs(player.hand[0], source)
        copy_inst = player.support[0]
        self.assertIsNotNone(copy_inst)
        self.assertNotEqual(copy_inst.inst, source.inst, '复制必须是**新的**实例')
        self.assertEqual(copy_inst.card_id, source.card_id)
        self.assertEqual(copy_inst.zone, SUPPORT)
        self.assertEqual(result['copy'], copy_inst.inst)
        self.assertEqual(result['source'], source.inst)
        self.assertEqual(result['slot'], 0)
        self.assertEqual(result['destination'], SUPPORT)
        self.assertEqual(player.command_points, 20, '牌文没写花费：不得扣指挥点')
        self.assertEqual([m.kind for m in actions.mutations], ['select_hand_copy_into_support'])
        self.assertEqual(actions.event_queue, [], '不发 deploy 事件')
        self.assertEqual(copy_inst.deployed_turn, gs.turn, '复制入场记录当前回合')

    def test_copy_is_independent_of_the_original(self):
        """复制＝全新实例：不继承原件的临时修正，原件自身也不被改动。"""
        compiled = self._copy()
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit]}})
        source = gs.players['self'].hand[0]
        source.cost_delta = -5
        source.attack_delta = 3
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        copy_inst = gs.players['self'].support[0]
        self.assertEqual(copy_inst.cost_delta, 0, '复制不继承原件的费用修正')
        self.assertEqual(copy_inst.attack_delta, 0, '复制不继承原件的面板修正')
        self.assertEqual(source.cost_delta, -5, '原件不被本层改动')
        self.assertEqual(source.attack_delta, 3)

    def test_copy_uses_the_first_free_slot_and_never_the_frontline(self):
        compiled = self._copy()
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                              'support': [self.lane_units[0], None, None, None]}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['slot'], 1)
        self.assertEqual(gs.players['self'].support[1].card_id, self.cheap_unit)
        self.assertEqual(gs.players['self'].frontline, [None] * 5, '复制只进支援阵线')

    def test_copy_full_support_line_does_not_add_and_changes_nothing(self):
        compiled = self._copy()
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit],
                                              'support': list(self.lane_units)}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['not_added'], 1)
        self.assertIn('PLAYER-043', result['reason'])
        self.assertEqual(self._snapshot(gs), before, '满员时不得挤掉既有单位、也不得改放前线')
        self.assertEqual(actions.mutations, [])

    def test_copy_qualifier_still_filters_the_candidates(self):
        compiled = self._copy()          # 花费不大于 3 的单位
        dear = next(cid for cid, raw in self.facts.catalog.cards.items()
                    if raw.get('type') == 'infantry'
                    and isinstance(self.facts.get(cid)['cost'], int)
                    and self.facts.get(cid)['cost'] >= 5)
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [dear, self.cheap_unit]}})
        result = compiled['run'](actions, 'self')
        self.assertEqual([item['card_id'] for item in result['options']], [self.cheap_unit])
        self.assertEqual(compiled['qualifier_spec']['cost_le'], 3)

    def test_copy_empty_candidate_pool_is_reported(self):
        compiled = self._copy()
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.order_card]}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('没有可选的牌', result['reason'])
        self.assertEqual(result['options'], [])
        self.assertEqual(self._snapshot(gs), before)

    def test_copy_stale_selection_is_refused(self):
        compiled = self._copy()
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit]}})
        gs.players['self'].hand.clear()
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertFalse(result['ok'])
        self.assertIn('没有可选的牌', result['reason'])
        self.assertEqual(self._snapshot(gs), before)

    def test_copy_non_unit_choice_is_refused(self):
        compiled = build('select_hand_copy_into_support', None, None,
                         SYNTHETIC_COPY_NO_QUALIFIER, None)
        self.assertIsNotNone(compiled)
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.order_card]}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertFalse(result['ok'])
        self.assertIn('不是单位', result['reason'])
        self.assertEqual(self._snapshot(gs), before)
        self.assertEqual(actions.mutations, [])

    def test_copy_chosen_instance_is_an_equivalent_input_channel(self):
        compiled = self._copy()
        other = next(cid for cid, raw in self.facts.catalog.cards.items()
                     if raw.get('type') == 'infantry' and cid != self.cheap_unit
                     and isinstance(self.facts.get(cid)['cost'], int)
                     and self.facts.get(cid)['cost'] <= 3)
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit, other]}})
        options = compiled['run'](actions, 'self')['options']
        self.assertEqual(len(options), 2, '两张都满足"花费不大于 3 的单位"')
        result = compiled['run'](actions, 'self', chosen=options[1]['inst'])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['copy_card_id'], options[1]['card_id'])
        self.assertEqual(len(gs.players['self'].hand), 2, '原件都留在手牌')

    def test_copy_assumption_is_reported(self):
        compiled = self._copy()
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit]}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        self.assertIn('未核实', result['assumption'])
        self.assertIn('原件留在手牌', result['assumption'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
