"""219 回滚演练回归（轮 375，所有者授权 Q-20261022-01）。"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "mechanics"))
import domain  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "rollback-drill-375.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-219回滚演练-375.md"


class RollbackDrillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.phases = {row["phase"]: row for row in cls.payload["phases"]}

    def test_authorization_recorded(self):
        self.assertIn("Q-20261022-01", self.payload["authorized_by"])
        self.assertIn("回滚", self.payload["authorized_by"])

    def test_rollback_effective(self):
        self.assertTrue(self.payload["verdict"]["rollback_effective"])
        phase = self.phases["rollback_218"]
        self.assertEqual(phase["consumer_version"], 218)
        self.assertEqual(phase["layout_version"], 218)
        self.assertEqual(phase["facts"], {"cards": domain.PINS["cards"], "order": 636, "countermeasure": 51})
        self.assertIn("kards-v218.json", phase["profile"])

    def test_reapply_effective(self):
        self.assertTrue(self.payload["verdict"]["reapply_effective"])
        phase = self.phases["reapplied_219"]
        self.assertEqual(phase["consumer_version"], 219)
        self.assertEqual(phase["layout_version"], 219)
        self.assertEqual(phase["facts"], {"cards": domain.PINS["cards"], "order": 637, "countermeasure": 50})
        self.assertIn("kards-v219.json", phase["profile"])

    def test_hashes_restored_except_timestamp(self):
        verdict = self.payload["verdict"]
        self.assertTrue(verdict["db_bytes_restored"])
        self.assertTrue(verdict["profile_semantic_restored"])
        self.assertFalse(verdict["profile_bytes_restored"])
        self.assertTrue(verdict["hashes_restored"])
        diff = self.payload["reapply_profile_diff"]
        self.assertEqual(diff["content_diff_keys"], [])
        self.assertTrue(diff["only_timestamp"])

    def test_commands_exit_zero(self):
        self.assertEqual(self.payload["commands"]["rollback"]["exit"], 0)
        self.assertEqual(self.payload["commands"]["reapply"]["exit"], 0)

    def test_current_state_is_219(self):
        consumer = json.loads((ROOT / "data/provenance/consumer.json").read_text(encoding="utf-8"))
        self.assertEqual(consumer["game_version"], 219)
        # 轮 419：派生 219 已启用（6 条英文按官方公告落定）⇒ release 不再是官方 8f2b，
        # 而是派生 1af6add9；"当前是 219" 的判据是 game_version＋备份仍在，而不是某个固定哈希。
        self.assertTrue(consumer["release"].startswith(("8f2b", "1af6add9")),
                        "live consumer 必须是 219 家族的 release（官方基线或派生）")
        backups = list((ROOT / "artifacts/sim/upgrade-219-backup").rglob("*"))
        self.assertTrue(any(p.is_file() for p in backups))

    def test_doc_exists(self):
        text = DOC.read_text(encoding="utf-8")
        for token in ("回滚生效", "重新升级生效", "verified_at", "clean run"):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
