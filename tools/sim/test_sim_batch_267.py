"""轮 267 守卫：在场第 3 回合晋升（真实回合流）＋ 静态战斗规则击杀攻击者。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import turn_flow
import receipt_execution_coverage as receipt


class Batch267Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def test_third_turn_promotion_in_real_turn_flow(self):
        for card_id in ('14th_guard_rifles', '22nd_guards_brigade'):
            with self.subTest(card=card_id):
                gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 12,
                                                       'support': [card_id]},
                                              'opp': {'cp': 20, 'slots': 12}})
                gs.active = 'self'
                actions = Actions(gs, RuleRegistry().as_actions_rules())
                flow = turn_flow.TurnFlow(gs, actions)
                unit = gs.players['self'].units_on_board()[0]
                unit.deployed_turn = gs.turn
                for _ in range(4):
                    flow.end('self')
                    flow.begin('opp')
                    flow.end('opp')
                    flow.begin('self')
                    if unit.card_id.endswith('_vet'):
                        break
                self.assertEqual(unit.card_id, card_id + '_vet')

    def test_static_combat_rule_kills_attacker(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 12,
                                               'frontline': ['1st_grenadier_regiment']},
                                      'opp': {'cp': 20, 'slots': 12,
                                              'frontline': ['102nd_rifles'],
                                              'support': ['102nd_rifles']}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['opp'].lane('frontline')[0]
        before = len(gs.players['opp'].units_on_board())
        Combat(actions).attack('opp', attacker,
                               target=gs.players['self'].lane('frontline')[0])
        self.assertEqual(len(gs.players['opp'].units_on_board()), before - 1)

    def test_receipt_states(self):
        for card_id in ('14th_guard_rifles', '22nd_guards_brigade'):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '触发派发已接线')
        self.assertEqual(self.states.get('1st_grenadier_regiment'), '静态规则已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
