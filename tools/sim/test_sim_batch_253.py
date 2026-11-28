"""轮 253 守卫（Lead 认账批）：模板早已存在并生效的 8 张静态卡——真实引擎逐张验证 + 回执状态。

验证要点：不是"文本匹配就当实现了"，而是**在真实引擎里观察到预期数值/判据变化**。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effects_restriction_conjunction as restr
import receipt_execution_coverage as receipt

BASE = '102nd_rifles'


class Batch253Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _atk(self, gs, cid):
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == cid)
        return unit.current_stats(self.facts, gs)['attack']

    def test_panzer_iiie_blitz_tank_aura(self):
        gs, _ = self._mk({'self': {'cp': 20, 'slots': 12,
                                   'support': ['panzer_iiie', 'bt7_1937', BASE]},
                          'opp': {'cp': 10, 'slots': 12}})
        self.assertEqual(self._atk(gs, 'bt7_1937'), 4, '闪击坦克 2→4')
        self.assertEqual(self._atk(gs, BASE), 1, '非闪击步兵不受影响（反例）')

    def test_wounded_aura(self):
        gs, _ = self._mk({'self': {'cp': 20, 'slots': 12,
                                   'support': ['392nd_rifles_vet', BASE]},
                          'opp': {'cp': 10, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == BASE)
        self.assertEqual(self._atk(gs, BASE), 1)
        unit.damage = 1
        self.assertEqual(self._atk(gs, BASE), 3, '受伤单位 1→3')

    def test_shock_aura(self):
        gs, _ = self._mk({'self': {'cp': 20, 'slots': 12,
                                   'support': ['type_4_chito', BASE]},
                          'opp': {'cp': 10, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == BASE)
        unit.granted_keywords = {'shock'}
        self.assertEqual(self._atk(gs, BASE), 3, '冲击单位 1→3')

    def test_adjacent_scaling_aura_both_cards(self):
        for holder in ('112th_infantry_regiment', '26th_infantry_regiment'):
            with self.subTest(card=holder):
                gs, _ = self._mk({'self': {'cp': 20, 'slots': 12,
                                           'support': [holder, BASE, BASE]},
                                  'opp': {'cp': 10, 'slots': 12}})
                printed = int(self.facts.get(holder).get('attack') or 0)
                self.assertEqual(self._atk(gs, holder), printed + 2, '1 个相邻 → +2')

    def test_battlefield_wounded_scaling(self):
        gs, _ = self._mk({'self': {'cp': 20, 'slots': 12,
                                   'support': ['220th_rifles', BASE]},
                          'opp': {'cp': 10, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == BASE)
        unit.damage = 1
        self.assertEqual(self._atk(gs, '220th_rifles'), 4, '1 个受伤单位 → +2')

    def test_restrictions(self):
        gs, _ = self._mk({'self': {'cp': 20, 'slots': 12,
                                   'support': ['tiger_ih', '10th_guards_regiment']},
                          'opp': {'cp': 10, 'slots': 12}})
        tiger = next(u for u in gs.players['self'].units_on_board() if u.card_id == 'tiger_ih')
        guards = next(u for u in gs.players['self'].units_on_board()
                      if u.card_id == '10th_guards_regiment')
        self.assertTrue(restr.has_restriction(gs, tiger, '无法被压制'))
        self.assertTrue(restr.has_restriction(gs, guards, '无法撤退'))
        self.assertFalse(restr.has_restriction(gs, guards, '无法被压制'), '反例：不共享限制')

    def test_receipt_states(self):
        expected = {
            'panzer_iiie': '光环已接线',
            '392nd_rifles_vet': '光环已接线',
            'type_4_chito': '光环已接线',
            '112th_infantry_regiment': '光环已接线',
            '26th_infantry_regiment': '光环已接线',
            '220th_rifles': '光环已接线',
            'tiger_ih': '静态规则已接线',
            '10th_guards_regiment': '静态规则已接线',
        }
        for card_id, state in expected.items():
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), state)


if __name__ == '__main__':
    unittest.main(verbosity=2)
