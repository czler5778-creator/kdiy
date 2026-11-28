# -*- coding: utf-8 -*-
"""轮 423：verify_learning 的"文档化跳过"机制回归（ITEM-0096-BROWSER-TEST-RED）。

背景：`test_understanding.cjs` 与 `test_browser.cjs` 已红（浏览器用例），修好前不能让整条链
永远红，也不能让它们悄悄消失。机制：`--skip <脚本名>` 只允许跳过**已登记**的红用例，
跳过项与原因写进回执 `skipped`，且非跳过脚本必须全绿才记 PASS。

判据：
  1. `run(skip=...)` 把跳过项写进 rows 之外的 `skipped`，带 reason；
  2. 跳过全部时 result=PASS（因为"没有非跳过脚本失败"），但 `skipped` 非空、`skip_disclosure` 明确写"跳过不等于通过"；
  3. 非跳过脚本失败时 result=FAIL（跳过不能掩盖别的失败）；
  4. 生产回执 `artifacts/learning/verification.json` 当前带 `skipped` + `skip_disclosure`，且跳过原因指向工作项。

跑：python -X utf8 tools/sim/test_sim_verify_learning_skip_423.py
"""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mvp"))
sys.path.insert(0, str(ROOT / "tools" / "deck_rules"))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))

import verify_learning  # noqa: E402


class _FakeCompleted:
    def __init__(self, returncode):
        self.returncode = returncode
        self.stdout = ""
        self.stderr = ""


class SkipMechanismTests(unittest.TestCase):
    def _run(self, returncode=0, skip=()):
        with tempfile.TemporaryDirectory() as folder:
            art = pathlib.Path(folder)
            with mock.patch.object(verify_learning, "ART", art), \
                    mock.patch.object(verify_learning.subprocess, "run",
                                      lambda *args, **kwargs: _FakeCompleted(returncode)):
                code = verify_learning.run(skip=skip)
            receipt = json.loads((art / "verification.json").read_text(encoding="utf-8"))
        return code, receipt

    def test_skip_records_reason_and_disclosure(self):
        code, receipt = self._run(returncode=0, skip=["test_understanding.cjs", "test_browser.cjs"])
        self.assertEqual(code, 0)
        self.assertEqual(receipt["result"], "PASS")
        skipped = {row["script"]: row["reason"] for row in receipt["skipped"]}
        self.assertEqual(set(skipped), {"test_understanding.cjs", "test_browser.cjs"})
        self.assertTrue(all("ITEM-0096-BROWSER-TEST-RED" in reason for reason in skipped.values()))
        self.assertIn("跳过不等于通过", receipt["skip_disclosure"])
        self.assertEqual(len(receipt["runs"]), len(verify_learning.SCRIPTS) - 2)

    def test_skip_all_still_pass_but_disclosed(self):
        code, receipt = self._run(returncode=0, skip=list(verify_learning.SCRIPTS))
        self.assertEqual(code, 0)
        self.assertEqual(len(receipt["skipped"]), len(verify_learning.SCRIPTS))
        self.assertEqual(receipt["runs"], [])
        self.assertIn("skip_disclosure", receipt)

    def test_skip_cannot_hide_other_failures(self):
        code, receipt = self._run(returncode=1, skip=["test_browser.cjs"])
        self.assertEqual(code, 1)
        self.assertEqual(receipt["result"], "FAIL")

    def test_production_receipt_discloses_skips(self):
        receipt = json.loads((ROOT / "artifacts/learning/verification.json").read_text(encoding="utf-8"))
        self.assertIn("skipped", receipt)
        self.assertIn("skip_disclosure", receipt)
        for row in receipt["skipped"]:
            with self.subTest(script=row["script"]):
                self.assertIn("known-red", row["reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
