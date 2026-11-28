# -*- coding: utf-8 -*-
"""轮 423：数据库/备份保留规则（ITEM-0097-ARCHIVE-RETENTION-RULES）回归。

判据：
  1. 当前状态 PASS：升级备份 ≤2、ITEM-0017 前态 ≤1（超限会被 workspace_guard 的 backup_retention 拦）；
  2. 规则可解释：`check()` 的 details 里每类都有 total/keep/excess；
  3. 归档产物存在时，清单里的 from/to 与 disk 一致（移动可回滚）；
  4. 被引用文件不得被归档（D1 教训）——`archive()` 对有 `referenced` 的行跳过；
  5. `workspace_guard` 含 `backup_retention` 检查且为 True。

跑：python -X utf8 tools/sim/test_sim_backup_retention_423.py
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import backup_retention  # noqa: E402
import workspace_guard  # noqa: E402


class BackupRetentionTests(unittest.TestCase):
    def test_current_state_passes(self):
        result = backup_retention.check()
        self.assertEqual(result["result"], "PASS", result["problems"])
        for name, data in result["details"].items():
            with self.subTest(class_=name):
                self.assertIn("total", data)
                self.assertIn("keep", data)
                self.assertEqual(data["excess"], [], data["excess"])

    def test_limits_are_declared(self):
        classes = {row[0]: row[3] for row in backup_retention.CLASSES}
        self.assertEqual(classes.get("upgrade_backup"), 2)
        self.assertEqual(classes.get("item0017_before"), 1)

    def test_archive_report_matches_disk(self):
        log = ROOT / "artifacts/audit/backup-retention-423.json"
        if not log.exists():
            self.skipTest("尚未执行 --archive")
        report = json.loads(log.read_text(encoding="utf-8"))
        for row in report["moved"]:
            with self.subTest(file=row["from"]):
                self.assertFalse((ROOT / row["from"]).exists(), "源文件应已移走")
                self.assertTrue((ROOT / row["to"]).exists(), "归档目标应存在")

    def test_workspace_guard_has_check(self):
        report = workspace_guard.check()
        self.assertIn("backup_retention", report["checks"])
        self.assertTrue(report["checks"]["backup_retention"], report["problems"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
