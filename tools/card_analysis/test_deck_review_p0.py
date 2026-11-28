import unittest
from unittest.mock import patch

from . import deck_review

SAMPLE = "%%38|5ChHjQp2s0zjzq;5Z6wpetFzw;5Bp1p6pczpzs;zi"


class DeckReviewP0Tests(unittest.TestCase):
    def test_role_profile_uses_points_and_primary(self):
        record = {
            "meta_effects": [
                {"verb": "draw", "points": 3.0},
                {"verb": "damage", "points": 1.0},
                {"verb": "damage", "points": 1.0},
            ],
            "roles": ["draw", "removal"],
        }
        profile = deck_review._role_profile(record)
        self.assertEqual(profile["draw"]["points"], 3.0)
        self.assertEqual(profile["removal"]["points"], 2.0)
        self.assertEqual(deck_review._primary_role(profile), "draw")

    def test_grade_letter_boundaries(self):
        self.assertEqual(deck_review._letter(90), "S")
        self.assertEqual(deck_review._letter(85), "A+")
        self.assertEqual(deck_review._letter(80), "A")
        self.assertEqual(deck_review._letter(74), "A-")
        self.assertEqual(deck_review._letter(68), "B+")
        self.assertEqual(deck_review._letter(0), "D")

    def test_review_has_grade_confidence_and_dedup_roles(self):
        result = deck_review.review({"code": SAMPLE, "mode": "standard", "goal": "控制慢速"})
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["summary"]["total"], 39)
        self.assertIn("letter", result["grade"])
        self.assertIn("dimensions", result["grade"])
        self.assertIn(result["confidence"]["level"], ("high", "medium", "low"))
        self.assertGreater(len(result["role_primary_counts"]), 0)
        package = result["packages"][0]
        for key in ("count", "unique", "raw_count", "status"):
            self.assertIn(key, package)
        self.assertGreaterEqual(len(result["top_changes"]), 1)
        self.assertTrue(result["top_changes"][0]["action"])

    def test_unknown_card_is_explicit(self):
        with patch.object(deck_review, "_occ", return_value={}):
            result = deck_review.review({"code": SAMPLE, "mode": "standard"})
        codes = {item["code"] for item in result["findings"]}
        self.assertIn("OUT_OF_SNAPSHOT", codes)
        self.assertEqual(result["summary"]["unknown"], 39)
        self.assertEqual(result["confidence"]["level"], "low")
        self.assertTrue(all(card["unknown"] for card in result["cards"]))
        self.assertTrue(any(change["action"] == "先确认未收录卡" for change in result["top_changes"]))


if __name__ == "__main__":
    unittest.main()
