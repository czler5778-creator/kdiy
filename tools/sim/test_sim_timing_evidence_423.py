# -*- coding: utf-8 -*-
"""轮 423：时序 19 条边界本地取证（ITEM-0043 切口）回归。

判据：
  1. 19 条边界的**每条都有状态**（有候选来源 / 四类本地来源确无），不允许空着；
  2. 四类语料真的加载了（所有者报告 ≥70、帮助文章 ≥50、官方公告 ≥1、REAA ≥2）；
  3. "确无"的边界**不得**声称有证据（needs_human_confirm 必须 False）；
  4. 已知有候选的边界必须有命中：TB-01（PLAYER-031 类别优先链）、TB-14（PLAYER-020/021/030 胜负判定）；
  5. 产物写入后可复算：`result=PASS`、summary 计数与边界表一致、limits 非空。

跑：python -X utf8 tools/sim/test_sim_timing_evidence_423.py
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import timing_evidence  # noqa: E402


class TimingEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = timing_evidence.report()
        cls.rows = {row["id"]: row for row in cls.report["boundaries"]}

    def test_result_and_checks(self):
        self.assertEqual(self.report["result"], "PASS", self.report["checks"])
        for key, value in self.report["checks"].items():
            with self.subTest(check=key):
                self.assertTrue(value, key)

    def test_boundaries_all_statused(self):
        import domain
        expected = domain.PINS["timing_boundaries"]
        self.assertEqual(len(self.rows), expected)
        self.assertEqual(len(self.rows), len(set(self.rows)))
        for ident in self.rows:
            self.assertRegex(ident, r"^TB-\d{2}$")
        for ident, row in self.rows.items():
            with self.subTest(boundary=ident):
                self.assertIn(row["status"], ("has_candidate_sources", "no_local_hits"))

    def test_corpora_loaded(self):
        corpora = self.report["corpora"]
        self.assertGreaterEqual(corpora["owner_report"], 70)
        self.assertGreaterEqual(corpora["client_encyclopedia"], 50)
        self.assertGreaterEqual(corpora["official_announcement"], 1)
        self.assertGreaterEqual(corpora["reaa"], 2)

    def test_no_hit_does_not_claim_evidence(self):
        for ident, row in self.rows.items():
            if row["status"] == "no_local_hits":
                with self.subTest(boundary=ident):
                    self.assertFalse(row["needs_human_confirm"])
                    self.assertEqual(row["hits"], [])

    def test_known_boundaries_have_hits(self):
        for ident in ("TB-01", "TB-14"):
            with self.subTest(boundary=ident):
                self.assertEqual(self.rows[ident]["status"], "has_candidate_sources")
                self.assertGreater(self.rows[ident]["hit_count"], 0)

    def test_summary_consistent(self):
        summary = self.report["summary"]
        with_hits = [row for row in self.report["boundaries"]
                     if row["status"] == "has_candidate_sources"]
        without = [row["id"] for row in self.report["boundaries"]
                   if row["status"] == "no_local_hits"]
        self.assertEqual(summary["with_candidate_sources"], len(with_hits))
        self.assertEqual(summary["no_local_hits_ids"], without)
        self.assertEqual(len(summary["no_local_hits_ids"]), summary["no_local_hits"])

    def test_written_artifact(self):
        timing_evidence.main(["--write"])
        import json
        sys.path.insert(0, str(ROOT / "tools" / "mechanics"))
        import domain
        saved = json.loads(timing_evidence.OUT.read_text(encoding="utf-8"))
        self.assertEqual(saved["result"], "PASS")
        self.assertTrue(saved["limits"])
        # 边界条数是 domain 的 pin，不在测试里重写数值
        self.assertEqual(len(saved["boundaries"]), domain.PINS["timing_boundaries"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
