"""W-23 完整性报告回归（轮 360）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import completeness_report as cr  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "completeness-report-360.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-完整性报告-W23.md"


class CompletenessReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = cr.build()
        cls.report = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.text = DOC.read_text(encoding="utf-8")

    def test_readings_match_terminal_state(self):
        readings = self.report["readings"]
        self.assertEqual(readings["catalog_cards"], 1646)
        self.assertEqual(readings["cards_with_text"], 1553)
        self.assertEqual(readings["compile"], {"complete": 1553, "partial": 0, "unmatched": 0})
        self.assertEqual(readings["exec_gap_cards"], 0)
        self.assertEqual(readings["exec_rows"], 1553)
        self.assertEqual(readings["units_supported"], readings["units"])
        self.assertEqual(readings["no_effect_units"], 93)
        self.assertEqual(readings["turn_manifest"], 959)

    def test_evidence_index_all_exist(self):
        self.assertTrue(self.payload["evidence_index"])
        missing = [row for row in self.report["evidence_index"] if not row["exists"]]
        self.assertEqual(missing, [], "证据索引里的路径必须存在：%s" % missing)

    def test_limits_are_explicit(self):
        limits = "\n".join(self.report["limits"])
        for token in ("officially_verified", "CKB", "W-27", "W-29", "W-30", "W-31",
                      "unresolved", "219"):
            self.assertIn(token, limits)

    def test_gaps_are_listed(self):
        gaps = self.report["gaps"]
        self.assertGreater(gaps["open_total"], 0)
        self.assertTrue(gaps["w_order_items"])
        self.assertEqual(self.report["library_unresolved"]["count"], 13)

    def test_markdown_contains_sections(self):
        for heading in ("双尺读数", "缺口与承接", "证据索引", "限制", "回滚"):
            self.assertIn("## ", self.text)
            self.assertIn(heading, self.text)
        self.assertIn("1553", self.text)

    def test_report_is_deterministic(self):
        again = cr.build()
        # 平台承接计数随轮次变化（不属确定性输入）；确定性只钉卡池/审计读数。
        self.assertEqual(again["readings"], self.report["readings"])
        self.assertEqual(again["evidence_index"], self.report["evidence_index"])
        self.assertIn("open_total", again["gaps"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
