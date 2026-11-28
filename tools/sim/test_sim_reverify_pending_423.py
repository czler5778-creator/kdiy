# -*- coding: utf-8 -*-
"""轮 423：21 项「待验证」重验表（ITEM-0096-RETIRED-STATUS-BACKLOG）回归。

判据：
  1. 恰好覆盖当前全部「待验证」项（不写死 21，按登记册现状取），每项都有验收点数与状态；
  2. 状态词只允许 verifier_pass / verifier_fail / mapped_not_run / no_confirmed_verifier，
     且 **verifier_pass 不得被解释成"验收通过"**（产物里 coverage 必须仍是 unverified）；
  3. 每项都能定位到候选验证器（locate_candidates 非空），否则说明关键词表失效；
  4. 实跑机制可用：用一条确定成功的命令验证 `run_one` 记录 exit 0 与末行；
  5. 已确认映射里的路径都必须真实存在。

跑：python -X utf8 tools/sim/test_sim_reverify_pending_423.py   （只做定位，不实跑重活）
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import reverify_pending  # noqa: E402


class ReverifyTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = reverify_pending.report(run=False, locate_only=True)
        cls.items = {row["item"]: row for row in cls.report["items"]}

    def test_covers_every_pending_item(self):
        pending = reverify_pending.pending_items()
        self.assertEqual(set(self.items), {item["id"] for item in pending})
        self.assertEqual(len(self.items), len(pending))

    def test_statuses_and_coverage_discipline(self):
        allowed = {"verifier_pass", "verifier_fail", "mapped_not_run", "no_confirmed_verifier"}
        for ident, row in self.items.items():
            with self.subTest(item=ident):
                self.assertIn(row["status"], allowed)
                self.assertEqual(row["coverage"], "unverified",
                                 "验证器通过不等于验收点通过，coverage 必须保持 unverified")
                self.assertGreaterEqual(row["acceptance_points"], 1)

    def test_every_item_has_candidates(self):
        for ident, row in self.items.items():
            with self.subTest(item=ident):
                self.assertTrue(row["locate_candidates"], "关键词定位失败：%s" % ident)

    def test_confirmed_paths_exist(self):
        for ident, paths in reverify_pending.CONFIRMED.items():
            if ident not in self.items:
                continue
            for rel in paths:
                with self.subTest(item=ident, path=rel):
                    self.assertTrue((ROOT / rel).exists(), "确认映射指向不存在的文件：%s" % rel)

    def test_run_one_mechanism(self):
        fast = reverify_pending.run_one("tools/mechanics/workspace_guard.py")
        self.assertEqual(fast["exit_code"], 0, fast)
        self.assertTrue(fast["tail"])

    def test_status_meaning_documented(self):
        meaning = self.report["status_meaning"]
        for status in ("verifier_pass", "verifier_fail", "mapped_not_run", "no_confirmed_verifier"):
            self.assertIn(status, meaning)
        self.assertIn("不代表", meaning["verifier_pass"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
