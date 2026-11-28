# -*- coding: utf-8 -*-
"""W66 回归（轮 411，轮 416 修订）：升级备份/回滚的防污染与可验证性。

轮 416 真实升级演练用 `--refresh-backup` 把旧的污染 219 备份改名留档，并写入**新的 218 原始备份**
（schema2：版本+sha256）。因此本回归不再断言"真实备份必为 legacy"，而断言：
  1. 沙箱受控演练全过（备份→升级→回滚字节往返；同版本重拍拒绝；旧格式/篡改备份拒绝；备份不覆盖）；
  2. 真实备份状态被如实检查：或 usable（且版本=218 原始备份），或 legacy（未刷新）；
  3. `--apply` 在当前 219 上仍被 ALREADY_AT_VERSION 拒绝；已有备份不静默覆盖。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "card_data",
              ROOT / "tools" / "provenance", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import upgrade_release as ur  # noqa: E402
import upgrade_rollback_drill as drill  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "upgrade-rollback-drill-411.json"


class UpgradeBackupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = drill.run_all(write=True)

    def test_drill_passes(self):
        self.assertEqual(self.report["result"], "PASS")
        for name, value in self.report["checks"].items():
            with self.subTest(check=name):
                self.assertTrue(value, name)

    def test_real_backup_state_reported(self):
        info = ur.inspect_backup(ur.BACKUP / "upgrade-219-backup")
        self.assertIn(info["status"], ("usable", "legacy_no_version_no_hash"))
        if info["usable"]:
            # 轮 419：派生 219 启用后 `--refresh-backup` 把备份刷成**官方 219 基线**备份，
            # 它才是"回滚到启用前"的正确落点（此前期望的 218 原始备份是轮 416 的状态）。
            manifest = json.loads((ur.BACKUP / "upgrade-219-backup" / "MANIFEST.json")
                                  .read_text(encoding="utf-8"))
            activation = json.loads(
                (ROOT / "artifacts/sim/full-pool-20261016/derived-219-activation.json")
                .read_text(encoding="utf-8"))
            self.assertEqual(info["version"], 219, "派生 219 的回滚落点是官方 219 基线备份")
            self.assertEqual(manifest.get("version"), 219)
            self.assertEqual(manifest.get("release"), activation["base"]["id"],
                             "备份的 release 必须等于派生 release 的基线")
            self.assertEqual(activation["base"]["unchanged"], True,
                             "启用派生不得改写官方基线文件")

    def test_apply_guard_blocks_pollution(self):
        guard = ur.backup_guard(ROOT, 219)
        self.assertFalse(guard["ok"])
        self.assertEqual(guard["code"], "ALREADY_AT_VERSION")
        existing = ur.existing_backup_guard(ur.BACKUP / "upgrade-219-backup")
        self.assertFalse(existing["ok"])
        self.assertEqual(existing["code"], "BACKUP_EXISTS")

    def test_artifact_matches_run(self):
        saved = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(saved["result"], "PASS")
        self.assertIn("pristine_roundtrip", saved["scenarios"])
        self.assertIn("real_backup", saved)
        self.assertTrue(saved["limits"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
