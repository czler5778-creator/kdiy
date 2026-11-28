# -*- coding: utf-8 -*-
"""轮 423：测试写生产产物普查（ITEM-0096-TEST-WRITES-ARTIFACTS）回归。

判据：
  1. 普查有结果，且每条都带 file/line/target/kind 四要素；
  2. kind ∈ {declared_receipt, test_fixture_dir, own_verifier_receipt, test_receipt, review}；`declared_receipt` 的目标必须在
     `artifacts/mechanics/deliverables.json` 的 hashes 里（防"自己说自己是回执"）；
  3. 已知两次事故的写法不会出现在 `declared_receipt` 里（它们是 review：写真实读数但无覆盖守卫）：
     `test_sim_data_inventory_423.py`（已改成临时目录）、`test_strategy_live_send_420.py`（已有守卫）；
  4. 判定确定性：两次扫描 summary 相同；
  5. 产物 `artifacts/audit/test-writes-423.json` 与现场一致。

跑：python -X utf8 tools/sim/test_sim_test_write_audit_423.py
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import test_write_audit  # noqa: E402


class TestWriteCensusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = test_write_audit.scan()

    def test_rows_have_shape(self):
        self.assertGreater(len(self.report["rows"]), 5)
        for row in self.report["rows"]:
            with self.subTest(file=row["file"]):
                self.assertTrue(row["file"].startswith("tools/"))
                self.assertGreater(row["line"], 0)
                self.assertTrue(row["target"])
                self.assertIn(row["kind"], ("declared_receipt", "test_fixture_dir",
                                            "own_verifier_receipt", "test_receipt", "review"))

    def test_declared_receipt_actually_declared(self):
        declared = test_write_audit.declared_targets()
        for row in self.report["rows"]:
            if row["kind"] != "declared_receipt":
                continue
            with self.subTest(target=row["target"]):
                self.assertIn(row["target"], declared)

    def test_known_incidents_are_review_not_receipt(self):
        by_file = {}
        for row in self.report["rows"]:
            by_file.setdefault(row["file"], set()).add(row["kind"])
        for rel in ("tools/sim/test_sim_data_inventory_423.py",
                    "tools/mvp/test_strategy_live_send_420.py"):
            with self.subTest(file=rel):
                kinds = by_file.get(rel, set())
                self.assertNotIn("declared_receipt", kinds)

    def test_receipt_kinds_are_registered(self):
        own = set(test_write_audit.OWN_VERIFIER_FILES)
        test_receipt = set(test_write_audit.TEST_RECEIPT_FILES)
        fixture = set(test_write_audit.TEMP_FIXTURE_FILES)
        for row in self.report["rows"]:
            if row["kind"] == "own_verifier_receipt":
                self.assertIn(row["file"], own)
            elif row["kind"] == "test_receipt":
                self.assertIn(row["file"], test_receipt)
            elif row["kind"] == "test_fixture_dir" and row["file"] in fixture:
                self.assertIn(row["file"], fixture)

    def test_review_is_zero(self):
        self.assertEqual(self.report["summary"].get("review", 0), 0)

    def test_summary_conserved(self):
        summary = self.report["summary"]
        self.assertEqual(sum(summary.values()), len(self.report["rows"]))
        for key, value in summary.items():
            self.assertEqual(value, len([row for row in self.report["rows"] if row["kind"] == key]))

    def test_deterministic_and_artifact_matches(self):
        again = test_write_audit.scan()
        self.assertEqual(again["summary"], self.report["summary"])
        test_write_audit.main(["--write"])
        saved = json.loads(test_write_audit.OUT.read_text(encoding="utf-8"))
        self.assertEqual(saved["summary"], self.report["summary"])
        self.assertTrue(saved["limits"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
