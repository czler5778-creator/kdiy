"""轮 257 守卫：L1 回填 operation_cost 后，「行动花费不小于 3」类触发头真实流程验证。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import operation_costs
import receipt_execution_coverage as receipt

COSTLY = '116th_infantry_regiment'   # operation_cost = 3
CHEAP = '102nd_rifles'               # operation_cost = 1


class Batch257Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_operation_cost_backfilled_from_official_sqlite(self):
        self.assertEqual(operation_costs.cost_for(CHEAP), 1)
        self.assertEqual(self.facts.get(CHEAP)['operation_cost'], 1)
        self.assertEqual(self.facts.get(COSTLY)['operation_cost'], 3)
        # 指令卡仍为 None（行动花费只有单位有）
        self.assertIsNone(self.facts.get('domination')['operation_cost']
                          if 'domination' in self.facts.catalog.cards else None)

    def test_13th_engineers_gains_slot(self):
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 2, 'support': ['13th_engineers_battalion'],
                                         'hand': [COSTLY]},
                                'opp': {'cp': 10, 'slots': 12}})
        actions.deploy('self', gs.players['self'].hand[0])
        self.assertEqual(gs.players['self'].slots, 3, '行动花费≥3 的单位部署 ⇒ 槽 +1')

    def test_13th_engineers_negative_cheap_unit(self):
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 2, 'support': ['13th_engineers_battalion'],
                                         'hand': [CHEAP]},
                                'opp': {'cp': 10, 'slots': 12}})
        actions.deploy('self', gs.players['self'].hand[0])
        self.assertEqual(gs.players['self'].slots, 2, '行动花费 1 的单位不触发')

    def test_les_terribles_draws(self):
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 12, 'support': ['les_terribles'],
                                         'hand': [COSTLY], 'deck': [CHEAP] * 4},
                                'opp': {'cp': 10, 'slots': 12}})
        hand_before = len(gs.players['self'].hand)
        actions.deploy('self', gs.players['self'].hand[0])
        self.assertEqual(len(gs.players['self'].hand), hand_before, '部署 1 张 + 抽 1 张')

    def test_receipt_states(self):
        self.assertEqual(self.states.get('13th_engineers_battalion'), '触发派发已接线')
        self.assertEqual(self.states.get('les_terribles'), '触发派发已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
