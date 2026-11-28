# -*- coding: utf-8 -*-
"""提问门禁回归：已答问题必须被 ask_guard 命中，禁止重复向所有者提问。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import ask_guard  # noqa: E402
import owner_question_gate  # noqa: E402


class OwnerQuestionGateTests(unittest.TestCase):
    def test_gate_passes(self):
        payload = owner_question_gate.run()
        self.assertEqual(payload["result"], "PASS")
        for row in payload["cases"]:
            self.assertTrue(row["ok"], row)

    def test_air_ground_incident_is_caught(self):
        hits = ask_guard.search("陆军能否攻击空军？支援阵线豁免范围？c6n 反制无法触发的时点？")
        self.assertIn("DOC-R67-空地基线与-c6n", {h["id"] for h in hits})

    def test_answered_question_blocks_repeat(self):
        hits = [h for h in ask_guard.search("同名多张随机取一张吗？取牌后洗切吗？")
                if h["status"] == "answered"]
        self.assertTrue(hits, "已答问题必须命中，禁止再问")

    def test_regression_file_is_valid(self):
        data = json.loads((ROOT / "data" / "rules" / "owner-question-regressions.json")
                          .read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["questions"]), 3)
        for case in data["questions"]:
            self.assertTrue(case["expected_answered"], case["id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
