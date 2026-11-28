# -*- coding: utf-8 -*-
"""`draw_trigger_family` 的自测（共享任务 task-21）。

覆盖：4 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中／条件不满足 ⇒ 零改动"；再钉住纪律：
  · 观察者（m3a3_honey）自行判在场（真实格位），不在场 ⇒ None 且零改动、不写 log；
  · 抽牌走 `actions.deck.draw`；「获得 N 个指挥点」写 `player.command_points`（**不是槽**）；
  · `synthetic_oil` 的「下个回合开始」严格晚于登记回合、结算一次、幂等。

运行：`python -X utf8 tools/sim/test_sim_draw_trigger_family.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import draw_trigger_family as layer  # noqa: E402
from draw_trigger_family import (lost_slots, on_friendly_draw,  # noqa: E402
                                on_friendly_turn_begin, record_slot_loss,
                                run_one_roof, run_stiff_upper_lip,
                                run_synthetic_oil)

FACTS = CardFacts()
GUARD_UNIT = '101st_bezhitsa'          # 卡面自带 guard
NON_GUARD_UNIT = '1005th_rifles'


class Harness:
    def __init__(self, seed=7):
        self.seed = seed

    def setup(self, spec):
        gs = build_state(FACTS, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=self.seed)
        return gs, actions

    def put(self, gs, side, card_id, zone):
        inst = gs.new_instance(card_id, side, zone)
        if zone in (SUPPORT,):
            gs.players[side].place(inst, zone)
        else:
            gs.players[side].hand.append(inst)
        return inst

    def log_lines(self, gs, kind=layer.LOG_KIND):
        return [row for row in gs.log if row and row[0] == kind]

    def snapshot(self, gs):
        out = {}
        for side, player in gs.players.items():
            out[side] = {
                'hq': player.hq, 'cp': player.command_points, 'slots': player.slots,
                'hand': [card.card_id for card in player.hand],
                'deck': len(player.deck),
                'support': [unit.card_id if unit is not None else None
                            for unit in player.support],
            }
        out['log'] = len(gs.log)
        out['ledger'] = dict(getattr(gs, layer.LOST_SLOTS_ATTR, {}) or {})
        out['pending'] = list(getattr(gs, layer.PENDING_ATTR, []) or [])
        return out


class HoneyDrawObserverTests(unittest.TestCase):
    """m3a3_honey：友方抽 1 张牌时，友方总部 +1 防御力。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_hq_plus_one(self):
        gs, actions = self.h.setup({'self': {'support': ['m3a3_honey'], 'hq': 20}, 'opp': {}})
        receipt = on_friendly_draw(actions, 'self')
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(gs.players['self'].hq, 21, '友方总部 +1 防御力')
        self.assertEqual(receipt['hq_delta'], 1)
        self.assertEqual(len(self.h.log_lines(gs)), 1, '命中只写一行 log')

    def test_negative_no_observer_zero_change(self):
        gs, actions = self.h.setup({'self': {'support': [NON_GUARD_UNIT], 'hq': 20}, 'opp': {}})
        before = self.h.snapshot(gs)
        self.assertIsNone(on_friendly_draw(actions, 'self'),
                          '观察者不在场 ⇒ None（自行门控）')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(self.h.log_lines(gs), [], '未命中不写 log')

    def test_negative_observer_not_real_on_board(self):
        gs, actions = self.h.setup({'self': {'support': ['m3a3_honey'], 'hq': 20}, 'opp': {}})
        watcher = gs.players['self'].support[0]
        gs.players['self'].remove_from_board(watcher)   # 只清格位，inst.zone 仍是 support
        before = self.h.snapshot(gs)
        self.assertIsNone(on_friendly_draw(actions, 'self'), '格位已空 ⇒ 不触发')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_negative_enemy_side_has_no_observer(self):
        gs, actions = self.h.setup({'self': {'support': ['m3a3_honey'], 'hq': 20}, 'opp': {}})
        before = self.h.snapshot(gs)
        self.assertIsNone(on_friendly_draw(actions, 'opp'), '敌方抽牌不看我方观察者')
        self.assertEqual(self.h.snapshot(gs), before)


class OneRoofTests(unittest.TestCase):
    """one_roof：抽 2；本局失去槽 ≥2 再 +4 指挥点。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_draw_two_and_cp(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['102_grenadier'] * 5}, 'opp': {}})
        record_slot_loss(actions, 'self', 2)
        value, source = lost_slots(gs, 'self')
        self.assertEqual(value, 2)
        self.assertEqual(source, 'local', '仓库没有既有账本 ⇒ 用本层账本')
        hand_before, cp_before = len(gs.players['self'].hand), gs.players['self'].command_points
        receipt = run_one_roof(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 2, '抽 2 张')
        self.assertEqual(receipt['drew'], 2)
        self.assertEqual(receipt['cp_gained'], 4)
        self.assertEqual(gs.players['self'].command_points, cp_before + 4, '获得 4 个指挥点')
        self.assertEqual(gs.players['self'].slots, 0, '指挥点不是槽：slots 不变')
        self.assertEqual(len(self.h.log_lines(gs)), 2)   # record + one_roof

    def test_negative_below_threshold(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['102_grenadier'] * 5}, 'opp': {}})
        record_slot_loss(actions, 'self', 1)
        cp_before = gs.players['self'].command_points
        receipt = run_one_roof(actions, 'self')
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['drew'], 2, '抽 2 张与条件无关')
        self.assertEqual(receipt['cp_gained'], 0, '槽数 1 <2 ⇒ 不给指挥点')
        self.assertEqual(gs.players['self'].command_points, cp_before)

    def test_negative_no_ledger_at_all(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['102_grenadier'] * 5}, 'opp': {}})
        value, source = lost_slots(gs, 'self')
        self.assertEqual((value, source), (0, 'none'))
        receipt = run_one_roof(actions, 'self')
        self.assertEqual(receipt['lost_slots'], 0)
        self.assertEqual(receipt['cp_gained'], 0)

    def test_external_ledger_takes_priority(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['102_grenadier'] * 5}, 'opp': {}})
        gs.slots_lost = {'self': 2}
        value, source = lost_slots(gs, 'self')
        self.assertEqual((value, source), (2, 'external'), '既有字段优先')
        receipt = run_one_roof(actions, 'self')
        self.assertEqual(receipt['cp_gained'], 4)


class StiffUpperLipTests(unittest.TestCase):
    """stiff_upper_lip：抽 1；有友方守护单位再抽 1。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_with_guard_draws_two(self):
        gs, actions = self.h.setup({'self': {'deck': ['102_grenadier'] * 5,
                                            'support': [GUARD_UNIT]}, 'opp': {}})
        hand_before = len(gs.players['self'].hand)
        receipt = run_stiff_upper_lip(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['drew'], 2, '有守护单位 ⇒ 抽 1 + 额外 1')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 2)
        self.assertEqual(len(receipt['guards']), 1)
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_without_guard_draws_one(self):
        gs, actions = self.h.setup({'self': {'deck': ['102_grenadier'] * 5,
                                            'support': [NON_GUARD_UNIT]}, 'opp': {}})
        hand_before = len(gs.players['self'].hand)
        receipt = run_stiff_upper_lip(actions, 'self')
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['drew'], 1, '没有守护 ⇒ 只抽 1')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)
        self.assertEqual(receipt['guards'], [])

    def test_guard_on_enemy_side_does_not_count(self):
        gs, actions = self.h.setup({'self': {'deck': ['102_grenadier'] * 5},
                                    'opp': {'support': [GUARD_UNIT]}})
        receipt = run_stiff_upper_lip(actions, 'self')
        self.assertEqual(receipt['drew'], 1, '只数友方守护单位')


class SyntheticOilTests(unittest.TestCase):
    """synthetic_oil：登记待办；下个回合开始 +10 CP 并抽 1（幂等）。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_settles_next_turn_once(self):
        gs, actions = self.h.setup({'self': {'cp': 2, 'deck': ['102_grenadier'] * 5}, 'opp': {}})
        gs.turn = 3
        registration = run_synthetic_oil(actions, 'self')
        self.assertTrue(registration['ok'], registration)
        self.assertEqual(registration['armed_turn'], 3)
        self.assertEqual(len(getattr(gs, layer.PENDING_ATTR)), 1, '登记待办')
        # 同一回合的回合开始：不提前结算
        self.assertIsNone(on_friendly_turn_begin(actions, 'self'), '严格更晚的回合才结算')
        self.assertEqual(gs.players['self'].command_points, 2)
        # 下一个回合开始：+10 CP + 抽 1
        gs.turn = 5
        hand_before = len(gs.players['self'].hand)
        cp_before = gs.players['self'].command_points
        receipt = on_friendly_turn_begin(actions, 'self')
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['settled'], 1)
        self.assertEqual(receipt['cp_gained'], 10, '获得 10 个指挥点')
        self.assertEqual(gs.players['self'].command_points, cp_before + 10)
        self.assertEqual(gs.players['self'].slots, 0, 'CP 不是槽：slots 不变')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '并抽 1 张')
        self.assertEqual(receipt['drew'], 1)
        self.assertEqual(len(getattr(gs, layer.PENDING_ATTR)), 0, '结算后移除')
        # 幂等：再调一次不重复给
        before_again = self.h.snapshot(gs)
        self.assertIsNone(on_friendly_turn_begin(actions, 'self'))
        self.assertEqual(self.h.snapshot(gs), before_again, '重复调用零改动')

    def test_negative_no_pending_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 2, 'deck': ['102_grenadier'] * 5}, 'opp': {}})
        gs.turn = 5
        before = self.h.snapshot(gs)
        self.assertIsNone(on_friendly_turn_begin(actions, 'self'), '没有待办 ⇒ None')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_other_side_pending_not_settled(self):
        gs, actions = self.h.setup({'self': {'cp': 2, 'deck': ['102_grenadier'] * 5},
                                    'opp': {'cp': 2, 'deck': ['102_grenadier'] * 5}})
        gs.turn = 3
        run_synthetic_oil(actions, 'self')
        gs.turn = 5
        before = self.h.snapshot(gs)
        self.assertIsNone(on_friendly_turn_begin(actions, 'opp'), '只结算本方的待办')
        self.assertEqual(self.h.snapshot(gs), before, '零改动')
        self.assertEqual(len(getattr(gs, layer.PENDING_ATTR)), 1)

    def test_two_copies_settle_both(self):
        gs, actions = self.h.setup({'self': {'cp': 0, 'deck': ['102_grenadier'] * 5}, 'opp': {}})
        gs.turn = 3
        run_synthetic_oil(actions, 'self')
        run_synthetic_oil(actions, 'self')
        gs.turn = 5
        receipt = on_friendly_turn_begin(actions, 'self')
        self.assertEqual(receipt['settled'], 2)
        self.assertEqual(receipt['cp_gained'], 20, '两份各 +10')
        self.assertEqual(receipt['drew'], 2)


class DisciplineTests(unittest.TestCase):
    """跨界纪律：抽牌走 deck.draw（有回执）、非法 side 零改动、账本只被显式累加。"""

    def setUp(self):
        self.h = Harness()

    def test_draw_goes_through_deck_draw(self):
        gs, actions = self.h.setup({'self': {'cp': 2, 'deck': ['102_grenadier'] * 5}, 'opp': {}})
        receipt = run_one_roof(actions, 'self')
        self.assertTrue(getattr(actions.deck, 'used', False), '走了 actions.deck.draw')
        self.assertEqual(len(receipt['drawn']), 2)

    def test_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 2, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        before = self.h.snapshot(gs)
        for entry in (run_one_roof, run_stiff_upper_lip, run_synthetic_oil):
            with self.subTest(entry=entry.__name__):
                receipt = entry(actions, 'nobody')
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_side_or_state')
        self.assertIsNone(on_friendly_draw(actions, 'nobody'))
        self.assertIsNone(on_friendly_turn_begin(actions, 'nobody'))
        self.assertEqual(self.h.snapshot(gs), before, '非法 side 零改动')

    def test_record_slot_loss_invalid_count(self):
        gs, actions = self.h.setup({'self': {'cp': 2}, 'opp': {}})
        before = self.h.snapshot(gs)
        for bad in (0, -1, 'x'):
            with self.subTest(count=bad):
                receipt = record_slot_loss(actions, 'self', bad)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_count')
                self.assertEqual(self.h.snapshot(gs), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
