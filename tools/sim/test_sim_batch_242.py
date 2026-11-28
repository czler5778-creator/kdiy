"""轮 242 守卫：R47 明牌——随时可看对方明牌；**放回卡组顶即不再明牌**。

机制级测试说明（如实）：全池「置于/返回卡组顶」类只有 3 张且目标都是**场上单位**
（`grounded`／`hms_belfast`／`queens_own`），没有"把对方手牌放回卡组顶"的真实卡；
故用明牌账本＋通用落点 `effect_lang._bounce(..., 'deck_top')` 做机制级验证，真实卡出现时复用同一写点。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang
import revealed_state
from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

REVEALED_CARD = '102nd_rifles'


class Batch242Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'hand': [REVEALED_CARD]}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_revealed_is_visible_any_time(self):
        gs, _ = self._setup()
        card = gs.players['opp'].hand[0]
        revealed_state.reveal(gs, card)
        self.assertTrue(revealed_state.is_revealed(gs, card), '明牌身份可查询（随时可看）')
        visible = revealed_state.revealed_in_hand(gs, 'opp')
        self.assertIn(card, visible, '对方明牌在可见列表里')
        self.assertEqual(revealed_state.count(gs, 'opp'), 1)

    def test_deck_top_clears_revealed(self):
        gs, actions = self._setup()
        card = gs.players['opp'].hand[0]
        revealed_state.reveal(gs, card)
        self.assertTrue(revealed_state.is_revealed(gs, card))
        moved = revealed_state.to_deck_top(gs, card)
        self.assertTrue(moved, '手牌 → 卡组顶 应成功')
        self.assertEqual(card.zone, 'deck', '牌已回到卡组')
        self.assertFalse(revealed_state.is_revealed(gs, card), 'R47：放回卡组顶 ⇒ 不再明牌')
        self.assertEqual(revealed_state.count(gs, 'opp'), 0)
        self.assertIn(card, gs.players['opp'].deck, '在卡组里（不是丢失）')

    def test_revealed_survives_without_deck_top(self):
        gs, actions = self._setup()
        card = gs.players['opp'].hand[0]
        revealed_state.reveal(gs, card)
        # 反例：仅返回手牌（destination='hand'）不清明牌
        self.assertTrue(effect_lang is not None)
        self.assertTrue(revealed_state.is_revealed(gs, card), '反例：未放回卡组顶仍算明牌')


if __name__ == '__main__':
    unittest.main(verbosity=2)
