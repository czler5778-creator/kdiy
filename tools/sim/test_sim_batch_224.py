"""轮 224 守卫：抉择族运行时（choice=0／1 两支都真的执行）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

COLONIES = 'call_to_the_colonies'      # 抉择：使友方总部获得 +8 防御力 或 抽 2 张牌
AIR_POWER = 'air_power'                # 抉择：消灭 1 个坦克 或 对 1 个敌方目标造成 2 点伤害
TANK = '101_infantry_regiment'


class Batch224Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, opp_units=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': list(opp_units)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_colonies_branch_zero_gives_hq_defense(self):
        gs, actions = self._setup([COLONIES])
        card = gs.players['self'].hand[0]
        before_def = gs.players['self'].hq
        result = actions.play_order('self', card, choice=0)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['self'].hq, before_def + 8, 'branch 0：+8 总部防御')

    def test_colonies_branch_one_draws_two(self):
        gs, actions = self._setup([COLONIES])
        card = gs.players['self'].hand[0]
        before_hand = len(gs.players['self'].hand)
        result = actions.play_order('self', card, choice=1)
        self.assertTrue(result.get('ok'), result)
        # 打出后离开手牌（-1）＋抽 2 ⇒ 净 +1
        self.assertEqual(len(gs.players['self'].hand), before_hand + 1, 'branch 1：抽 2 张')

    def test_air_power_branches(self):
        # branch 0：消灭 1 个坦克（需要敌方坦克目标）
        tank = None
        for cid in sorted(self.facts.catalog.cards):
            if self.facts.get(cid).get('type') == 'tank':
                tank = cid
                break
        self.assertTrue(tank)
        gs, actions = self._setup([AIR_POWER], opp_units=[tank])
        target = gs.players['opp'].units_on_board()[0]
        card = gs.players['self'].hand[0]
        destroyed = actions.play_order('self', card, target=target, choice=0)
        self.assertTrue(destroyed.get('ok'), destroyed)
        self.assertEqual(target.zone, 'discard', 'branch 0：消灭 1 个坦克')

        # branch 1：对 1 个敌方目标造成 2 点伤害
        gs2, actions2 = self._setup([AIR_POWER], opp_units=[tank])
        victim = gs2.players['opp'].units_on_board()[0]
        card2 = gs2.players['self'].hand[0]
        dmg = actions2.play_order('self', card2, target=victim, choice=1)
        self.assertTrue(dmg.get('ok'), dmg)
        self.assertGreaterEqual(victim.damage, 2, 'branch 1：目标受到 2 点伤害')


if __name__ == '__main__':
    unittest.main(verbosity=2)
