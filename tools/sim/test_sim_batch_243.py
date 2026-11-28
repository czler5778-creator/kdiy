"""轮 243 守卫：R50 反制激活窗口（使用后激活 → 下一个友方回合开始若仍在手牌则取消激活）。

所有者原文：「使用反制后视为激活，直到下一个友方回合开始时，若还在手上，取消激活」。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow

COUNTER = 'first_responders'


class Batch243Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 4, 'deck': ['102nd_rifles'] * 12,
                                               'hand': [COUNTER]},
                                      'opp': {'cp': 30, 'slots': 4, 'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        card = gs.players['self'].hand[0]
        card.counter_activated = True   # 模拟"使用后视为激活"
        card.counter_paid = 2
        return gs, actions, card

    def test_own_turn_start_deactivates_and_keeps_card(self):
        gs, actions, card = self._setup()
        flow = TurnFlow(gs, actions)
        flow.begin('self', draw=False)
        self.assertFalse(card.counter_activated, 'R50：自己的回合开始 ⇒ 取消激活')
        self.assertIn(card, gs.players['self'].hand, '仍在手牌（未离手，只是取消激活）')
        self.assertTrue(any(row[0] == 'counter_deactivated_turn_start' for row in gs.log),
                        '需有日志可审计')

    def test_opponent_turn_start_keeps_activation(self):
        gs, actions, card = self._setup()
        flow = TurnFlow(gs, actions)
        flow.begin('opp', draw=False)
        self.assertTrue(card.counter_activated,
                        '反例：对方回合开始不影响我方的激活窗口（等到"下一个友方回合"）')

    def test_card_removed_before_turn_start_no_crash(self):
        gs, actions, card = self._setup()
        gs.players['self'].hand.remove(card)   # 离手（被消耗/弃掉）
        flow = TurnFlow(gs, actions)
        flow.begin('self', draw=False)         # 不应抛异常
        # 假定（如实）：R50 只规定「若还在手上则取消激活」；离手后的置位由既有消费点负责，
        # 本规则不越权改写（这里只断言不崩、不影响盘面）。
        self.assertNotIn(card, gs.players['self'].hand)


if __name__ == '__main__':
    unittest.main(verbosity=2)
