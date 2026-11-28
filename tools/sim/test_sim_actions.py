"""L1 动作层／触发层／度量层回归（M1）。

跑：python -X utf8 tools/sim/test_sim_actions.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import CANNOT_RETREAT, Actions  # noqa: E402
from facts import HAND, SUPPORT, FRONTLINE, CardFacts  # noqa: E402
from measure import run_deploy_loop, state_fingerprint  # noqa: E402
from scenario import build_state  # noqa: E402
from sources import Undecidable  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

BE4 = 'beriev_be4'
KANAZAWA = 'kanazawa_regiment'
SURVEIL = 'surveil'


def make(extra_support=None, hand=(BE4, BE4), protect_first=True, cp=12):
    facts = CardFacts()
    support = [BE4, KANAZAWA] + (extra_support or [])
    support = (support + [None, None, None, None])[:4]
    gs = build_state(facts, {
        'self': {'slots': 12, 'cp': cp, 'support': support,
                 'protect': ({0: [CANNOT_RETREAT]} if protect_first else {}),
                 'hand': list(hand)},
    })
    registry = RuleRegistry()
    return gs, Actions(gs, registry.as_actions_rules()), registry


class DeployCostTests(unittest.TestCase):
    def test_cost_drops_with_reducers_on_field(self):
        gs, actions, _ = make(hand=(BE4,))
        inst = gs.players['self'].hand[0]
        # 场上已有 1 张别-4 → 手牌这张 1 费
        self.assertEqual(actions.deploy_cost('self', inst), 1)

    def test_cost_floor_is_zero(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'slots': 12, 'cp': 12,
                                          'support': [BE4, BE4, BE4, None],
                                          'hand': [BE4]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        self.assertEqual(actions.deploy_cost('self', gs.players['self'].hand[0]), 0)

    def test_deploy_refuses_without_command_points(self):
        gs, actions, _ = make(cp=0, hand=(BE4,))
        inst = gs.players['self'].hand[0]
        result = actions.deploy('self', inst)
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], '指挥点不足')
        self.assertIn(inst, gs.players['self'].hand, '失败后卡必须留在手上')


class RetreatRuleTests(unittest.TestCase):
    """官方撤退去向 + 所有者 2026-10-06 的纠正读法。"""

    def test_retreat_from_support_always_returns_to_hand(self):
        gs, actions, _ = make(protect_first=False)
        target = [i for i in gs.players['self'].units_on_board() if i.card_id == BE4][0]
        self.assertEqual(actions.retreat('self', target)['destination'], HAND)
        self.assertIn(target, gs.players['self'].hand)

    def test_retreat_from_frontline_goes_to_support_when_space(self):
        gs, actions, _ = make(protect_first=False)
        target = [i for i in gs.players['self'].units_on_board() if i.card_id == BE4][0]
        actions.move_zone('self', target, FRONTLINE, 0)
        # 支援阵线空出 1 格 → 回支援阵线
        self.assertEqual(actions.retreat('self', target)['destination'], SUPPORT)

    def test_cannot_retreat_blocks_all_retreats(self):
        """所有者 Q2：「无法撤退」挡一切撤退行为 → 不进入撤退流程、不产生离场事件。"""
        gs, actions, _ = make()
        protected = gs.players['self'].support[0]
        self.assertIn(CANNOT_RETREAT, protected.protect_flags)
        result = actions.retreat('self', protected)
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], CANNOT_RETREAT)
        self.assertIsNone(result['event'], '被挡住时不得产生 leave_board 事件')
        self.assertIn(protected, gs.players['self'].support, '被挡住时仍应留在场上')


class TriggerOrderTests(unittest.TestCase):
    """所有者 Q3：部署者自己不触发，场上其他都触发（被贴的不动）。"""

    def test_deployer_does_not_trigger_itself_and_protected_does_not_move(self):
        """部署者自己不触发（Q3）；被贴的那张不动（Q2）。"""
        gs, actions, _ = make(hand=(BE4,))
        deployed = gs.players['self'].hand[0]
        protected = gs.players['self'].support[0]
        self.assertIn(CANNOT_RETREAT, protected.protect_flags)
        result = actions.deploy('self', deployed)
        produced = actions.drain_events(result['event'])
        # 唯一的事件就是部署本身；没有因本次部署产生的 leave_board
        self.assertEqual([e.kind for e in produced], ['deploy'],
                         '本次只有部署者自己，而它不触发自己 → 不应有 leave_board')
        self.assertIn(deployed.inst, [i.inst for i in gs.players['self'].units_on_board()])
        self.assertIn(protected.inst, [i.inst for i in gs.players['self'].units_on_board()],
                      '被"无法撤退"保护的必须仍在场上')

    def test_second_deploy_bounces_the_unprotected_copy(self):
        """按所有者口述：部署下一张时，场上没被贴的那张回手（产生 1 次离场）。"""
        gs, actions, _ = make(hand=(BE4, BE4))
        first_move = actions.deploy('self', gs.players['self'].hand[0])
        actions.drain_events(first_move['event'])
        self.assertEqual(sum(1 for i in gs.players['self'].units_on_board() if i.card_id == BE4), 2)
        unprotected = [i for i in gs.players['self'].units_on_board()
                       if i.card_id == BE4 and CANNOT_RETREAT not in i.protect_flags][0]
        result = actions.deploy('self', gs.players['self'].hand[0])
        produced = actions.drain_events(result['event'])
        leaves = [e for e in produced if e.kind == 'leave_board']
        self.assertEqual(len(leaves), 1, '未贴的那张应回手（恰 1 次离场）：%s' % produced)
        self.assertEqual(leaves[0].inst.inst, unprotected.inst)
        self.assertIn(unprotected.inst, [i.inst for i in gs.players['self'].hand])
        self.assertIn(gs.players['self'].support[0].inst,
                      [i.inst for i in gs.players['self'].units_on_board()],
                      '被贴的那张始终不动')


class BoundaryTests(unittest.TestCase):
    """未建模即抛错（ITEM-0082）。"""

    def test_deploy_from_non_hand_raises(self):
        gs, actions, _ = make()
        stray = gs.new_instance(BE4, 'self', 'deck')
        with self.assertRaises(Undecidable):
            actions.deploy('self', stray)

    def test_move_to_full_lane_raises(self):
        gs, actions, _ = make(protect_first=False)
        target = [i for i in gs.players['self'].units_on_board() if i.card_id == BE4][0]
        # 手工把前线填满 5 格（未建模的卡用别-4 实例占位）
        for index in range(5):
            filler = gs.new_instance(BE4, 'self', FRONTLINE)
            gs.players['self'].place(filler, FRONTLINE, index)
        self.assertEqual(gs.players['self'].free_slots(FRONTLINE), 0)
        with self.assertRaises(Undecidable):
            actions.move_zone('self', target, FRONTLINE, 0)


class LoopMeasurementTests(unittest.TestCase):
    def test_loop_is_detected_and_costs_zero_after_setup(self):
        """核心回归：铺设完成后每轮 0 费、每次产生离场；迭代次数由执行得出。"""
        gs, actions, _ = make(hand=(BE4, BE4))
        summary = run_deploy_loop(actions, 'self', BE4, max_iter=20)
        costs = [row['cost'] for row in summary['iterations_detail']]
        self.assertTrue(costs, '至少要能部署一次')
        self.assertEqual(costs[0], 1, '场上已有 1 张减费件 → 首次（补第 2 张）1 费')
        self.assertTrue(all(c == 0 for c in costs[1:]), '此后场上有 2 张减费件 → 应为 0 费：%s' % costs)
        self.assertGreaterEqual(summary['retreats_total'], 1)
        self.assertIn(summary['stop_reason'], ('no_copy_in_hand', 'loop', 'max_iter'))

    def test_fingerprint_changes_when_state_changes(self):
        gs, actions, _ = make(hand=(BE4,))
        before = state_fingerprint(gs)
        actions.deploy('self', gs.players['self'].hand[0])
        self.assertNotEqual(before, state_fingerprint(gs))


class ReceiptConsistencyTests(unittest.TestCase):
    """golden：执行器跑出的迭代与回执必须一致（防回执陈旧）。"""

    def test_receipt_matches_a_fresh_run(self):
        import json
        import receipt_be4_loop
        receipt_path = pathlib.Path(__file__).resolve().parents[2] / 'artifacts/sim/be4-loop-receipt.json'
        self.assertTrue(receipt_path.exists(), '回执必须先由 receipt_be4_loop.py --write 生成')
        saved = json.loads(receipt_path.read_text(encoding='utf-8'))
        _, _, _, summary = receipt_be4_loop.run(max_iter=12)
        self.assertEqual(saved['observed']['first_iteration_cost'],
                         summary['iterations_detail'][0]['cost'])
        self.assertEqual(saved['observed']['retreats_total'], summary['retreats_total'])
        self.assertEqual(saved['observed']['hq_damage'], summary['hq_damage'])
        self.assertEqual(len(saved['iterations']), len(summary['iterations_detail']))

    def test_damage_is_two_per_leave_and_loop_keeps_going(self):
        """每轮 1 次离场＝2 点；到安全阀仍未停止 → 证明"可重复"（不宣称无限）。"""
        import receipt_be4_loop
        _, _, _, summary = receipt_be4_loop.run(max_iter=12)
        self.assertEqual(summary['hq_damage'].get('opp'), 22, '12 轮：首轮铺场 0 伤害＋11 轮×2 点')
        self.assertEqual(summary['stop_reason'], 'max_iter',
                         'max_iter 是安全阀：应明确报告未证明有限，而不是说循环结束')
        self.assertTrue(all(row['retreats'] == 1 for row in summary['iterations_detail'][1:]))
        self.assertTrue(all(row['cost'] == 0 for row in summary['iterations_detail'][1:]))


if __name__ == '__main__':
    unittest.main(verbosity=2)
