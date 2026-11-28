# -*- coding: utf-8 -*-
"""轮 423：备份恢复演练（ITEM-0097-BACKUP-RESTORE-DRILL）回归。

判据：
  1. 演练产物存在且 summary 三项全 true（归档备份可复制、可读、与 219 基线一致）；
  2. 归档备份文件确实存在，且 sqlite integrity_check=ok、卡数=1646；
  3. 归档清单（backup-retention-423.json）的 moved 条目 from 已不在、to 存在（可回滚语义）；
  4. 演练全程不写主库：主库 sha256 与演练记录里的 live 基线一致（未改动）。

跑：python -X utf8 tools/sim/test_sim_backup_restore_drill_423.py
"""
import hashlib
import json
import pathlib
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))
import domain  # noqa: E402  事实唯一来源

ARTIFACT = ROOT / "artifacts" / "audit" / "backup-restore-drill-423.json"
RETENTION = ROOT / "artifacts" / "audit" / "backup-retention-423.json"
ARCHIVE = ROOT / "artifacts" / "archive" / "db" / "upgrade_backup"
CURRENT_PROFILE = ROOT / "data" / "rules" / "kards-v219.json"


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


class RestoreDrillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(ARTIFACT.read_text(encoding="utf-8"))

    def test_summary_all_green(self):
        summary = self.report["summary"]
        self.assertGreaterEqual(summary["archived_backups"], 1)
        self.assertTrue(summary["all_restore_equal"], summary)
        self.assertTrue(summary["all_readable"], summary)
        self.assertTrue(summary["all_match_live_baseline"], summary)

    def test_archived_backups_are_readable(self):
        files = sorted(ARCHIVE.rglob("*.sqlite3"))
        self.assertGreaterEqual(len(files), 1)
        for path in files:
            with self.subTest(file=path.name):
                con = sqlite3.connect(str(path))
                try:
                    self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(con.execute("SELECT count(*) FROM cards").fetchone()[0],
                                     domain.PINS["cards"])
                finally:
                    con.close()

    def test_retention_moved_entries_are_consistent(self):
        log = json.loads(RETENTION.read_text(encoding="utf-8"))
        for row in log["moved"]:
            with self.subTest(to=row["to"]):
                self.assertFalse((ROOT / row["from"]).exists(), "源应已移走")
                self.assertTrue((ROOT / row["to"]).exists(), "归档目标应存在")

    def test_live_baseline_untouched(self):
        active = sorted((ROOT / "data" / "cards").glob("official-*.sqlite3"))
        self.assertEqual(len(active), 1, "当前官方物理库必须唯一")
        profile = json.loads(CURRENT_PROFILE.read_text(encoding="utf-8"))
        self.assertEqual(sha(active[0]), profile["catalog_sha256"],
                         "当前主库必须与版本配置绑定")
        record = next(row for row in self.report["items"] if row["archive"])
        archived = ROOT / record["archive"]
        self.assertTrue(archived.exists())
        self.assertEqual(sha(archived), record["archive_sha256"])
        self.assertEqual(record["restored_sha256"], record["archive_sha256"])
        self.assertTrue(record["matches_live_baseline"],
                        "演练当时的基线匹配结果必须保留")


if __name__ == "__main__":
    unittest.main(verbosity=2)
