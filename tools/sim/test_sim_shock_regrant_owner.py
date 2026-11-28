"""PLAYER-044: shock is one combat-damage exemption per grant, not an extra action."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from effect_lang import compile_effect  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402


class ShockRegrantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def fixture(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['102nd_rifles']},
            'opp': {'support': ['mito_regiment', 'mito_regiment']},
        })
        attacker = gs.players['self'].units_on_board()[0]
        attacker.granted_keywords.update({'shock', 'fury'})
        return gs, Actions(gs), attacker, gs.players['opp'].units_on_board()

    def test_rebuilding_combat_does_not_refresh_consumed_shock(self):
        gs, actions, attacker, targets = self.fixture()
        first = Combat(actions).attack('self', attacker, target=targets[0])
        self.assertTrue(first['shock'])
        self.assertNotIn('shock', self.facts.effective_attributes(attacker))
        second = Combat(actions).attack('self', attacker, target=targets[1])
        self.assertTrue(second['ok'], second)
        self.assertFalse(second.get('shock', False))
        self.assertGreater(second['counter'], 0)

    def test_regrant_refreshes_one_exemption_without_extra_action(self):
        gs, actions, attacker, targets = self.fixture()
        first = Combat(actions).attack('self', attacker, target=targets[0])
        self.assertTrue(first['shock'])
        used_before = attacker.action_used
        grant = compile_effect('使其获得冲击。')
        self.assertEqual(grant['name'], 'grant_keyword')
        self.assertTrue(grant['run'](actions, 'self', target=attacker)['ok'])
        self.assertEqual(attacker.action_used, used_before)
        self.assertIn('shock', self.facts.effective_attributes(attacker))
        second = Combat(actions).attack('self', attacker, target=targets[1])
        self.assertTrue(second['shock'])
        self.assertEqual(second['counter'], 0)
        self.assertEqual(attacker.action_used, 2)  # fury allowed second attack; shock did not


if __name__ == '__main__':
    unittest.main()
