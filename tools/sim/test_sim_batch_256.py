"""轮 256 守卫：攻击总部「时」与「失去指挥点槽」两个 producer —— 真实流程验证。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import effects_cp_slot_loss as cp
import receipt_execution_coverage as receipt


class Batch256Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_dingo_on_attacking_enemy_hq(self):
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 12, 'frontline': ['dingo'],
                                         'deck': ['102nd_rifles'] * 4},
                                'opp': {'cp': 10, 'slots': 12, 'hq': 20}})
        attacker = next(u for u in gs.players['self'].units_on_board() if u.card_id == 'dingo')
        Combat(actions).attack('self', attacker, face=True)
        self.assertEqual(gs.players['self'].hq, 21, '使友方总部获得 +1 防御力')
        self.assertEqual(len(gs.players['self'].hand), 1, '抽 1 张牌')

    def test_e13a_jake_on_slot_loss(self):
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 5, 'support': ['e13a_jake', '102nd_rifles']},
                                'opp': {'cp': 10, 'slots': 12}})
        plan = cp._lose_cp_slot(actions, 'self', '失去 1 个指挥点槽。', 'test')
        plan['run'](actions, 'self')
        self.assertEqual(gs.players['self'].slots, 4)
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == '102nd_rifles')
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1),
                         '使所有友方单位获得 +1+1')

    def test_receipt_states(self):
        self.assertEqual(self.states.get('dingo'), '触发派发已接线')
        self.assertEqual(self.states.get('e13a_jake'), '触发派发已接线')
        # 反例：重复/半执行/已由既有机制覆盖的卡不认账
        for card_id in ('174th_independent', 'in_the_navy'):
            with self.subTest(card=card_id):
                self.assertNotEqual(self.states.get(card_id), '触发派发已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
