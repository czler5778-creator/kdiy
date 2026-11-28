"""行为回归：「对所有目标造成 N 点伤害」＝双方所有单位＋双方总部（所有者裁定 R3）。

依据＝**所有者裁定 R3**（2026-10-08 原话「目标包含总部，所有包括友方敌方」）：
所有者随后追加裁定：**按官方依据入账**（`basis_kind=owner_ruling_official`，视为官方）。
见 `artifacts/sim/owner-rulings-20261008/rulings.json`。

测试设计注意（踩过）：①HQ 初值是 `build_state(..., hq_defense=N)` 顶层参数，不是每方 spec 字段；
②别用带**亡计**的单位做"是否被消灭"的观察对象——亡计会在双方各触发一次，污染总部伤害读数
（实测 `102nd_rifles` 被 AOE 消灭后总部多掉血，第一版测试因此误判为"引擎双重结算"）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effect_lang  # noqa: E402

# 高防御、无亡计的单位：AOE 1 点时存活，便于干净观察伤害分布
# 轮 185：kv2 现为**伤害修正卡**（指令伤害按重甲扣减）⇒ 夹具换成高防御且无牌文的单位，
# 避免干扰 AOE 分布读数（只改夹具选型，不改任何语义断言）。
TOUGH = '14th_guard_rifles_vet'


class AllTargetsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def play(self, card, own=(), opp=(), hq_defense=20):
        spec = {'self': {'slots': 12, 'cp': 20, 'hand': [card], 'support': list(own)},
                'opp': {'slots': 12, 'cp': 20, 'support': list(opp)}}
        gs = build_state(self.facts, spec, hq_defense=hq_defense)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].hand[0]
        result = actions.play_order('self', inst, 0)
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, result

    # ── 编译与依据标注 ───────────────────────────────────────────
    def test_compiles_with_owner_ruling_basis(self):
        compiled = effect_lang.compile_effect(
            self.facts.get('winter_warfare')['effect'], 'order')
        self.assertEqual(compiled['name'], 'damage_all_targets')
        # 所有者 2026-10-08 追加裁定：本条按**官方依据**入账（来源＝所有者裁定）
        self.assertIn('owner_ruling_official', compiled['basis'])
        self.assertIn('所有者裁定', compiled['basis'],
                      '依据串必须写明来源是"所有者裁定"，不得与第三方官方条文混为一类')

    # ── 作用域：双方单位 + 双方总部 ───────────────────────────────
    def test_hits_both_sides_units_and_both_hqs(self):
        gs, result = self.play('winter_warfare', own=(TOUGH,), opp=(TOUGH,))
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.hq_damage.get('self'), 1, '友方总部也掉血（所有含友方敌方）')
        self.assertEqual(gs.hq_damage.get('opp'), 1, '敌方总部掉血（目标含总部）')
        for side in ('self', 'opp'):
            unit = next(u for u in gs.players[side].units_on_board())
            self.assertEqual(unit.damage, 1, (side, unit.card_id))

    def test_units_survive_when_damage_below_defense(self):
        gs, result = self.play('winter_warfare', own=(TOUGH,), opp=(TOUGH,))
        self.assertEqual([u.zone for u in gs.players['self'].units_on_board()], ['support'])
        self.assertEqual([u.zone for u in gs.players['opp'].units_on_board()], ['support'])

    def test_four_damage_destroys_units_on_both_sides(self):
        gs, result = self.play('winter_offensive', own=('102_grenadier',),
                               opp=('102_grenadier',))
        self.assertTrue(result.get('ok'), result)
        for side in ('self', 'opp'):
            self.assertTrue(any(row[0] == 'destroyed' and row[1] == side for row in gs.log),
                            (side, gs.log[-6:]))

    def test_hq_can_go_lethal(self):
        gs, result = self.play('winter_offensive', hq_defense=3)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.hq_damage.get('opp'), 4)
        self.assertLessEqual(gs.players['opp'].hq, -1, '4 点对 3 点总部应打爆')

    def test_result_reports_scope_basis(self):
        # `play_order` 把内层结算读数**并到顶层**（`result['result']` 为 None，别照直觉取）
        gs, result = self.play('winter_warfare')
        self.assertIn('owner_ruling', str(result.get('scope_basis')))
        self.assertEqual(result['hq_damage'], {'self': 1, 'opp': 1})

    # ── 反例：必须**不**误伤（口径边界）────────────────────────────
    def test_is_not_units_only_and_not_enemy_only(self):
        """反例：若实现成"仅敌方单位"或"仅单位不含总部"，下面的读数就会不同。"""
        gs, result = self.play('winter_warfare', own=(TOUGH,), opp=(TOUGH,))
        self.assertEqual(gs.hq_damage.get('self'), 1, '不是"仅敌方"')
        self.assertEqual(gs.hq_damage.get('opp'), 1, '不是"仅友方"')
        self.assertEqual(next(u for u in gs.players['self'].units_on_board()).damage, 1,
                         '不是"仅单位不含总部"的反面：友方单位也受伤')


if __name__ == '__main__':
    unittest.main(verbosity=2)
