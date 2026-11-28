"""ITEM-0029：序列化断点恢复＋回放（轮 373，L2 补齐）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import batch_matches as bm  # noqa: E402
import random  # noqa: E402
from match_session import SimulationSession  # noqa: E402

SCENARIO = {
    "active": "self",
    "self": {"cp": 20, "slots": 8, "deck": ["101_infantry_regiment"] * 12},
    "opp": {"cp": 20, "slots": 8, "deck": ["102nd_rifles"] * 12},
}


def _pick_sequence(limit=16, seed=7):
    sim = SimulationSession(SCENARIO, seed=seed)
    rng = random.Random(seed)
    requests = []
    while sim.outcome() is None and len(requests) < limit:
        request, side = bm._choose(sim, rng)
        if request is None:
            break
        result = sim.execute(side, request)
        if not result.get("ok"):
            break
        requests.append({"side": side, "request": request})
    return requests


class CheckpointTests(unittest.TestCase):
    def test_checkpoint_is_json_serializable(self):
        requests = _pick_sequence()
        sim = SimulationSession(SCENARIO, seed=7)
        for row in requests[:5]:
            self.assertTrue(sim.execute(row["side"], row["request"])["ok"])
        checkpoint = sim.checkpoint()
        text = json.dumps(checkpoint, ensure_ascii=False)
        restored = json.loads(text)
        self.assertEqual(restored["steps"], 5)
        resumed = SimulationSession.from_checkpoint(restored)
        self.assertEqual(json.dumps(resumed.observe("self"), sort_keys=True, ensure_ascii=False),
                         json.dumps(sim.observe("self"), sort_keys=True, ensure_ascii=False))
        self.assertEqual(resumed.state_signature(), sim.state_signature())

    def test_resume_continues_identically(self):
        requests = _pick_sequence(limit=12)
        self.assertGreater(len(requests), 6)
        split = 6
        # 全程不中断
        full = SimulationSession(SCENARIO, seed=7)
        for row in requests:
            self.assertTrue(full.execute(row["side"], row["request"])["ok"])
        # 断点处保存 → JSON 往返 → 恢复 → 用同一动作序列继续
        first = SimulationSession(SCENARIO, seed=7)
        for row in requests[:split]:
            self.assertTrue(first.execute(row["side"], row["request"])["ok"])
        checkpoint = json.loads(json.dumps(first.checkpoint(), ensure_ascii=False))
        resumed = SimulationSession.from_checkpoint(checkpoint)
        for row in requests[split:]:
            result = resumed.execute(row["side"], row["request"])
            self.assertTrue(result["ok"], result)
        self.assertEqual(resumed.state_signature(), full.state_signature(),
                         "断点恢复后继续执行必须与不中断一致")
        self.assertEqual(resumed.export_replay()["actions"], full.export_replay()["actions"])
        self.assertEqual(len(resumed.history), len(full.history))

    def test_bad_checkpoint_rejected(self):
        with self.assertRaises(ValueError):
            SimulationSession.from_checkpoint({"schema": 2, "record": {}})
        with self.assertRaises(ValueError):
            SimulationSession.from_checkpoint({"schema": 1})

    def test_reset_returns_to_initial_state(self):
        sim = SimulationSession(SCENARIO, seed=7)
        initial = sim.state_signature()
        for row in _pick_sequence(limit=6):
            self.assertTrue(sim.execute(row["side"], row["request"])["ok"])
        self.assertNotEqual(sim.state_signature(), initial)
        observation = sim.reset()
        self.assertEqual(sim.state_signature(), initial, "reset 必须回到开局")
        self.assertEqual(observation, sim.observe("self"))
        self.assertEqual(sim.history, [], "reset 必须清空历史")


if __name__ == "__main__":
    unittest.main(verbosity=2)
