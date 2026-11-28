"""第二战线 ＋ 虎王：复制回来的那个回合是 OTK 回合（回归测试）。

跑：python -X utf8 tools/sim/test_sim_second_front.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import HAND, SUPPORT, CardFacts  # noqa: E402
from measure import run_action_loop  # noqa: E402
from scenario import build_state, describe  # noqa: E402
from second_front import SecondFront  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turns import TurnEngine  # noqa: E402

TIGER = 'king_tiger'
SECOND = 'second_front'
INFANTRY30 = '30_infantry_regiment'


def setup():
    facts = CardFacts()
    gs = build_state(facts, {'self': {'slots': 12, 'cp': 20,
                                      'support': [TIGER, None, None, None],
                                      'hand': [SECOND, TIGER]}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    turns = TurnEngine(gs)
    front = SecondFront(actions, turns)
    return gs, actions, turns, front


class SecondFrontTests(unittest.TestCase):
    def test_it_removes_the_target_and_schedules_return(self):
        gs, actions, turns, front = setup()
        tiger = gs.players['self'].support[0]
        result = front.resolve('self', tiger)
        self.assertTrue(result['ok'])
        self.assertEqual(result['fire_turn'], 3, '当前回合 1 → 下个敌方回合结束＝回合 3')
        self.assertNotIn(tiger, gs.players['self'].units_on_board(), '目标应已被移除')
        self.assertEqual(len(turns.pending()), 1)

    def test_return_and_copy_makes_two_and_does_not_trigger_deploy(self):
        """所有者口径：返回并复制 = 2 张，且**不算部署**（不触发部署回蓝）。"""
        gs, actions, turns, front = setup()
        tiger = gs.players['self'].support[0]
        front.resolve('self', tiger)
        cp_before = gs.players['self'].command_points
        fired = turns.advance('opp')     # 回合 2：敌方回合
        self.assertEqual(fired, [], '回合 2 尚未到期（下个敌方回合结束时）')
        fired = turns.advance('self')    # 回合 3
        self.assertEqual(len(fired), 1)
        payload = fired[0]['result']
        self.assertFalse(payload['deploy_triggered'], '返回复制不得触发部署效果')
        on_field = [i for i in gs.players['self'].units_on_board() if i.card_id == TIGER]
        self.assertEqual(len(on_field), 2, '1 张虎王 → 2 张虎王')
        self.assertEqual(gs.players['self'].command_points, cp_before,
                         '不得因"部署"而回蓝（本实现不触发部署事件）')

    def test_only_german_army_can_be_targeted(self):
        from sources import Undecidable
        gs, actions, turns, front = setup()
        card_id = next(cid for cid, card in gs.facts.catalog.cards.items()
                       if card.get('type') in ('infantry', 'tank', 'artillery')
                       and card.get('faction') != 'Germany')
        non_german = gs.new_instance(card_id, 'self', SUPPORT)
        gs.players['self'].support[1] = non_german
        with self.assertRaises(Undecidable):
            front.resolve('self', non_german)

    def test_two_tigers_double_the_action_payoff(self):
        """OTK 回合：场上 2 张虎王、德国单位更多 → 回蓝显著高于 1 张的情形。"""
        gs, actions, turns, front = setup()
        # 铺场面：再造两张虎王（模拟复制后的场面）＋若干德国单位
        for _ in range(2):
            gs.players['self'].place(gs.new_instance(TIGER, 'self', SUPPORT), SUPPORT)
        for cid in ('101_infantry_regiment', '102_grenadier'):
            gs.players['self'].place(gs.new_instance(cid, 'self', SUPPORT), SUPPORT)
        tigers = [i for i in gs.players['self'].units_on_board() if i.card_id == TIGER]
        self.assertGreaterEqual(len(tigers), 2)
        gs.players['self'].command_points = 30
        summary = run_action_loop(actions, 'self', tigers[0], max_iter=6)
        gains = [row['cp_gain'] for row in summary['iterations_detail']]
        self.assertTrue(gains and gains[0] > 0)
        german = sum(1 for i in gs.players['self'].units_on_board()
                     if gs.facts.get(i.card_id)['faction'] == 'Germany')
        self.assertEqual(gains[0], 2 * german,
                         '虎王自身行动：回蓝＝2×在场德国单位数')
        self.assertEqual(summary['iterations_detail'][0]['action_cost'], 4)

    def test_scope_notes_turn_semantics(self):
        gs, actions, turns, front = setup()
        result = front.resolve('self', gs.players['self'].support[0])
        self.assertIn('不算部署', result['note'])
        self.assertEqual(result['source']['source'], '所有者实测')


if __name__ == '__main__':
    unittest.main(verbosity=2)
