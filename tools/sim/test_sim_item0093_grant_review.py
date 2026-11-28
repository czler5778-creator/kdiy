"""ITEM-0093: live grant deathrattle positive and negative behavior checks."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts
from scenario import build_state
from actions import Actions
from triggers import RuleRegistry
from damage import destroy_unit


class GrantReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self, hand=(), victim='16th_rifles', cp=12):
        gs = build_state(self.facts, {'self': {'cp': cp, 'hand': list(hand),
                                              'support': [victim],
                                              'deck': ['production_order'] * 6},
                                      'opp': {'cp': 0}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def kill(self, gs, actions, victim='16th_rifles'):
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == victim)
        before = len(gs.players['self'].hand)
        self.assertTrue(destroy_unit(actions, unit))
        return unit, len(gs.players['self'].hand) - before

    def test_grant_draws_once_even_after_repeat_destroy_and_drain(self):
        gs, actions = self.state(hand=['greater_purpose'])
        self.assertTrue(actions.play_order('self', gs.players['self'].hand[0])['ok'])
        unit, drawn = self.kill(gs, actions)
        self.assertEqual(drawn, 1)
        self.assertFalse(destroy_unit(actions, unit))
        actions.drain_events()
        self.assertEqual(len(gs.players['self'].hand), 1)
        self.assertEqual(sum(e[0] == 'granted_deathrattle' for e in gs.log), 1)

    def test_no_grant_draws_zero(self):
        gs, actions = self.state()
        _, drawn = self.kill(gs, actions)
        self.assertEqual(drawn, 0)
        self.assertFalse(getattr(gs, 'granted_deathrattles', None))

    def test_illegal_grant_has_zero_play_side_effects_and_zero_draw(self):
        gs, actions = self.state(hand=['greater_purpose'], cp=0)
        before = (gs.players['self'].command_points, tuple(gs.players['self'].hand),
                  tuple(gs.players['self'].discard), len(gs.log))
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertFalse(result['ok'])
        self.assertEqual(before, (gs.players['self'].command_points, tuple(gs.players['self'].hand),
                                  tuple(gs.players['self'].discard), len(gs.log)))
        self.assertFalse(getattr(gs, 'granted_deathrattles', None))
        _, drawn = self.kill(gs, actions)
        self.assertEqual(drawn, 0)

    def test_existing_own_deathrattle_draws_once(self):
        gs, actions = self.state(victim='61st_infantry_regiment')
        unit, drawn = self.kill(gs, actions, '61st_infantry_regiment')
        self.assertEqual(drawn, 1)
        self.assertFalse(destroy_unit(actions, unit))
        self.assertEqual(len(gs.players['self'].hand), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)

