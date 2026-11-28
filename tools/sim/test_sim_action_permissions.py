"""行动权限：压制门例外与「同一回合移动并攻击」（goal 检验轮 45）。

真实卡：`14_panzergrenadier_vet`（友方被压制的单位可以行动）／`59_panzergrenadier`（本单位…）／
`obice_da_7513`（所有友方**山地**单位…）。判据走真实 `Movement.can_act` 与真实 `Instance.suppressed`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from effect_lang import compile_effect
from facts import CardFacts
from movement import Movement
from actions import Actions
from triggers import RuleRegistry
from scenario import build_state
import action_permissions


class ActionPermissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _gs(self, support):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': list(support)}, 'opp': {}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_compiled_to_the_permission_templates(self):
        expect = {'14_panzergrenadier_vet': 'allow_suppressed_friendly_to_act',
                  '59_panzergrenadier': 'allow_move_and_attack_same_turn',
                  'obice_da_7513': 'allow_move_and_attack_same_turn'}
        for cid, name in expect.items():
            with self.subTest(cid=cid):
                row = self.facts.get(cid)
                compiled = compile_effect(row['effect'].strip(), row.get('type'))
                self.assertIsNotNone(compiled, cid)
                self.assertEqual(compiled['name'], name, cid)

    def test_suppressed_friendly_may_act_only_with_the_source(self):
        gs, actions = self._gs(['14_panzergrenadier_vet', '102nd_rifles'])
        victim = next(i for i in gs.players['self'].units_on_board() if i.card_id == '102nd_rifles')
        victim.pin(gs)
        self.assertTrue(victim.suppressed)
        self.assertTrue(Movement(actions).can_act(victim)[0],
                        '有「友方被压制的单位可以行动」来源时，被压制单位应可行动')
        # 反例：拿掉来源 ⇒ 恢复被压制
        gs2, actions2 = self._gs(['102nd_rifles'])
        victim2 = next(i for i in gs2.players['self'].units_on_board() if i.card_id == '102nd_rifles')
        victim2.pin(gs2)
        ok, why = Movement(actions2).can_act(victim2)
        self.assertFalse(ok, '无来源时被压制单位不得行动')
        self.assertIn('压制', why)

    def test_move_then_attack_forbidden_without_permission(self):
        gs, actions = self._gs(['102nd_rifles'])
        unit = gs.players['self'].units_on_board()[0]
        unit.move_used = True
        ok, why = Movement(actions).can_act(unit, 'attack')
        self.assertFalse(ok, '普通步兵移动后不得攻击（反例）')
        self.assertIn('额度', why)

    def test_self_permission_allows_move_then_attack(self):
        gs, actions = self._gs(['59_panzergrenadier'])
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == '59_panzergrenadier')
        unit.move_used = True
        self.assertTrue(Movement(actions).can_act(unit, 'attack')[0],
                        '「本单位能在同一回合移动并攻击」⇒ 移动后仍可攻击')

    def test_group_permission_is_filtered_by_alpine(self):
        gs, actions = self._gs(['obice_da_7513', '139_gebirgsjger', '102nd_rifles'])
        alpine = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == '139_gebirgsjger')
        plain = next(i for i in gs.players['self'].units_on_board()
                     if i.card_id == '102nd_rifles')   # 非坦克、非山地 ⇒ 适合当反例
        alpine.move_used = True
        plain.move_used = True
        self.assertTrue(Movement(actions).can_act(alpine, 'attack')[0],
                        '山地单位应获「同一回合移动并攻击」（筛选须真的生效）')
        self.assertFalse(Movement(actions).can_act(plain, 'attack')[0],
                         '非山地单位不得获得')

    def test_permission_query_is_read_only_and_repeatable(self):
        gs, actions = self._gs(['14_panzergrenadier_vet', '102nd_rifles'])
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == '102nd_rifles')
        unit.pin(gs)
        first = action_permissions.can(gs, unit, 'suppressed')
        second = action_permissions.can(gs, unit, 'suppressed')
        self.assertEqual(first, second)
        self.assertTrue(first)


if __name__ == '__main__':
    unittest.main(verbosity=2)
