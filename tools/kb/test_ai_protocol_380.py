# -*- coding: utf-8 -*-
"""W-37 AI 查询协议＋评测集回归（轮 380）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))

import ai_protocol  # noqa: E402

CASES = json.loads((ROOT / "data" / "kb" / "ai-eval-cases.json").read_text(encoding="utf-8"))["cases"]


class AiProtocolTests(unittest.TestCase):
    def _run(self, case):
        if "request" in case:
            return ai_protocol.answer_request(case["request"])
        return ai_protocol.answer_question(case["question"])

    def test_eval_cases(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                out = self._run(case)
                self.assertEqual(out["refused"], case["expect_refused"],
                                 (case["id"], out.get("answer")))
                if not case["expect_refused"]:
                    if "expect_level" in case:
                        self.assertEqual(out["capability_level"], case["expect_level"])
                    if "expect_grade" in case:
                        self.assertEqual(out["evidence_grade"], case["expect_grade"])
                    self.assertGreaterEqual(len(out["citations"]),
                                            case.get("min_citations", 1))

    def test_citation_completeness(self):
        for case in CASES:
            if case["expect_refused"]:
                continue
            out = self._run(case)
            self.assertTrue(out["citations"], case["id"])
            for citation in out["citations"]:
                self.assertTrue((ROOT / citation["path"]).exists(), citation["path"])

    def test_no_d_grade_answer(self):
        for case in CASES:
            out = self._run(case)
            if not out["refused"]:
                self.assertIn(out["evidence_grade"], ("A", "B", "C"))

    def test_bad_request_refused(self):
        out = ai_protocol.answer_request({"op": "unknown_op", "args": {}})
        self.assertTrue(out["refused"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
