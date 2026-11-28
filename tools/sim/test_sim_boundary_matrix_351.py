"""W-16 逐卡边界矩阵回归（轮 351）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import boundary_matrix as bm  # noqa: E402
from facts import CardFacts  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "boundary-matrix-351.json"


class BoundaryMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.facts = CardFacts()

    def test_matrix_shape_and_counts(self):
        self.assertEqual(self.payload["cards_total"], 1646)
        self.assertEqual(self.payload["counts"]["texted_cards"], 1553)
        self.assertEqual(len(self.payload["rows"]), 1553)
        counts = self.payload["counts"]
        self.assertEqual(counts["positive_silent"], 0, "正路径不得静默无效果")
        self.assertEqual(counts["negative_with_state_change"], 0, "反路径拒绝必须零改动")
        self.assertEqual(counts["positive_ok"], 1151)
        self.assertEqual(counts["positive_refused_with_reason"], 351)
        self.assertEqual(counts["positive_not_applicable"], 51)
        self.assertEqual(counts["negative_refused"], 1508)

    def test_every_row_has_state_and_scope(self):
        ids = {row["card_id"] for row in self.payload["rows"]}
        self.assertEqual(len(ids), 1553)
        for row in self.payload["rows"]:
            with self.subTest(card=row["card_id"]):
                self.assertTrue(row.get("state"), "每张卡都要有第二把尺状态")
                self.assertIn(("已接线" in row["state"]) or row["state"] in ("打出即结算",), (True,))
                self.assertTrue(row["boundary_scope"])

    def test_no_exceptions_in_positive_path(self):
        bad = [row["card_id"] for row in self.payload["rows"]
               if row["positive"].get("exception")]
        self.assertEqual(bad, [], "正路径不得抛异常（fail-closed 必须给理由）")

    def test_spot_check_live_attempts(self):
        rows = self.payload["rows"]
        picks = rows[::max(1, len(rows) // 30)][:30]
        for row in picks:
            with self.subTest(card=row["card_id"]):
                live = bm._attempt(self.facts, row["card_id"])
                self.assertEqual(live["ok"], row["positive"]["ok"])
                self.assertEqual(live["state_unchanged"], row["positive"]["state_unchanged"])

    def test_regression_cards_from_findings(self):
        """轮 351 修复的两张：pact_of_steel 不再崩溃；partisans 显式拒绝而非 AttributeError。"""
        rows = {row["card_id"]: row for row in self.payload["rows"]}
        self.assertFalse(rows["pact_of_steel"]["positive"].get("exception"))
        self.assertTrue(rows["partisans"]["positive"].get("ok") is False)
        self.assertIn("未返回结果", rows["partisans"]["positive"]["reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
