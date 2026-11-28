# -*- coding: utf-8 -*-
"""`reveal_effects_round2`（「揭示：」族第二批）的正反用例（轮 301 worker F，task-18）。

覆盖：
  ① 三张真实卡文本与卡池一致、都带隐蔽属性（防卡池漂移）；
  ② `115th_separate_btn`：隐蔽中每个友方回合结束 +2+1，**逐回合累积**；已揭示/敌方回合/无本层卡 ⇒ 零改动；
  ③ `133rd_ironman`：本层前线回合账本 ×3 伤敌方总部；无账本 ⇒ 0 伤零改动；无本层卡 ⇒ None 零改动；
  ④ `38th_guard_rifles`：隐蔽回合数 ≥3 ⇒「T-34 1942」入支援阵线（真卡、5/5 苏联坦克）；
     回合不足/支援满 ⇒ 如实拒绝零改动；无本层卡 ⇒ None 零改动；
  ⑤ `fire_revealed` 走 `reveal_covert.reveal()` **真实揭示路径**（隐蔽消失、`revealed_turn` 落账、
     日志有 `('revealed',…)`），且对已揭示实例**不二次结算**；
  ⑥ 纪律：命中恰好写一行 `gs.log`；所有未命中/拒绝路径零改动。

跑：python -X utf8 tools/sim/test_sim_reveal_effects_round2.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts, SUPPORT  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
import reveal_covert as rc  # noqa: E402

import reveal_effects_round2 as R2  # noqa: E402

BLANK = '1_infantry_regiment'          # 无牌文步兵（对照用；不带隐蔽）
COVERT_115 = '115th_separate_btn'
COVERT_133 = '133rd_ironman'
COVERT_38 = '38th_guard_rifles'


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        return (self.facts.get(card_id)['effect'] or '').strip()

    def _state(self, spec):
        spec = dict(spec)
        for side in ('self', 'opp'):
            block = dict(spec.get(side) or {})
            block.setdefault('cp', 20)
            block.setdefault('slots', 12)
            spec[side] = block
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _snapshot(self, gs):
        return {
            'hq': {side: player.hq for side, player in gs.players.items()},
            'units': {side: [inst.inst for inst in player.units_on_board()]
                      for side, player in gs.players.items()},
            'hand': {side: [card.inst for card in player.hand]
                     for side, player in gs.players.items()},
            'deltas': {inst.inst: (inst.attack_delta, inst.defense_delta)
                       for player in gs.players.values()
                       for inst in player.units_on_board()},
            'log_len': len(gs.log),
        }

    def _assert_unchanged(self, before, gs, msg=''):
        after = self._snapshot(gs)
        self.assertEqual(before['hq'], after['hq'], msg or '总部不变')
        self.assertEqual(before['units'], after['units'], msg or '场上单位不变')
        self.assertEqual(before['hand'], after['hand'], msg or '手牌不变')
        self.assertEqual(before['deltas'], after['deltas'], msg or '攻防增量不变')
        return after

    def _rows(self, gs, prefix):
        return [row for row in gs.log if row and row[0] == prefix]


class CardFactsTests(_Base):
    def test_pool_texts_match_the_layer_constants(self):
        self.assertEqual(self.text(COVERT_115), R2.TEXT_115TH)
        self.assertEqual(self.text(COVERT_133), R2.TEXT_133RD)
        self.assertEqual(self.text(COVERT_38), R2.TEXT_38TH)
        for card_id in (COVERT_115, COVERT_133, COVERT_38):
            self.assertIn('covert', self.facts.get(card_id)['attributes'], card_id)

    def test_named_reinforcement_resolves_to_the_first_pool_card(self):
        gs, _ = self._state({'self': {}, 'opp': {}})
        card_id = R2.resolve_named_unit(gs, R2.REINFORCE_NAME)
        self.assertEqual(card_id, 't34_1942', '卡池顺序第一个（同名 t34_1942_b 在后）')
        row = self.facts.get(card_id)
        self.assertEqual((row['type'], row['attack'], row['defense']), ('tank', 5, 5))


class TurnEnd115Tests(_Base):
    def test_115th_gains_two_one_on_every_friendly_turn_end_while_covert(self):
        gs, actions = self._state({'self': {'support': [COVERT_115]}, 'opp': {}})
        unit = gs.players['self'].support[0]
        self.assertTrue(rc.is_covert(gs, unit), '卡面带隐蔽属性 ⇒ 部署即隐蔽')
        first = R2.on_friendly_turn_end(actions, 'self')
        self.assertEqual(len(first), 1, first)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (2, 1), '第 1 次回合结束 +2+1')
        second = R2.on_friendly_turn_end(actions, 'self')
        self.assertEqual(len(second), 1, second)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (4, 2),
                         '逐回合累积（第 2 次再 +2+1）')
        self.assertEqual(len(self._rows(gs, 'reveal_round2_115th')), 2, '每次命中一行日志')

    def test_115th_stops_once_revealed(self):
        gs, actions = self._state({'self': {'support': [COVERT_115]}, 'opp': {}})
        unit = gs.players['self'].support[0]
        R2.on_friendly_turn_end(actions, 'self')
        self.assertTrue(rc.reveal(actions, unit, reason='test'))      # 走既有真实揭示
        self.assertFalse(rc.is_covert(gs, unit))
        before = self._snapshot(gs)
        result = R2.on_friendly_turn_end(actions, 'self')
        self.assertIsNone(result, '揭示后不再结算，返回 None')
        self._assert_unchanged(before, gs, '已揭示 ⇒ 零改动')
        self.assertEqual(len(self._rows(gs, 'reveal_round2_115th_skipped')), 1)

    def test_115th_is_zero_change_when_no_layer_card_is_on_board(self):
        gs, actions = self._state({'self': {'support': [BLANK]}, 'opp': {'support': [BLANK]}})
        before = self._snapshot(gs)
        self.assertIsNone(R2.on_friendly_turn_end(actions, 'self'))
        self._assert_unchanged(before, gs)
        self.assertEqual(before['log_len'], len(gs.log), '无本层卡 ⇒ 不写任何日志')

    def test_115th_does_not_fire_on_the_owners_enemy_turn_end(self):
        gs, actions = self._state({'self': {'support': [COVERT_115]}, 'opp': {}})
        unit = gs.players['self'].support[0]
        before = self._snapshot(gs)
        self.assertIsNone(R2.on_friendly_turn_end(actions, 'opp'))
        self._assert_unchanged(before, gs)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (0, 0))


class IronmanTests(_Base):
    def _board(self):
        return self._state({'self': {'frontline': [None, COVERT_133]}, 'opp': {}})

    def test_ironman_damages_enemy_hq_three_per_frontline_turn(self):
        gs, actions = self._board()
        unit = gs.players['self'].frontline[1]
        self.assertEqual(R2.record_turn_end(actions, 'self')['recorded'], {unit.inst: 1})
        self.assertEqual(R2.record_turn_end(actions, 'self')['recorded'], {unit.inst: 2})
        self.assertEqual(R2.frontline_turns(gs, unit), 2)
        hq_before = gs.players['opp'].hq
        receipts = R2.fire_revealed(actions, unit)
        self.assertEqual(len(receipts), 1, receipts)
        receipt = receipts[0]
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['frontline_turns'], 2)
        self.assertEqual(receipt['damage'], 6, '2 回合 × 3 点')
        self.assertEqual(gs.players['opp'].hq, hq_before - 6, '敌方总部 20→14')
        self.assertFalse(rc.is_covert(gs, unit), '走 reveal_covert.reveal 真实路径')
        self.assertEqual(unit.revealed_turn, gs.turn)
        self.assertEqual(len(self._rows(gs, 'reveal_round2_ironman')), 1)
        self.assertEqual(len(self._rows(gs, 'revealed')), 1, '复用既有揭示派发口')

    def test_ironman_deals_nothing_without_frontline_turns(self):
        gs, actions = self._board()
        unit = gs.players['self'].frontline[1]
        hq_before = gs.players['opp'].hq
        receipts = R2.fire_revealed(actions, unit)
        self.assertEqual(len(receipts), 1, receipts)
        self.assertFalse(receipts[0]['ok'], receipts[0])
        self.assertEqual(receipts[0]['skipped'], 'no_frontline_turns')
        self.assertEqual(receipts[0]['damage'], 0)
        self.assertEqual(gs.players['opp'].hq, hq_before, '无账本 ⇒ 敌方总部不变')
        self.assertTrue(rc.is_covert(gs, unit) is False, '揭示本身仍然发生（由 reveal_covert 决定）')

    def test_ironman_is_zero_change_for_an_unrelated_revealed_unit(self):
        gs, actions = self._state({'self': {'support': [BLANK]}, 'opp': {}})
        other = gs.players['self'].support[0]
        before = self._snapshot(gs)
        self.assertIsNone(R2.on_revealed(actions, 'self', other))
        self._assert_unchanged(before, gs)
        self.assertEqual(before['log_len'], len(gs.log), '不是本层卡 ⇒ 不写日志')

    def test_frontline_ledger_only_counts_units_in_the_frontline(self):
        gs, actions = self._state({'self': {'support': [COVERT_115],
                                            'frontline': [None, COVERT_133]}, 'opp': {}})
        front = gs.players['self'].frontline[1]
        support = gs.players['self'].support[0]
        event = R2.record_turn_end(actions, 'self')
        self.assertEqual(event['recorded'], {front.inst: 1}, '只记前线单位')
        self.assertEqual(R2.frontline_turns(gs, support), 0)
        # 没有单位在前线 ⇒ None 且不写日志
        gs2, actions2 = self._state({'self': {'support': [COVERT_115]}, 'opp': {}})
        before = self._snapshot(gs2)
        self.assertIsNone(R2.record_turn_end(actions2, 'self'))
        self._assert_unchanged(before, gs2)
        self.assertEqual(before['log_len'], len(gs2.log))


class GuardRiflesTests(_Base):
    def _board(self, deployed_turn, support=None):
        gs, actions = self._state({'self': {'support': support or [COVERT_38]}, 'opp': {}})
        gs.turn = 5
        unit = gs.players['self'].support[0]
        unit.deployed_turn = deployed_turn
        return gs, actions, unit

    def test_38th_adds_a_t34_when_covert_for_three_turns(self):
        gs, actions, unit = self._board(deployed_turn=1)      # (5-1)//2+1 = 3
        self.assertEqual(rc.covert_turns(gs, unit), 3)
        self.assertEqual(gs.players['self'].free_slots(SUPPORT), 3)
        receipts = R2.fire_revealed(actions, unit)
        self.assertEqual(len(receipts), 1, receipts)
        receipt = receipts[0]
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['card_id'], 't34_1942')
        added = gs.find(receipt['added'])
        self.assertIsNotNone(added, receipt['added'])
        self.assertEqual(added.card_id, 't34_1942')
        self.assertEqual(added.zone, SUPPORT)
        self.assertEqual(added.owner, 'self')
        self.assertEqual(added.deployed_turn, gs.turn)
        self.assertEqual(len(gs.players['self'].units_on_board()), 2, '多出 1 个单位')
        self.assertEqual(len(self._rows(gs, 'reveal_round2_guard')), 1)
        self.assertFalse(rc.is_covert(gs, unit))

    def test_38th_declines_below_three_covert_turns(self):
        gs, actions, unit = self._board(deployed_turn=5)      # 1 回合
        self.assertEqual(rc.covert_turns(gs, unit), 1)
        before = self._snapshot(gs)
        receipts = R2.fire_revealed(actions, unit)
        self.assertEqual(receipts[0]['skipped'], 'covert_turns_lt_3')
        self.assertFalse(receipts[0]['ok'])
        self._assert_unchanged(before, gs)                   # 揭示只改隐蔽标记/日志，不改盘面数值
        self.assertEqual(len(gs.players['self'].units_on_board()), 1)
        self.assertEqual(len(self._rows(gs, 'reveal_round2_guard_skipped')), 1)

    def test_38th_declines_when_the_support_line_is_full(self):
        gs, actions, unit = self._board(deployed_turn=1,
                                        support=[COVERT_38, BLANK, BLANK, BLANK])
        self.assertEqual(gs.players['self'].free_slots(SUPPORT), 0)
        receipts = R2.fire_revealed(actions, unit)
        self.assertEqual(receipts[0]['skipped'], 'support_full')
        self.assertFalse(receipts[0]['ok'])
        self.assertEqual(len(gs.players['self'].units_on_board()), 4, '零改动')
        self.assertEqual(len(self._rows(gs, 'reveal_round2_guard_skipped')), 1)

    def test_38th_is_zero_change_for_an_unrelated_unit(self):
        gs, actions = self._state({'self': {'support': [BLANK]}, 'opp': {}})
        other = gs.players['self'].support[0]
        before = self._snapshot(gs)
        self.assertIsNone(R2.on_revealed(actions, 'self', other))
        self._assert_unchanged(before, gs)
        self.assertEqual(before['log_len'], len(gs.log))

    def test_on_revealed_skips_an_off_board_instance(self):
        gs, actions = self._state({'self': {'frontline': [None, COVERT_133]}, 'opp': {}})
        unit = gs.players['self'].frontline[1]
        R2.record_turn_end(actions, 'self')
        gs.players['self'].frontline[1] = None                 # 夹具：把实例移出盘面（仍保留对象）
        unit.zone = 'discard'
        hq_before = gs.players['opp'].hq
        self.assertIsNone(R2.on_revealed(actions, 'self', unit), '不在场 ⇒ 不结算')
        self.assertEqual(gs.players['opp'].hq, hq_before, '零改动')
        self.assertEqual(len(self._rows(gs, 'reveal_round2_off_board_skipped')), 1)

    def test_on_revealed_can_self_scan_the_side_without_an_instance(self):
        gs, actions = self._state({'self': {'support': [COVERT_38]}, 'opp': {}})
        gs.turn = 5
        unit = gs.players['self'].support[0]
        unit.deployed_turn = 1
        receipts = R2.on_revealed(actions, 'self', None)     # 后端自查"本方场上有对应卡"
        self.assertEqual(len(receipts), 1, receipts)
        self.assertTrue(receipts[0]['ok'], receipts[0])
        self.assertEqual(len(gs.players['self'].units_on_board()), 2)


class RevealPathTests(_Base):
    def test_fire_revealed_reuses_the_existing_reveal_path_only_once(self):
        gs, actions = self._state({'self': {'frontline': [None, COVERT_133]}, 'opp': {}})
        unit = gs.players['self'].frontline[1]
        R2.record_turn_end(actions, 'self')
        hq_after_first = None
        first = R2.fire_revealed(actions, unit)
        self.assertTrue(first[0]['ok'], first)
        hq_after_first = gs.players['opp'].hq
        self.assertEqual(hq_after_first, 17, '20 - 3')
        before = self._snapshot(gs)
        self.assertIsNone(R2.fire_revealed(actions, unit), '已揭示 ⇒ 不二次结算')
        self._assert_unchanged(before, gs)
        self.assertEqual(gs.players['opp'].hq, hq_after_first)

    def test_turn_end_entry_point_records_and_settles(self):
        gs, actions = self._state({'self': {'support': [COVERT_115],
                                            'frontline': [None, COVERT_133]}, 'opp': {}})
        unit_115 = gs.players['self'].support[0]
        front = gs.players['self'].frontline[1]
        result = R2.on_turn_end(actions, 'self')
        self.assertIsNotNone(result, result)
        self.assertEqual(result['recorded']['recorded'], {front.inst: 1})
        self.assertEqual(len(result['gains']), 1)
        self.assertEqual((unit_115.attack_delta, unit_115.defense_delta), (2, 1))
        self.assertEqual(R2.frontline_turns(gs, front), 1)
        # 无本层卡的一方 ⇒ None
        gs2, actions2 = self._state({'self': {}, 'opp': {}})
        before = self._snapshot(gs2)
        self.assertIsNone(R2.on_turn_end(actions2, 'self'))
        self._assert_unchanged(before, gs2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
