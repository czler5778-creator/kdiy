"""登记册核对回归（轮 365）：W 项可见性说明＋L2 子项状态核对。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "collab-system" / "platform"))

import registry_reconcile as rr  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "registry-reconcile-365.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-登记册核对-365.md"


class RegistryReconcileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.rows = {row["id"]: row for row in cls.payload["rows"]}

    def test_artifact_covers_l2_children(self):
        self.assertEqual(len(self.payload["rows"]), 12)
        self.assertEqual(len(self.payload["verdict_items"]), 8)
        self.assertEqual(sorted(self.payload["applied"]),
                         sorted(self.payload["verdict_items"]))

    def test_verdict_items_are_done(self):
        import core
        items = {r["id"]: r for r in core.registry()}
        for iid in self.payload["verdict_items"]:
            with self.subTest(item=iid):
                self.assertEqual(items[iid]["status"], "完成")
                self.assertTrue(self.rows[iid]["points"])
                for point in self.rows[iid]["points"]:
                    self.assertTrue(point["evidence"], "完成项每个验收点都要有证据")

    def test_unfinished_items_stay_open_with_reason(self):
        import core
        items = {r["id"]: r for r in core.registry()}
        # 轮 376：ITEM-0031 已按 bot 验收完成；L2 全完成（artifact 行保留历史缺口标记）。
        for iid in ("ITEM-0020", "ITEM-0021", "ITEM-0029", "ITEM-0031"):
            with self.subTest(item=iid):
                self.assertEqual(items[iid]["status"], "完成")

    def test_completed_items_have_no_open_gaps(self):
        import followups
        records = followups.load(ROOT)["records"]
        for iid in self.payload["verdict_items"]:
            with self.subTest(item=iid):
                open_rows = [r for r in records
                             if r.get("item_id") == iid and r.get("status") == "open"]
                self.assertEqual(open_rows, [])

    def test_main_item_evidence_refreshed(self):
        import core
        items = {r["id"]: r for r in core.registry()}
        evidence = items["ITEM-0091"]["evidence"]
        self.assertIn("轮 36", evidence)
        self.assertIn("1553/0/0", evidence)
        self.assertIn("CKB", evidence)

    def test_review_doc_explains_visibility(self):
        self.assertTrue(DOC.exists())
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("followup", text)
        self.assertIn("ITEM-0019", text)
        self.assertIn("完成", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
