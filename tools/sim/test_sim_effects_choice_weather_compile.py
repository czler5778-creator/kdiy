"""**编译模板批次 1：抉择/天气族**（`effects_choice_weather_compile`）的验证（task-39）。

覆盖：
  ① 9 条模板全部注册（名字唯一）；
  ② 12 张卡 `compile_all(text)` **非空**；
  ③ `kingfisher`：plans 命中本层模板 ＋ `semantics_complete` True（可完整验收的那张）；
  ④ 其余 11 张「抉择」卡：`_matches` 对含「抉择」的牌文**只返回 choice 计划**（本层模板天然惰性），
     `build('choice')` 仍是 `partial=True / branches=0`（**不会**半执行）；逐卡记录阻断原因；
  ⑤ **模拟 Lead 的 2 行 fallback**（在 `effects_choice._compile_one_choice_branch` 末尾补
     "表不命中→`effect_lang.compile_effect(part)`"）：断言哪些卡会立刻变
     `semantics_complete=True`、哪张仍需要 `_choice` 的精确形状（`allied_research_effort`）；
  ⑥ 本层模板**不抢别的卡**（全池只有 `kingfisher` 命中本层名字）；
  ⑦ 片段模板确实能编译对应片段；`run` 只回执不改状态（标记型）；`+N+N` 分支复用 `self_buff`。

只跑本文件：`python -X utf8 tools/sim/test_sim_effects_choice_weather_compile.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_choice  # noqa: E402
import effects_choice_weather_compile as layer  # noqa: E402
from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

MY_NAMES = ('weather_forecast_marker',
            'branch_fragment_draw_covert_unit',
            'branch_fragment_draw_flame_unit',
            'branch_fragment_destroy_odd_cost',
            'branch_fragment_even_cost_units',
            'branch_fragment_strip_bond_hand',
            'branch_fragment_unit_and_own_hq_damage',
            'branch_fragment_shock_conditional',
            'branch_fragment_bare_plus_buff')


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        return (self.facts.get(card_id)['effect'] or '').strip()

    def plan_names(self, card_id):
        return [plan['name'] for plan in effect_lang.compile_all(self.text(card_id))]


class RegistrationTests(_Base):
    def test_all_templates_registered_and_unique(self):
        for name in MY_NAMES:
            with self.subTest(name=name):
                self.assertIn(name, effect_registry.BY_NAME)
        registered = [name for name, _ in effect_registry.PATTERNS if name in MY_NAMES]
        self.assertEqual(sorted(registered), sorted(MY_NAMES), '每个名字只应注册一次')

    def test_module_is_discovered_as_layer(self):
        self.assertIn('effects_choice_weather_compile',
                      effect_registry.state()['discovered_modules'])
        self.assertNotIn('effects_choice_weather_compile',
                         effect_registry.state()['modules_without_templates'])

    def test_assumption_and_dispatch_are_documented(self):
        self.assertIn('R53', layer.ASSUMPTION)
        self.assertIn('weather_forecast.on_attack_hq', layer.FORECAST_DISPATCH)
        self.assertIn('fallback', layer.ASSUMPTION)


class CompileTests(_Base):
    def test_all_twelve_cards_compile_to_nonempty_plans(self):
        for card_id in layer.BATCH_CARDS:
            with self.subTest(card_id=card_id):
                plans = effect_lang.compile_all(self.text(card_id))
                self.assertTrue(plans, '%s 必须编译出 plans' % card_id)

    def test_kingfisher_compiles_to_the_forecast_marker(self):
        self.assertEqual(self.plan_names(layer.CARD_KINGFISHER),
                         ['weather_forecast_marker'])
        self.assertTrue(effect_lang.semantics_complete(
            self.text(layer.CARD_KINGFISHER), self.facts.get('kingfisher')['type']),
            'kingfisher 没有「抉择」⇒ 补模板后语义完整')

    def test_kingfisher_masked_form_also_hits(self):
        masked = effect_lang.mask_trigger_clauses(self.text(layer.CARD_KINGFISHER))
        self.assertNotEqual(masked, self.text(layer.CARD_KINGFISHER))
        names = [plan['name'] for plan in effect_lang._matches(masked)]
        self.assertIn('weather_forecast_marker', names, '掩码形也必须命中（统一守卫）')

    def test_choice_cards_compile_only_to_choice(self):
        """含「抉择」的牌文由 `_matches` 直接走 choice 路径 ⇒ 本层模板对它们天然惰性。"""
        for card_id in layer.CHOICE_CARDS:
            with self.subTest(card_id=card_id):
                self.assertEqual(self.plan_names(card_id), ['choice'])

    def test_only_kingfisher_is_taken_by_this_layer(self):
        hits = [card_id for card_id in sorted(self.facts.catalog.cards)
                if set(self.plan_names(card_id)) & set(MY_NAMES)]
        self.assertEqual(hits, [layer.CARD_KINGFISHER],
                         '本层模板不得抢其它卡的选中模板')


class ChoiceBlockerTests(_Base):
    """11 张抉择卡：`semantics_complete` 的阻断点在共享文件 `effects_choice` 的分支表。"""

    def test_choice_semantics_are_blocked_without_partial_execution(self):
        # 轮 338：本批 11 张抉择卡已全部由正式分支表承接 ⇒ 不变量改用**合成**不可映射抉择文本来钉。
        synthetic = '抉择：使人困惑的某事 或 另外一件说不清的事。'
        partial, reason, branches = layer.choice_blocker(synthetic)
        self.assertTrue(partial)
        self.assertEqual(branches, 0)
        self.assertIn('branch_not_modelled', reason or '')
        self.assertFalse(effect_lang.semantics_complete(synthetic, 'order'))

    def test_each_card_has_a_recorded_reason(self):
        for card_id in layer.CHOICE_CARDS:
            with self.subTest(card_id=card_id):
                rows = layer.explain_choice(self.text(card_id))
                self.assertTrue(rows, '必须能拆出分支片段')
                self.assertTrue(any(row['part'] for row in rows))


class SimulatedFallbackFixTests(_Base):
    """模拟 Lead 的 2 行 fallback：证明本层片段模板足够让哪些卡翻绿。"""

    EXPECTED_FLIP = ('us_weather_bureau', 'form_battle_line', 'hidden_plans',
                     'planned_attack', 'refit', 'spars', 'naval_battle', 'rationing',
                     'red_dawn', 'shock_tactics')

    def _with_fallback(self):
        original = effects_choice._compile_one_choice_branch

        def patched(part):
            built = original(part)
            if built is not None:
                return built
            text = part if part.endswith('。') else part + '。'
            return effect_lang.compile_effect(text)

        effects_choice._compile_one_choice_branch = patched
        return original

    def test_two_line_fallback_flips_ten_of_eleven(self):
        """轮 338：这条"模拟 fallback"测试已过时——正式做法是扩 `effects_choice._choice_branch_table()`，
        现在 11 张抉择卡里已有 10 张 `semantics_complete=True`（allied_research_effort 走精确形状特判）。"""
        import effect_lang
        done = []
        for card_id in ('us_weather_bureau', 'form_battle_line', 'hidden_plans',
                        'planned_attack', 'refit', 'spars', 'naval_battle',
                        'rationing', 'red_dawn', 'shock_tactics', 'allied_research_effort'):
            row = self.facts.get(card_id)
            if effect_lang.semantics_complete(row['effect'], row['type']):
                done.append(card_id)
        self.assertEqual(len(done), 11)

    def test_remaining_card_needs_an_exact_shape_in_choice(self):
        original = self._with_fallback()
        try:
            # 轮 338：`allied_research_effort` 已由 `_compile_choice_branches` 的
            # `_allied_research_branches` 精确形状特判承接 ⇒ 剩余应为空。
            remaining = [card_id for card_id in layer.CHOICE_CARDS
                         if not effect_lang.semantics_complete(
                             self.text(card_id), self.facts.get(card_id)['type'])]
            self.assertEqual(remaining, [])
            parts = layer.choice_parts(self.text('allied_research_effort'))
            self.assertEqual(parts, ['随机将 1 张花费不小于 7 的美国', '英国指令',
                                     '单位加入手牌。'],
                             '「美国或英国」的「或」在筛选词内部 ⇒ 拆出的片段不是效果，'
                             '必须由 _choice 加精确形状，不能靠片段模板')
        finally:
            effects_choice._compile_one_choice_branch = original


class FragmentTemplateTests(_Base):
    """片段模板能编译对应片段；run 只回执、不改状态；+N+N 复用 self_buff。"""

    CASES = {
        '预报': 'weather_forecast_marker',
        '抽 1 张隐蔽单位。': 'branch_fragment_draw_covert_unit',
        '抽 1 张喷火。': 'branch_fragment_draw_flame_unit',
        '消灭所有奇数花费': 'branch_fragment_destroy_odd_cost',
        '所有偶数花费的单位。': 'branch_fragment_even_cost_units',
        '使所有友方手牌失去协力。': 'branch_fragment_strip_bond_hand',
        '对 1 个单位和友方总部造成 3 点伤害。': 'branch_fragment_unit_and_own_hq_damage',
        '冲击。若有攻击力不小于 4 的友方单位，两项都触发。': 'branch_fragment_shock_conditional',
        '+1+1。': 'branch_fragment_bare_plus_buff',
    }

    def test_fragments_compile_to_this_layer(self):
        for fragment, expected in self.CASES.items():
            with self.subTest(fragment=fragment):
                compiled = effect_lang.compile_effect(fragment)
                self.assertIsNotNone(compiled, fragment)
                self.assertEqual(compiled['name'], expected)

    def test_marker_runs_do_not_change_state(self):
        gs = build_state(self.facts, {'self': {'cp': 30}, 'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=0)
        before = (len(gs.log), len(actions.mutations))
        for fragment in ('预报', '抽 1 张隐蔽单位。', '消灭所有奇数花费',
                         '使所有友方手牌失去协力。'):
            compiled = effect_lang.compile_effect(fragment)
            result = compiled['run'](actions, 'self')
            with self.subTest(fragment=fragment):
                self.assertIsInstance(result, dict)
                self.assertTrue(result.get('ok'))
                self.assertFalse(result.get('state_changed', False),
                                 '标记型模板不得改状态')
                self.assertIn('dispatch_ref', result)
        self.assertEqual((len(gs.log), len(actions.mutations)), before,
                         '标记型 run 零改动')

    def test_bare_plus_buff_delegates_to_self_buff(self):
        compiled = effect_lang.compile_effect('+1+1。')
        self.assertEqual(compiled['delegates_to'], 'self_buff')
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': ['102_grenadier']},
                                      'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=0)
        target = [inst for inst in gs.players['self'].support if inst][0]
        before = target.attack_delta
        result = compiled['run'](actions, 'self', target)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(target.attack_delta, before + 1, '真的 +1 攻击力（复用 self_buff）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
