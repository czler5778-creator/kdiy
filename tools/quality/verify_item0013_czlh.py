# -*- coding: utf-8 -*-
"""Read-only, source-bound evidence audit for KARDS ITEM-0013."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path


def _hash(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _present(value):
    return value is not None and value != "" and value != [] and value != {}


def _verified_human_evaluation(evaluation):
    # A declared evaluation needs all three attribution fields to enter this count.
    # This does not verify the judgment itself; see judgments_verified below.
    return (isinstance(evaluation, dict) and
            evaluation.get("reviewer_type") == "human" and
            _present(evaluation.get("reviewer_identity")) and
            _present(evaluation.get("source")))


def _explicit_evidence_link(evaluation, decision):
    # Sharing a revision is only cooccurrence; the decision must name this evaluation.
    return (isinstance(evaluation, dict) and isinstance(decision, dict) and
            _present(evaluation.get("id")) and
            decision.get("evaluation_id") == evaluation["id"])


def audit(root, include_independent_review=True):
    root = Path(root).resolve()
    consumer_path = root / "data/provenance/consumer.json"
    consumer = _read(consumer_path)
    release_id = consumer.get("release")
    game_version = consumer.get("game_version")
    release_path = (root / "data/provenance/releases" / (release_id + ".json")
                    if isinstance(release_id, str) and re.fullmatch(r"[0-9a-f]{64}", release_id)
                    else None)
    release = _read(release_path) if release_path and release_path.is_file() else None
    release_ok = bool(release and _hash(release_path) == release_id and
                      _present(game_version) and release.get("game_version") == game_version)
    reference_dir = root / "data/provenance/references"
    references = []
    hashes = {"consumer": _hash(consumer_path)}
    if release is not None:
        hashes["release"] = _hash(release_path)
    for path in sorted(reference_dir.glob("*.json")):
        record = _read(path)
        hashes["reference/" + path.name] = _hash(path)
        known_version = (release_ok and _present(record.get("game_version")) and
                         _present(record.get("release")) and
                         record["release"] == release_id and
                         record["game_version"] == game_version)
        references.append({"id": path.stem, "content_hash_valid": hashes["reference/" + path.name] == path.stem,
                           "version_bound": known_version,
                           "version_metadata_missing": not _present(record.get("game_version")) or not _present(record.get("release")),
                           "has_source": bool(record.get("source")),
                           "declared_source": record.get("source"),
                           "declared_game_version": record.get("game_version"),
                           "declared_release": record.get("release"),
                           "sample_kind": (record.get("sample") or {}).get("kind")})
    claim_path = root / "artifacts/item-0013/owner-reference-version-claim-20261127.json"
    claim = _read(claim_path) if claim_path.is_file() else None
    claimed_ids = set()
    if claim is not None:
        ids = claim.get("reference_ids")
        known_ids = {row["id"] for row in references}
        if (claim.get("schema") != "kdiy.owner_reference_version_claim/1" or
                claim.get("attribution") != "owner_statement_in_current_conversation" or
                claim.get("current_game_version") != game_version or
                claim.get("claimed_historical_game_version") != game_version - 1 or
                claim.get("release_id") is not None or
                not isinstance(ids, list) or len(ids) != len(set(ids)) or
                not set(ids) <= known_ids):
            raise ValueError("所有者历史版本声明与现役绑定或参考 ID 不一致")
        claimed_ids = set(ids)
        hashes["owner_reference_version_claim"] = _hash(claim_path)
    for row in references:
        row["owner_declared_historical_version"] = game_version - 1 if row["id"] in claimed_ids else None
        row["historical_version_evidence"] = ("owner_statement_not_independently_verified"
                                              if row["id"] in claimed_ids else None)
    independent_review = None
    if include_independent_review and claimed_ids and root == Path(__file__).resolve().parents[2]:
        from review_item0013_v218 import review as review_v218
        independent_review = review_v218()
    learning_path = root / "platform/local/deck-learning.json"
    learning = _read(learning_path) if learning_path.is_file() else {"cases": []}
    if learning_path.is_file():
        hashes["learning"] = _hash(learning_path)
    indexed_revisions = [(case_index, revision_index, revision)
                         for case_index, case in enumerate(learning.get("cases", []))
                         for revision_index, revision in enumerate(case.get("revisions", []))]
    revisions = [revision for _, _, revision in indexed_revisions]
    known_revisions = sum(release_ok and r.get("draft", {}).get("game_version") == game_version
                          and r.get("draft", {}).get("release_id") == release_id for r in revisions)
    program = sum(_present(r.get("validation")) or _present(r.get("strategy_quality"))
                  for r in revisions)
    evaluations = sum(_present(r.get("draft", {}).get("evaluation")) for r in revisions)
    verified_human_evaluations = sum(
        _verified_human_evaluation(r.get("draft", {}).get("evaluation")) for r in revisions)
    decisions = sum(_present(r.get("draft", {}).get("decision")) for r in revisions)
    match_fields = sum(any(_present(container.get(key))
                           for container in (r, r.get("draft", {}))
                           for key in ("match_evidence", "real_match_evidence", "matches"))
                       for r in revisions)
    cooccurrences = sum(_present(r.get("draft", {}).get("evaluation")) and
                        _present(r.get("draft", {}).get("decision")) for r in revisions)
    explicit_links = sum(_explicit_evidence_link(r.get("draft", {}).get("evaluation"),
                                                 r.get("draft", {}).get("decision"))
                         for r in revisions)
    separated = all("validation" in r and "strategy_quality" in r and
                    "evaluation" in r.get("draft", {}) for r in revisions)
    program_records, evaluation_records, match_records, improvement_records = [], [], [], []
    for case_index, revision_index, revision in indexed_revisions:
        pointer = {"case_index": case_index, "revision_index": revision_index}
        draft = revision.get("draft", {})
        indicators = {key: revision[key] for key in ("validation", "strategy_quality")
                      if _present(revision.get(key))}
        if indicators:
            program_records.append({**pointer, "indicators": indicators})
        if _present(draft.get("evaluation")):
            evaluation_records.append({**pointer, "evaluation": draft["evaluation"],
                                       "verified_human_evaluation":
                                       _verified_human_evaluation(draft["evaluation"])})
        declared_matches = {f"{container_name}.{key}": container[key]
                            for container_name, container in (("revision", revision), ("draft", draft))
                            for key in ("match_evidence", "real_match_evidence", "matches")
                            if _present(container.get(key))}
        if declared_matches:
            match_records.append({**pointer, "declared_fields": declared_matches})
        if _present(draft.get("decision")):
            improvement_records.append({**pointer, "decision": draft["decision"],
                                        "cooccurrence": _present(draft.get("evaluation")),
                                        "explicit_evidence_link": _explicit_evidence_link(
                                            draft.get("evaluation"), draft["decision"])})
    bound_references = sum(r["version_bound"] and r["content_hash_valid"] for r in references)
    return {
        "schema": 3, "item": "ITEM-0013", "mode": "read-only-evidence-inventory",
        "source": str(root), "source_hashes": hashes,
        "version_provenance": {
            "consumer_release": release_id, "consumer_game_version": game_version,
            "release_hash_and_version_valid": release_ok,
            "reference_records": len(references),
            "reference_records_with_current_version": bound_references,
            "reference_records_without_current_version": len(references) - bound_references,
            "reference_records_missing_version_metadata": sum(r["version_metadata_missing"] for r in references),
            "reference_records_with_owner_historical_version": len(claimed_ids),
            "reference_records_without_version_evidence": sum(
                not r["version_bound"] and r["id"] not in claimed_ids for r in references),
            "independent_historical_review": None if independent_review is None else {
                "result": independent_review["result"],
                "report": "artifacts/item-0013/reference-v218-review-20261127.json"},
            "reference_record_ids_missing_version_metadata": [
                r["id"] for r in references if r["version_metadata_missing"]],
            "reference_content_hash_failures": [r["id"] for r in references if not r["content_hash_valid"]],
            "reference_sample_kinds": dict(Counter(r["sample_kind"] for r in references)),
            "all_reference_sources_present": all(r["has_source"] for r in references),
            "reference_details": references,
            "card_provenance_verified": False,
            "external_reference_source_verified": False,
        },
        "evaluation_separation": {
            "learning_cases": len(learning.get("cases", [])), "revisions": len(revisions),
            "revisions_with_current_version": known_revisions,
            "revisions_with_evaluation": evaluations,
            "revisions_with_decision": decisions,
            "program_and_evaluation_fields_separate": separated,
        },
        "program_indicators": {"revisions_with_declared_indicators": program,
                               "records": program_records, "values_verified": False},
        "human_evaluation": {"declared_evaluation": evaluations,
                             "verified_human_evaluation": verified_human_evaluations,
                             "records": evaluation_records, "judgments_verified": False},
        "real_match_evidence": {"revisions_with_declared_match_fields": match_fields,
                                "records": match_records, "matches_verified": False},
        "improvement_records": {"revisions_with_declared_decision": decisions,
                                "cooccurrence": cooccurrences,
                                "explicit_evidence_link": explicit_links,
                                "records": improvement_records, "outcomes_verified": False},
        "acceptance": {
            "1": ("pass" if independent_review and independent_review["result"] == "PASS"
                  else "needs_independent_review") if release_ok and references and
                 all((r["version_bound"] or r["owner_declared_historical_version"] is not None)
                     and r["content_hash_valid"] and r["has_source"]
                     for r in references) else "gap_or_unavailable",
            "2": "needs_independent_review" if separated and program and verified_human_evaluations and
                 match_fields and explicit_links else "gap_or_unavailable",
        },
        "verdict": "not_proven", "writes_to_source": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    args = parser.parse_args()
    result = audit(args.root)
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    print(rendered)


if __name__ == "__main__":
    main()
