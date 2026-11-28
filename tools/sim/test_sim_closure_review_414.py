# -*- coding: utf-8 -*-
"""收口复核（轮 419 修订）：承接分类与结论。

判据（轮 419 更新，理由：ITEM-0091 已按逐条验收 4/4 通过置完成、5 条开放承接按证据 resolved）：
  1. 所有仍开放承接都被分类（unclassified 为空）；结果为 SCOPE_COMPLETE_WITH_EXTERNAL_BLOCKERS
     （本地待执行 0、本地完成待载体 0——承运载体已在轮 419 按证据关闭）；
  2. 目标范围内只剩**不属于 ITEM-0091 验收**的外部输入：ITEM-0040 真实发送授权；依赖 5 条属 ITEM-0012 自身范围；
  3. 目标范围状态与事实一致：0033/0034/W66/0091 完成；W53/W55/W67/DRAW/REAA 已按证据解决；
     0040 待授权、0012 点③未复验；
  4. 两尺/manifest/证据索引与 readiness 审计一致，工件与文档已生成；
  5. 限制句（客户端未核、规范为本项目明文规范）必须留在报告里。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "collab-system" / "platform"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import closure_review_414 as review  # noqa: E402

ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/closure-review-414.json"
DOC = ROOT / "docs/tasks/2026-10-25-ITEM-0091-轮414-收口复核.md"


class ClosureReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = review.run_all(write=True)

    def test_every_gap_classified(self):
        self.assertEqual(self.report["result"], "SCOPE_COMPLETE_WITH_EXTERNAL_BLOCKERS")
        self.assertEqual(self.report["unclassified_gaps"], [])
        self.assertEqual(self.report["local_work_pending"], [])
        counts = self.report["counts"]
        self.assertEqual(counts["local_work_done_carrier"], 0,
                         "轮 419：W53/W55 已按证据 resolved，不再需要载体")
        # 轮 421：ITEM-0040 完成后外部输入类清零（此前 1 条＝0040 真实发送授权）
        self.assertEqual(counts["external_input_required"], 0)
        # 轮 422：0012 的专业化承接也已按证据 resolved 并置完成 ⇒ 目标范围内无开放承接
        self.assertEqual(counts["dependency_item"], 0)
        self.assertEqual(counts["local_work_done_carrier"], 0)
        self.assertEqual(counts["local_work_pending"], 0)

    def test_no_0091_carrier_left_open(self):
        """轮 419：0091 的 5 条承接全部 resolved，任何「已完成工作但保留 open」的载体都必须消失。"""
        classified = self.report["classified_gaps"]
        for gone in ("ITEM-0091-W53", "ITEM-0091-W55", "ITEM-0091-W67",
                     "ITEM-0091-DRAW-NAMED-UNSTATED", "ITEM-0091-REAA-DECRYPT-ASK"):
            self.assertNotIn(gone, classified, "%s 应已 resolved" % gone)
        self.assertTrue(all(not gap_id.startswith("ITEM-0091-")
                            for gap_id in classified),
                        "ITEM-0091 不应再有任何开放承接")

    def test_no_external_blocker_left(self):
        # 轮 421：ITEM-0040 已完成真实模型联调并置完成 ⇒ 目标范围内外部阻塞清零
        blockers = set(self.report["blockers_for_objective"])
        self.assertEqual(blockers, set(), "目标范围内不应再有外部阻塞承接")
        self.assertEqual(self.report["counts"]["external_input_required"], 0)

    def test_objective_scope_matches_facts(self):
        scope = self.report["objective_scope"]
        self.assertIn("完成", scope["ITEM-0033"])
        self.assertIn("完成", scope["ITEM-0034"])
        self.assertIn("完成", scope["W66"])
        self.assertIn("完成", scope["ITEM-0091"])
        self.assertIn("已按证据解决", scope["W53"])
        self.assertIn("已按证据解决", scope["W55"])
        self.assertIn("已按证据解决", scope["W67"])
        self.assertIn("已按证据解决", scope["DRAW-NAMED"])
        self.assertIn("已按证据解决", scope["REAA"])
        self.assertIn("完成", scope["ITEM-0040"])
        self.assertIn("已补齐并收口", scope["ITEM-0012 点③"])
        self.assertIn("完成", scope["ITEM-0012 点③"])

    def test_limits_keep_the_unverified_sentence(self):
        joined = "；".join(self.report["limits"])
        self.assertIn("客户端未核", joined, "「以公告为准、客户端未核」这句不得删除")
        self.assertIn("本项目明文规范", joined)

    def test_rulers_and_indices(self):
        self.assertEqual(self.report["rulers"]["compile"],
                         {"complete": 1553, "partial": 0, "unmatched": 0})
        self.assertEqual(self.report["rulers"]["receipt"]["play_and_resolve"], 476)
        self.assertEqual(self.report["rulers"]["manifest"], 959)
        self.assertEqual(self.report["evidence_index"]["missing"], [])
        self.assertEqual(self.report["combos"]["db_verified"], 13)

    def test_artifact_and_doc(self):
        saved = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(saved["round"], 419)
        self.assertEqual(saved["unclassified_gaps"], [])
        self.assertTrue(DOC.exists())
        self.assertIn("收口复核", DOC.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
