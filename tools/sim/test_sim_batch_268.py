"""轮 268 守卫：静态面板光环 4 张 + 既有层 2 张（真实引擎读数）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import auras
import receipt_execution_coverage as receipt


class Batch268Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _attack(self, gs, unit):
        return (self.facts.get(unit.card_id).get('attack') or 0) + auras.attack_delta(gs, unit)

    def test_frontline_count_aura(self):
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12,
                                         'frontline': ['3inch_m5', '102nd_rifles', '102nd_rifles']},
                                'opp': {'cp': 20, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == '3inch_m5')
        self.assertEqual(self._attack(gs, unit),
                         (self.facts.get('3inch_m5')['attack'] or 0) + 3)

    def test_adjacent_faction_aura(self):
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12,
                                         'frontline': ['106th_infantry_regiment', '3rd_yokosuka',
                                                       '106th_infantry_regiment']},
                                'opp': {'cp': 20, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == '3rd_yokosuka')
        self.assertEqual(self._attack(gs, unit),
                         (self.facts.get('3rd_yokosuka')['attack'] or 0) + 2)

    def test_cp_lead_aura(self):
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 8, 'support': ['78th_yongsan']},
                                'opp': {'cp': 20, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == '78th_yongsan')
        self.assertEqual(self._attack(gs, unit),
                         (self.facts.get('78th_yongsan')['attack'] or 0) + 4)

    def test_named_other_friendly_aura(self):
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12,
                                         'support': ['aichi_d3a2', 'aichi_d3a1', 'aichi_d3a1']},
                                'opp': {'cp': 20, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == 'aichi_d3a2')
        self.assertEqual(self._attack(gs, unit),
                         (self.facts.get('aichi_d3a2')['attack'] or 0) + 4)

    def test_covert_cost_reduction(self):
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'support': ['the_deuce'],
                                         'hand': ['101st_bezhitsa']},
                                'opp': {'cp': 20, 'slots': 12}})
        base_gs, base_actions = self._mk({'self': {'cp': 20, 'slots': 12,
                                                   'hand': ['101st_bezhitsa']},
                                          'opp': {'cp': 20, 'slots': 12}})
        with_aura = actions.deploy_cost('self', gs.players['self'].hand[0])
        without = base_actions.deploy_cost('self', base_gs.players['self'].hand[0])
        self.assertEqual(with_aura, without - 1)

    def test_exile_blitz_grant(self):
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'support': ['yak_9_pl'],
                                         'frontline': ['1st_grenadier_regiment']},
                                'opp': {'cp': 20, 'slots': 12}})
        base_gs, base_actions = self._mk({'self': {'cp': 20, 'slots': 12,
                                                   'frontline': ['1st_grenadier_regiment']},
                                          'opp': {'cp': 20, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board()
                    if u.card_id == '1st_grenadier_regiment')
        base = next(u for u in base_gs.players['self'].units_on_board()
                    if u.card_id == '1st_grenadier_regiment')
        self.assertIn('blitz', Combat(actions).keywords(unit))
        self.assertNotIn('blitz', Combat(base_actions).keywords(base))

    def test_receipt_states(self):
        expected = {'3inch_m5': '光环已接线', '3rd_yokosuka': '光环已接线',
                    '78th_yongsan': '光环已接线', 'aichi_d3a2': '光环已接线',
                    'the_deuce': '触发派发已接线', 'yak_9_pl': '触发派发已接线'}
        for card_id, state in expected.items():
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), state)


if __name__ == '__main__':
    unittest.main(verbosity=2)
