# -*- coding: utf-8 -*-
"""轮 413／419 回归：ITEM-0091 收口就绪审计（现行两尺/证据索引/开放承接/依赖/组合计数）。

判据（轮 419 更新，理由：ITEM-0091 已按逐条验收 4/4 通过置完成）：
  1. 两尺与轮次读数同源（编译 1553/0/0、回执 1553/476/236、manifest 959）；
  2. 证据索引 19+ 项全部存在（缺失 0），每条带 sha256；
  3. 本案项**完成**后不得残留开放阻塞承接：ITEM-0091 的开放阻塞承接为空集；
     仍 open 的阻塞承接只剩不属于本项验收的 ITEM-0040（外部授权）；
  4. 依赖状态：0031/0033/0034/0039/0044 完成、0040 待评估、0012 保留历史状态值；
  5. 验收点覆盖口径翻转：完成项的四个验收点**都不得有**开放阻塞承接，
     且 4/4 均已通过（判据与平台 `followups.audit` 同源）；
  6. CKB 13 组合全部 verified。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "collab-system" / "platform"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import acceptance_readiness_413 as audit  # noqa: E402

ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/acceptance-readiness-413.json"
DOC = ROOT / "docs/tasks/2026-10-25-ITEM-0091-收口就绪-413.md"


class AcceptanceReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = audit.run_all(write=True)

    def test_pins_match_current_rulers(self):
        pins = self.report["pins"]
        self.assertEqual(pins["compile"], {"complete": 1553, "partial": 0, "unmatched": 0})
        self.assertEqual(pins["receipt"]["included"], 1553)
        self.assertEqual(pins["receipt"]["play_and_resolve"], 476)
        self.assertEqual(pins["receipt"]["deploy_wired"], 236)
        self.assertEqual(pins["manifest"], 959)

    def test_evidence_index_complete(self):
        self.assertEqual(self.report["missing_evidence"], [])
        self.assertGreaterEqual(len(self.report["evidence_index"]), 19)
        for row in self.report["evidence_index"]:
            self.assertTrue(row["exists"], row["path"])
            self.assertEqual(len(row["sha256"]), 64)

    def test_open_gaps_reflect_platform(self):
        ids = {gap["id"] for gap in self.report["open_gaps"]}
        # 轮 419：5 条 0091 承接已按证据 resolved ⇒ 不再出现在开放阻塞集合里
        for gone in ("ITEM-0091-W53", "ITEM-0091-W55", "ITEM-0091-DRAW-NAMED-UNSTATED",
                     "ITEM-0091-REAA-DECRYPT-ASK", "ITEM-0091-W67", "ITEM-0091-W66"):
            self.assertNotIn(gone, ids, "%s 应已 resolved" % gone)
        self.assertEqual({gap["id"] for gap in self.report["open_gaps"]
                          if gap["item_id"] == "ITEM-0091"}, set(),
                         "完成项不得残留开放阻塞承接")
        # 轮 421：ITEM-0040 已完成真实模型联调并置完成 ⇒ 其承运载体已 resolved，不再出现在开放集合里
        self.assertNotIn("ITEM-0040-STRATEGY-CHECKLIST", ids, "0040 载体应已 resolved")
        self.assertEqual({gap["id"] for gap in self.report["open_gaps"]
                          if gap["item_id"] == "ITEM-0040"}, set(),
                         "完成项不得残留开放阻塞承接")
        self.assertEqual(self.report["item_status"], "完成")
        self.assertEqual(self.report["result"], "COMPLETE")

    def test_dependency_statuses(self):
        deps = self.report["dependencies"]
        for ident in ("ITEM-0031", "ITEM-0033", "ITEM-0034", "ITEM-0039", "ITEM-0044"):
            self.assertEqual(deps[ident]["status"], "完成", ident)
        self.assertEqual(deps["ITEM-0040"]["status"], "完成",
                         "轮 421：ITEM-0040 已按逐条验收 3/3 通过")
        # 轮 422：ITEM-0012 已按逐条验收 3/3 通过置完成（此前是历史「待验证」值）
        self.assertEqual(deps["ITEM-0012"]["status"], "完成")

    def test_point_coverage_and_combos(self):
        coverage = self.report["point_coverage"]
        # 口径翻转（轮 419）：完成项的每个验收点都**不得**再有开放阻塞承接
        for point in ("1", "2", "3", "4"):
            self.assertEqual(coverage[point], [],
                             "完成项验收点 %s 不应再有开放阻塞承接" % point)
        self.assertEqual(self.report["accepted_points"], [1, 2, 3, 4],
                         "逐条验收 4/4 通过（平台 verdict 记录）")
        combos = self.report["combos"]
        self.assertEqual(combos["specs"], combos["verified"])
        self.assertEqual(combos["db_verified"], 13)

    def test_artifact_and_doc_written(self):
        saved = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(saved["round"], 419)
        self.assertFalse(saved["missing_evidence"])
        self.assertTrue(DOC.exists())
        self.assertIn("收口就绪", DOC.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
