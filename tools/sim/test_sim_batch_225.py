"""轮 225 守卫：条件感知伤害 3 张（空优／轰炸机突袭／致命一击）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state

AIR_SUP = 'air_superiority'
BOMBER_RUN = 'bomber_run'
CRITICAL = 'critical_damage'
TANK = '101_infantry_regiment'


class Batch225Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.fighter = cls._first('fighter')
        cls.strong_bomber = None
        for cid in sorted(cls.facts.catalog.cards):
            row = cls.facts.get(cid)
            if row.get('type') == 'bomber' and int(row.get('attack') or 0) >= 5:
                cls.strong_bomber = cid
                break

    @classmethod
    def _first(cls, kind):
        for cid in sorted(cls.facts.catalog.cards):
            if cls.facts.get(cid).get('type') == kind:
                return cid
        return None

    def _setup(self, hand, opp_units=(), support_self=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': list(opp_units)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _amount(self, card_id, hand_extra=(), support_self=(), opp_units=(TANK,)):
        gs, actions = self._setup([card_id] + list(hand_extra), opp_units=opp_units,
                                  support_self=support_self)
        target = gs.players['opp'].units_on_board()[0]
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=target)
        self.assertTrue(result.get('ok'), result)
        return target.damage, gs

    def test_air_superiority_base_and_upgrade(self):
        base, _ = self._amount(AIR_SUP)
        self.assertEqual(base, 1, '无友方空军 ⇒ 1 点')
        upgraded, _ = self._amount(AIR_SUP, support_self=[self.fighter])
        self.assertEqual(upgraded, 3, '有友方空军 ⇒ 改为 3 点')

    def test_bomber_run_base_and_upgrade(self):
        base, _ = self._amount(BOMBER_RUN)
        self.assertEqual(base, 2, '无强力轰炸机 ⇒ 2 点')
        upgraded, _ = self._amount(BOMBER_RUN, support_self=[self.strong_bomber])
        self.assertEqual(upgraded, 5, '有攻击力≥5 的友方轰炸机 ⇒ 改为 5 点')

    def test_critical_damage_isolated_vs_adjacent(self):
        # 敌方只有一个单位（孤立）⇒ 2 点
        isolated, _ = self._amount(CRITICAL)
        self.assertEqual(isolated, 2, '没有相邻单位 ⇒ 改为 2 点')
        # 敌方两个单位相邻 ⇒ 1 点
        gs, actions = self._setup([CRITICAL], opp_units=[TANK, TANK])
        lane = gs.players['opp'].support
        target = lane[0]
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(target.damage, 1, '有相邻单位 ⇒ 1 点')


if __name__ == '__main__':
    unittest.main(verbosity=2)
