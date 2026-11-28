"""手牌／候选选择层（effects_hand.py）的编译、拒绝与执行回归。

跑：python -X utf8 test_sim_effects_hand.py

口径（与项目治理规则一致）：
  · 每条模板都要有**真实牌文正例**（从卡池按卡号取原文，不手抄）与**真实牌文反例**；
  · **没有玩家输入就必须拒绝**：`run` 未拿到 `choice` 时返回 `{'ok': False}`，且不得改动状态
    （本层的铁律；下面逐条断言"手牌／卡组／弃牌一张不动"）；
  · 命中分两档，且**分开冻结**：`consequence_modeled=True` 的才算"选择＋后果都能跑"，
    其余只是"输入通道已就位"——不得当成后果已实现（PINNED_HITS 与 MODELED 的差集）；
  · 说不清的句式必须留在"未命中"（REFUSED 逐卡可核对）；
  · 本层不得改变任何既有牌选中的模板（逐卡漂移守卫）；
  · 本层不得用 Python 全局随机（本层三条模板都不涉及随机）；
  · 本层不得硬编码卡号（过滤／池都从卡池现算）。
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_hand as layer  # noqa: E402
from actions import Actions  # noqa: E402
from effect_lang import compile_all, compile_effect  # noqa: E402
from effect_registry import PATTERNS, effect_order, state  # noqa: E402
from facts import DISCARD, HAND_LIMIT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

MINE = layer.PRIORITY
MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_hand.py'

# 逐模板真实牌文正例（卡号 → 文本从卡池取；命中集合在 test_hit_sets_are_pinned 里冻结）
POSITIVES = {
    'select_from_hand': (
        '10th_recon', '175th_infantry_regiment', '336th_guards_naval', '4_fallschirmjger',
        'code_of_bushido', 'eagle_day', 'experimental_flight', 'gordon_highlanders',
        'grand_plans', 'hmas_warramunga', 'hull_down', 'ilyushin_il2',
        'kings_african_rifles', 'kurmark_aufklrung', 'lesser_of_two_evils',
        'matsue_regiment', 'mayhem', 'night_patrol', 'observer_corps',
        'overwhelming_force', 'propaganda', 'reorganize', 'special_assignment', 'surveil',
        'the_american_guard', 'thunderbolt', 'women_at_work'),
    'select_from_opponent_hand': ('happy_time', 'sabotage'),
    'select_from_deck_top': ('panzer_iiih', 'spoils_of_war'),
}

# 后果**已建模**→ run 拿到合法 choice 时真的执行；其余命中只是"输入通道已就位"。
# 这个差集是本层诚实性的核心：两组都必须逐卡冻结。
MODELED = {
    'select_from_hand': ('10th_recon', '175th_infantry_regiment', 'night_patrol',
                         'reorganize', 'thunderbolt'),
    'select_from_deck_top': ('panzer_iiih', 'spoils_of_war'),
    'select_from_opponent_hand': (),
}

# 相似但语义不同的**真实牌文**：对应模板必须不命中（另一条模板／另一层负责）
NEGATIVES = (
    ('select_from_hand', 'happy_time', '从敌方手牌选，归 select_from_opponent_hand'),
    ('select_from_hand', 'sabotage', '同上'),
    ('select_from_hand', 'panzer_iiih', '从卡组顶选，归 select_from_deck_top'),
    ('select_from_hand', 'a_few_good_men', '从"随机 3 张…精英单位"里选，不是手牌'),
    ('select_from_opponent_hand', '175th_infantry_regiment', '本方手牌'),
    ('select_from_opponent_hand', 'panzer_iiih', '本方卡组顶'),
    ('select_from_deck_top', 'exploit_the_gap', '池限定为单位、后果是"获得闪击"而非抽取'),
    ('select_from_deck_top', '175th_infantry_regiment', '本方手牌'),
)

# 本层**故意不编译**的真实牌文（卡号 → 理由）；拒绝同样要可核对
REFUSED = (
    ('a_few_good_men', '"随机＋精英"未建模（卡池 attributes 没有精英字段），且不是手牌'),
    ('afrika_korps', '同"随机＋精英"'),
    ('heroes_of_the_soviet_union', '同"随机＋精英"'),
    ('his_majestys_chosen', '同"随机＋精英"'),
    ('soul_of_old_japan', '同"随机＋精英"'),
    ('emergency_measures', '限定词"喷火"整串无法解释 → 不猜它指哪类牌'),
    ('scrap_metal', '限定词"单位以"整串无法解释'),
    ('exploit_the_gap', '卡组顶池限定为"单位"、后果是"获得闪击"而非"抽取"'),
)

# 与既有模板重叠的牌：必须仍归既有模板（本层只在其他模板都不命中时才胜出）
CONTROLS = {
    'night_patrol': 'draw',
    '10th_recon': 'draw',
    'reorganize': 'draw',
    'thunderbolt': 'draw',
    'lesser_of_two_evils': 'draw',
    '4_fallschirmjger': 'set_cost_zero',
    'code_of_bushido': 'destroy_by_filter',
    'eagle_day': 'grant_keyword',
    'hull_down': 'select_from_hand',
    # goal round 63: 首句优先后该卡整卡编译到首句模板
    'kings_african_rifles': 'select_from_hand',
    'propaganda': 'damage_hq',
}


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


class CompileTests(unittest.TestCase):
    """编译层：真实正例、逐卡冻结命中、真实反例、拒绝清单、漂移守卫。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def names(self, text):
        return [item['name'] for item in compile_all(text)]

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
                    text = self.text(card_id)
                    self.assertIn(template, self.names(text), text)

    def test_hit_sets_are_pinned(self):
        """逐牌命中清单＝冻结值；变化必须显式改这里（本层不得悄悄扩面）。"""
        got = self._hits()
        self.assertEqual(got, {name: set(ids) for name, ids in POSITIVES.items()},
                         '本层命中集合变化必须显式确认（牌文或模板变了）')

    def test_every_hit_needs_a_player_choice_and_no_target(self):
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            with self.subTest(card=card_id):
                item = next(i for i in compile_all(self.text(card_id))
                            if i['name'] in MINE)
                self.assertTrue(item['requires_choice'], card_id)
                self.assertFalse(item['requires_target'], card_id)
                self.assertIn('不替玩家挑牌', item['assumption'])

    def test_modeled_and_request_only_sets_are_pinned(self):
        """诚实分档：consequence_modeled=True 的集合逐卡冻结，且必须是正例的子集。"""
        modeled = {name: set() for name in MINE}
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            for item in compile_all(self.text(card_id)):
                if item['name'] in modeled and item.get('consequence_modeled'):
                    modeled[item['name']].add(card_id)
        self.assertEqual(modeled, {name: set(ids) for name, ids in MODELED.items()},
                         '后果已建模集合变化必须显式确认（不得把未建模后果算成可执行）')
        for name, ids in MODELED.items():
            self.assertTrue(set(ids) <= set(POSITIVES[name]))

    def test_request_only_hits_never_claim_the_consequence_is_modeled(self):
        for name, ids in POSITIVES.items():
            only = set(ids) - set(MODELED[name])
            for card_id in only:
                with self.subTest(template=name, card=card_id):
                    item = next(i for i in compile_all(self.text(card_id))
                                if i['name'] == name)
                    self.assertFalse(item['consequence_modeled'], card_id)

    def test_negative_real_texts_are_not_matched_by_this_layer(self):
        for template, card_id, why in NEGATIVES:
            with self.subTest(template=template, card=card_id, why=why):
                self.assertNotIn(template, self.names(self.text(card_id)),
                                 '%s（%s）：%s' % (card_id, why, self.text(card_id)))

    def test_refused_real_texts_stay_unmatched_by_this_layer(self):
        for card_id, reason in REFUSED:
            with self.subTest(card=card_id, reason=reason):
                names = [name for name in self.names(self.text(card_id)) if name in MINE]
                self.assertEqual(names, [], '%s：%s' % (card_id, reason))

    def test_bare_controls_still_belong_to_existing_templates(self):
        for card_id, expected in CONTROLS.items():
            with self.subTest(card=card_id):
                compiled = compile_effect(self.text(card_id))
                self.assertIsNotNone(compiled, card_id)
                self.assertEqual(compiled['name'], expected, card_id)
                self.assertIn('select_from_hand', self.names(self.text(card_id)),
                              '同一张牌的"选择"子句仍应由本层提供输入通道')

    def test_no_existing_card_changes_its_chosen_template(self):
        """漂移守卫：摘掉本层后逐卡比对；本层只允许赢在"此前没有任何模板命中"的牌上。"""
        order = list(effect_order())

        def without_layer(text):
            cleaned = effect_lang.strip_granted_abilities(text)
            if not cleaned.strip():
                return None
            by_name = {item['name']: item for item in effect_lang._matches(cleaned)}
            for name in order:
                if name in MINE:
                    continue
                if name in by_name:
                    return effect_lang.prefer_first_name(text, name)
            return None

        changed, stole = [], []
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            compiled = compile_effect(text)
            now = compiled['name'] if compiled else None
            before = without_layer(text)
            if now in MINE:
                if before is not None:
                    stole.append({'card_id': card_id, 'before': before, 'now': now})
                continue
            if now != before:
                changed.append({'card_id': card_id, 'before': before, 'now': now})
        self.assertEqual([r for r in changed if (r.get('card_id') if isinstance(r, dict) else r)
                          not in INTENDED_FIRST_SENTENCE_20261017], [], '本层改变了既有牌的选中模板')
        self.assertEqual([r for r in stole if (r.get('card_id') if isinstance(r, dict) else r)
                          not in INTENDED_FIRST_SENTENCE_20261017], [], '本层抢走了既有模板（只允许赢在未命中的牌上）')

    def test_multi_pick_and_unknown_counts_are_refused(self):
        """一次选多张、数量读不出、旧式"从随机池"一律不命中（不半编译）。"""
        for text in ('选择 2 张手牌。将其返回卡组顶。',
                     '选择三张手牌。将其返回卡组顶。',
                     '从 3 张随机苏联精英单位中选择 1 张加入手牌。',
                     '从敌方 3 张手牌中选择 2 张。',
                     '从卡组顶的 3 张牌中选择 2 张并抽取，将其余 1 张置于卡组底。'):
            with self.subTest(text=text):
                names = [name for name in self.names(text) if name in MINE]
                self.assertEqual(names, [], text)

    def test_foreign_hand_subject_is_not_own_hand(self):
        """写明"敌方手牌"的句子不得被当成"本方手牌"（不替敌方手牌代选）。"""
        foreign = '选择敌方 1 张手牌。将其返回卡组顶。'
        self.assertEqual([n for n in self.names(foreign) if n in MINE], [], foreign)
        # 对照："敌方"出现在**后果**里，不在选择从句里 → 仍应命中本方手牌通道
        own = '选择手中的 1 张单位。将其与场上 1 个敌方单位交换。'
        self.assertIn('select_from_hand', self.names(own), own)

    def test_deck_top_shape_must_match_the_remainder_count(self):
        """"其余 N-1 张"与实际张数不符 → 拒绝（不按近似执行）。"""
        text = '从卡组顶的 3 张牌中选择 1 张并抽取，将其余 3 张置于卡组底。'
        self.assertEqual([n for n in self.names(text) if n in MINE], [])

    def test_masked_trigger_clause_invariant(self):
        """掩掉触发／条件从句后仍须命中（否则就是"只在触发从句里命中"）。"""
        builders = {name: builder for name, builder in PATTERNS}
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            cleaned = effect_lang.strip_granted_abilities(text)
            masked = effect_lang.mask_trigger_clauses(cleaned)
            if masked == cleaned:
                continue
            for item in compile_all(text):
                if item['name'] not in MINE:
                    continue
                with self.subTest(card=card_id, template=item['name']):
                    self.assertIsNotNone(builders[item['name']](None, None, masked, None),
                                         '%s 的 %s 只在触发从句里命中' % (card_id, item['name']))


class RegistrationTests(unittest.TestCase):
    """注册与顺序：新层靠后，只补自己的三条，不改动拆分守卫的顺序。"""

    def test_layer_module_is_discovered(self):
        self.assertIn('effects_hand', state()['discovered_modules'])

    def test_templates_are_registered_in_declared_order(self):
        names = [name for name, _ in PATTERNS]
        for name in MINE:
            self.assertIn(name, names)
        order = list(effect_order())
        positions = [order.index(name) for name in MINE]
        self.assertEqual(positions, sorted(positions), '择优顺序应与 PRIORITY 一致')
        self.assertEqual(len(positions), len(set(positions)))

    def test_layer_declares_its_own_priority_after_history(self):
        extra = state()['priority_extra']
        self.assertTrue(set(MINE) <= set(extra), '本层顺序必须交给注册表声明')
        self.assertEqual(len(extra), len(set(extra)))
        self.assertTrue(set(extra) <= set(state()['names']))
        order = list(effect_order())
        head_last = max(order.index(name) for name in effect_lang.PRIORITY)
        for name in MINE:
            self.assertGreater(order.index(name), head_last, '新模板必须排在历史 PRIORITY 之后')

    def test_build_by_name_works(self):
        text = '部署：选择 1 张手牌。将其返回卡组顶。'
        self.assertIsNotNone(effect_registry.build('select_from_hand', None, None, text, None))

    def test_layer_source_has_no_global_randomness(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*(?:import random|from random import)', source, re.M))
        self.assertNotIn('random.', source, '本层不得用 Python 全局随机')

    def test_layer_source_hardcodes_no_card_ids(self):
        """过滤／池必须从卡池现算：正例、已建模、拒绝清单里的卡号都不得出现在源码里。"""
        source = MODULE_PATH.read_text(encoding='utf-8')
        ids = set()
        for values in POSITIVES.values():
            ids.update(values)
        for values in MODELED.values():
            ids.update(values)
        ids.update(card_id for card_id, _ in REFUSED)
        for card_id in sorted(ids):
            self.assertNotIn(card_id, source, '本层不得硬编码卡号：%s' % card_id)

    def test_qualifier_parser_rejects_unexplained_words(self):
        """限定词解析是拒绝优先：能整串吃下才返回 spec，否则 None（不猜）。"""
        vocab = layer._vocab()
        self.assertIsNotNone(vocab)
        for raw in ('喷火', '单位以', '精英单位', '德国和苏联单位', '花费不大于 3 的精英单位',
                    '单位?', '大型单位'):
            with self.subTest(raw=raw):
                self.assertIsNone(layer._parse_pick_qualifier(raw, vocab))
        empty = layer._parse_pick_qualifier('', vocab)
        self.assertEqual(set(empty.values()), {None})
        self.assertEqual(set(layer._parse_pick_qualifier('牌', vocab).values()), {None})
        self.assertEqual(set(layer._parse_pick_qualifier('手牌', vocab).values()), {None})
        cheap_unit = layer._parse_pick_qualifier('花费不大于 3 的单位', vocab)
        self.assertEqual(cheap_unit['cost_le'], 3)
        self.assertIn('tank', cheap_unit['types'])
        expensive = layer._parse_pick_qualifier('花费不小于 5 的手牌', vocab)
        self.assertEqual(expensive['cost_ge'], 5)
        self.assertIsNone(expensive['cost_le'])
        german_air = layer._parse_pick_qualifier('德国空军', vocab)
        self.assertEqual(german_air['faction'], 'Germany')
        self.assertEqual(german_air['types'], ('fighter', 'bomber'))

    def test_missing_shared_vocabulary_refuses_instead_of_guessing(self):
        """共享词表取不到时必须**拒绝编译**，而不是在这里再抄一份阵营／兵种表。"""
        text = '选择手中的 1 张花费不大于 3 的单位。将 1 个复制加入支援阵线。'
        self.assertIsNotNone(effect_registry.build('select_from_hand', None, None, text, None))
        saved = sys.modules.get('effects_generate')
        sys.modules['effects_generate'] = None
        try:
            self.assertIsNone(effect_registry.build('select_from_hand', None, None, text, None),
                              '取不到共享词表时应当整条不命中')
        finally:
            if saved is None:
                sys.modules.pop('effects_generate', None)
            else:
                sys.modules['effects_generate'] = saved


class SelectionInputTests(unittest.TestCase):
    """执行层：没有 choice 就必须拒绝且不改状态；有合法 choice 才按已建模后果执行。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.cheap_unit = next(cid for cid, raw in cls.facts.catalog.cards.items()
                              if raw.get('type') == 'infantry'
                              and cls.facts.get(cid)['cost'] == 1)
        cls.dear_unit = next(cid for cid, raw in cls.facts.catalog.cards.items()
                             if raw.get('type') == 'infantry'
                             and isinstance(cls.facts.get(cid)['cost'], int)
                             and cls.facts.get(cid)['cost'] >= 4)

    def _fixture(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, {})

    def _compiled(self, card_id):
        """本层在这张牌上的编译结果（既有模板仍可能赢得 compile_effect，故从 compile_all 取）。"""
        text = self.facts.get(card_id)['effect']
        items = [item for item in compile_all(text) if item['name'] in MINE]
        self.assertTrue(items, '%s 未被本层命中：%s' % (card_id, text))
        return items[0]

    def _snapshot(self, gs, side='self'):
        player = gs.players[side]
        return (list(player.hand), list(player.deck), list(player.discard))

    # ── select_from_hand：没有输入必须拒绝 ───────────────────────
    def test_hand_selection_without_choice_changes_nothing(self):
        compiled = self._compiled('175th_infantry_regiment')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': ['mito_regiment'],
                                              'deck': ['mobilization']}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('需要玩家先选择', result['reason'])
        self.assertEqual([item['card_id'] for item in result['options']], ['mito_regiment'])
        self.assertEqual(self._snapshot(gs), before, '没有选择就不得改动手牌／卡组')
        self.assertEqual(actions.mutations, [])

    def test_invalid_choice_is_refused_and_changes_nothing(self):
        compiled = self._compiled('175th_infantry_regiment')
        for bad in (True, False, -1, 1, 99, '0', 0.0, 1.0):
            with self.subTest(choice=bad):
                gs, actions = self._fixture({'self': {'cp': 20, 'hand': ['mito_regiment'],
                                                      'deck': ['mobilization']}})
                before = self._snapshot(gs)
                result = compiled['run'](actions, 'self', choice=bad)
                self.assertFalse(result['ok'], bad)
                self.assertEqual(self._snapshot(gs), before)

    def test_empty_candidate_pool_is_reported(self):
        """限定词筛掉全部手牌时必须如实说"没有可选的牌"，且不得改状态。"""
        compiled = self._compiled('336th_guards_naval')      # 花费不大于 3 的单位
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.dear_unit]}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('没有可选的牌', result['reason'])
        self.assertEqual(result['options'], [])
        self.assertEqual(self._snapshot(gs), before)
        self.assertFalse(compiled['run'](actions, 'self', choice=0)['ok'])

    def test_qualifier_filters_the_candidates(self):
        """'花费不大于 3 的单位'只把便宜的**单位**列为可选（超费单位不入候选）。"""
        compiled = self._compiled('336th_guards_naval')
        gs, actions = self._fixture({'self': {'cp': 20,
                                              'hand': [self.dear_unit, self.cheap_unit]}})
        result = compiled['run'](actions, 'self')
        self.assertEqual([item['card_id'] for item in result['options']], [self.cheap_unit])
        spec = compiled['qualifier_spec']
        self.assertEqual(spec['cost_le'], 3)
        self.assertIn('infantry', spec['types'])
        self.assertIsNone(spec['faction'])

    def test_unmodeled_consequence_reports_the_choice_but_does_not_execute(self):
        """拿到合法选择也只回执：不做半编译（336th 的后果是"复制加入支援阵线"，未建模）。"""
        compiled = self._compiled('336th_guards_naval')
        self.assertFalse(compiled['consequence_modeled'])
        gs, actions = self._fixture({'self': {'cp': 20,
                                              'hand': [self.dear_unit, self.cheap_unit]}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertFalse(result['ok'])
        self.assertIn('未建模', result['reason'])
        self.assertEqual(result['selected']['card_id'], self.cheap_unit)
        self.assertEqual(self._snapshot(gs), before, '后果未建模时不得改动任何区')
        self.assertEqual(actions.mutations, [])

    def test_matsue_discard_request_is_channel_only(self):
        """松江联队：识别出"选择并弃 1 张牌"，但弃牌的后果未建模 → 只回执不执行。"""
        compiled = self._compiled('matsue_regiment')
        self.assertTrue(compiled['discard'])
        self.assertEqual(compiled['qualifier'], '牌')
        self.assertFalse(compiled['consequence_modeled'])
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': ['mito_regiment']}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertFalse(result['ok'])
        self.assertEqual(self._snapshot(gs), before)

    # ── select_from_hand：已建模后果真的执行 ─────────────────────
    def test_deck_top_consequence_moves_the_chosen_card(self):
        compiled = self._compiled('175th_infantry_regiment')
        self.assertTrue(compiled['consequence_modeled'])
        gs, actions = self._fixture({'self': {'cp': 20,
                                              'hand': ['mito_regiment', 'arctic_convoy'],
                                              'deck': ['mobilization']}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        player = gs.players['self']
        self.assertEqual([inst.card_id for inst in player.hand], ['arctic_convoy'])
        self.assertEqual([inst.card_id for inst in player.deck], ['mito_regiment', 'mobilization'])
        self.assertEqual(player.deck[0].zone, 'deck')
        self.assertEqual(result['destination'], 'deck_top')
        self.assertEqual([m.kind for m in actions.mutations], ['select_hand_to_deck_top'])

    def test_shuffle_consequence_shuffles_then_draws(self):
        compiled = self._compiled('10th_recon')
        self.assertTrue(compiled['consequence_modeled'])
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': ['mito_regiment'],
                                              'deck': ['mobilization', 'arctic_convoy']}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        player = gs.players['self']
        self.assertTrue(result['shuffled'])
        self.assertEqual(result['selected']['card_id'], 'mito_regiment')
        self.assertEqual(len(result['drawn']), 1)
        self.assertEqual(len(player.hand), 1, '选掉 1 张 + 抽 1 张')
        self.assertEqual(len(player.deck), 2, '洗入 1 张 + 抽走 1 张')
        self.assertIn('洗切', result['assumption'])

    def test_shuffle_consequence_honours_the_nine_card_hand_limit(self):
        compiled = self._compiled('10th_recon')
        hand = [('mito_regiment', 9)]
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': hand,
                                              'deck': ['mobilization']}})
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        player = gs.players['self']
        self.assertLessEqual(len(player.hand), HAND_LIMIT.value)
        self.assertEqual(len(player.deck), 1)

    # ── select_from_opponent_hand：隐藏信息 ──────────────────────
    def test_opponent_hand_lists_no_candidates_and_never_selects_for_the_player(self):
        compiled = self._compiled('happy_time')
        gs, actions = self._fixture({'self': {'cp': 20},
                                     'opp': {'hand': ['mito_regiment', 'arctic_convoy',
                                                      'mobilization']}})
        before = self._snapshot(gs, 'opp')
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('需要玩家先选择', result['reason'])
        self.assertIsNone(result['options'], '对手手牌是隐藏信息，不得列候选')
        self.assertEqual(result['pool_size'], 3)
        self.assertEqual(self._snapshot(gs, 'opp'), before)
        chosen = compiled['run'](actions, 'self', choice=1)
        self.assertFalse(chosen['ok'], '后果未建模且候选不可见 → 任何输入都不执行')
        self.assertIn('隐藏信息', chosen['reason'])
        self.assertEqual(self._snapshot(gs, 'opp'), before)

    def test_opponent_hand_too_small_is_reported(self):
        compiled = self._compiled('sabotage')
        gs, actions = self._fixture({'self': {'cp': 20}, 'opp': {'hand': ['mito_regiment']}})
        before = self._snapshot(gs, 'opp')
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('不足', result['reason'])
        self.assertEqual(result['opponent_hand_size'], 1)
        self.assertEqual(self._snapshot(gs, 'opp'), before)

    # ── select_from_deck_top：候选可见、后果已建模 ───────────────
    def _deck_fixture(self, deck_ids, hand=()):
        gs, actions = self._fixture({'self': {'cp': 20, 'deck': list(deck_ids),
                                              'hand': list(hand)}})
        return gs, actions

    def test_deck_top_without_choice_refuses_and_lists_candidates(self):
        compiled = self._compiled('panzer_iiih')
        deck = ['mobilization', 'arctic_convoy', 'mito_regiment', 'usaaf_spitfire_ix']
        gs, actions = self._deck_fixture(deck)
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('需要玩家先选择', result['reason'])
        self.assertEqual([item['card_id'] for item in result['options']], deck[:3])
        self.assertEqual(self._snapshot(gs), before, '没有选择就不得动卡组')

    def test_deck_top_choice_draws_and_puts_the_rest_on_the_bottom(self):
        compiled = self._compiled('panzer_iiih')
        deck = ['mobilization', 'arctic_convoy', 'mito_regiment', 'usaaf_spitfire_ix']
        gs, actions = self._deck_fixture(deck)
        rest_ids = [inst.inst for inst in gs.players['self'].deck[:2]]
        result = compiled['run'](actions, 'self', choice=2)
        self.assertTrue(result['ok'], result)
        player = gs.players['self']
        self.assertEqual([inst.card_id for inst in player.hand], ['mito_regiment'])
        self.assertEqual([inst.card_id for inst in player.deck],
                         ['usaaf_spitfire_ix', 'mobilization', 'arctic_convoy'])
        self.assertEqual(result['drawn'], [player.hand[0].inst])
        self.assertEqual(result['rest_to_bottom'], rest_ids)
        self.assertIn('卡组底', result['assumption'])

    def test_deck_top_with_full_hand_discards_the_drawn_card(self):
        compiled = self._compiled('spoils_of_war')
        deck = ['mobilization', 'arctic_convoy', 'mito_regiment']
        gs, actions = self._deck_fixture(deck, hand=[('usaaf_spitfire_ix', 9)])
        result = compiled['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        player = gs.players['self']
        self.assertEqual(len(player.hand), HAND_LIMIT.value)
        self.assertEqual(result['drawn'], [])
        self.assertEqual(len(result['overflow_discarded']), 1)
        self.assertEqual(len(player.discard), 1)
        self.assertEqual(player.discard[0].zone, DISCARD)

    def test_deck_top_short_deck_is_refused(self):
        compiled = self._compiled('panzer_iiih')
        gs, actions = self._deck_fixture(['mobilization', 'arctic_convoy'])
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertFalse(result['ok'])
        self.assertIn('不足 3 张', result['reason'])
        self.assertEqual(self._snapshot(gs), before)

    # ── 通用 ────────────────────────────────────────────────────
    def test_missing_game_state_is_refused_not_crashed(self):
        for card_id in ('175th_infantry_regiment', 'happy_time', 'panzer_iiih'):
            with self.subTest(card=card_id):
                compiled = self._compiled(card_id)
                self.assertFalse(compiled['run'](None, 'self')['ok'])
                self.assertFalse(compiled['run'](None, 'self', choice=0)['ok'])

    def test_every_hit_survives_run_without_choice_or_with_bad_choice(self):
        """全池命中逐条跑一遍本层的 run：没有 choice（或非法 choice）必须拒绝且不抛异常。"""
        facts = self.facts
        for name, ids in POSITIVES.items():
            for card_id in ids:
                with self.subTest(template=name, card=card_id):
                    compiled = self._compiled(card_id)
                    gs, actions = self._fixture({'self': {'cp': 20,
                                                          'hand': ['mito_regiment'],
                                                          'deck': ['mobilization'],
                                                          'support': [None, None, None, None]},
                                                 'opp': {'hand': ['mito_regiment']}})
                    before = self._snapshot(gs)
                    for bad in (None, -1, 5, '0', True):
                        result = compiled['run'](actions, 'self', choice=bad)
                        self.assertFalse(result['ok'], (card_id, bad))
                    self.assertEqual(self._snapshot(gs), before, card_id)

    def test_hand_zone_is_left_untouched_when_the_card_went_missing(self):
        """选择的是"界面上的牌"：牌已离开手牌时必须拒绝（按实例号选择也一样）。"""
        compiled = self._compiled('175th_infantry_regiment')
        gs, actions = self._deck_fixture(['mobilization'], hand=['mito_regiment'])
        options = compiled['run'](actions, 'self')['options']
        picked_inst = options[0]['inst']
        gs.players['self'].hand.clear()
        before = self._snapshot(gs)
        for stale in ({'choice': 0}, {'chosen': picked_inst}):
            with self.subTest(input=stale):
                result = compiled['run'](actions, 'self', **stale)
                self.assertFalse(result['ok'])
                self.assertIn('没有可选的牌', result['reason'])
        self.assertEqual(self._snapshot(gs), before)

    def test_chosen_instance_is_an_equivalent_input_channel(self):
        """`chosen`（实例号）与 `choice`（下标）等价，且两个都给必须拒绝。"""
        compiled = self._compiled('175th_infantry_regiment')
        gs, actions = self._deck_fixture(['mobilization'],
                                         hand=['mito_regiment', 'arctic_convoy'])
        options = compiled['run'](actions, 'self')['options']
        result = compiled['run'](actions, 'self', chosen=options[1]['inst'])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['selected']['card_id'], 'arctic_convoy')
        self.assertEqual([inst.card_id for inst in gs.players['self'].hand], ['mito_regiment'])
        # 两个都给：拒绝，且不改状态
        gs2, actions2 = self._deck_fixture(['mobilization'],
                                           hand=['mito_regiment', 'arctic_convoy'])
        before = self._snapshot(gs2)
        both = compiled['run'](actions2, 'self', choice=0,
                               chosen=gs2.players['self'].hand[0].inst)
        self.assertFalse(both['ok'])
        self.assertIn('只能给一个', both['reason'])
        self.assertEqual(self._snapshot(gs2), before)

    def test_unknown_chosen_instance_is_refused(self):
        compiled = self._compiled('336th_guards_naval')
        gs, actions = self._fixture({'self': {'cp': 20, 'hand': [self.cheap_unit]}})
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', chosen='inst-不存在')
        self.assertFalse(result['ok'])
        self.assertIn('不在可选牌里', result['reason'])
        self.assertEqual(self._snapshot(gs), before)

    def test_chosen_instance_outside_the_qualifier_is_refused(self):
        """实例号在手里但不满足限定（超费单位）：不属于候选 → 拒绝，不按它执行。"""
        compiled = self._compiled('336th_guards_naval')
        gs, actions = self._fixture({'self': {'cp': 20,
                                              'hand': [self.cheap_unit, self.dear_unit]}})
        outside = gs.players['self'].hand[1].inst
        before = self._snapshot(gs)
        result = compiled['run'](actions, 'self', chosen=outside)
        self.assertFalse(result['ok'])
        self.assertIn('不符合牌文限定', result['reason'])
        self.assertEqual(self._snapshot(gs), before)

    def test_opponent_hand_refuses_instance_input(self):
        """隐藏信息通道不接受牌面实例输入（只能用下标），避免把隐藏牌身份带进执行器。"""
        compiled = self._compiled('happy_time')
        gs, actions = self._fixture({'self': {'cp': 20},
                                     'opp': {'hand': ['mito_regiment', 'arctic_convoy',
                                                      'mobilization']}})
        result = compiled['run'](actions, 'self', chosen='inst-1')
        self.assertFalse(result['ok'])
        self.assertIn('隐藏信息', result['reason'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
