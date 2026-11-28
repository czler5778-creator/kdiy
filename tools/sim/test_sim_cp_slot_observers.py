"""「友方额外获得 1 个指挥点槽时」观察者的正反用例（ITEM-0091，goal 第 4 批）。

证明：①真实加槽路径（指令 `the_war_machine`）派发 `cp_slot_gained`；
②`sb2c_helldiver` 在场时触发复制入手（`copy_self_to_hand`）；
③`1st_texas_infantry` 在场时触发面板翻倍（`panel_double`）；
④没有加槽就不触发（负例）；⑤**对手**加槽不触发（牌文是"友方"）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

SLOT_ORDER = 'the_war_machine'          # 「额外获得 1 个指挥点槽。」（既有 resource_slot_orders 消费点）
SB2C = 'sb2c_helldiver'
TEXAS = '1st_texas_infantry'


class CpSlotObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play_slot_order(self, gs, actions, side='self'):
        player = gs.players[side]
        inst = next(card for card in player.hand if card.card_id == SLOT_ORDER)
        result = actions.play_order(side, inst)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events()
        return result

    def test_sb2c_copies_itself_when_a_friendly_slot_is_gained(self):
        gs, actions = self._setup({'self': {'cp': 20, 'support': [SB2C], 'hand': [SLOT_ORDER]},
                                   'opp': {'cp': 20}})
        if SLOT_ORDER not in gs.players['self'].hand and not any(
                c.card_id == SLOT_ORDER for c in gs.players['self'].hand):
            self.skipTest('卡池/夹具里没有 %s' % SLOT_ORDER)
        hand_before = len(gs.players['self'].hand)
        self._play_slot_order(gs, actions)
        copies = [card for card in gs.players['self'].hand if card.card_id == SB2C]
        self.assertTrue(copies, '加槽时应触发 sb2c 的复制入手')
        self.assertEqual(len(gs.players['self'].hand), hand_before, '打出一张、复制一张')
        records = getattr(gs, 'cp_slot_triggers', None) or []
        self.assertTrue(any(row.get('template') == 'copy_self_to_hand' for row in records), records)

    def test_texas_doubles_its_panel_when_a_friendly_slot_is_gained(self):
        gs, actions = self._setup({'self': {'cp': 20, 'support': [TEXAS], 'hand': [SLOT_ORDER]},
                                   'opp': {'cp': 20}})
        unit = gs.players['self'].units_on_board()[0]
        self._play_slot_order(gs, actions)
        records = getattr(gs, 'cp_slot_triggers', None) or []
        self.assertTrue(any(row.get('template') == 'panel_double' for row in records), records)
        self.assertTrue(getattr(gs, 'panel_doubles', None) or unit.attack_delta or unit.defense_delta,
                        '面板翻倍必须留下可核对的痕迹')

    def test_no_slot_gain_no_trigger(self):
        gs, actions = self._setup({'self': {'cp': 20, 'support': [SB2C]}, 'opp': {'cp': 20}})
        before = len(gs.players['self'].hand)
        actions.drain_events()
        self.assertEqual(len(gs.players['self'].hand), before)
        self.assertFalse(getattr(gs, 'cp_slot_triggers', None))

    def test_opponent_slot_gain_does_not_trigger_friendly_observer(self):
        gs, actions = self._setup({'self': {'cp': 20, 'support': [SB2C]},
                                   'opp': {'cp': 20, 'hand': [SLOT_ORDER]}})
        before = len(gs.players['self'].hand)
        self._play_slot_order(gs, actions, side='opp')
        self.assertEqual(len(gs.players['self'].hand), before, '「友方」加槽才触发')
        records = getattr(gs, 'cp_slot_triggers', None) or []
        self.assertFalse([row for row in records if row.get('source', '').startswith(SB2C)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
