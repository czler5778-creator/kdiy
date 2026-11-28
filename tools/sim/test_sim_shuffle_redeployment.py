"""`redeployment`（「将所有手牌洗入卡组，抽取洗入数量加 1 的卡牌。」）的回归用例（goal 第 36 批）。

**修的是缺陷**：模板此前把**正在结算的这张指令**也一起洗进卡组，随后 `play_order` 结算完成时
执行 `player.hand.remove(inst)` ⇒ `ValueError`（族批实测）。修法：`play_order` 以 `resolving=inst`
把正在结算的实例传给模板，模板排除它 ⇒ 洗入"其余手牌"，本牌按正常流程进弃牌堆。

证明：①真实 `play_order` **不抛异常**且 `ok=True`；②其余手牌真的进了卡组、本牌进**弃牌堆**；
③抽牌数＝**洗入数量 + 1**；④手牌只剩本牌时也能结算（洗入 0 ⇒ 抽 1）；⑤同种子两次回放一致。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from deck import Deck
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state


class RedeploymentShuffleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': list(hand),
                                               'deck': ['production_order'] * 8},
                                      'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        return gs, actions

    def test_play_order_does_not_raise_and_settles(self):
        gs, actions = self._setup(['redeployment', '102nd_rifles', 'irish_guards'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'redeployment')
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual([i.card_id for i in gs.players['self'].discard], ['redeployment'],
                         '正在结算的牌应进弃牌堆（不是被自己洗走）')
        self.assertNotIn('redeployment', [i.card_id for i in gs.players['self'].hand])

    def test_shuffled_cards_go_to_deck_and_draw_is_shuffled_plus_one(self):
        gs, actions = self._setup(['redeployment', '102nd_rifles', 'irish_guards'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'redeployment')
        deck_before = len(gs.players['self'].deck)
        actions.play_order('self', order)
        # 洗入 2 张 ⇒ 抽 3 张；卡组净变化 = +2 − 3
        self.assertEqual(len(gs.players['self'].deck), deck_before + 2 - 3,
                         '洗入 2 张、抽 3 张（洗入数量 + 1）')
        self.assertEqual(len(gs.players['self'].hand), 3, '手牌应为抽到的 3 张')

    def test_alone_in_hand_still_settles(self):
        gs, actions = self._setup(['redeployment'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'redeployment')
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), 1, '洗入 0 ⇒ 抽 1（洗入数量 + 1）')

    def test_same_seed_replay_is_identical(self):
        snapshots = []
        for _ in range(2):
            gs, actions = self._setup(['redeployment', '102nd_rifles', 'irish_guards'])
            order = next(i for i in gs.players['self'].hand if i.card_id == 'redeployment')
            actions.play_order('self', order)
            snapshots.append((tuple(sorted(i.card_id for i in gs.players['self'].hand)),
                              tuple(sorted(i.card_id for i in gs.players['self'].deck))))
        self.assertEqual(snapshots[0], snapshots[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
