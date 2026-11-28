"""轮 266 守卫：order_lab 严格判据通过的指令卡（真实 play_order，真效果才算过）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import order_lab
import receipt_execution_coverage as receipt

MATRIX = [
    {'card_id': 'conscripts', 'mode': None, 'choice': None, 'expect': ['self_deck:12→13']},
    {'card_id': 'fortified_position', 'mode': 'enemy_unit', 'choice': 0, 'expect': ['102nd_rifles#16:(0, 0, 0, False, False)→(0, 0, 0, True, False)']},
    {'card_id': 'jungle_fever', 'mode': None, 'choice': None, 'expect': ['102nd_rifles#14:(0, 0, 0, False, False)→(3, 0, 0, True, False)', '102nd_rifles#15:(0, 0, 0, False, False)→(3, 0, 0, True, False)', '102nd_rifles#16:(0, 0, 0, False, False)→(3, 0, 0, False, False)', '102nd_rifles#17:(0, 0, 0, False, False)→(3, 0, 0, False, False)', 'logs:event,play_order,suppress,temp_all_attack_then_suppress_unat']},
    {'card_id': 'molotov_cocktail', 'mode': None, 'choice': None, 'expect': ['logs:enemy_discard,event,play_order']},
    {'card_id': 'pummel', 'mode': 'enemy_unit', 'choice': 0, 'expect': ['units:4→3', 'logs:destroyed,event,play_order', 'l:destroyed_log:0→1', 'd:dead_by_turn:0→1']},
    {'card_id': 'resistance_b', 'mode': None, 'choice': None, 'expect': ['self_hq:20→19', 'logs:event,hq_damage,play_order', 'd:hq_damage:0→1', 'd:turn_ledger:0→4']},
    {'card_id': 'screening_force', 'mode': None, 'choice': None, 'expect': ['units:4→6']},
    {'card_id': 'southern_plan', 'mode': None, 'choice': None, 'expect': ['self_slots:12→13']},
    {'card_id': 'surprise_attack', 'mode': 'enemy_unit', 'choice': 0, 'expect': ['102nd_rifles#16:(0, 0, 0, False, False)→(0, 0, 0, True, False)']},
    {'card_id': 'unity_is_strength', 'mode': 'friendly_unit', 'choice': 0, 'expect': ['102nd_rifles#14:(0, 0, 0, False, False)→(2, 2, 0, False, False)']},
    {'card_id': 'war_bonds', 'mode': None, 'choice': None, 'expect': ['self_slots:12→14']},
]


class Batch266Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def test_each_verified_order_reproduces_effect(self):
        for row in MATRIX:
            with self.subTest(card=row['card_id']):
                gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 12,
                                                       'hand': [row['card_id']],
                                                       'deck': ['102nd_rifles'] * 12,
                                                       'frontline': ['102nd_rifles'],
                                                       'support': ['102nd_rifles']},
                                              'opp': {'cp': 10, 'slots': 12, 'hq': 20,
                                                      'support': ['102nd_rifles'],
                                                      'frontline': ['102nd_rifles']}})
                gs.active = 'self'
                actions = Actions(gs, RuleRegistry().as_actions_rules())
                target = None
                if row['mode'] == 'enemy_unit':
                    target = gs.players['opp'].units_on_board()[0]
                elif row['mode'] == 'friendly_unit':
                    target = gs.players['self'].units_on_board()[0]
                before = order_lab.snapshot(gs)
                result = actions.play_order('self', gs.players['self'].hand[0],
                                            target=target, choice=row['choice'])
                self.assertTrue(result.get('ok'), result)
                changes = order_lab.diff(before, order_lab.snapshot(gs))
                for expected in row['expect']:
                    self.assertIn(expected, changes,
                                  '%s 未复现：%s' % (row['card_id'], expected))

    def test_receipt_states(self):
        for row in MATRIX:
            with self.subTest(card=row['card_id']):
                self.assertIn(self.states.get(row['card_id']),
                              ('打出即结算', '触发派发已接线'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
