"""轮 260 守卫：既有实现层（smoke_loss_rules）2 张认账 —— 真实攻击流程验证。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import receipt_execution_coverage as receipt


class Batch260Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}
        cls.smoky = next(cid for cid, card in cls.facts.catalog.cards.items()
                         if card.get('type') in ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
                         and any('smokescreen' in str(a) for a in (card.get('attributes') or [])))

    def _attack_with_smoke_lost(self, observer_id):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 12, 'support': [observer_id],
                                               'frontline': [self.smoky]},
                                      'opp': {'cp': 10, 'slots': 12, 'support': ['102nd_rifles']}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = next(u for u in gs.players['self'].units_on_board() if u.card_id == self.smoky)
        target = gs.players['opp'].units_on_board()[0]
        Combat(actions).attack('self', attacker, target=target)
        return attacker

    def test_p1y1_smoke_buff(self):
        attacker = self._attack_with_smoke_lost('p1y1_model_11')
        self.assertTrue(attacker.lost_smokescreen)
        self.assertEqual((attacker.attack_delta, attacker.defense_delta), (2, 2))

    def test_hirosaki_smoke_buff_and_cost(self):
        attacker = self._attack_with_smoke_lost('hirosaki_brigade')
        self.assertEqual((attacker.attack_delta, attacker.defense_delta), (1, 1))
        self.assertEqual(getattr(attacker, 'action_cost_delta', 0), -1)

    def test_receipt_states(self):
        for card_id in ('p1y1_model_11', 'hirosaki_brigade'):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '触发派发已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
