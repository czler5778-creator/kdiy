"""W-09 旧承接复核回归（轮 359）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "collab-system" / "platform"))

import review_legacy_followups as rlf  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "legacy-followup-review-359.json"


class LegacyFollowupReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))

    def test_review_covers_all_open_records(self):
        self.assertEqual(self.payload["open_before"], 95)
        counts = self.payload["counts"]
        self.assertEqual(sum(counts.values()), 95)
        self.assertEqual(counts["stale_superseded"], 26)
        self.assertEqual(counts["order_item_keep"] + counts["ckb_excluded_keep"], 17)

    def test_stale_records_resolved_with_evidence(self):
        import followups
        records = {r["id"]: r for r in followups.load(ROOT)["records"]}
        for rid in self.payload["resolved_ids"]:
            with self.subTest(rid=rid):
                self.assertEqual(records[rid]["status"], "resolved")
                self.assertTrue(records[rid].get("resolution_evidence"))
        self.assertEqual(len(self.payload["resolved_ids"]), 26)

    def test_reviewed_records_are_marked_and_open(self):
        import followups
        records = {r["id"]: r for r in followups.load(ROOT)["records"]}
        for rid in self.payload["reviewed_ids"]:
            with self.subTest(rid=rid):
                status = records[rid]["status"]
                self.assertIn(status, ("open", "resolved"))
                if status == "resolved":
                    self.assertTrue(records[rid].get("resolution_evidence"))
                else:
                    self.assertIn("W-09 复核", records[rid]["next_action"])

    def test_no_stale_records_remain(self):
        again = rlf.build(apply=False, write_artifact=False)
        stale = [r["id"] for r in again["rows"] if r["category"] == "stale_superseded"]
        self.assertEqual(stale, [], "复核后不应再有阶段读数类过时记录")

    def test_order_items_and_ckb_are_preserved(self):
        rows = self.payload["rows"]
        order_ids = [r["id"] for r in rows if r["category"] == "order_item_keep"]
        ckb_ids = [r["id"] for r in rows if r["category"] == "ckb_excluded_keep"]
        self.assertTrue(all(rid.startswith("ITEM-0091-W") for rid in order_ids))
        # CKB 类按关键词判定（W25a 属顺序表 W 项，按 S1 保留在 order_item_keep）
        self.assertIn("ITEM-0091-FULL-POOL-ROUTE", ckb_ids)
        self.assertIn("ITEM-0091-W25a", order_ids)
        self.assertEqual(len(order_ids), 15)


if __name__ == "__main__":
    unittest.main(verbosity=2)
