"""群体修复的正反用例（ITEM-0091，goal 第 25 批）。

背景：单体 `heal_or_repair` 此前吃掉群体句（把「给全体」执行成「给一个目标」），第 24 批加了
**群体作用域守卫**把它挡下，本批由 `effects_group_repair.heal_group_filtered` 真正实现。

证明：①真卡 `tamanskaya`「完全修复所有友方陆军。」只修复**友方陆军**（不改空军、不改敌方）；
②`naval_engagement` 首句「完全修复友方支援阵线所有单位。」只修复**本方支援阵线**（前线/敌方不动）；
③每个被修复的单位都派发 `repaired` ⇒ **群体修复也能触发「被完全修复时，…」**（`60th_infantry_regiment`
在群体修复里也产出复制）；④满血单位不产生 `repaired`（与单体同口径）；
⑤单体模板仍拒绝群体句（守卫没被绕过）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state


class GroupRepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_compiles_to_the_group_template(self):
        for cid in ('tamanskaya', 'naval_engagement', '162nd_regiment',
                    '43e_rgiment_motoris'):
            with self.subTest(cid=cid):
                compiled = self._plan(cid)
                self.assertIsNotNone(compiled, cid)
                self.assertEqual(compiled['name'], 'heal_group_filtered', cid)

    def test_single_target_template_still_refuses_group_text(self):
        for text in ('完全修复所有友方单位。', '完全修复所有友方陆军。',
                     '完全修复友方支援阵线所有单位。'):
            with self.subTest(text=text):
                compiled = compile_effect(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], 'heal_group_filtered', text)
                self.assertFalse(compiled.get('requires_target'))
        # 单体形状仍归单体模板
        self.assertEqual(compile_effect('完全修复本单位。')['name'], 'heal_or_repair')

    def test_kind_filter_heals_only_friendly_army(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['tamanskaya',
                                                                 '102nd_rifles'],
                                            'frontline': ['p47d_thunderbolt']},
                                   'opp': {'cp': 30, 'support': ['irish_guards']}})
        units = {i.card_id: i for i in gs.players['self'].units_on_board()}
        enemy = gs.players['opp'].units_on_board()[0]
        infantry = units['102nd_rifles']          # 步兵 ⇒ 属于「陆军」
        aircraft = units['p47d_thunderbolt']      # 战斗机 ⇒ 不属于「陆军」
        for inst in (infantry, aircraft, enemy):
            inst.damage = 2
        plan = self._plan('tamanskaya')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(infantry.damage, 0, '友方步兵应被完全修复')
        self.assertEqual(aircraft.damage, 2, '空军不属于「陆军」，不得被修复')
        self.assertEqual(enemy.damage, 2, '敌方单位不得被修复')
        self.assertEqual({row['card'] for row in result['healed']}, {'102nd_rifles'})

    def test_support_lane_scope_only_touches_that_lane(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['naval_engagement',
                                                                 '102nd_rifles'],
                                            'frontline': ['irish_guards']},
                                   'opp': {'cp': 30, 'support': ['cruiser_mk_iii']}})
        support_unit = next(i for i in gs.players['self'].support if i and i.card_id == '102nd_rifles')
        frontline_unit = next(i for i in gs.players['self'].units_on_board()
                              if i.card_id == 'irish_guards')
        enemy_support = gs.players['opp'].units_on_board()[0]
        for inst in (support_unit, frontline_unit, enemy_support):
            inst.damage = 1
        # 首句形状（多子句牌文的子句级编译）
        plan = compile_effect('完全修复友方支援阵线所有单位。')
        self.assertIsNotNone(plan)
        self.assertEqual(plan['name'], 'heal_group_filtered')
        result = plan['run'](actions, 'self')
        self.assertEqual(support_unit.damage, 0, '本方支援阵线应被修复')
        self.assertEqual(frontline_unit.damage, 1, '前线不在作用域内')
        self.assertEqual(enemy_support.damage, 1, '敌方支援阵线不在作用域内')
        self.assertEqual(result['lane'], '支援阵线')

    def test_group_repair_dispatches_repaired_so_observers_fire(self):
        """群体修复也派发 `repaired` ⇒ 「被完全修复时，…」观察者照常触发。"""
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['tamanskaya',
                                                                 '60th_infantry_regiment']},
                                   'opp': {'cp': 30}})
        target = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == '60th_infantry_regiment')
        target.damage = 2
        before = [i.card_id for i in gs.players['self'].support if i]
        plan = self._plan('tamanskaya')
        plan['run'](actions, 'self')
        self.assertEqual(target.damage, 0)
        after = [i.card_id for i in gs.players['self'].support if i]
        self.assertEqual(after.count('60th_infantry_regiment'), before.count('60th_infantry_regiment') + 1,
                         '群体修复应触发「被完全修复时」的复制')
        store = getattr(gs, 'repaired_triggers', None) or []
        self.assertTrue(store, '应留下 repaired 观察者记录')

    def test_undamaged_units_produce_no_repaired_event(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['tamanskaya',
                                                                 '60th_infantry_regiment']},
                                   'opp': {'cp': 30}})
        before = [i.card_id for i in gs.players['self'].support if i]
        plan = self._plan('tamanskaya')
        result = plan['run'](actions, 'self')
        self.assertEqual(result['count'], 0, '满血单位不应被修复')
        self.assertIsNone(getattr(gs, 'repaired_triggers', None))
        self.assertEqual([i.card_id for i in gs.players['self'].support if i], before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
