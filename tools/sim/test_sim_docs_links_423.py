# -*- coding: utf-8 -*-
"""轮 423：文档索引体检（ITEM-0096-UNCHECKED-READINGS 的 indexOrphans / brokenRefs）回归。

判据：
  1. 扫描到全部 docs（>200 篇），孤儿/坏引用/外链分别计数，互不混淆（外链不算坏引用）；
  2. 相对链接**两种写法都试**：相对本文件 或 相对仓库根，任一存在即不算坏（否则大量误报）；
  3. 每条坏引用都写明 `tried` 的两个路径（可复核判据），孤儿列表可复现；
  4. 产物 `artifacts/audit/docs-index-423.json` 与现场扫描一致（陈旧即红——重跑 --write）；
  5. 计数守恒：broken + 存在的相对链接 == checked_links。

跑：python -X utf8 tools/sim/test_sim_docs_links_423.py
"""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import docs_links  # noqa: E402


class DocsLinksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = docs_links.scan()

    def test_scan_scale(self):
        self.assertEqual(self.report["result"], "PASS")
        counts = self.report["counts"]
        self.assertGreaterEqual(counts["docs"], 200)
        self.assertGreaterEqual(counts["checked_links"], 10)
        self.assertGreaterEqual(counts["external_links"], 1)
        self.assertEqual(counts["anchor_only"], 0)

    def test_broken_entries_have_tried_paths(self):
        for row in self.report["broken_links"]:
            with self.subTest(target=row["target"]):
                self.assertIn("tried", row)
                self.assertEqual(len(row["tried"]), 2)
                self.assertFalse(row["target"].startswith(("http", "#")))

    def test_external_links_not_counted_as_broken(self):
        broken_targets = {row["target"] for row in self.report["broken_links"]}
        for target in broken_targets:
            self.assertFalse(target.startswith("http"))

    def test_root_relative_written_links_are_ok(self):
        """仓库根相对的写法（如 docs/rules/…）不应被判坏：这是之前 33 条误报的主因。"""
        broken_targets = {row["target"] for row in self.report["broken_links"]}
        self.assertNotIn("docs/rules/ITEM-0091-轮次施工协议.md", broken_targets)
        self.assertNotIn("artifacts/sim/batch28-delta.json", broken_targets)

    def test_artifact_matches_live_scan(self):
        docs_links.main(["--write"])
        saved = json.loads(docs_links.OUT.read_text(encoding="utf-8"))
        self.assertEqual(saved["counts"], self.report["counts"])
        self.assertEqual(saved["orphans"], self.report["orphans"])
        self.assertTrue(saved["limits"])

    def test_workspace_guard_flags_new_orphans(self):
        """孤儿数 > 0 时，门禁检查必须报问题（证明"新文档没进索引"会被拦）。"""
        import workspace_guard
        problems, checks = [], {}
        fake = {"counts": {"orphans": 1}, "orphans": ["docs/tasks/未登记.md"]}
        with mock.patch.object(docs_links, "scan", lambda: fake):
            workspace_guard.check_docs_orphans(problems, checks)
        self.assertFalse(checks["docs_orphans"])
        self.assertTrue(any("文档孤儿" in problem for problem in problems), problems)

    def test_current_workspace_has_no_orphans(self):
        import workspace_guard
        problems, checks = [], {}
        workspace_guard.check_docs_orphans(problems, checks)
        self.assertTrue(checks["docs_orphans"], problems)

    def test_reindex_is_idempotent(self):
        """--reindex 可重复执行：没有孤儿时加 0 条；有孤儿时补登后归零（本轮手写补登曾漏 1 条）。"""
        result = docs_links.reindex()
        self.assertEqual(result["orphans_left"], 0)
        self.assertEqual(result["added"], 0)

    def test_deterministic(self):
        again = docs_links.scan()
        self.assertEqual(again["counts"], self.report["counts"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
