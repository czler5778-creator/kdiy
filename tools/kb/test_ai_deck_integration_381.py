# -*- coding: utf-8 -*-
"""W-26 组卡/评卡 AI 接入（CKB 证据）回归（轮 381）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))

import ai_deck_integration as ai  # noqa: E402

CODE = "%%43|frmwqDx8;7S85o2wozm;7Wg5zC;5B7Hu4uz"


class AiDeckIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context = ai.deck_context(CODE, "classic")

    def test_deck_context_has_card_levels(self):
        self.assertEqual(self.context["status"], "ok")
        cards = {c["card_id"]: c for c in self.context["cards"]}
        self.assertIn("beriev_be4", cards)
        self.assertEqual(cards["beriev_be4"]["capability_level"], "L1")
        self.assertEqual(cards["beriev_be4"]["evidence_grade"], "A")
        self.assertTrue(cards["beriev_be4"]["roles"])

    def test_deck_context_has_verified_combo(self):
        combos = {c["combo_id"]: c for c in self.context["combos"]}
        self.assertIn("bie4_otk", combos)
        self.assertEqual(combos["bie4_otk"]["capability_level"], "L3")
        self.assertEqual(combos["bie4_otk"]["evidence_grade"], "B")

    def test_citations_exist_on_disk(self):
        self.assertTrue(self.context["citations"])
        for citation in self.context["citations"]:
            self.assertTrue((ROOT / citation["path"]).exists(), citation["path"])

    def test_review_has_evidence_and_no_winrate_claim(self):
        review = ai.answer_deck_review(CODE, "classic", goal="别4 OTK")
        self.assertFalse(review["refused"])
        self.assertIn("证据", review["answer"])
        self.assertIn("不推导胜率", review["answer"])
        for card in review["cards"]:
            self.assertIn("card_id", card)
            self.assertIn("level", card)
            self.assertIn("grade", card)

    def test_deck_question_uses_ckb_combo(self):
        out = ai.answer_deck_question(CODE, "别4 OTK 怎么打？", "classic")
        self.assertFalse(out["refused"])
        self.assertEqual(out["capability_level"], "L3")
        self.assertIn("bie4_otk", out["combos"])
        self.assertTrue(out["citations"])

    def test_unknown_question_refused(self):
        out = ai.answer_deck_question(CODE, "完全不存在的组合怎么打？", "classic")
        self.assertTrue(out["refused"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
