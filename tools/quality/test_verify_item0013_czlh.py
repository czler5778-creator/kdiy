# -*- coding: utf-8 -*-
"""In-memory fixtures: testing this read-only verifier creates no data files."""

import unittest
from pathlib import Path
from unittest.mock import patch

from tools.quality import verify_item0013_czlh as verifier


RELEASE = "a" * 64
REFERENCE = "b" * 64


class AuditTests(unittest.TestCase):
    def audit(self, reference=None, revision=None, release_hash=RELEASE, claimed=False):
        reference = reference if reference is not None else {
            "source": "https://example.invalid/deck", "game_version": 42,
            "release": RELEASE, "sample": {"kind": "historical"},
        }
        revision = revision if revision is not None else {
            "validation": {"score": 0.8}, "strategy_quality": {"score": 0.7},
            "draft": {"game_version": 42, "release_id": RELEASE,
                      "evaluation": {"explanation": "revise", "goal_fit": 0.7,
                                     "legality": 1, "usability": 0.6},
                      "decision": {"action": "change"}},
        }
        records = {
            "consumer.json": {"release": RELEASE, "game_version": 42},
            RELEASE + ".json": {"game_version": 42},
            REFERENCE + ".json": reference,
            "deck-learning.json": {"cases": [{"revisions": [revision]}]},
            "owner-reference-version-claim-20261127.json": {
                "schema": "kdiy.owner_reference_version_claim/1",
                "attribution": "owner_statement_in_current_conversation",
                "current_game_version": 42, "claimed_historical_game_version": 41,
                "release_id": None, "reference_ids": [REFERENCE] if claimed else []},
        }

        def fake_hash(path):
            if path.name == RELEASE + ".json":
                return release_hash
            if path.name == REFERENCE + ".json":
                return REFERENCE
            return "0" * 64

        def fake_glob(path, pattern):
            self.assertEqual(pattern, "*.json")
            return [path / (REFERENCE + ".json")]

        with patch.object(verifier, "_read", side_effect=lambda path: records[path.name]), \
             patch.object(verifier, "_hash", side_effect=fake_hash), \
             patch.object(Path, "glob", fake_glob), \
             patch.object(Path, "is_file", return_value=True):
            return verifier.audit(Path.cwd(), include_independent_review=False)

    def test_unknown_historical_version_is_not_inferred(self):
        result = self.audit(reference={"source": "old snapshot", "sample": {"kind": "historical"}})
        provenance = result["version_provenance"]
        self.assertEqual(provenance["reference_records_missing_version_metadata"], 1)
        self.assertEqual(provenance["reference_record_ids_missing_version_metadata"], [REFERENCE])
        self.assertEqual(provenance["reference_records_with_current_version"], 0)
        self.assertFalse(provenance["reference_details"][0]["version_bound"])
        self.assertEqual(provenance["reference_details"][0]["declared_source"], "old snapshot")
        self.assertIsNone(provenance["reference_details"][0]["declared_release"])
        self.assertEqual(result["acceptance"]["1"], "gap_or_unavailable")

    def test_partial_version_metadata_is_located_without_inferring_version(self):
        result = self.audit(reference={"source": "old snapshot", "game_version": 42})
        provenance = result["version_provenance"]
        self.assertEqual(provenance["reference_records_missing_version_metadata"], 1)
        self.assertEqual(provenance["reference_record_ids_missing_version_metadata"], [REFERENCE])
        self.assertFalse(provenance["reference_details"][0]["version_bound"])
        self.assertEqual(result["acceptance"]["1"], "gap_or_unavailable")

    def test_owner_previous_version_claim_is_attributed_without_inventing_release(self):
        result = self.audit(reference={"source": "old snapshot", "sample": {"kind": "historical"}},
                            claimed=True)
        provenance = result["version_provenance"]
        self.assertEqual(provenance["reference_records_with_owner_historical_version"], 1)
        self.assertEqual(provenance["reference_records_without_version_evidence"], 0)
        self.assertEqual(provenance["reference_records_missing_version_metadata"], 1)
        self.assertEqual(provenance["reference_details"][0]["owner_declared_historical_version"], 41)
        self.assertIsNone(provenance["reference_details"][0]["declared_release"])
        self.assertEqual(result["acceptance"]["1"], "needs_independent_review")
        self.assertEqual(result["verdict"], "not_proven")

    def test_fields_are_separate_and_match_is_not_assumed(self):
        result = self.audit()
        self.assertEqual(result["version_provenance"]["reference_record_ids_missing_version_metadata"], [])
        self.assertEqual(result["version_provenance"]["reference_records_with_current_version"], 1)
        self.assertEqual(result["program_indicators"]["revisions_with_declared_indicators"], 1)
        self.assertEqual(result["program_indicators"]["records"][0]["indicators"]["validation"],
                         {"score": 0.8})
        self.assertEqual(result["human_evaluation"]["declared_evaluation"], 1)
        self.assertEqual(result["human_evaluation"]["verified_human_evaluation"], 0)
        self.assertFalse(result["human_evaluation"]["records"][0]["verified_human_evaluation"])
        self.assertEqual(result["real_match_evidence"]["revisions_with_declared_match_fields"], 0)
        self.assertEqual(result["improvement_records"]["cooccurrence"], 1)
        self.assertEqual(result["improvement_records"]["explicit_evidence_link"], 0)
        self.assertFalse(result["improvement_records"]["records"][0]["explicit_evidence_link"])
        self.assertEqual(result["acceptance"]["2"], "gap_or_unavailable")
        self.assertEqual(result["verdict"], "not_proven")
        self.assertFalse(result["writes_to_source"])

    def test_declared_match_still_requires_independent_review(self):
        revision = {
            "validation": {"score": 1}, "strategy_quality": {"score": 1},
            "match_evidence": [{"result": "win"}],
            "draft": {"game_version": 42, "release_id": RELEASE,
                      "evaluation": {"note": "good"}, "decision": {"action": "keep"}},
        }
        result = self.audit(revision=revision)
        self.assertEqual(result["real_match_evidence"]["revisions_with_declared_match_fields"], 1)
        self.assertEqual(result["real_match_evidence"]["records"][0]["declared_fields"]
                         ["revision.match_evidence"], [{"result": "win"}])
        self.assertFalse(result["real_match_evidence"]["matches_verified"])
        self.assertEqual(result["acceptance"]["2"], "gap_or_unavailable")

    def test_explicit_metadata_and_matching_id_still_do_not_prove_acceptance(self):
        revision = {
            "validation": {"score": 1}, "strategy_quality": {"score": 1},
            "match_evidence": [{"result": "win"}],
            "draft": {"game_version": 42, "release_id": RELEASE,
                      "evaluation": {"id": "eval-1", "reviewer_type": "human",
                                     "reviewer_identity": "reviewer-1", "source": "review-1"},
                      "decision": {"evaluation_id": "eval-1", "action": "change"}},
        }
        result = self.audit(revision=revision)
        self.assertEqual(result["human_evaluation"]["verified_human_evaluation"], 1)
        self.assertEqual(result["improvement_records"]["cooccurrence"], 1)
        self.assertEqual(result["improvement_records"]["explicit_evidence_link"], 1)
        self.assertEqual(result["acceptance"]["2"], "needs_independent_review")
        self.assertEqual(result["verdict"], "not_proven")

    def test_mismatched_evaluation_id_is_not_a_link(self):
        revision = {"draft": {"evaluation": {"id": "eval-1"},
                              "decision": {"evaluation_id": "eval-2"}}}
        result = self.audit(revision=revision)
        self.assertEqual(result["improvement_records"]["cooccurrence"], 1)
        self.assertEqual(result["improvement_records"]["explicit_evidence_link"], 0)

    def test_human_label_without_identity_or_source_is_only_declared(self):
        revision = {"draft": {"evaluation": {"reviewer_type": "human",
                                               "explanation": "good"}}}
        result = self.audit(revision=revision)
        self.assertEqual(result["human_evaluation"]["declared_evaluation"], 1)
        self.assertEqual(result["human_evaluation"]["verified_human_evaluation"], 0)

    def test_bad_release_hash_invalidates_version_binding(self):
        result = self.audit(release_hash="c" * 64)
        self.assertFalse(result["version_provenance"]["release_hash_and_version_valid"])
        self.assertEqual(result["version_provenance"]["reference_records_with_current_version"], 0)
        self.assertEqual(result["evaluation_separation"]["revisions_with_current_version"], 0)

    def test_empty_evaluation_does_not_count(self):
        revision = {"validation": {"score": 1}, "strategy_quality": {"score": 1},
                    "draft": {"evaluation": {}, "decision": {"action": "change"}}}
        result = self.audit(revision=revision)
        self.assertEqual(result["human_evaluation"]["declared_evaluation"], 0)
        self.assertEqual(result["human_evaluation"]["verified_human_evaluation"], 0)
        self.assertEqual(result["improvement_records"]["cooccurrence"], 0)
        self.assertEqual(result["improvement_records"]["explicit_evidence_link"], 0)


if __name__ == "__main__":
    unittest.main()
