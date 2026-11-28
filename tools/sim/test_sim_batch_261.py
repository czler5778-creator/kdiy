"""轮 261 守卫：既有实现层 `slot_loss_trigger`（murase_battalion）+ card_lab 批量验证台可用性。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effects_cp_slot_loss as cp
import receipt_execution_coverage as receipt


class Batch261Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def test_murase_gains_three_command_points(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 5,
                                               'support': ['murase_battalion']},
                                      'opp': {'cp': 10, 'slots': 12}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        plan = cp._lose_cp_slot(actions, 'self', '失去 1 个指挥点槽。', 'test')
        plan['run'](actions, 'self')
        self.assertEqual(gs.players['self'].slots, 4)
        self.assertEqual(gs.players['self'].command_points, 23, '失去槽 ⇒ 获得 3 个指挥点')

    def test_receipt_state(self):
        self.assertEqual(self.states.get('murase_battalion'), '触发派发已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
