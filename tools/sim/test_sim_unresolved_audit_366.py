"""W-28 未决规则校准回归（轮 366）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import unresolved_audit as ua  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "unresolved-audit-366.json"


class UnresolvedAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.rows = {row["id"]: row for row in cls.payload["unresolved"]}
        cls.rows = {row["id"]: row for row in cls.payload["unresolved"]}

    def test_all_thirteen_classified(self):
        self.assertEqual(self.payload["counts"]["unresolved"], 13)
        self.assertEqual(len(self.rows), 13)
        self.assertEqual(self.payload["counts"]["assumed_and_implemented"], 11)
        self.assertEqual(self.payload["counts"]["unknown_open"], 0)
        self.assertEqual(self.payload["counts"]["resolved_official_caps"], 1)
        self.assertEqual(self.payload["counts"]["cancelled_scope"], 1)

    def test_assumed_rows_have_evidence(self):
        for row in self.payload["unresolved"]:
            if row["verdict"] != "assumed_and_implemented":
                continue
            with self.subTest(item=row["id"]):
                self.assertTrue(row["assumption"], "必须有书面假设")
                self.assertTrue(row["evidence"], "必须有实现/测试证据")
                self.assertTrue(row["checks_passed"])

    def test_u012_resolved_by_official_caps(self):
        row = self.rows["U012"]
        self.assertEqual(row["verdict"], "resolved_official_caps")
        self.assertTrue(row["assumption"])
        self.assertTrue(row["evidence"])

    def test_cancelled_scope_is_owner_decision(self):
        row = self.rows["U013"]
        self.assertEqual(row["verdict"], "cancelled_scope")
        self.assertTrue(any("撤销" in item for item in row["evidence"]))

    def test_assumption_ledger_reviewed(self):
        self.assertGreaterEqual(self.payload["summary"]["assumptions"], 200)
        self.assertEqual(self.payload["summary"]["unknown_open"], 0)
        self.assertEqual(self.payload["summary"]["unchecked_rows"], 0)
        self.assertEqual(self.payload["conflicts"], [],
                         "关键词重合不是矛盾，不编造冲突")
        self.assertLessEqual(len(self.payload["review_prompts"]), 40)

    def test_build_is_deterministic(self):
        again = ua.build()
        self.assertEqual(again["counts"], self.payload["counts"])
        self.assertEqual(again["summary"], self.payload["summary"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
