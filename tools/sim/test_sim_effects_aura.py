"""光环／静态面板修正层测试：每条模板都要有**真实牌文正例**与**相似但语义不同的反例**。

为什么正反都要测：本层会**直接改写面板**（防御力设定／翻倍／花费修正），误命中的代价是
凭空改动场面与手牌。反例优先取真实卡池里"看起来像但本层应当拒绝"的牌文；只有"把计数词
塞进同一句型"这一类用合成句，因为卡池里没有"每有…使其他友方单位获得 +1 防御力"的写法。

与 T8（`effects_scaling.py`：按数量缩放）的边界由三处守：
  1. 逐卡 pin 的命中清单（`PINNED_HITS`）冻结本层在真实卡池里的全部命中；
  2. `T8_COUNTING` 里每条都用"每有／等同于"塞进本层句型，必须全部不命中；
  3. 真实反例 `48th_armored_infantry`／`m6`／`4th_guards_rifles` 是**卡池里真实存在的**
     计数写法，也必须不命中。

另外冻结两条结构不变式（都逐卡跑全池 1553 张）：
  · 本层命中与任何其它模板**不同卡共现**（`test_layer_never_co_occurs_with_another_template`）；
  · 本层不得让任何既有牌改选模板（`test_no_existing_card_changes_its_chosen_template`）。

第二十一批新增 `StaticAuraQueryTests`：验证 `tools/sim/auras.py` 的三个公开入口
（`board_auras`／`attack_delta`／`defense_delta`）真的把 `static_stat_aura` 的光环接进了
`facts.Instance.current_stats(facts, gs=None)`，并覆盖四种"不该加成"的反例
（阵营不符／兵种不符／来源自身／敌方来源）与两种失效（来源被抑制／来源离场）。
"""
import ast
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_aura  # noqa: E402
import auras  # noqa: E402
from actions import Actions  # noqa: E402
from facts import FRONTLINE, HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_aura.py'

NEW_TEMPLATES = tuple(effects_aura.PRIORITY)

# 逐牌冻结清单：本层在真实卡池里的全部命中（卡池一变就先红，逼迫显式确认口径）
PINNED_HITS = {
    'aoe_defense_other_friendly': ('26_engineer_regiment',),
    'defense_set': ('great_patriotic_war', 'monsoon_rot', 'no_9_commando'),
    'panel_double': ('1st_texas_infantry', 'patriotic_zeal', 'strategic_planning'),
    # 第二十六批：加两个可选槽后，wolves_of_tuscany（条件槽：来源在前线）与
    # 511th_regiment_vet（qualifier 槽：印刷防御力=1）从"如实拒绝"变成**正确命中**。
    # 第二十七批：再加**目标阵线槽**，m8_greyhound（来源在前线时只加成支援阵线的友方）也转为命中。
    'static_stat_aura': ('1st_london_brigade', 'p38d_lightning', 'storm_division',
                         'type_92_105mm_field_gun', 'type_93', 'type_97_chiha',
                         'wolves_of_tuscany', '511th_regiment_vet', 'm8_greyhound'),
    'in_hand_cost_delta': ('34th_guards', '39th_bologna_regiment', 'mig_3',
                           'sturmbrigade_rhodos', 'wellington'),
    'hq_damage_reduction': ('593rd_jasco',),
    'unit_combat_damage_reduction': ('p39_airacobra',),
    'unit_combat_damage_cap': ('2nd_california',),
    'unit_combat_damage_multiplier': ('2nd_marines_battalion',),
}

# 相似但语义不同的**真实牌文**：对应模板必须不命中（拒绝也要有据可查）
REFUSED = (
    ('aoe_defense_other_friendly', 'torrential_rain', '同一句还有未建模的混合对象（步兵和总部）'),
    ('aoe_defense_other_friendly', 'type_92_105mm_field_gun',
     '该句是静态群体光环（由 static_stat_aura 承担），不是"使其他友方单位获得 +N 防御力"'),
    # 第二十六批：这两条从"拒绝"变成"支持"，理由写进 PINNED_HITS：
    #   wolves_of_tuscany —— 已加**条件槽**（source_frontline）；不再拒绝。
    #   511th_regiment_vet —— 已加 **qualifier 槽**（defense_eq）；不再拒绝。
    # 第二十七批：m8_greyhound 已加**目标阵线槽**（target_zone=support），也不再拒绝。
    # 保留同一类句式的负例：位置限定（matilda_frog 的"本单位左侧"）仍然拒绝。
    ('static_stat_aura', 'admiral_yamamoto', '时序词"本回合"＋"和闪击"（数值串没被整段解释）'),
    ('static_stat_aura', 'patriotic_firestorm', '时序词"本回合"＋阵线限定'),
    ('static_stat_aura', 'ura', '时序词"本回合"＋"使"＋未建模尾句'),
    ('static_stat_aura', 'sdf', '每有计数 → T8，不是静态光环'),
    ('static_stat_aura', '392nd_rifles_vet', '筛选词"受伤"是状态词，_parse_unit_filter 拒绝'),
    ('static_stat_aura', 'panzer_iiie', '筛选词"闪击坦克"含能力词，_parse_unit_filter 拒绝'),
    ('static_stat_aura', 'royal_west_kents',
     '筛选词"守护"是能力词＋尾句"和闪击"未建模'),
    ('static_stat_aura', 'type_4_chito', '筛选词"冲击"是能力词'),
    # 第二十六批：511th_regiment_vet 已由 qualifier 槽（defense_eq）支持，见 PINNED_HITS；
    # 负例改由"带面板条件但条件形态未建模"的句子承担（见 REFUSED_TEXTS 合成句）。
    ('static_stat_aura', 'matilda_frog', '位置限定（本单位左侧）＋两句'),
    ('static_stat_aura', 'pb2y_coronado', '整张牌有两句效果，不是"只有这一句"'),
    ('static_stat_aura', '4th_alabama', '时序词"直到回合结束"，且是主动指令'),
    ('static_stat_aura', 'burning_sun', '时序词"直到回合结束"'),
    ('static_stat_aura', 'close_combat', '时序词"直到回合结束"'),
    ('static_stat_aura', 'rally', '时序词"直到回合结束"＋多句'),
    ('static_stat_aura', 'plan_d', '抉择＋时序词'),
    ('static_stat_aura', '5th_medical_battalion', '同句还有未建模的"完全修复"从句'),
    ('static_stat_aura', '10th_engineers_battalion', '"相邻陆军"是位置限定，不是群体光环'),
    ('static_stat_aura', 'kv1s', '"每有 1 个对战词条"计数 → T8'),
    ('defense_set', 'alpenfestung', '第二句"从卡组顶移除 10 张牌"未建模 → 整条拒绝'),
    ('defense_set', 'ancient_empire', '同一句还有未建模的"抽 1 张…"'),
    ('defense_set', 'naval_support', '"攻击力等同于其防御力"是 T8 缩放且对象不同'),
    ('defense_set', 'national_service', '对象是"卡组中所有英国单位"（范围未建模）'),
    ('defense_set', 'kagoshima_regiment', '"无法获得防御力"是禁令，不是"设定为 N"'),
    ('panel_double', 'dilemma', '交换≠翻倍'),
    ('panel_double', 'meteor', '是"加入卡组一张双倍数值的复制"，不是翻倍现有面板'),
    ('panel_double', 'overwhelming_force', '"获得其攻击力和防御力"是复制数值，不是翻倍'),
    ('in_hand_cost_delta', '4th_guards_rifles', '触发按"敌方每抽 1 张牌"计数 → T8'),
    ('in_hand_cost_delta', '5th_regiment', '同句并存"若在场上 +2+1／若在手中 -2 花费"'),
    ('in_hand_cost_delta', 'mikawa_regiment', '历史 hand_cost_delta 的"整个手牌"主体'),
    ('in_hand_cost_delta', '27_fsiliers', '"使其获得 -1 花费，至少为 1"有下限，且对象是他牌'),
    ('in_hand_cost_delta', 'observer_corps', '需要"选择 1 张手牌"'),
    ('in_hand_cost_delta', 'orp_orze', '对象是"敌方明牌"'),
    ('in_hand_cost_delta', 'pzl_p_11', '对象是"手牌中所有流亡牌"（派生子类别未建模）'),
    ('in_hand_cost_delta', 'standard_ammo', '"手中和卡组中所有友方单位"混合范围'),
    ('hq_damage_reduction', 'm6', '"每有 1 个攻击力不小于 4 的友方单位"计数 → T8'),
    ('hq_damage_reduction', '48th_armored_infantry', '"每有 1 个相邻单位"计数 → T8'),
    ('hq_damage_reduction', 'seagull', '"每回合…累计失去的防御力至多为 4"计数 → T8'),
    ('unit_combat_damage_reduction', '48th_armored_infantry', '计数 → T8，且是"受到的伤害"'),
    ('unit_combat_damage_reduction', '252nd_rifles_vet',
     '第一句"无法被压制或被抑制"未建模 → 整条拒绝'),
    ('unit_combat_damage_reduction', '2nd_california', '"至多为"是上限，不是 -N'),
    ('unit_combat_damage_reduction', '2nd_marines_battalion', '"翻倍"不是 -N'),
    ('unit_combat_damage_cap', '162nd_regiment', '主体是"友方步兵"群体，且第二句未建模'),
    ('unit_combat_damage_cap', '2nd_marines_battalion', '"翻倍"不是上限'),
    ('unit_combat_damage_cap', '48th_armored_infantry', '计数 → T8'),
    ('unit_combat_damage_multiplier', '2nd_california', '"至多为"是上限，不是倍率'),
    ('unit_combat_damage_multiplier', '71st_zhytomyr', '是"造成的对战伤害"（输出向），不是"受到的"'),
    ('unit_combat_damage_multiplier', '48th_armored_infantry', '计数 → T8'),
)

# T8 边界（合成句：把计数写法塞进本层句型；卡池里没有同形真实牌文）
T8_COUNTING = (
    ('aoe_defense_other_friendly', '每有 1 个相邻单位，使其他友方单位获得 +1 防御力。'),
    ('aoe_defense_other_friendly', '使其他友方单位获得等同于友方单位数的防御力。'),
    ('defense_set', '每有 1 个友方单位，使友方总部的防御力为 12。'),
    ('defense_set', '使所有敌方单位的防御力等同于友方单位数。'),
    ('panel_double', '每有 1 个友方单位，将本单位的攻击力和防御力翻倍。'),
    ('panel_double', '将本单位的攻击力和防御力翻倍等同于友方单位数。'),
    ('static_stat_aura', '每有 1 个友方单位，其他友方单位具有 +1 攻击力。'),
    ('static_stat_aura', '所有友方步兵具有等同于友方单位数的攻击力。'),
    ('in_hand_cost_delta', '若在手中，每有 1 个友方单位被消灭，获得 -1 花费。'),
    ('hq_damage_reduction', '每有 1 个友方单位，友方总部受到的伤害 -1。'),
    ('unit_combat_damage_reduction', '每有 1 个友方单位，受到的对战伤害 -1。'),
    ('unit_combat_damage_cap', '每有 1 个友方单位，本单位受到的对战伤害至多为 1。'),
    ('unit_combat_damage_multiplier', '每有 1 个友方单位，本单位受到的对战伤害翻倍。'),
)

# 历史模板必须继续赢（本层不得抢走已有语义；这些句子的原文取自真实卡池）
HISTORICAL_OWNS = (
    ('友方指令造成的伤害 +1。', 'damage_bonus_vs'),
    ('使所有友方单位获得 +2 防御力。', 'aoe_defense_friendly'),
    ('部署：使友方手牌获得 +1 花费。', 'hand_cost_delta'),
)

# 第二十一批修正：整组/光环范围**不再**由 attack_delta 承担（它只能改一个实例的面板）。
# 旧的 HISTORICAL_OWNS 把"所有友方步兵具有 +1 攻击力"钉成 attack_delta，
# 等于把队友自己报出的语义错位固定成"正确行为"——已改为断言它不再被该模板命中。
GROUP_ATTACK_AURA_TEXTS = (
    '所有友方步兵具有 +1 攻击力。',
    '其他友方英国陆军具有 +2 攻击力。',
)


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


def _logic_source():
    """模块**逻辑**源码：去掉模块 docstring 与整行注释。

    本层 docstring 会列真实卡名与卡号（供复核），但"池筛选不得硬编码卡号"这条不变式
    约束的是**代码**，所以这里只检查去掉说明文字后的部分。
    """
    source = MODULE_PATH.read_text(encoding='utf-8')
    doc = ast.get_docstring(ast.parse(source))
    if doc:
        source = source.replace(doc, '')
    return '\n'.join(line for line in source.splitlines()
                     if not line.lstrip().startswith('#'))


class CompileTests(unittest.TestCase):
    """编译层：真实牌文正例、逐牌冻结命中、相似反例、T8 边界、与历史模板的边界。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '')
                     for cid in cls.facts.catalog.cards}

    def _names(self, card_id):
        return [item['name'] for item in effect_lang.compile_all(self.texts[card_id])]

    def _hits(self, template):
        return {cid for cid, text in self.texts.items()
                if text.strip() and template in
                [item['name'] for item in effect_lang.compile_all(text)]}

    def test_every_template_has_real_card_positives(self):
        """每条模板的正例都必须是**真实牌文**（从卡池按卡号取原文）。"""
        for template in NEW_TEMPLATES:
            card_ids = PINNED_HITS[template]
            self.assertTrue(card_ids, '%s 没有正例' % template)
            for card_id in card_ids:
                self.assertIn(template, self._names(card_id),
                              '%s 未命中 %s：%s' % (template, card_id, self.texts[card_id]))

    def test_hit_sets_are_pinned(self):
        """逐牌命中清单＝冻结值；变化必须显式改这里（本层不得悄悄扩面）。"""
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                self.assertEqual(self._hits(template), set(card_ids))

    def test_similar_real_texts_are_refused(self):
        for template, card_id, why in REFUSED:
            with self.subTest(card_id=card_id, template=template):
                self.assertNotIn(template, self._names(card_id),
                                 '%s（%s）被误命中：%s' % (card_id, why, self.texts[card_id]))

    def test_t8_counting_sentences_are_refused(self):
        """把"每有／等同于"塞进本层句型：一条都不许命中（T7/T8 的硬边界）。"""
        for template, text in T8_COUNTING:
            with self.subTest(template=template, text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertNotIn(template, names, text)
                self.assertFalse(set(names) & set(NEW_TEMPLATES), names)

    def test_t8_counting_real_cards_are_left_to_the_scaling_layer(self):
        """真实计数牌文不得落进本层（48th／m6 用"每有"，252nd 用"每"）。"""
        for card_id in ('48th_armored_infantry', 'm6', 'spirit_of_rome',
                        '133rd_ironman', '4th_guards_rifles'):
            with self.subTest(card_id=card_id):
                names = self._names(card_id)
                self.assertFalse(set(names) & set(NEW_TEMPLATES), names)

    def test_sole_effect_rule_rejects_unmodeled_tails(self):
        """带未建模尾句／并列效果的真实牌文一律整条拒绝（不半编译）。"""
        for card_id, tail in (('alpenfestung', '从卡组顶移除 10 张牌'),
                              ('ancient_empire', '抽 1 张'),
                              ('252nd_rifles_vet', '无法被压制或被抑制'),
                              ('162nd_regiment', '完全修复所有友方步兵')):
            with self.subTest(card_id=card_id):
                self.assertIn(tail, self.texts[card_id])
                self.assertFalse(set(self._names(card_id)) & set(NEW_TEMPLATES),
                                 self.texts[card_id])

    def test_historical_templates_keep_winning(self):
        for text, expected in HISTORICAL_OWNS:
            with self.subTest(text=text):
                compiled = effect_lang.compile_effect(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], expected, text)

    def test_group_attack_aura_is_not_claimed_by_single_target_template(self):
        """第二十一批：`attack_delta` 只能改**一个实例**的面板，整组光环必须拒绝。

        这些句子以前被它命中并编译成"给一个指定目标 +N"，是语义错位；
        真正的光环层要接进 `current_stats` 之后才能实现（已登记承接）。
        """
        for text in GROUP_ATTACK_AURA_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertNotIn('attack_delta', names, text)
        # 正向对照：单体形式必须仍然命中
        for text in ('使其获得 +2 攻击力。', '使 1 个友方单位获得 +2 攻击力。',
                     '本单位获得 +3 攻击力。'):
            with self.subTest(single=text):
                self.assertEqual(effect_lang.compile_effect(text)['name'], 'attack_delta', text)

    def test_all_hits_are_chosen_by_this_layer(self):
        """本层命中的每一张牌，`compile_effect` 选中的都必须是本层模板（不是被历史模板抢走）。"""
        for template, card_ids in PINNED_HITS.items():
            for card_id in card_ids:
                with self.subTest(card_id=card_id):
                    # 与覆盖率同一口径：把卡类型传进去（指令＝打出即结算，触发已知）
                    compiled = effect_lang.compile_effect(
                        self.texts[card_id], self.facts.get(card_id)['type'])
                    self.assertEqual(compiled['name'], template, self.texts[card_id])
                    self.assertFalse(compiled.get('partial'), '触发已归类，不应标 partial')

    def test_layer_never_co_occurs_with_another_template(self):
        """本层与任何其它模板**不同卡共现**：出现共现说明边界没划清，必须先裁决。"""
        for card_id, text in self.texts.items():
            if not text.strip():
                continue
            names = [item['name'] for item in effect_lang.compile_all(text)]
            if set(names) & set(NEW_TEMPLATES):
                self.assertEqual(len(names), 1,
                                 '%s 同时命中 %s' % (card_id, names))

    def test_no_existing_card_changes_its_chosen_template(self):
        """把本层从择优顺序里去掉，逐卡重算：既有牌选中的模板必须一模一样。"""
        order_without = [name for name in effect_registry.effect_order()
                         if name not in NEW_TEMPLATES]
        for card_id, text in self.texts.items():
            if not text.strip():
                continue
            by_name = {item['name']: item for item in effect_lang.compile_all(text)}
            if not by_name:
                continue
            before = next((name for name in order_without if name in by_name), None)
            before = effect_lang.prefer_first_name(text, before)
            if before is None:
                continue          # 只有本层模板命中 → 属本层新增覆盖
            after = effect_lang.compile_effect(text)['name']
            self.assertEqual(before, after, '%s：%s' % (card_id, text))

    def test_new_templates_rank_after_every_historical_template(self):
        """层声明只把自己排在后面：历史 PRIORITY 前缀逐项不变（逐卡选中模板才不变）。"""
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        last_historical = len(historical) - 1
        for name in NEW_TEMPLATES:
            self.assertIn(name, order)
            self.assertGreater(order.index(name), last_historical, name)
        extra = effect_registry.state()['priority_extra']
        self.assertEqual(len(extra), len(set(extra)), 'priority_extra 不得重复')
        for name in NEW_TEMPLATES:
            self.assertIn(name, extra)

    def test_card_ids_are_not_hardcoded_in_the_layer(self):
        logic = _logic_source()
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                self.assertNotIn(card_id, logic, '池筛选不得硬编码卡号：%s' % card_id)

    def test_layer_has_no_random_dependency(self):
        """本层八条模板都是常量写法：不得 import random、不得碰 actions.rng。"""
        tree = ast.parse(MODULE_PATH.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')
            if isinstance(node, ast.Attribute):
                self.assertNotEqual(node.attr, 'rng', '不得读取 actions.rng')

    def test_subject_vocabulary_is_closed(self):
        """对象解析是**闭集**：卡组／手牌范围、引号卡名、混合对象、裸"所有单位"一律拒绝。"""
        ok = {'友方总部': 'hq', '双方总部': 'hq', '所有敌方单位': 'units',
              '1 个敌方单位': 'units', '所有友方单位': 'units', '本单位': 'self'}
        for who, scope in ok.items():
            with self.subTest(who=who):
                spec = effects_aura._parse_subject(who, allow_hq=True)
                self.assertIsNotNone(spec, who)
                self.assertEqual(spec['scope'], scope)
        for who in ('卡组中所有英国单位', '手中所有单位', '所有单位', '1 个“军团”',
                    '所有友方步兵和总部', '手牌和卡组中的所有苏联坦克'):
            with self.subTest(who=who):
                self.assertIsNone(effects_aura._parse_subject(who, allow_hq=True), who)
        self.assertIsNone(effects_aura._parse_subject('友方总部', allow_hq=False),
                          '面板翻倍没有总部写法')


class PanelEditTests(unittest.TestCase):
    """执行层：面板设定／翻倍／群体加成真的落到实例与总部上，且不越界。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, raw in cls.facts.catalog.cards.items()
                            if raw.get('type') == 'infantry')
        cls.tank = next(cid for cid, raw in cls.facts.catalog.cards.items()
                        if raw.get('type') == 'tank')

    def _actions(self, spec=None):
        gs = build_state(self.facts, spec or {'self': {'cp': 20}})
        return gs, Actions(gs, {})

    def _compile(self, card_id):
        text = self.facts.get(card_id)['effect']
        compiled = effect_lang.compile_effect(text)
        self.assertIsNotNone(compiled, text)
        self.assertIn(compiled['name'], NEW_TEMPLATES, text)
        return compiled

    def _defense(self, inst):
        return inst.current_stats(self.facts)['defense']

    # ── aoe_defense_other_friendly ───────────────────────────
    def test_group_defense_excludes_the_source_when_target_is_given(self):
        compiled = self._compile('26_engineer_regiment')
        self.assertEqual(compiled['value'], 2)
        self.assertFalse(compiled['requires_target'])
        spec = {'self': {'cp': 20, 'support': [self.infantry, self.tank, None, None]}}
        gs, actions = self._actions(spec)
        source, other = gs.players['self'].support[0], gs.players['self'].support[1]
        result = compiled['run'](actions, 'self', target=source)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['excluded_source'], source.inst)
        self.assertEqual(other.defense_delta, 2)
        self.assertEqual(source.defense_delta, 0, '"其他友方单位"不得包含来源自身')

    def test_group_defense_without_target_buffs_all_and_says_so(self):
        compiled = self._compile('26_engineer_regiment')
        spec = {'self': {'cp': 20, 'support': [self.infantry, self.tank, None, None]}}
        gs, actions = self._actions(spec)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['source_known'])
        self.assertIn('其他友方单位', result['assumption'])
        for inst in gs.players['self'].units_on_board():
            self.assertEqual(inst.defense_delta, 2)

    def test_group_defense_touches_own_side_only(self):
        compiled = self._compile('26_engineer_regiment')
        spec = {'self': {'cp': 20, 'support': [self.infantry, None, None, None]},
                'opp': {'support': [self.tank, None, None, None]}}
        gs, actions = self._actions(spec)
        compiled['run'](actions, 'self')
        self.assertEqual(gs.players['opp'].support[0].defense_delta, 0)

    # ── defense_set ──────────────────────────────────────────
    def test_hq_defense_is_set_to_the_written_value(self):
        compiled = self._compile('great_patriotic_war')
        self.assertEqual(compiled['scope'], 'hq')
        self.assertFalse(compiled['requires_target'])
        gs, actions = self._actions({'self': {'cp': 20}, 'opp': {'cp': 20}})
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].hq, 12)
        self.assertEqual(gs.players['opp'].hq, 12)
        self.assertEqual([row['side'] for row in result['hq']], ['self', 'opp'])

    def test_all_enemy_units_defense_is_set(self):
        compiled = self._compile('monsoon_rot')
        self.assertFalse(compiled['requires_target'])
        spec = {'self': {'cp': 20, 'support': [self.infantry, None, None, None]},
                'opp': {'support': [self.tank, None, None, None],
                        'frontline': [self.infantry, None, None, None]}}
        gs, actions = self._actions(spec)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        for inst in gs.players['opp'].units_on_board():
            self.assertEqual(self._defense(inst), 1)
        self.assertEqual(gs.players['self'].support[0].defense_delta, 0,
                         '不得顺手改友方面板')

    def test_single_enemy_unit_defense_set_needs_a_target(self):
        compiled = self._compile('no_9_commando')
        self.assertTrue(compiled['requires_target'])
        spec = {'self': {'cp': 20, 'support': [self.infantry, None, None, None]},
                'opp': {'support': [self.tank, None, None, None],
                        'hand': [self.infantry]}}
        gs, actions = self._actions(spec)
        missing = compiled['run'](actions, 'self')
        self.assertFalse(missing['ok'])
        self.assertIn('指定目标', missing['reason'])

        enemy = gs.players['opp'].support[0]
        ok = compiled['run'](actions, 'self', target=enemy)
        self.assertTrue(ok['ok'], ok)
        self.assertEqual(self._defense(enemy), 1)

        friendly = gs.players['self'].support[0]
        wrong_side = compiled['run'](actions, 'self', target=friendly)
        self.assertFalse(wrong_side['ok'])
        self.assertIn('阵营', wrong_side['reason'])

        off_board = gs.players['opp'].hand[0]
        self.assertFalse(compiled['run'](actions, 'self', target=off_board)['ok'])

    def test_defense_set_without_context_is_refused_not_raised(self):
        compiled = self._compile('monsoon_rot')
        result = compiled['run'](None, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('reason', result)

    # ── panel_double ─────────────────────────────────────────
    def test_all_friendly_units_are_doubled(self):
        compiled = self._compile('strategic_planning')
        self.assertFalse(compiled['requires_target'])
        spec = {'self': {'cp': 20, 'support': [self.infantry, self.tank, None, None]},
                'opp': {'support': [self.infantry, None, None, None]}}
        gs, actions = self._actions(spec)
        before = [inst.current_stats(self.facts) for inst
                  in gs.players['self'].units_on_board()]
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        for inst, old in zip(gs.players['self'].units_on_board(), before):
            now = inst.current_stats(self.facts)
            self.assertEqual(now['attack'], 2 * old['attack'])
            self.assertEqual(now['defense'], 2 * old['defense'])
        self.assertEqual(gs.players['opp'].support[0].attack_delta, 0)

    def test_single_friendly_unit_double_needs_a_target(self):
        compiled = self._compile('patriotic_zeal')
        self.assertTrue(compiled['requires_target'])
        spec = {'self': {'cp': 20, 'support': [self.infantry, None, None, None]}}
        gs, actions = self._actions(spec)
        self.assertFalse(compiled['run'](actions, 'self')['ok'])
        inst = gs.players['self'].support[0]
        before = inst.current_stats(self.facts)
        result = compiled['run'](actions, 'self', target=inst)
        self.assertTrue(result['ok'], result)
        after = inst.current_stats(self.facts)
        self.assertEqual(result['changed'][0]['before'], (before['attack'], before['defense']))
        self.assertEqual(after['attack'], 2 * before['attack'])
        self.assertEqual(after['defense'], 2 * before['defense'])

    def test_self_double_needs_the_source_instance(self):
        compiled = self._compile('1st_texas_infantry')
        self.assertTrue(compiled['requires_target'])
        spec = {'self': {'cp': 20, 'support': [self.tank, None, None, None]}}
        gs, actions = self._actions(spec)
        missing = compiled['run'](actions, 'self')
        self.assertFalse(missing['ok'])
        self.assertIn('自身实例', missing['reason'])
        inst = gs.players['self'].support[0]
        before = inst.current_stats(self.facts)
        self.assertTrue(compiled['run'](actions, 'self', target=inst)['ok'])
        self.assertEqual(inst.current_stats(self.facts)['attack'], 2 * before['attack'])

    def test_double_clears_the_temporary_defense_ledger(self):
        """翻倍要改的是**当前值**；临时加成账的防御分量必须清掉，否则到期回退会拽回去。"""
        compiled = self._compile('strategic_planning')
        spec = {'self': {'cp': 20, 'support': [self.tank, None, None, None]}}
        gs, actions = self._actions(spec)
        inst = gs.players['self'].support[0]
        inst.attack_delta = 1
        inst.defense_delta = 3
        inst.temporary_buffs.append((gs.turn, 0, 3))
        base = self.facts.get(inst.card_id)
        self.assertTrue(compiled['run'](actions, 'self')['ok'])
        self.assertEqual(inst.temporary_buffs, [(gs.turn, 0, 0)])
        self.assertEqual(inst.attack_delta, base['attack'] + 2)
        self.assertEqual(inst.defense_delta, base['defense'] + 6)
        now = inst.current_stats(self.facts)
        self.assertEqual(now['attack'], 2 * (base['attack'] + 1))
        self.assertEqual(now['defense'], 2 * (base['defense'] + 3))

    def test_double_without_numeric_panel_is_refused(self):
        """没有数值攻防的实例（如总部类）不得被"翻倍"硬改成 0。"""
        compiled = self._compile('strategic_planning')
        gs, actions = self._actions({'self': {'cp': 20}})
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['changed'], [])
        self.assertEqual(gs.players['self'].support, [None] * len(gs.players['self'].support))

    # ── in_hand_cost_delta ───────────────────────────────────
    def test_in_hand_cost_delta_writes_the_instance_cost_delta(self):
        compiled = self._compile('wellington')
        self.assertEqual(compiled['value'], -2)
        self.assertTrue(compiled['requires_target'])
        gs, actions = self._actions({'self': {'cp': 20, 'hand': ['wellington']}})
        inst = gs.players['self'].hand[0]
        self.assertEqual(inst.zone, HAND)
        result = compiled['run'](actions, 'self', target=inst)
        self.assertTrue(result['ok'], result)
        self.assertEqual(inst.cost_delta, -2)
        self.assertEqual(result['cost_delta_after'], -2)
        self.assertEqual(inst.current_cost(self.facts),
                         self.facts.get('wellington')['cost'] - 2)

    def test_in_hand_cost_delta_accumulates_per_trigger(self):
        compiled = self._compile('34th_guards')
        gs, actions = self._actions({'self': {'cp': 20, 'hand': ['34th_guards']}})
        inst = gs.players['self'].hand[0]
        compiled['run'](actions, 'self', target=inst)
        compiled['run'](actions, 'self', target=inst)
        self.assertEqual(inst.cost_delta, -4, '每次触发各写一次（-2 × 2）')
        self.assertEqual([m.kind for m in actions.mutations], ['cost_delta', 'cost_delta'])

    def test_in_hand_cost_delta_refuses_when_not_in_hand(self):
        compiled = self._compile('39th_bologna_regiment')
        self.assertEqual(compiled['value'], 1)
        spec = {'self': {'cp': 20, 'support': ['39th_bologna_regiment', None, None, None]}}
        gs, actions = self._actions(spec)
        inst = gs.players['self'].support[0]
        result = compiled['run'](actions, 'self', target=inst)
        self.assertFalse(result['ok'])
        self.assertIn('不在手牌中', result['reason'])
        self.assertEqual(inst.cost_delta, 0, '条件不成立时不得改花费')

    def test_target_requiring_templates_are_refused_without_target(self):
        for card_id in ('no_9_commando', 'patriotic_zeal', '1st_texas_infantry',
                        'wellington'):
            with self.subTest(card_id=card_id):
                compiled = self._compile(card_id)
                self.assertTrue(compiled['requires_target'], card_id)
                gs, actions = self._actions({'self': {'cp': 20}})
                result = compiled['run'](actions, 'self')
                self.assertFalse(result['ok'], card_id)
                self.assertIn('reason', result)


class PassiveModifierTests(unittest.TestCase):
    """静态"受到的伤害"修正：只登记被动规格（战斗层读取），本层不直接改血。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _compile(self, card_id):
        text = self.facts.get(card_id)['effect']
        compiled = effect_lang.compile_effect(text)
        self.assertIsNotNone(compiled, text)
        self.assertIn(compiled['name'], NEW_TEMPLATES, text)
        return compiled

    def test_hq_damage_reduction_registers_a_passive_spec(self):
        compiled = self._compile('593rd_jasco')
        self.assertEqual(compiled['value'], 1)
        self.assertFalse(compiled['requires_target'])
        # 第二十一批：passives.py 已成为消费者（combat.py 的总部伤害入口接上），
        # 因此不再是 not_wired；接线由 test_sim_passives.py 的执行用例证明。
        self.assertFalse(compiled['not_wired'], '已接入就必须把 not_wired 改成 False')
        result = compiled['run'](None, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['passive'], 'hq_damage_reduction')
        self.assertEqual(result['spec'], {'scope': 'hq', 'side': 'self', 'value': -1})
        self.assertIn('passives.py', result['note'])

    def test_passive_templates_are_wired_into_combat(self):
        """四条被动必须在 passives 的消费集合里，且 combat 真的调用它。"""
        import passives
        expected = {'hq_damage_reduction', 'unit_combat_damage_reduction',
                    'unit_combat_damage_cap', 'unit_combat_damage_multiplier'}
        self.assertTrue(expected <= passives.PASSIVE_TEMPLATES)
        source = (pathlib.Path(__file__).resolve().parent / 'combat.py').read_text(encoding='utf-8')
        self.assertIn('passives.combat_damage(', source)
        self.assertIn('passives.hq_damage(', source)

    def test_unit_combat_damage_reduction_keeps_the_versus_types(self):
        compiled = self._compile('p39_airacobra')
        self.assertEqual(compiled['value'], 2)
        self.assertEqual(compiled['versus_types'], ['infantry', 'tank', 'artillery'])
        result = compiled['run'](None, 'self')
        self.assertEqual(result['passive'], 'unit_combat_damage_reduction')
        self.assertEqual(result['spec']['value'], -2)
        self.assertEqual(result['spec']['versus_types'], ['infantry', 'tank', 'artillery'])

    def test_cap_and_multiplier_are_distinct_specs(self):
        cap = self._compile('2nd_california')
        self.assertEqual(cap['run'](None, 'self')['spec'], {'scope': 'self_combat', 'cap': 1})
        multiplier = self._compile('2nd_marines_battalion')
        self.assertEqual(multiplier['run'](None, 'self')['spec'],
                         {'scope': 'self_combat', 'multiplier': 2})

    def test_passive_templates_do_not_mutate_the_board(self):
        gs = build_state(self.facts, {'self': {'cp': 20}})
        actions = Actions(gs, {})
        before = (dict(gs.players['self'].__dict__), list(actions.mutations))
        for card_id in ('593rd_jasco', 'p39_airacobra', '2nd_california',
                        '2nd_marines_battalion'):
            self._compile(card_id)['run'](actions, 'self')
        self.assertEqual(actions.mutations, before[1])
        self.assertEqual(gs.players['self'].hq, before[0]['hq'])


class StaticAuraQueryTests(unittest.TestCase):
    """`tools/sim/auras.py`：静态群体光环真的接进面板读取路径（ITEM-0091-AURA-PANEL-READ）。

    正例用真实牌文与真实卡池实例；反例覆盖"不该加成"的四种情形（阵营不符／兵种不符／
    来源自身／敌方来源）。`defense` 通道合成句覆盖——卡池里没有"群体 +N 防御力"的真实牌文。
    """

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.by_type_faction = {}
        for card_id, raw in cls.facts.catalog.cards.items():
            cls.by_type_faction.setdefault((raw.get('type'), raw.get('faction')),
                                           card_id)

    def _pick(self, card_type, faction):
        """按兵种／阵营从卡池取一个真实卡号（不猜卡名）。"""
        found = self.by_type_faction.get((card_type, faction))
        self.assertIsNotNone(found, '%s/%s 在卡池里不存在' % (card_type, faction))
        return found

    def _state(self, self_support=(), self_front=(), opp_front=(), opp_support=()):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'support': list(self_support) + [None] * 4,
                     'frontline': list(self_front) + [None] * 4},
            'opp': {'cp': 20, 'support': list(opp_support) + [None] * 4,
                    'frontline': list(opp_front) + [None] * 4},
        })
        return gs, Actions(gs, {})

    def test_board_auras_returns_the_contract_shape(self):
        gs, actions = self._state(self_support=['type_92_105mm_field_gun'],
                                  self_front=[self._pick('infantry', 'Soviet')])
        specs = auras.board_auras(gs, 'self')
        self.assertEqual(len(specs), 1)
        spec = specs[0]
        self.assertEqual(set(spec), {'source', 'attack', 'defense', 'types',
                                     'factions', 'exclude_source'})
        self.assertIs(spec['source'], gs.players['self'].support[0])
        self.assertEqual(spec['attack'], 1)
        self.assertEqual(spec['defense'], 0)
        self.assertEqual(spec['types'], ('infantry',))
        self.assertIsNone(spec['factions'])
        self.assertFalse(spec['exclude_source'])

    def test_attack_delta_matches_type_and_side(self):
        infantry = self._pick('infantry', 'Soviet')
        tank = self._pick('tank', 'Soviet')
        gs, actions = self._state(self_support=['type_92_105mm_field_gun'],
                                  self_front=[infantry], opp_front=[infantry])
        self.assertEqual(auras.attack_delta(gs, gs.players['self'].frontline[0]), 1)
        self.assertEqual(auras.defense_delta(gs, gs.players['self'].frontline[0]), 0)
        # 反例：兵种不符（坦克）／阵营是敌方 → 都不加
        gs2, _ = self._state(self_support=['type_92_105mm_field_gun'],
                             self_front=[tank], opp_front=[infantry])
        self.assertEqual(auras.attack_delta(gs2, gs2.players['self'].frontline[0]), 0)
        self.assertEqual(auras.attack_delta(gs2, gs2.players['opp'].frontline[0]), 0,
                         '光环只作用于来源方自己')

    def test_exclude_source_skips_the_aura_source_itself(self):
        tank = self._pick('tank', 'Soviet')
        infantry = self._pick('infantry', 'Soviet')
        gs, actions = self._state(self_support=['type_93'],
                                  self_front=[tank, infantry])
        source = gs.players['self'].support[0]
        other_tank, other_infantry = gs.players['self'].frontline[0], gs.players['self'].frontline[1]
        self.assertEqual(auras.attack_delta(gs, source), 0, '"其他友方单位"不含来源自身')
        self.assertEqual(auras.attack_delta(gs, other_tank), 1)
        self.assertEqual(auras.attack_delta(gs, other_infantry), 1)

    def test_faction_filter_only_buffs_that_faction(self):
        gs, actions = self._state(self_support=['1st_london_brigade'],
                                  self_front=[self._pick('infantry', 'Britain'),
                                              self._pick('infantry', 'Soviet'),
                                              self._pick('fighter', 'Britain')])
        brit_inf, sov_inf, brit_fighter = (gs.players['self'].frontline[0],
                                           gs.players['self'].frontline[1],
                                           gs.players['self'].frontline[2])
        self.assertEqual(auras.attack_delta(gs, brit_inf), 2)
        self.assertEqual(auras.attack_delta(gs, sov_inf), 0, '阵营不符不加')
        self.assertEqual(auras.attack_delta(gs, brit_fighter), 0, '"英国陆军"不含空军')

    def test_aura_stops_when_the_source_is_inhibited_or_leaves_the_board(self):
        infantry = self._pick('infantry', 'Soviet')
        gs, actions = self._state(self_support=['type_92_105mm_field_gun'],
                                  self_front=[infantry])
        unit = gs.players['self'].frontline[0]
        self.assertEqual(auras.attack_delta(gs, unit), 1)
        gs.players['self'].support[0].inhibit()
        self.assertEqual(auras.attack_delta(gs, unit), 0, '被抑制来源的光环必须失效')
        gs2, _ = self._state(self_support=['type_92_105mm_field_gun'],
                             self_front=[infantry])
        source = gs2.players['self'].support[0]
        gs2.players['self'].remove_from_board(source)
        self.assertEqual(auras.board_auras(gs2, 'self'), [], '离场来源不再提供光环')

    def test_enemy_sources_never_buff_this_side(self):
        infantry = self._pick('infantry', 'Soviet')
        gs, actions = self._state(self_front=[infantry],
                                  opp_support=['type_92_105mm_field_gun'])
        self.assertEqual(auras.attack_delta(gs, gs.players['self'].frontline[0]), 0)

    def test_defense_channel_uses_the_same_matching(self):
        """卡池没有"群体 +N 防御力"的真实牌文，因此这一条用**合成文本＋合成规格**验证通道。"""
        compiled = effect_lang.compile_effect('所有友方步兵具有 +2 防御力。')
        self.assertEqual(compiled['name'], 'static_stat_aura')
        self.assertEqual(compiled['aura'], {'attack': 0, 'defense': 2,
                                            'types': ('infantry',), 'factions': None,
                                            'exclude_source': False})
        infantry = self._pick('infantry', 'Soviet')
        tank = self._pick('tank', 'Soviet')
        gs, _ = self._state(self_front=[infantry, tank])
        original = auras.board_auras
        auras.board_auras = lambda gs_, side_: [
            {'source': gs.players['self'].support[0], 'attack': 0, 'defense': 2,
             'types': ('infantry',), 'factions': None, 'exclude_source': False}]
        try:
            self.assertEqual(auras.defense_delta(gs, gs.players['self'].frontline[0]), 2)
            self.assertEqual(auras.defense_delta(gs, gs.players['self'].frontline[1]), 0)
        finally:
            auras.board_auras = original

    def test_current_stats_adds_the_aura_only_when_gs_is_passed(self):
        """接线的判定：传 gs 才有光环分量，不传 gs 与拆分前完全一致（面板写入路径）。"""
        infantry = self._pick('infantry', 'Soviet')
        gs, actions = self._state(self_support=['type_92_105mm_field_gun'],
                                  self_front=[infantry])
        unit = gs.players['self'].frontline[0]
        base = self.facts.get(infantry)
        without = unit.current_stats(self.facts)
        self.assertEqual(without['attack'], base['attack'])
        self.assertEqual(without['aura_attack'], 0)
        with_gs = unit.current_stats(self.facts, gs)
        self.assertEqual(with_gs['attack'], base['attack'] + 1)
        self.assertEqual(with_gs['aura_attack'], 1)
        self.assertEqual(with_gs['attack_delta'], 0, '光环不得被写回实例的 attack_delta')

    def test_api_is_safe_without_gs_or_instance(self):
        gs, actions = self._state(self_support=['type_92_105mm_field_gun'])
        self.assertEqual(auras.board_auras(None, 'self'), [])
        self.assertEqual(auras.attack_delta(None, None), 0)
        self.assertEqual(auras.defense_delta(None, None), 0)
        self.assertEqual(auras.board_auras(gs, 'nobody'), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
