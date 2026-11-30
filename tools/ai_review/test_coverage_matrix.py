"""Coverage samples are reproducible and matrix generation is read-only."""
import unittest
from unittest import mock

from tools.ai_review import coverage_matrix
from tools.card_analysis import dossier


class CoverageMatrixTest(unittest.TestCase):
    def test_random_supplement_is_legal_without_writing_dossiers(self):
        with mock.patch.object(dossier, "save", side_effect=AssertionError("write")):
            result = coverage_matrix.build()
        self.assertEqual(result["decks"], 30)
        self.assertEqual(result["supplemental_probes"][0]["derivative_types"], ["random"])
        self.assertTrue(result["supplemental_probes"][0]["standard_legal"])
        self.assertEqual(result["gaps"]["derivative_types_in_reference"], ["random"])
        self.assertEqual(result["gaps"]["derivative_types"], [])
        self.assertEqual(result["gaps"]["four_decision_tasks"], "not_passed")


if __name__ == "__main__":
    unittest.main()
