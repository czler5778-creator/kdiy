"""W-11 胜负判定回归（轮 357）：总部归零／同时归零／疲劳到死。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from match_session import SimulationSession  # noqa: E402
from scenario import build_state  # noqa: E402


class OutcomeRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _sim(self, hq_self=20, hq_opp=20, active='self'):
        return SimulationSession({'active': active,
                                  'self': {'hq': hq_self, 'deck': ['production_order'] * 2},
                                  'opp': {'hq': hq_opp, 'deck': ['production_order'] * 2}},
                                 facts=self.facts)

    def test_hq_defeated_and_replayable(self):
        sim = self._sim()
        self.assertIsNone(sim.outcome())
        sim.gs.players['self'].hq = 0
        outcome = sim.outcome()
        self.assertEqual(outcome['winner'], 'opp')
        self.assertEqual(outcome['reason'], 'hq_defeated')
        # 手动改 HQ 后 export 的 initial 不含该突变 ⇒ 不属于回放契约；这里只钉判定本身。
        self.assertEqual(sim.outcome(), outcome, '判定必须确定')

    def test_simultaneous_hq_defeat_current_turn_player_loses(self):
        for active, loser in (('self', 'opp'), ('opp', 'self')):
            with self.subTest(active=active):
                sim = self._sim(active=active)
                sim.gs.players['self'].hq = 0
                sim.gs.players['opp'].hq = 0
                outcome = sim.outcome()
                self.assertEqual(outcome['reason'], 'simultaneous_hq_defeat')
                self.assertEqual(outcome['winner'], loser,
                                 '同时归零时当前行动方判负（PLAYER-026）')
                self.assertFalse(outcome['officially_verified'])

    def test_fatigue_death_path(self):
        sim = self._sim()
        sim.gs.players['self'].deck = []
        actions = Actions(sim.gs)
        hq = sim.gs.players['self'].hq
        expected = [hq - 1, hq - 3, hq - 6]        # 疲劳 1/2/3 递增
        got = []
        for _ in range(3):
            sim.deck.draw('self', 1, actions)
            got.append(sim.gs.players['self'].hq)
        self.assertEqual(got, expected, '疲劳伤害必须递增（1/2/3）')
        self.assertIsNone(sim.outcome())
        # 继续抽到 0 ⇒ hq_defeated
        for _ in range(10):
            if sim.gs.players['self'].hq <= 0:
                break
            sim.deck.draw('self', 1, actions)
        self.assertLessEqual(sim.gs.players['self'].hq, 0)
        self.assertEqual(sim.outcome()['reason'], 'hq_defeated')
        fatigue_logs = [row for row in sim.gs.log if 'fatigue' in str(row).lower()]
        self.assertTrue(fatigue_logs, '疲劳伤害应有日志')

    def test_no_other_end_conditions_declared(self):
        sim = self._sim()
        self.assertFalse(hasattr(sim, 'surrender'), '没有投降入口（未实现，如实记录）')
        self.assertIsNone(sim.outcome(), 'HQ 正常时无终局')


if __name__ == "__main__":
    unittest.main(verbosity=2)
