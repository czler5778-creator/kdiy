"""轮 226 守卫：条件伤害续（attrition 老兵⇒撤退／direct_hit 行动花费0⇒消灭）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

ATTRITION = 'attrition'
DIRECT_HIT = 'direct_hit'
PLAIN = '101_infantry_regiment'


class Batch226Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.veteran = None
        cls.free_cost = None
        for cid in sorted(cls.facts.catalog.cards):
            row = cls.facts.get(cid)
            if row.get('type') not in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
                continue
            attrs = cls.facts.raw_attributes.get(cid) or []
            if cls.veteran is None and any(str(a).startswith('VeteranOf:') for a in attrs):
                cls.veteran = cid
            if cls.free_cost is None and int(row.get('operation_cost') or 0) == 0:
                cls.free_cost = cid

    def _setup(self, card, opp_units):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': [card]},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': list(opp_units)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_attrition_veteran_retreats(self):
        self.assertTrue(self.veteran, '卡池需要有老兵卡')
        gs, actions = self._setup(ATTRITION, [self.veteran])
        target = gs.players['opp'].units_on_board()[0]
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertTrue(result.get('veteran'), result)
        self.assertEqual(target.damage, 0, '老兵 ⇒ 不受伤、改为撤退')
        self.assertNotEqual(target.zone, 'support', '撤退后离开支援阵线')

    def test_attrition_non_veteran_takes_two(self):
        gs, actions = self._setup(ATTRITION, [PLAIN])
        target = gs.players['opp'].units_on_board()[0]
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertFalse(result.get('veteran'), result)
        self.assertEqual(target.damage, 2, '非老兵 ⇒ 2 点伤害')

    def test_direct_hit_free_cost_destroyed(self):
        self.assertTrue(self.free_cost, '卡池需要有行动花费 0 的单位')
        gs, actions = self._setup(DIRECT_HIT, [self.free_cost])
        target = gs.players['opp'].units_on_board()[0]
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(target.zone, 'discard', '行动花费为 0 ⇒ 直接消灭（不打 1 点）')

    def test_direct_hit_normal_cost_takes_one(self):
        gs, actions = self._setup(DIRECT_HIT, [PLAIN])
        target = gs.players['opp'].units_on_board()[0]
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(target.damage, 1, '非 0 花费 ⇒ 1 点伤害')


if __name__ == '__main__':
    unittest.main(verbosity=2)
