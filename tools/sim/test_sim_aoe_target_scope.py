"""真实群体单位/目标范围回归；总部走统一免疫入口。"""
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts
from scenario import build_state
from actions import Actions
from immunity import grant_hq
import effect_lang


class AoeTargetScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def execute(self, card, side='self', immune=False):
        enemy = 'opp' if side == 'self' else 'self'
        gs = build_state(self.facts, {side: {'support': ['104th_infantry_regiment']},
                                      enemy: {'support': ['104th_infantry_regiment']}})
        actions = Actions(gs)
        if immune:
            grant_hq(gs.players[enemy])
        before = gs.players[enemy].hq
        outcome = effect_lang.compile_effect(self.facts.get(card)['effect'], 'order')['run'](actions, side)
        return gs, enemy, before, outcome

    def test_actual_target_cards_hit_hq_and_units_both_views(self):
        for card, amount in [('22nd_guards_brigade_vet', 3), ('tora_tora_tora', 1), ('manhattan_project', 6)]:
            for side in ('self', 'opp'):
                with self.subTest(card=card, side=side):
                    gs, enemy, before, outcome = self.execute(card, side)
                    self.assertEqual(gs.players[enemy].hq, before - amount)
                    self.assertEqual(outcome['hq_actual_damage'], amount)
                    self.assertEqual(gs.players[side].hq, 20)
                    self.assertEqual(list(outcome['actual_damage'].values()), [amount])

    def test_units_only_card_does_not_hit_hq(self):
        gs, enemy, before, outcome = self.execute('carpet_bombing')
        self.assertEqual(gs.players[enemy].hq, before)
        self.assertEqual(outcome['hq_actual_damage'], 0)
        self.assertEqual(list(outcome['actual_damage'].values()), [3])

    def test_target_scope_respects_hq_immunity(self):
        gs, enemy, before, outcome = self.execute('tora_tora_tora', immune=True)
        self.assertEqual(gs.players[enemy].hq, before)
        self.assertEqual(outcome['hq_actual_damage'], 0)
        self.assertEqual(list(outcome['actual_damage'].values()), [1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
