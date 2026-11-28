"""移除区／延迟返回原语回归（所有者裁定 R27／R28，视为官方）。

正例：来源失去 ⇒ 立即返回；返回位置＝支援阵线**最右侧**；返回＝**新建同名实例**（不带旧伤害）、
      记 `deployed_turn`（未行动，只有闪击可动）。
反例：无返回描述的移除**永不返回**；支援阵线满员**不加入**；不是这条来源的失去**不触发**返回。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import removal_rules as RR  # noqa: E402
from actions import Actions, SUPPORT  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

SOURCE = '5th_rangers'     # 任意单位都可当"来源"，用真实卡避免构造


class RemovalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self, own=('5th_rangers', '102_grenadier'), opp=('102_grenadier',)):
        gs = build_state(self.facts, {'self': {'slots': 5, 'cp': 30, 'support': list(own)},
                                      'opp': {'slots': 5, 'cp': 30, 'support': list(opp)}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def source_unit(self, gs):
        return next(u for u in gs.players['self'].units_on_board()
                    if u.card_id == SOURCE)

    def victim(self, gs):
        return next(u for u in gs.players['opp'].units_on_board()
                    if u.card_id == '102_grenadier')

    # ── 永不返回 ────────────────────────────────────────────────
    def test_remove_without_return_description_never_returns(self):
        gs, actions = self.state()
        victim = self.victim(gs)
        result = RR.remove_unit(actions, victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['return_rule'], RR.RETURN_NEVER)
        self.assertNotIn(victim, gs.players['opp'].units_on_board())
        self.assertTrue(RR.is_removed(victim))
        # 来源失去、回合结束都不该把它带回来
        RR.on_source_lost(actions, self.source_unit(gs))
        RR.on_turn_end(actions, 'opp')
        self.assertEqual(len(RR.removals(gs)), 1)
        self.assertNotIn(victim.card_id, [u.card_id for u in gs.players['opp'].units_on_board()])

    # ── 来源失去 ⇒ 立即返回（最右侧）─────────────────────────────
    def test_source_lost_returns_immediately_to_rightmost_support(self):
        gs, actions = self.state()
        source = self.source_unit(gs)
        victim = self.victim(gs)
        RR.remove_unit(actions, victim, return_rule=RR.RETURN_SOURCE_LOST, source=source)
        self.assertTrue(RR.is_removed(victim))
        returned = RR.on_source_lost(actions, source)
        self.assertEqual(len(returned), 1, returned)
        self.assertTrue(returned[0]['ok'], returned[0])
        lane = gs.players['opp'].lane(SUPPORT)
        self.assertIsNotNone(lane[-1], '必须回到支援阵线最右侧')
        self.assertEqual(lane[-1].card_id, victim.card_id)

    def test_returned_unit_is_a_fresh_instance_not_actionable(self):
        gs, actions = self.state()
        source = self.source_unit(gs)
        victim = self.victim(gs)
        victim.damage = 3                       # 离场前带伤 ⇒ 不得带到新实例
        RR.remove_unit(actions, victim, return_rule=RR.RETURN_SOURCE_LOST, source=source)
        returned = RR.on_source_lost(actions, source)[0]
        fresh = gs.players['opp'].units_on_board()[-1]
        self.assertNotEqual(fresh.inst, victim.inst, 'R28：返回的是新建的同名实例')
        self.assertEqual(fresh.damage, 0, 'R28：不保留离场时的伤害')
        self.assertEqual(fresh.deployed_turn, gs.turn, 'R28：未行动（只有闪击可动）')
        self.assertEqual(returned['deployed_turn'], gs.turn)

    def test_support_full_means_no_return(self):
        """R27：返回时支援阵线**满员 ⇒ 不加入**（不排队、不替换）。"""
        gs, actions = self.state()
        source = self.source_unit(gs)
        victim = self.victim(gs)
        RR.remove_unit(actions, victim, return_rule=RR.RETURN_SOURCE_LOST, source=source)
        # 把它离场腾出的位置用新实例填满 ⇒ 触发返回时支援阵线是满的
        lane = gs.players['opp'].lane(SUPPORT)
        for index in [i for i, cell in enumerate(lane) if cell is None]:
            filler = gs.new_instance('102_grenadier', 'opp', zone=SUPPORT)
            gs.players['opp'].place(filler, SUPPORT, index)
        self.assertTrue(all(cell is not None for cell in lane), '前置：支援阵线应为满员')
        result = RR.on_source_lost(actions, source)
        self.assertEqual(len(result), 1, result)
        self.assertFalse(result[0]['ok'], result[0])
        self.assertIn('满员', result[0]['reason'])
        self.assertEqual(
            [r for r in RR.removals(gs) if r.blocked_reason == 'support_full'].__len__(), 1,
            '满员时记录应被标记为"不加入"（不再出现在待返回清单）')
        self.assertEqual(RR.pending(gs), [], '被阻塞的记录不再待返回')

    # ── 回合结束口径 ────────────────────────────────────────────
    def test_turn_end_rule_returns_only_for_its_own_side(self):
        gs, actions = self.state()
        victim = self.victim(gs)
        RR.remove_unit(actions, victim, return_rule=RR.RETURN_TURN_END)
        self.assertEqual(RR.on_turn_end(actions, 'self'), [])
        out = RR.on_turn_end(actions, 'opp')
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]['ok'], out[0])
        self.assertEqual(gs.players['opp'].lane(SUPPORT)[-1].card_id, victim.card_id)

    # ── 反例：不是这条来源 ──────────────────────────────────────
    def test_unrelated_source_does_not_trigger_return(self):
        gs, actions = self.state()
        source = self.source_unit(gs)
        other = next(u for u in gs.players['self'].units_on_board()
                     if u.card_id != SOURCE)
        victim = self.victim(gs)
        RR.remove_unit(actions, victim, return_rule=RR.RETURN_SOURCE_LOST, source=source)
        self.assertEqual(RR.on_source_lost(actions, other), [],
                         '别的单位失去不得触发返回')
        self.assertTrue(RR.is_removed(victim))

    def test_removing_off_board_unit_is_refused(self):
        gs, actions = self.state()
        victim = self.victim(gs)
        RR.remove_unit(actions, victim)
        again = RR.remove_unit(actions, victim)
        self.assertFalse(again['ok'])
        self.assertIn('不在场上', again['reason'])

    # ── 端到端：来源被真实消灭 ⇒ 事件钩子自动返回 ────────────────
    def test_source_destroyed_through_engine_returns_unit(self):
        """接线验证：不走手工 `on_source_lost`，而是**真的把来源消灭**，看返回是否自动发生。"""
        from damage import destroy_unit
        gs, actions = self.state()
        source = self.source_unit(gs)
        victim = self.victim(gs)
        RR.remove_unit(actions, victim, return_rule=RR.RETURN_SOURCE_LOST, source=source)
        self.assertEqual(len(RR.pending(gs, rule=RR.RETURN_SOURCE_LOST)), 1)
        destroy_unit(actions, source, reason='test_destroy')
        lane = gs.players['opp'].lane(SUPPORT)
        self.assertIsNotNone(lane[-1], 'R27：来源失去 ⇒ 立即返回（支援阵线最右侧）')
        self.assertEqual(lane[-1].card_id, victim.card_id)
        self.assertEqual(lane[-1].deployed_turn, gs.turn, 'R28：未行动')
        self.assertEqual(RR.pending(gs), [], '记录应已结算')


    # ── 下个友方回合开始（时机来自牌文）──────────────────────────
    def test_next_friendly_turn_returns_to_battlefield(self):
        gs, actions = self.state()
        victim = self.victim(gs)
        RR.remove_unit(actions, victim, return_rule=RR.RETURN_NEXT_FRIENDLY_TURN)
        self.assertEqual(RR.on_turn_start(actions, 'self'), [],
                         '不是这一方的回合开始，不得返回')
        gs.start_turn('opp')
        lane = gs.players['opp'].lane(SUPPORT)
        self.assertIsNotNone(lane[-1], 'R27：回支援阵线最右侧')
        self.assertEqual(lane[-1].card_id, victim.card_id)
        self.assertEqual(lane[-1].deployed_turn, gs.turn, 'R28：未行动')

    def test_next_friendly_turn_returns_to_hand(self):
        gs, actions = self.state()
        victim = self.victim(gs)
        RR.remove_unit(actions, victim, return_rule=RR.RETURN_NEXT_FRIENDLY_TURN,
                       destination=RR.DEST_HAND)
        before = len(gs.players['opp'].hand)
        gs.start_turn('opp')
        self.assertEqual(len(gs.players['opp'].hand), before + 1, '牌文写"返回手牌"')
        self.assertEqual(gs.players['opp'].hand[-1].card_id, victim.card_id)
        self.assertEqual(RR.pending(gs), [])

if __name__ == '__main__':
    unittest.main(verbosity=2)
