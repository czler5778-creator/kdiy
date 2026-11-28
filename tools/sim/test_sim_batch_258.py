"""轮 258 守卫：被敌方指令指向 / 被弃掉 / 敌方抽「抵抗」三个 producer —— 真实流程验证。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt


class Batch258Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_targeted_by_enemy_draws(self):
        for card_id in ('1005th_rifles', 't3485'):
            with self.subTest(card=card_id):
                gs, actions = self._mk({'self': {'cp': 10, 'slots': 12, 'support': [card_id],
                                                 'deck': ['102nd_rifles'] * 5},
                                        'opp': {'cp': 40, 'slots': 12, 'hand': ['act_on_the_intel']}})
                target = gs.players['self'].units_on_board()[0]
                hand_before = len(gs.players['self'].hand)
                actions.play_order('opp', gs.players['opp'].hand[0], target=target)
                self.assertEqual(len(gs.players['self'].hand), hand_before + 1,
                                 '被敌方指令指向 ⇒ 抽 1 张')

    def test_discarded_draws(self):
        gs, actions = self._mk({'self': {'cp': 10, 'slots': 12, 'hand': ['ki21_sally'],
                                         'deck': ['102nd_rifles'] * 8},
                                'opp': {'cp': 40, 'slots': 12, 'hand': ['molotov_cocktail'],
                                        'deck': ['102nd_rifles'] * 4}})
        hand_before = len(gs.players['self'].hand)
        actions.play_order('opp', gs.players['opp'].hand[0])
        self.assertEqual(len(gs.players['self'].hand), hand_before - 1 + 2,
                         '被弃掉 1 张后再抽 2 张')

    def test_enemy_drew_resistance(self):
        resist = [cid for cid, card in self.facts.catalog.cards.items()
                  if (card.get('name') or '') == '抵抗'][0]
        gs, actions = self._mk({'self': {'cp': 10, 'slots': 12, 'support': ['1er_bcp'],
                                         'deck': ['102nd_rifles'] * 6},
                                'opp': {'cp': 10, 'slots': 12, 'hq': 20,
                                        'deck': [resist] * 2}})
        hand_before = len(gs.players['self'].hand)
        actions.deck.draw('opp', 1, actions)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '1er_bcp 抽 1 张')

        gs, actions = self._mk({'self': {'cp': 10, 'slots': 12, 'support': ['27e_dia'],
                                         'deck': ['102nd_rifles'] * 6},
                                'opp': {'cp': 10, 'slots': 12, 'hq': 20,
                                        'deck': [resist] * 2}})
        actions.deck.draw('opp', 1, actions)
        self.assertEqual(gs.players['opp'].hq, 18, '27e_dia 敌方总部 2 点伤害')

    def test_receipt_states(self):
        for card_id in ('1005th_rifles', 't3485', 'ki21_sally', '1er_bcp', '27e_dia'):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '触发派发已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
