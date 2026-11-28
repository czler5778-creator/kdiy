# -*- coding: utf-8 -*-
"""轮 423：孤儿数据处置表（ITEM-0097）回归。

判据：
  1. 规则可解释：五类建议都能被构造出的行命中（archive/rollback/archive_after_review/review_keep/review_delete）；
  2. 组聚合守恒：各组 files 之和 == 总 files；各组 bytes 之和 == 总 bytes；
  3. 处置表与盘点产物一致：总 files/bytes 等于 `artifacts/audit/data-inventory-423.json` 的 orphan_candidate 计数与体积
     （若盘点产物不存在则跳过并注明）；
  4. 只给建议不动手：产物里没有任何"已移动/已删除"字段，limits 明确写"必须人工确认"。

跑：python -X utf8 tools/sim/test_sim_orphan_disposition_423.py
"""
import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import data_inventory  # noqa: E402
import orphan_disposition  # noqa: E402


class RuleTests(unittest.TestCase):
    def test_actions_cover_five_cases(self):
        cases = [
            ({"path": "artifacts/archive/scratch/r253/x.json", "bytes": 10}, "keep_archive"),
            ({"path": "artifacts/sim/upgrade-219-backup-old/x.json", "bytes": 10}, "keep_rollback"),
            ({"path": "artifacts/mechanics/item0017-before/x.json", "bytes": 10}, "keep_rollback"),
            ({"path": "artifacts/sim/some-run/x.json", "bytes": 10}, "archive_after_review"),
            ({"path": "artifacts/mechanics/notes/x.json", "bytes": 10}, "review_keep"),
            ({"path": "artifacts/a/b/x.tmp", "bytes": 10}, "review_delete"),
        ]
        for row, expected in cases:
            with self.subTest(path=row["path"]):
                self.assertEqual(orphan_disposition.action_for(row), expected)

    def test_grouping_conserves_totals(self):
        rows = [{"path": "artifacts/sim/run-a/one.json", "bytes": 100, "category": "orphan_candidate"},
                {"path": "artifacts/sim/run-a/two.json", "bytes": 200, "category": "orphan_candidate"},
                {"path": "artifacts/mechanics/notes/three.json", "bytes": 300, "category": "orphan_candidate"},
                {"path": "artifacts/mechanics/notes/four.json", "bytes": 400, "category": "orphan_candidate"}]
        with mock.patch.object(data_inventory, "scan", lambda: rows):
            report = orphan_disposition.build()
        self.assertEqual(report["totals"]["files"], 4)
        self.assertEqual(report["totals"]["bytes"], 1000)
        self.assertEqual(sum(group["files"] for group in report["groups"]), 4)
        self.assertEqual(sum(group["bytes"] for group in report["groups"]), 1000)
        self.assertEqual(report["result"], "PASS")

    def test_advice_only(self):
        rows = [{"path": "artifacts/sim/run-a/one.json", "bytes": 100, "category": "orphan_candidate"}]
        with mock.patch.object(data_inventory, "scan", lambda: rows):
            report = orphan_disposition.build()
        text = json.dumps(report, ensure_ascii=False)
        self.assertNotIn("moved", text)
        self.assertNotIn("deleted_files", text)
        self.assertTrue(any("人工确认" in limit for limit in report["limits"]))
        self.assertTrue(report["next_step"])


class ArtifactTests(unittest.TestCase):
    def test_artifact_bound_to_inventory_snapshot(self):
        """处置表绑定它依据的盘点快照：盘点重跑后不重出 → 红（防止拿旧建议当真）。

        不再与"现场扫描"比：处置表是**建议快照**，允许在两次盘点之间保持不变；
        它必须明确写出所依据的 `inventory_sha256`，且与当前盘点产物一致。
        """
        inventory_path = ROOT / "artifacts/audit/data-inventory-423.json"
        disposition_path = ROOT / "artifacts/audit/orphan-disposition-423.json"
        if not (inventory_path.exists() and disposition_path.exists()):
            self.skipTest("盘点/处置产物尚未生成")
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
        disposition = json.loads(disposition_path.read_text(encoding="utf-8"))
        self.assertEqual(disposition.get("inventory_sha256"), inventory.get("inventory_sha256"),
                         "处置表依据的盘点快照已变：重跑 data_inventory.py --write 后再跑 orphan_disposition.py --write")
        orphan = inventory["summary"]["by_category"].get("orphan_candidate") or {}
        self.assertEqual(disposition["totals"]["files"], orphan.get("count"))
        self.assertEqual(disposition["totals"]["bytes"], orphan.get("bytes"))
        self.assertIn(disposition["result"], ("PASS", "FAIL"))
        self.assertTrue(disposition["rules"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
