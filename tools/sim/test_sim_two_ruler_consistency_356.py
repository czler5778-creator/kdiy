"""W-10 两尺一致性回归（轮 356）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import two_ruler_consistency as trc  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "two-ruler-consistency-356.json"


class TwoRulerConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))

    def test_zero_inconsistency(self):
        counts = self.payload["counts"]
        self.assertEqual(counts["texted_cards"], 1553)
        self.assertEqual(counts["gap_states"], 0, "执行尺缺口必须为 0")
        self.assertEqual(counts["inconsistent"], 0)
        for check in self.payload["checks"]:
            with self.subTest(check=check["id"]):
                self.assertTrue(check["passed"], check["failures"][:5])

    def test_evidence_accounting(self):
        counts = self.payload["counts"]
        self.assertEqual(counts["template"], 1499)
        self.assertEqual(counts["non_template"], 54)
        self.assertEqual(counts["template"] + counts["non_template"], 1553)
        self.assertEqual(counts["by_evidence_kind"], {
            "template": 1499, "channel": 16, "non_template_channel": 13,
            "card_rule": 22, "death_clause": 2, "static_rule": 1,
        })

    def test_every_row_has_state_and_kind(self):
        for row in self.payload["rows"]:
            with self.subTest(card=row["card_id"]):
                self.assertTrue(row["state"])
                self.assertNotEqual(row["evidence_kind"], "unaccounted")
                self.assertFalse(row["is_gap_state"])

    def test_artifact_matches_live_receipt(self):
        import receipt_execution_coverage as rc
        from facts import CardFacts
        live = {row["card_id"]: row["state"] for row in rc.audit(CardFacts())["rows"]}
        rows = self.payload["rows"]
        picks = rows[::max(1, len(rows) // 40)][:40]
        for row in picks:
            with self.subTest(card=row["card_id"]):
                self.assertEqual(row["state"], live[row["card_id"]])

    def test_build_is_deterministic(self):
        again = trc.build()
        self.assertEqual(again["counts"], self.payload["counts"])
        self.assertEqual(again["checks"], self.payload["checks"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
