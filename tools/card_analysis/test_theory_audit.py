import unittest

from .theory_audit import build_audit


class TheoryTakeoverAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = build_audit()

    def test_no_structural_problems(self):
        self.assertEqual(self.result["structural_problem_count"], 0)
        self.assertTrue(self.result["ok"])

    def test_every_partial_has_reason(self):
        self.assertEqual(self.result["partial_missing_reason"], [])
        for card in self.result["partial"]:
            self.assertTrue(card["reasons"], card["id"])

    def test_every_assumed_has_tag(self):
        self.assertEqual(self.result["assumed_missing_tag"], [])
        for card in self.result["assumed"]:
            self.assertTrue(
                card["assumed_templates"] or card["assumption_flags"] or card["effect_tags"],
                card["id"],
            )

    def test_counts_are_complete(self):
        counts = self.result["status_counts"]
        self.assertEqual(sum(counts.values()), self.result["cards_total"])
        self.assertEqual(counts.get("partial"), self.result["partial_count"])
        self.assertEqual(counts.get("assumed"), self.result["assumed_count"])


if __name__ == "__main__":
    unittest.main()
