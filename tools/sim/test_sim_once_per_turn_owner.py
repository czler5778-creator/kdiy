"""PLAYER-038/042: per-instance turn quota is consumed before nested resolution."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import once_per_turn  # noqa: E402
import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from state import GameState  # noqa: E402


class OncePerTurnOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_nested_trigger_cannot_reenter_same_instance(self):
        gs = GameState(self.facts)
        unit = gs.new_instance('dornier_do_17z', 'self')
        self.assertTrue(once_per_turn.allow_instance(gs, unit, 'leave_board'))
        # This call represents an event raised while the first effect is still resolving.
        self.assertFalse(once_per_turn.allow_instance(gs, unit, 'leave_board'))
        gs.turn += 1
        self.assertTrue(once_per_turn.allow_instance(gs, unit, 'leave_board'))

    def test_conversion_new_instance_gets_new_quota(self):
        gs = GameState(self.facts)
        old = gs.new_instance('dornier_do_17z', 'self')
        self.assertTrue(once_per_turn.allow_instance(gs, old, 'leave_board'))
        converted = gs.new_instance('dornier_do_17z', 'self')
        self.assertTrue(once_per_turn.allow_instance(gs, converted, 'leave_board'))
        self.assertFalse(once_per_turn.allow_instance(gs, converted, 'leave_board'))

    def test_named_join_partial_capacity_does_not_cancel_effect(self):
        gs = GameState(self.facts)
        for _ in range(3):
            unit = gs.new_instance('mito_regiment', 'self')
            gs.players['self'].place(unit, 'support')
        compiled = effect_lang.compile_effect('亡计：将 2 个“步兵第 16 团”加入支援阵线。')
        self.assertEqual(compiled['name'], 'add_named_to_support')
        result = compiled['run'](Actions(gs), 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['placed']), 1)
        self.assertEqual(result['not_added'], 1)
        self.assertEqual(gs.players['self'].free_slots('support'), 0)


if __name__ == '__main__':
    unittest.main()
