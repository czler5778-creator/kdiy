"""L1 事实层与状态层的回归测试（M0）。

跑：python -X utf8 tools/sim/test_sim_facts_state.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts, HAND, SUPPORT, FRONTLINE, LANE_CAPACITY  # noqa: E402
from scenario import build_state, describe  # noqa: E402
from state import HQ_DEFENSE, SLOT_MAX, GameState  # noqa: E402

# 别4 OTK 的关键件（所有者 2026-10-06 给定）
BE4 = 'beriev_be4'
KANAZAWA = 'kanazawa_regiment'
SURVEIL = 'surveil'
NO_RETREAT = 'no_retreat'


class FactsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_key_cards_read_from_bound_pool(self):
        be4 = self.facts.get(BE4)
        self.assertEqual(be4['name'], '别-4')
        self.assertEqual(be4['cost'], 3)
        self.assertEqual(be4['type'], 'fighter')
        self.assertIn('友方单位具有 -2 花费', be4['effect'])
        self.assertIn('本单位撤退', be4['effect'])

    def test_lane_capacity_comes_with_official_source(self):
        from facts import SOURCE_LANE_CAPACITY
        self.assertEqual(LANE_CAPACITY[SUPPORT], 4)
        self.assertEqual(LANE_CAPACITY[FRONTLINE], 5)
        self.assertEqual(SOURCE_LANE_CAPACITY.source, '官方文档')

    def test_unknown_card_raises(self):
        with self.assertRaises(KeyError):
            self.facts.get('not_a_real_card_id')


class StateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_official_numbers(self):
        self.assertEqual(HQ_DEFENSE.value, 20)
        self.assertEqual(SLOT_MAX.value, 12)
        self.assertEqual(HQ_DEFENSE.source, '官方文档')

    def test_start_turn_slots_and_command_points(self):
        gs = GameState(self.facts)
        gs.start_turn('self')
        self.assertEqual(gs.players['self'].slots, 1)
        self.assertEqual(gs.players['self'].command_points, 1)
        for _ in range(20):
            gs.start_turn('self')
        # 槽上限 12（卡牌效果可突破到 24，回合推进本身只到 12）
        self.assertEqual(gs.players['self'].slots, 12)

    def test_spend_refuses_when_insufficient(self):
        gs = GameState(self.facts)
        gs.start_turn('self')
        self.assertFalse(gs.spend('self', 5), '指挥点不够时必须拒绝，而不是变成负数')
        self.assertEqual(gs.players['self'].command_points, 1)


class ScenarioTests(unittest.TestCase):
    """搭出"别4 OTK"的初始状态：这正是 L0 静态分析看不到的东西。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_build_be4_scenario(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 12,
                     'support': [BE4, KANAZAWA, None, None],
                     'protect': {0: ['无法撤退']},
                     'hand': [(BE4, 2), SURVEIL, NO_RETREAT]},
        })
        me = gs.players['self']
        on_board = me.units_on_board()
        self.assertEqual(len(on_board), 2)
        self.assertEqual(on_board[0].card_id, BE4)
        self.assertEqual(on_board[1].card_id, KANAZAWA)
        self.assertEqual(len(me.hand), 4, '手牌：别-4×2＋监视＋背水一战')
        self.assertIn('无法撤退', on_board[0].protect_flags)
        self.assertNotIn('无法撤退', on_board[1].protect_flags)
        self.assertEqual(me.free_slots(SUPPORT), 2)

    def test_support_line_capacity_is_four(self):
        gs = build_state(self.facts, {'self': {'support': [BE4, BE4, BE4, BE4]}})
        me = gs.players['self']
        self.assertEqual(me.free_slots(SUPPORT), 0)
        # 满员时不能再放
        extra = gs.new_instance(BE4, 'self', SUPPORT)
        self.assertIsNone(me.place(extra, SUPPORT), '支援阵线满员必须拒绝')

    def test_describe_shows_zones_and_flags(self):
        gs = build_state(self.facts, {
            'self': {'support': [BE4, KANAZAWA, None, None], 'protect': {0: ['无法撤退']},
                     'hand': [(BE4, 2)]}})
        text = describe(gs)
        self.assertIn('别-4', text)
        self.assertIn('无法撤退', text)
        self.assertIn('支援阵线', text)

    def test_instances_are_distinct_per_copy(self):
        gs = build_state(self.facts, {'self': {'hand': [(BE4, 3)]}})
        ids = {i.inst for i in gs.players['self'].hand}
        self.assertEqual(len(ids), 3, '同名 3 张必须是 3 个可区分实例')


if __name__ == '__main__':
    unittest.main(verbosity=2)
