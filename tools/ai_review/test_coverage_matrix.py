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
        self.assertEqual(result["gaps"]["four_decision_tasks"], "accepted")
        self.assertEqual(result["g5_1_derivative_contract"]["status"], "passed")
        self.assertEqual(result["g5_1_derivative_contract"]["events"], 248)
        self.assertEqual(result["g5_1_derivative_contract"]["violations"], 0)
        self.assertEqual(len(result["g5_1_derivative_contract"]["kinds"]), 11)
        self.assertEqual(result["g4_derivative_overlay"]["status"],
                         "applied_safe_subset")
        self.assertEqual(result["g4_derivative_overlay"]["writeback"],
                         "partial_177_of_216")
        self.assertEqual(result["g4_derivative_overlay"]["unpriced"], 39)
        self.assertEqual(result["g4_derivative_overlay"]["silent_null"], 0)
        self.assertEqual(
            result["g4_derivative_overlay"]["prior_decomposition_preview"]["status"],
            "preview_not_safe")
        self.assertEqual(
            result["g4_derivative_overlay"]["three_value_preview"]["status"],
            "preview_ready")
        self.assertEqual(
            result["g4_derivative_overlay"]["hq_segmented_preview"]["status"],
            "preview_ready")
        self.assertEqual(result["g3_axis_weights"]["status"],
                         "owner_pairwise_recorded")
        evidence = result["four_decision_task_evidence"]
        self.assertEqual(evidence["path"], "artifacts/ai-review/p3-real-v6.json")
        self.assertEqual(evidence["prompt_version"], "ai-review/6")
        self.assertEqual(evidence["model_calls"], 4)
        self.assertEqual(evidence["quality_verdict"], "not_passed")
        self.assertEqual(evidence["owner_review_path"], "docs/ai-review/p3-owner-v6.json")
        self.assertEqual(evidence["v5b"]["quality_verdict"], "not_passed")
        self.assertEqual(evidence["v7_task3"]["path"], "artifacts/ai-review/p3-real-v7-task3.json")
        self.assertEqual(evidence["v7_task3"]["prompt_version"], "ai-review/7")
        self.assertEqual(evidence["v7_task3"]["model_calls"], 1)
        self.assertEqual(evidence["v7_task3"]["quality_verdict"], "accepted")
        self.assertEqual(evidence["v7_task3"]["owner_review_path"], "docs/ai-review/p3-owner-v7.json")
        self.assertEqual(evidence["v8_generalization"]["path"],
                         "artifacts/ai-review/p3-real-v8-generalization.json")
        self.assertEqual(evidence["v8_generalization"]["prompt_version"], "ai-review/8")
        self.assertEqual(evidence["v8_generalization"]["model_calls"], 1)
        self.assertEqual(evidence["v8_generalization"]["quality_verdict"], "accepted_with_followup")
        self.assertEqual(evidence["v8_generalization"]["owner_review_path"],
                         "docs/ai-review/p3-owner-v8.json")
        self.assertEqual(evidence["high_cost_unit_generalization"], "accepted_context_followup")
        self.assertEqual(evidence["combo_nation_context"], "accepted")
        self.assertEqual(evidence["board_width_context"], "accepted")
        self.assertEqual(evidence["v10_board_width"]["path"],
                         "artifacts/ai-review/p3-real-v10-boardwidth.json")
        self.assertEqual(evidence["v10_board_width"]["prompt_version"], "ai-review/10")
        self.assertEqual(evidence["v10_board_width"]["model_calls"], 1)
        self.assertEqual(evidence["v10_board_width"]["quality_verdict"], "accepted")
        self.assertEqual(evidence["v10_board_width"]["owner_review_path"],
                         "docs/ai-review/p3-owner-v10.json")
        self.assertEqual(evidence["v10_four_tasks"]["path"],
                         "artifacts/ai-review/p3-real-v10-four.json")
        self.assertEqual(evidence["v10_four_tasks"]["prompt_version"], "ai-review/10")
        self.assertEqual(evidence["v10_four_tasks"]["model_calls"], 4)
        self.assertEqual(evidence["v10_four_tasks"]["quality_verdict"],
                         "accepted_task1_context_fixes_pending_ack")
        self.assertEqual(evidence["v11_four_tasks"]["path"],
                         "artifacts/ai-review/p3-real-v11-four.json")
        self.assertEqual(evidence["v11_four_tasks"]["prompt_version"], "ai-review/11")
        self.assertEqual(evidence["v11_four_tasks"]["model_calls"], 4)
        self.assertEqual(evidence["v11_four_tasks"]["quality_verdict"],
                         "rejected_task4")
        self.assertEqual(evidence["v11_four_tasks"]["owner_review_path"],
                         "docs/ai-review/p3-owner-v11.json")
        self.assertEqual(evidence["v14_task4"]["path"],
                         "artifacts/ai-review/p3-real-v14-task4.json")
        self.assertEqual(evidence["v14_task4"]["prompt_version"], "ai-review/14")
        self.assertEqual(evidence["v14_task4"]["model_calls"], 1)
        self.assertEqual(evidence["v14_task4"]["quality_verdict"],
                         "owner_review_pending")
        self.assertEqual(evidence["v15_task4"]["path"],
                         "artifacts/ai-review/p3-real-v15-task4.json")
        self.assertEqual(evidence["v15_task4"]["prompt_version"], "ai-review/15")
        self.assertEqual(evidence["v15_task4"]["model_calls"], 1)
        self.assertEqual(evidence["v15_task4"]["quality_verdict"],
                         "owner_review_pending")
        self.assertEqual(evidence["v16_task4"]["path"],
                         "artifacts/ai-review/p3-real-v16-task4.json")
        self.assertEqual(evidence["v16_task4"]["prompt_version"], "ai-review/16")
        self.assertEqual(evidence["v16_task4"]["model_calls"], 1)
        self.assertEqual(evidence["v16_task4"]["quality_verdict"],
                         "owner_review_pending")
        self.assertEqual(evidence["v20_task4"]["path"],
                         "artifacts/ai-review/p3-real-v20-task4.json")
        self.assertEqual(evidence["v20_task4"]["prompt_version"], "ai-review/20")
        self.assertEqual(evidence["v20_task4"]["model_calls"], 1)
        self.assertEqual(evidence["v20_task4"]["quality_verdict"], "accepted")
        self.assertEqual(evidence["v20_task4"]["owner_review_path"],
                         "docs/ai-review/p3-owner-v20.json")
        self.assertEqual(evidence["v10_four_tasks"]["owner_review_path"],
                         "docs/ai-review/p3-owner-v10-four.json")


if __name__ == "__main__":
    unittest.main()
