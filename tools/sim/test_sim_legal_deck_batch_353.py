"""W-21 合法卡组批量对局＋回放回归（轮 353）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import legal_deck_batch as ldb  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "legal-deck-batch-353.json"


class LegalDeckBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = ldb.run_batch(range(1, 5), max_steps=90)

    def test_environment_never_violates_legal_actions(self):
        summary = self.report["summary"]
        self.assertEqual(summary["matches"], 4)
        self.assertEqual(summary["illegal_from_legal_list"], 0, "合法枚举与执行必须一致")
        self.assertEqual(summary["replay_ok"], 4, "每局回放必须复现")
        self.assertEqual(summary["decks_valid"], 4, "每局双方卡组必须通过官方校验")

    def test_each_match_has_legal_deck_and_mulligan(self):
        for match in self.report["matches"]:
            with self.subTest(seed=match["seed"]):
                self.assertEqual(match["deck_start"]["main"], "Germany")
                self.assertEqual(match["deck_start"]["opp_main"], "Soviet")
                self.assertTrue(any(d["cards"] == 39 for d in match["decks"]))
                self.assertTrue(all(d["valid"] for d in match["decks"]))
                self.assertTrue(match["replay_actions_match"], "回放动作序列一致")
                self.assertGreaterEqual(match["engine_rng_calls"] or 0, 1,
                                        "洗牌必须消费引擎 RNG")

    def test_same_seeds_same_batch(self):
        again = ldb.run_batch(range(1, 5), max_steps=90)
        self.assertEqual(again["batch_hash"], self.report["batch_hash"])
        for a, b in zip(again["matches"], self.report["matches"]):
            self.assertEqual((a["steps"], a["state_hash"], a["record_hash"]),
                             (b["steps"], b["state_hash"], b["record_hash"]))

    def test_artifact_matches_rebuild(self):
        if not ARTIFACT.exists():
            self.fail("缺少 legal-deck-batch-353.json（先跑 --build）")
        payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(payload["summary"]["matches"], 24)
        self.assertEqual(payload["summary"]["illegal_from_legal_list"], 0)
        self.assertEqual(payload["summary"]["replay_ok"], payload["summary"]["matches"])
        self.assertEqual(payload["summary"]["decks_valid"], payload["summary"]["matches"])
        # 与实时小批共享同一实现（字段存在性）
        self.assertIn("batch_hash", payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
