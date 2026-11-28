"""W-20 起手换牌（mulligan）回归。

官方依据（客户端百科 CLIENT-mulligan）：
「重新调度发生在对局开始时。在此阶段中，您有一次更换起始卡牌的机会。
选择不想要的手牌并点击确认，然后抽取等量的卡牌替换。」
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "tools" / "deck_rules"))

from match_session import SimulationSession  # noqa: E402


class MulliganTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = SimulationSession.from_deck('Germany', 'Soviet', seed=5)

    def _fresh(self):
        return SimulationSession.from_deck('Germany', 'Soviet', seed=5)

    def test_starting_hands_and_deck_sizes(self):
        sim = self._fresh()
        self.assertEqual(len(sim.gs.players['self'].hand), 4, "先手 4 张")
        self.assertEqual(len(sim.gs.players['opp'].hand), 5, "后手 5 张")
        self.assertEqual(len(sim.gs.players['self'].deck), 35)
        self.assertEqual(len(sim.gs.players['opp'].deck), 34)
        self.assertTrue(sim.mulligan_open)

    def test_replace_two_cards_keeps_hand_size(self):
        sim = self._fresh()
        hand = list(sim.gs.players['self'].hand)
        result = sim.mulligan('self', hand[:2])
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['replaced']), 2)
        self.assertEqual(len(result['drawn']), 2, "官方：抽等量替换")
        self.assertEqual(len(sim.gs.players['self'].hand), 4, "手牌数量不变")
        self.assertEqual(len(sim.gs.players['self'].deck), 35, "牌库总量恢复")
        self.assertTrue(sim.mulligan_done['self'])

    def test_only_once_per_side(self):
        sim = self._fresh()
        self.assertTrue(sim.mulligan('self', list(sim.gs.players['self'].hand)[:1])['ok'])
        again = sim.mulligan('self', list(sim.gs.players['self'].hand)[:1])
        self.assertFalse(again['ok'])
        self.assertIn('一次', again['reason'])

    def test_closed_after_both_sides(self):
        sim = self._fresh()
        # 空选择＝保留全部（官方确认），同样消耗该方唯一一次机会。
        self.assertTrue(sim.mulligan('self', [])['ok'])
        self.assertFalse(sim.mulligan('self', list(sim.gs.players['self'].hand)[:1])['ok'],
                         '每方只有一次机会')
        self.assertTrue(sim.mulligan('opp', [])['ok'])
        self.assertFalse(sim.mulligan_open)
        self.assertFalse(sim.mulligan('self', [])['ok'])

    def test_legal_action_and_execute_path(self):
        sim = self._fresh()
        actions = sim.legal_actions('self')
        self.assertEqual(actions, [{'kind': 'mulligan', 'side': 'self'}])
        hand = list(sim.gs.players['self'].hand)
        result = sim.execute('self', {'kind': 'mulligan', 'insts': [hand[0].inst, hand[1].inst]})
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(sim.gs.players['self'].hand), 4)
        # 换牌后进入正常动作枚举（不再返回换牌）
        self.assertNotIn({'kind': 'mulligan', 'side': 'self'}, sim.legal_actions('self'))

    def test_scenario_session_has_no_mulligan(self):
        sim = SimulationSession({'self': {'hand': ['102nd_rifles']},
                                 'opp': {'hand': ['102nd_rifles']}, 'active': 'self'})
        self.assertFalse(sim.mulligan_open)
        self.assertFalse(sim.mulligan('self', [])['ok'])

    def test_replay_with_mulligan(self):
        sim = self._fresh()
        hand = list(sim.gs.players['self'].hand)
        sim.execute('self', {'kind': 'mulligan', 'insts': [hand[0].inst]})
        record = sim.export_replay()
        again = SimulationSession.replay(record)
        self.assertEqual(again.to_dict() if hasattr(again, 'to_dict') else again.history,
                         sim.history, "含换牌的回放必须一致")


if __name__ == "__main__":
    unittest.main(verbosity=2)
