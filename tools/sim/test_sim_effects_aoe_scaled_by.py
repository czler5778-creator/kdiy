"""群体缩放伤害族层（effects_aoe_scaled_by.py）的编译、拒绝与执行回归。

口径（与项目治理规则一致）：
  · 每条模板都要有**真实牌文正例**（从卡池按卡号取，不手抄）与**真实牌文反例**；
  · 整句锚定：多一句未建模结算就留在"未命中"（拒绝清单逐卡可核对）；
  · 缩放依据只允许已建模的计数（场上单位按兵种/阵营计数，复用 effect_lang 的解析器）；
    未建模依据（明牌数／阵线单位数／双方合计／修复数值…）一律拒绝；
  · `run(target=None)` 必须返回 `{'ok': False}` 而不是抛异常（本模板不需要目标）；
  · 本层不得改变任何既有牌选中的模板（逐卡漂移守卫，且正向 pin 出**恰好**变化的 2 张牌）；
  · 本层不得用 Python 全局 random；也不得产生"只在触发从句里命中"的匹配。
跑：python -X utf8 test_sim_effects_aoe_scaled_by.py
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effects_aoe_scaled_by as layer  # noqa: E402
from actions import Actions  # noqa: E402
from effect_lang import compile_all, compile_effect  # noqa: E402
from effect_registry import PATTERNS, effect_order, state  # noqa: E402
from facts import CardFacts, FRONTLINE, SUPPORT  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

MINE = layer.PRIORITY
TEMPLATE = 'aoe_scaled_by_friendly_count'

# 逐模板真实牌文正例（卡号 → 文本从卡池取；命中集合在 test_hit_sets_are_pinned 里冻结）
POSITIVES = {
    TEMPLATE: ('regia_aeronautica',      # 对所有敌方目标造成等同于友方空军数的伤害。
               'the_empire_strikes'),    # 对所有敌方目标造成等同于友方轰炸机数 +1 的伤害。
}

# 真实牌文反例：**固定数值**的群体伤害（必须仍归历史 aoe_damage_all）
FIXED_AOE = ('manhattan_project',        # 对所有敌方目标造成 6 点伤害。
             'tora_tora_tora',           # 对所有敌方目标造成 1 点伤害。
             'breda_ba_65')              # 部署：对所有敌方目标造成 1 点伤害。

# 真实牌文反例：**未建模依据或形状不同**的缩放，必须不被本层命中
UNMODELED = ('act_on_the_intel',         # 等同于敌方明牌数量（隐藏信息）
             'stars_stripes',            # 等同于该阵线单位数（阵线过滤）
             'ijn_shinano',              # 等同于所有单位数（双方合计）＋随机分配
             'sabae_regiment',           # 同上（洗切触发）
             '158th_bushmasters',        # 等同于修复数值＋随机分配
             'mass_attack',              # 对 1 个目标（单体，不是"所有敌方目标"）
             'defend_in_depth',          # 等同于敌方手牌数
             'the_tide_turns')           # 等同于洗入的海军牌数

NEGATIVES = {
    TEMPLATE: FIXED_AOE + UNMODELED + ('type_92_105mm_field_gun',),   # 静态光环也不该命中
}

# 本层**故意不编译**的真实牌文（卡号 → 理由）；拒绝同样要可核对
REFUSED = (
    ('act_on_the_intel', '依据＝敌方明牌数量：隐藏信息未建模'),
    ('stars_stripes', '依据＝该阵线单位数（阵线过滤）＋"对…所有单位"形状不同'),
    ('ijn_shinano', '依据＝所有单位数（双方合计）＋随机分配，形状不同'),
    ('sabae_regiment', '同上（并在洗切触发下）'),
    ('158th_bushmasters', '依据＝修复数值（修复事件量）＋随机分配'),
    ('mass_attack', '单体"对 1 个目标"，不是"对所有敌方目标"'),
    ('defend_in_depth', '依据＝敌方手牌数（隐藏信息）'),
    ('the_tide_turns', '依据＝洗入的海军牌数（未建模）'),
    ('by_the_sword', '动作是抽牌（"抽取等同于敌方单位数的卡牌"），不是群体伤害'),
)

# 与既有模板重叠的牌：必须仍归既有模板，不得被本层抢走
CONTROLS = {
    'manhattan_project': 'aoe_damage_all',
    'tora_tora_tora': 'aoe_damage_all',
    'breda_ba_65': 'aoe_damage_all',
}

# 合成文本用例（真实卡池没有对应牌文，用于覆盖词表分支；如实标注为合成）
SYNTHETIC_ACCEPT = {
    '对所有敌方目标造成等同于友方空军数的伤害。': ('友方空军数', 0),
    '对所有敌方目标造成等同于友方轰炸机数 +1 的伤害。': ('友方轰炸机数', 1),
    '对所有敌方目标造成等同于友方苏联单位数的伤害。': ('友方苏联单位数', 0),
    '对所有敌方目标造成等同于友方单位数的伤害。': ('友方单位数', 0),
    '对所有敌方目标造成等同于友方空军或步兵数的伤害。': ('友方空军或步兵数', 0),
    '部署：对所有敌方目标造成等同于友方空军数的伤害。': ('友方空军数', 0),
}
SYNTHETIC_REFUSE = (
    '对所有敌方目标造成等同于友方空军数 -1 的伤害。',      # 只允许 +N 修正
    '对所有敌方目标造成等同于友方明牌数的伤害。',          # 未登记词
    # 第 25 轮：裁定 R21 后「精英」＝稀有度 Elite ⇒ 该句已可规划，移出拒绝样本
    '对所有敌方目标造成等同于敌方空军数的伤害。',          # 只建模"友方"计数
    '对所有敌方目标造成等同于友方空军数的伤害。抽 1 张牌。',  # 整句锚定：多一句
)


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


class RegistrationTests(unittest.TestCase):
    def test_layer_module_is_discovered(self):
        self.assertIn('effects_aoe_scaled_by', state()['discovered_modules'])

    def test_template_is_registered_in_declared_order(self):
        names = [name for name, _ in PATTERNS]
        self.assertIn(TEMPLATE, names)
        order = list(effect_order())
        self.assertEqual([order.index(name) for name in MINE],
                         sorted(order.index(name) for name in MINE))

    def test_layer_declares_its_own_priority_after_the_historical_head(self):
        extra = state()['priority_extra']
        self.assertTrue(set(MINE) <= set(extra))
        self.assertEqual(len(extra), len(set(extra)))
        self.assertTrue(set(extra) <= set(state()['names']))
        order = list(effect_order())
        head_last = max(order.index(name) for name in effect_lang.PRIORITY)
        self.assertGreater(order.index(TEMPLATE), head_last,
                           '新模板必须排在历史 PRIORITY 之后')

    def test_layer_source_has_no_global_randomness(self):
        source = pathlib.Path(layer.__file__).read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*(?:import random|from random import)', source, re.M))
        self.assertNotIn('random.', source)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def names(self, text):
        return [item['name'] for item in compile_all(text)]

    def build(self, text):
        return dict(PATTERNS)[TEMPLATE](None, None, text, None)

    def test_positives_are_real_cards_and_choose_our_template(self):
        for card_id in POSITIVES[TEMPLATE]:
            with self.subTest(card=card_id):
                text = self.text(card_id)
                self.assertIn(TEMPLATE, self.names(text), text)
                self.assertEqual(compile_effect(text)['name'], TEMPLATE, text)

    def test_positive_cards_are_single_effect_after_this_layer(self):
        for card_id in POSITIVES[TEMPLATE]:
            with self.subTest(card=card_id):
                self.assertEqual(len(self.names(self.text(card_id))), 1)

    def test_hit_sets_are_pinned_to_real_cards(self):
        got = {TEMPLATE: set()}
        for card_id in self.facts.catalog.cards:
            for item in self.names(self.facts.get(card_id)['effect'] or ''):
                if item in got:
                    got[item].add(card_id)
        self.assertEqual(got, {TEMPLATE: set(POSITIVES[TEMPLATE])},
                         '本层命中集合变化必须显式确认（牌文或模板变了）')

    def test_compiled_shape_and_assumption(self):
        compiled = compile_effect(self.text('regia_aeronautica'))
        self.assertFalse(compiled['requires_target'])
        self.assertEqual(compiled['filter']['types'], ('fighter', 'bomber'))
        self.assertEqual(compiled['modifier'], 0)
        self.assertIn('未核实', compiled['assumption'])
        empire = compile_effect(self.text('the_empire_strikes'))
        self.assertEqual(empire['filter']['types'], ('bomber',))
        self.assertEqual(empire['modifier'], 1)

    def test_negative_real_texts_are_not_matched_by_this_layer(self):
        for card_id in NEGATIVES[TEMPLATE]:
            with self.subTest(card=card_id):
                text = self.text(card_id)
                self.assertNotIn(TEMPLATE, self.names(text), text)

    def test_fixed_value_aoe_still_belongs_to_the_historical_template(self):
        for card_id, expected in CONTROLS.items():
            with self.subTest(card=card_id):
                compiled = compile_effect(self.text(card_id))
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], expected, card_id)

    def test_refused_real_texts_stay_unmatched_by_this_layer(self):
        for card_id, reason in REFUSED:
            with self.subTest(card=card_id, reason=reason):
                names = self.names(self.text(card_id))
                self.assertEqual([name for name in names if name in MINE], [],
                                 '%s：%s' % (card_id, reason))

    def test_synthetic_texts_accepted_with_expected_modifier(self):
        """词表分支的合成用例（真实卡池只有空军／轰炸机两条正例）。"""
        for text, (based_on, modifier) in SYNTHETIC_ACCEPT.items():
            with self.subTest(text=text):
                compiled = self.build(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['based_on'], based_on)
                self.assertEqual(compiled['modifier'], modifier)

    def test_synthetic_texts_refused(self):
        for text in SYNTHETIC_REFUSE:
            with self.subTest(text=text):
                self.assertIsNone(self.build(text), text)

    def test_parser_unavailable_refuses_to_compile(self):
        real = effect_lang._parse_unit_filter
        effect_lang._parse_unit_filter = None
        try:
            self.assertIsNone(self.build(self.text('regia_aeronautica')))
        finally:
            effect_lang._parse_unit_filter = real
        self.assertIsNotNone(self.build(self.text('regia_aeronautica')))

    def test_only_the_two_pinned_cards_change_their_chosen_template(self):
        """漂移守卫（正向版）：本层只允许这 2 张牌从"未命中"变成"本层模板"。"""
        def without_layer(text):
            cleaned = effect_lang.strip_granted_abilities(text)
            if not cleaned.strip():
                return None
            by_name = {item['name']: item for item in effect_lang._matches(cleaned)}
            for name in effect_order():
                if name in MINE:
                    continue
                if name in by_name:
                    return effect_lang.prefer_first_name(text, name)
            return None

        changed = []
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            compiled = compile_effect(text)
            now = compiled['name'] if compiled else None
            if now in MINE:
                changed.append(card_id)
                continue
            self.assertEqual(now, without_layer(text),
                             '%s 的选中模板被本层改动' % card_id)
        self.assertEqual(sorted(changed), sorted(POSITIVES[TEMPLATE]),
                         '变化的牌必须恰好是正例清单')

    def test_layer_never_matches_only_inside_a_trigger_clause(self):
        from effect_lang import mask_trigger_clauses, strip_granted_abilities
        builder = dict(PATTERNS)[TEMPLATE]
        for card_id in self.facts.catalog.cards:
            text = strip_granted_abilities(self.facts.get(card_id)['effect'] or '')
            masked = mask_trigger_clauses(text)
            if masked == text:
                continue
            with self.subTest(card=card_id):
                self.assertFalse(builder(None, None, text, None)
                                 and builder(None, None, masked, None) is None,
                                 '%s 的本层命中只在触发从句里' % card_id)


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.fighter = 'p38d_lightning'        # fighter, def 5
        cls.bomber = 'a24_banshee'            # bomber, def 3
        cls.infantry = '101st_airborne'       # infantry, def 3
        cls.soviet_a = '101st_bezhitsa'       # Soviet infantry, def 6
        cls.soviet_b = '1005th_rifles'        # Soviet infantry, def 3
        cls.enemy_a = 'maus'                  # tank, def 10
        cls.enemy_b = '101st_bezhitsa'        # infantry, def 6

    def _fixture(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _compiled(self, card_id):
        return compile_effect(self.facts.get(card_id)['effect'])

    def _air_fixture(self):
        return self._fixture({
            'self': {'cp': 30,
                     'support': [self.fighter, self.infantry, None, None],
                     'frontline': [self.bomber, None, None, None, None]},
            'opp': {'support': [self.enemy_a, self.enemy_b, None, None]}})

    def test_air_count_scales_damage_on_all_enemy_units(self):
        gs, actions = self._air_fixture()
        hq_before = gs.players['opp'].hq
        own_fighter = gs.players['self'].support[0]
        result = self._compiled('regia_aeronautica')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2, '友方空军＝战斗机＋轰炸机')
        self.assertEqual(result['damage'], 2)
        self.assertEqual(len(result['hits']), 2)
        for inst in gs.players['opp'].units_on_board():
            self.assertEqual(result['actual_damage'][inst.inst], 2)
        self.assertEqual(gs.players['opp'].hq, hq_before, '"敌方目标"不含敌方总部')
        self.assertEqual(own_fighter.damage, 0, '本方单位不在伤害范围内')
        self.assertIn('aoe_damage', [m.kind for m in actions.mutations])
        self.assertIn('未核实', result['assumption'])

    def test_bomber_count_plus_one(self):
        gs, actions = self._air_fixture()
        result = self._compiled('the_empire_strikes')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1)
        self.assertEqual(result['modifier'], 1)
        self.assertEqual(result['damage'], 2)

    def test_zero_friendly_air_deals_zero(self):
        gs, actions = self._fixture({
            'self': {'cp': 30, 'support': [self.infantry, None, None, None]},
            'opp': {'support': [self.enemy_a, None, None, None]}})
        result = self._compiled('regia_aeronautica')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage'], 0)
        self.assertEqual(gs.players['opp'].support[0].damage, 0)

    def test_modifier_applies_even_with_zero_bombers(self):
        gs, actions = self._fixture({
            'self': {'cp': 30, 'support': [self.fighter, None, None, None]},
            'opp': {'support': [self.enemy_a, None, None, None]}})
        result = self._compiled('the_empire_strikes')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0)
        self.assertEqual(result['damage'], 1)
        self.assertEqual(gs.players['opp'].support[0].damage, 1)

    def test_no_enemy_units_is_not_redirected_to_hq(self):
        gs, actions = self._fixture({
            'self': {'cp': 30, 'support': [self.fighter, None, None, None]},
            'opp': {}})
        hq_before = gs.players['opp'].hq
        result = self._compiled('regia_aeronautica')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['hits'], [])
        self.assertEqual(gs.players['opp'].hq, hq_before,
                         '敌方场上无单位时不得把伤害转移到总部')

    def test_suppressed_friendly_air_still_counts(self):
        """未核实口径：被抑制／压制的单位仍计入（写进 assumption，不静默改变）。"""
        gs, actions = self._air_fixture()
        gs.players['self'].support[0].suppressed = True
        result = self._compiled('regia_aeronautica')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2, '被压制的空军仍计入（assumption 已标注）')

    def test_faction_filter_counts_only_that_faction(self):
        """合成牌文覆盖"阵营计数"分支（真实卡池无此类正例）。"""
        gs, actions = self._fixture({
            'self': {'cp': 30,
                     'support': [self.soviet_a, self.soviet_b, self.fighter, None]},
            'opp': {'support': [self.enemy_a, None, None, None]}})
        compiled = self.build('对所有敌方目标造成等同于友方苏联单位数的伤害。')
        self.assertIsNotNone(compiled)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2)
        self.assertEqual(gs.players['opp'].support[0].damage, 2)

    def build(self, text):
        return dict(PATTERNS)[TEMPLATE](None, None, text, None)

    def test_filter_checker_unavailable_refuses_to_run(self):
        """校验器缺失必须拒绝执行，而不是把计数降级成 0（静默近似）。"""
        gs, actions = self._air_fixture()
        compiled = self._compiled('regia_aeronautica')
        real = effect_lang._filter_ok
        effect_lang._filter_ok = None
        try:
            result = compiled['run'](actions, 'self')
        finally:
            effect_lang._filter_ok = real
        self.assertFalse(result['ok'])
        self.assertIn('校验器', result['reason'])
        self.assertEqual(gs.players['opp'].support[0].damage, 0)

    def test_missing_context_refuses(self):
        result = self._compiled('regia_aeronautica')['run'](None, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('上下文', result['reason'])


class RefusalIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_all_listed_card_ids_exist_with_text(self):
        ids = set(POSITIVES[TEMPLATE]) | set(FIXED_AOE) | set(UNMODELED) | set(CONTROLS)
        ids |= {card_id for card_id, _ in REFUSED}
        for card_id in ids:
            with self.subTest(card=card_id):
                self.assertIn(card_id, self.facts.catalog.cards)
                self.assertTrue((self.facts.get(card_id)['effect'] or '').strip())


if __name__ == '__main__':
    unittest.main(verbosity=2)
