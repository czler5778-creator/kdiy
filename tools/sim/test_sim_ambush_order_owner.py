"""Owner rule document and PLAYER-046: ambush precedes combat damage only."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402


class AmbushOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_ambush_kills_attacker_before_its_combat_damage(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['102nd_rifles']},
            'opp': {'support': ['mito_regiment']},
        })
        attacker = gs.players['self'].units_on_board()[0]
        target = gs.players['opp'].units_on_board()[0]
        target.granted_keywords.add('ambush')
        result = Combat(Actions(gs)).attack('self', attacker, target=target)
        self.assertTrue(result['ambush'])
        self.assertTrue(result['attack_damage_cancelled_by_ambush'])
        self.assertEqual(result['damage_dealt'], 0)
        self.assertEqual(target.damage, 0)
        self.assertEqual(attacker.zone, 'discard')

    def test_ambush_quota_is_shared_across_combat_objects_in_turn(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['102nd_rifles', '102nd_rifles']},
            'opp': {'support': ['mito_regiment']},
        })
        attacker1, attacker2 = gs.players['self'].units_on_board()
        target = gs.players['opp'].units_on_board()[0]
        target.granted_keywords.add('ambush')
        actions = Actions(gs)
        self.assertTrue(Combat(actions).attack('self', attacker1, target=target)['ambush'])
        second = Combat(actions).attack('self', attacker2, target=target)
        self.assertFalse(second.get('ambush', False))
        self.assertGreater(second['damage_dealt'], 0)


if __name__ == '__main__':
    unittest.main()
