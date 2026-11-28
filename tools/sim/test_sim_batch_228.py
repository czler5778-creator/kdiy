"""轮 228 守卫：伤害事件→总部防御族（7th_alpini_regiment：本单位造成伤害时，友方总部+同等防御）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
from combat import Combat

CARD = '7th_alpini_regiment'
FILLER = '101_infantry_regiment'


class Batch228Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'support': [CARD]},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': [FILLER]}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == CARD)
        gs.players['self'].support.remove(unit)
        gs.players['self'].frontline[0] = unit
        unit.zone = FRONTLINE
        unit.deployed_turn = -1
        return gs, actions, unit

    def test_dealt_damage_grants_hq_defense(self):
        gs, actions, unit = self._setup()
        target = gs.players['opp'].units_on_board()[0]
        hq_before = gs.players['self'].hq
        result = Combat(actions).attack('self', unit, target=target)
        self.assertTrue(result.get('ok'), result)
        dealt = target.damage
        self.assertGreater(dealt, 0)
        self.assertEqual(gs.players['self'].hq, hq_before + dealt,
                         '本单位造成伤害 ⇒ 友方总部获得同等防御力')

    def test_no_damage_no_gain(self):
        gs, actions, unit = self._setup()
        hq_before = gs.players['self'].hq
        # 不攻击：不应有变化
        self.assertEqual(gs.players['self'].hq, hq_before)
        kinds = [row[0] for row in gs.log]
        self.assertNotIn('hq_defense_from_event', kinds)


if __name__ == '__main__':
    unittest.main(verbosity=2)
