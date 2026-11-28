"""L2 收口证据回归（轮 374：0020/0021/0029 逐条验收）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "collab-system" / "platform"))

import l2_completion_index as l2  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "l2-completion-374.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-L2子项收口-374.md"


class L2CompletionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.rows = {row["id"]: row for row in cls.payload["items"]}

    def test_three_items_done_with_evidence(self):
        for iid in ("ITEM-0020", "ITEM-0021", "ITEM-0029"):
            with self.subTest(item=iid):
                row = self.rows[iid]
                self.assertEqual(row["status"], "完成")
                self.assertTrue(row["points"])
                for point in row["points"]:
                    self.assertTrue(point["evidence"], point)
                self.assertTrue(row["tests"])

    def test_only_0031_remains(self):
        self.assertEqual(self.payload["remaining_l2"], [])  # 0031 已按 bot 验收完成（轮 376）

    def test_dual_rulers_unchanged(self):
        rulers = self.payload["dual_rulers"]
        self.assertEqual(rulers["compile_complete"], 1553)
        self.assertEqual(rulers["compile_partial"], 0)
        self.assertEqual(rulers["compile_unmatched"], 0)
        self.assertEqual(rulers["unwired_total"], 0)
        self.assertEqual(rulers["turn_manifest"], 959)

    def test_live_registry_matches(self):
        import core
        items = {row["id"]: row for row in core.registry()}
        for iid in ("ITEM-0020", "ITEM-0021", "ITEM-0029"):
            self.assertEqual(items[iid]["status"], "完成")
        self.assertEqual(items["ITEM-0031"]["status"], "完成")
        # 轮 419：ITEM-0091 已按逐条验收 4/4 通过置完成（此前该行是「进行中」，
        # 而登记册与平台缓存不同步；轮 419 的 item.verdict 使两处一致）。
        self.assertEqual(items["ITEM-0091"]["status"], "完成",
                         "ITEM-0091 轮 419 收口：4/4 通过、开放承接 0")

    def test_doc_exists(self):
        text = DOC.read_text(encoding="utf-8")
        for iid in ("ITEM-0020", "ITEM-0021", "ITEM-0029"):
            self.assertIn(iid, text)
        self.assertIn("剩余未完成 L2 子项：无", text)

    def test_build_is_deterministic(self):
        again = l2.build()
        self.assertEqual(again["remaining_l2"], self.payload["remaining_l2"])
        self.assertEqual(again["dual_rulers"], self.payload["dual_rulers"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
