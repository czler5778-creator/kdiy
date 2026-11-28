"""宾语位放宽（裁定 R19）的行为回归：没有阵营词的「消灭/伤害 + 兵种词」＝任意（玩家选）。

依据＝**所有者裁定 R19**（2026-10-08）原话「任意（玩家选目标，不限阵营）」，
`basis_kind=owner_ruling_official`（见 `artifacts/sim/owner-rulings-20261008/rulings.json`）。

覆盖面：`destroy_by_filter` 与 `damage_any_unit` 的两个**新宾语位**
（「消灭 1 个坦克」／「对 1 个坦克造成 N 点伤害」）——它们此前整卡编译为 None。
判据（不猜）：筛选词必须在 `_parse_unit_filter` 里有依据，否则拒绝（如「精英」卡池无该字段）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class ObjectSlotWideningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self, own=('102_grenadier',), opp=('102_grenadier', '3_7cm_flak_37')):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20, 'support': list(own)},
                                      'opp': {'slots': 12, 'cp': 20, 'support': list(opp)}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ── 编译面 ───────────────────────────────────────────────────
    def test_bare_type_object_slots_compile(self):
        for text, template in (('消灭 1 个坦克。', 'destroy_by_filter'),
                               ('对 1 个坦克造成 2 点伤害。', 'damage_any_unit')):
            with self.subTest(text=text):
                compiled = effect_lang.compile_effect(text, 'order')
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], template)

    def test_basis_is_recorded(self):
        compiled = effect_lang.compile_effect('消灭 1 个坦克。', 'order')
        self.assertIn('R19', compiled.get('basis', ''),
                      '依据串必须写明是所有者裁定 R19，便于复盘')

    def test_unsupported_filter_still_refused(self):
        # 「精英」在卡池没有对应字段 ⇒ 保持拒绝（不猜）
        # 第 25 轮：裁定 R21「精英＝稀有度」后该句**合法可编译**；改成仍未接线的「特种」作反例
        self.assertIsNotNone(effect_lang.compile_effect('消灭 1 个精英。', 'order'))
        # 第 26 轮：所有者给出「特种」名单后它也可编译 ⇒ 反例换成仍未接线的「主国」
        self.assertIsNone(effect_lang.compile_effect('消灭 1 个主国单位。', 'order'))

    def test_position_condition_still_refused(self):
        # goal 第 25 批：相邻数为 2 的位置条件句**已建模**（`effects_adjacent_batch`）⇒
        # 本用例改用相邻数为 3 的形状（实测仍不命中）来钉住"位置条件不得乱编译"。
        self.assertIsNone(effect_lang.compile_effect(
            '消灭 1 个与 3 个单位相邻的敌方单位。', 'order'))

    def test_plain_unit_slot_keeps_its_old_template(self):
        self.assertEqual(effect_lang.compile_effect('消灭 1 个单位。', 'order')['name'],
                         'destroy_target')

    # ── 执行面 ───────────────────────────────────────────────────
    def test_destroy_tank_target_works_and_filter_is_checked(self):
        gs, actions = self.state()
        tank = next(u for u in gs.players['opp'].units_on_board()
                    if u.card_id == '3_7cm_flak_37')
        infantry = next(u for u in gs.players['opp'].units_on_board()
                        if u.card_id == '102_grenadier')
        compiled = effect_lang.compile_effect('消灭 1 个坦克。', 'order')
        bad = compiled['run'](actions, 'self', target=infantry)
        self.assertFalse(bad['ok'], '步兵不是坦克，筛选词必须挡住：%s' % bad)
        good = compiled['run'](actions, 'self', target=tank)
        self.assertTrue(good['ok'], good)
        self.assertNotIn(tank, gs.players['opp'].units_on_board())

    def test_damage_typed_slot_deals_damage(self):
        gs, actions = self.state()
        tank = next(u for u in gs.players['opp'].units_on_board()
                    if u.card_id == '3_7cm_flak_37')
        compiled = effect_lang.compile_effect('对 1 个坦克造成 2 点伤害。', 'order')
        result = compiled['run'](actions, 'self', target=tank)
        self.assertTrue(result['ok'], result)
        self.assertEqual(tank.damage, 2)

    def test_missing_target_is_refused_with_zero_change(self):
        gs, actions = self.state()
        before = [(u.inst, u.damage) for u in gs.players['opp'].units_on_board()]
        compiled = effect_lang.compile_effect('消灭 1 个坦克。', 'order')
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertEqual([(u.inst, u.damage) for u in gs.players['opp'].units_on_board()],
                         before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
