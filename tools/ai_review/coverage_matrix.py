"""Reproducible G5 coverage matrix; coverage is not a quality verdict."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from desktop.theory_review import evaluate as evaluate_theory
from tools.ai_review.multi_deck_eval import load_decks
from tools.card_analysis import common, context_value, deck_service, derivative_contract


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "artifacts/ai-review/coverage-matrix-v2.json"
P3_REPORT = ROOT / "artifacts/ai-review/p3-real-v5b.json"
P3_REPORT_V6 = ROOT / "artifacts/ai-review/p3-real-v6.json"
P3_REPORT_V7_TASK3 = ROOT / "artifacts/ai-review/p3-real-v7-task3.json"
P3_REPORT_V8 = ROOT / "artifacts/ai-review/p3-real-v8-generalization.json"
P3_REPORT_V10 = ROOT / "artifacts/ai-review/p3-real-v10-boardwidth.json"
P3_REPORT_V10_FOUR = ROOT / "artifacts/ai-review/p3-real-v10-four.json"
P3_REPORT_V11_FOUR = ROOT / "artifacts/ai-review/p3-real-v11-four.json"
P3_OWNER_V11 = ROOT / "docs/ai-review/p3-owner-v11.json"
P3_REPORT_V14_TASK4 = ROOT / "artifacts/ai-review/p3-real-v14-task4.json"
P3_REPORT_V15_TASK4 = ROOT / "artifacts/ai-review/p3-real-v15-task4.json"
P3_REPORT_V16_TASK4 = ROOT / "artifacts/ai-review/p3-real-v16-task4.json"
P3_REPORT_V20_TASK4 = ROOT / "artifacts/ai-review/p3-real-v20-task4.json"
P3_OWNER_V20 = ROOT / "docs/ai-review/p3-owner-v20.json"
P3_OWNER_BLIND_V3 = ROOT / "docs/ai-review/p3-owner-blind-v3.json"
G4_OVERLAY = ROOT / "artifacts/card-analysis/derivative-overlay-preview-20261201.json"
G4_DIFF = ROOT / "artifacts/card-analysis/derivative-overlay-writeback-preview-20261201.json"
G4_SAFE = ROOT / "artifacts/card-analysis/derivative-overlay-safe-writeback-preview-20261201.json"
G4_REPORT = ROOT / "artifacts/card-analysis/derivative-writeback-report-20261201.json"
G4_UNPRICED = ROOT / "artifacts/card-analysis/derivative-unpriced-ledger-20261201.json"
G4_PRIOR_PREVIEW = ROOT / "artifacts/card-analysis/derivative-prior-decomposition-preview-20261201.json"
G4_THREE_VALUE = ROOT / "artifacts/card-analysis/derivative-three-value-preview-20261201.json"
HQ_SEGMENTED = ROOT / "artifacts/card-analysis/hq-segmented-preview-20261201.json"
G3_WEIGHTS = ROOT / "docs/ai-review/g3-axis-weights-v1.md"
P3_OWNER = ROOT / "docs/ai-review/p3-owner-v5b.json"
P3_OWNER_V6 = ROOT / "docs/ai-review/p3-owner-v6.json"
P3_OWNER_V7 = ROOT / "docs/ai-review/p3-owner-v7.json"
P3_OWNER_V8 = ROOT / "docs/ai-review/p3-owner-v8.json"
P3_OWNER_V10 = ROOT / "docs/ai-review/p3-owner-v10.json"
P3_OWNER_V10_FOUR = ROOT / "docs/ai-review/p3-owner-v10-four.json"
KINDS = {"add_named", "develop", "transform", "copy", "forecast", "shuffle", "random"}
ARCHETYPES = {"aggro", "midrange", "control", "otk", "ramp"}


def _archetype(name):
    name = name.lower()
    if "otk" in name:
        return "otk"
    if "大跳" in name or "跳费" in name:
        return "ramp"
    if "快攻" in name or "进攻" in name:
        return "aggro"
    if "控制" in name or "控铺" in name or "断" in name:
        return "control"
    if "中速" in name:
        return "midrange"
    return "unclassified"


def _kind(event):
    kind = event["kind"]
    if kind.startswith("develop") or kind == "granted_develop":
        return "develop"
    if "copy" in kind:
        return "copy"
    if "shuffle" in kind:
        return "shuffle"
    if "random" in kind:
        return "random"
    return kind


def _random_generation_probe(decks, records):
    """One legal synthetic swap supplements, but does not inflate, the 30 reference decks."""
    source = next(deck for deck in decks if deck["id"] == "uk-de-control")
    catalog = common.load_catalog()
    parsed = catalog.parse(source["code"])
    counts = {entry["card_id"]: entry["count"] for entry in parsed["cards"]}
    removed, added = "85_pioneer_company", "atlantic_convoy"
    if counts.get(removed, 0) < 1 or counts.get(added, 0):
        raise ValueError("random generation fixture drift")
    counts[removed] -= 1
    if not counts[removed]:
        counts.pop(removed)
    counts[added] = 1
    candidate = {"main": parsed["main"], "ally": parsed["ally"], "hq": parsed["hq"],
                 "cards": [{"card_id": card_id, "count": count}
                           for card_id, count in sorted(counts.items())]}
    code = catalog.export(candidate)
    valid = bool(deck_service._validation_payload(catalog, catalog.parse(code),
                                                   "standard").get("valid"))
    kinds = sorted({_kind(event) for event in
                    (records[added].get("derivatives") or {}).get("events") or []})
    if not valid or "random" not in kinds:
        raise ValueError("random generation fixture invalid")
    return {"id": "synthetic-random-add", "source_reference": source["id"],
            "sample_kind": "one_card_swap_not_user_reference",
            "remove": removed, "add": added,
            "code_sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
            "standard_legal": valid, "derivative_types": kinds}


def build():
    records, generated = context_value.load()
    decks = load_decks(30)
    if len(decks) != 30:
        raise ValueError("expected 30 reference decks")
    rows = []
    catalog = common.load_catalog()
    card_ids = set()
    nations = Counter()
    archetypes = Counter()
    legality = Counter()
    for deck in decks:
        profile = catalog.parse(deck["code"])
        combo = profile["main"] + "/" + profile["ally"]
        arch = _archetype(deck["name"])
        legal = bool(deck_service._validation_payload(catalog, profile, "standard")["valid"])
        ids = [card["card_id"] for card in profile["cards"]]
        card_ids.update(ids)
        nations[combo] += 1
        archetypes[arch] += 1
        legality["standard_legal" if legal else "standard_invalid"] += 1
        rows.append({"id": deck["id"], "name": deck["name"],
                     "country_pair": combo, "archetype_name_heuristic": arch,
                     "standard_legal": legal, "card_ids": ids})
    complexity = Counter()
    event_types = Counter()
    for card_id in card_ids:
        record = records.get(card_id)
        if record is None:
            complexity["not_in_occupancy"] += 1
            continue
        if not record.get("effects_detail"):
            complexity["simple"] += 1
        if any(marker in str(record.get("effect") or "") for marker in ("时", "后")):
            complexity["triggered_text"] += 1
        if any(marker in str(record.get("effect") or "") for marker in ("若", "如果", "随机")):
            complexity["conditional_or_random_text"] += 1
        if evaluate_theory(record)["status"] == "partial":
            complexity["partial_theory"] += 1
        card_events = (record.get("derivatives") or {}).get("events") or []
        if card_events:
            complexity["derivative_source"] += 1
        for event in card_events:
            event_types[_kind(event)] += 1
    all_events = context_value.coverage(records=records, generated=generated)
    theoretical_events = context_value.coverage(records=records, generated=generated,
                                                theoretical=True)
    random_probe = _random_generation_probe(decks, records)
    covered_with_probe = set(event_types) | set(random_probe["derivative_types"])
    p3_rows = json.loads(P3_REPORT.read_text(encoding="utf-8")) if P3_REPORT.is_file() else []
    p3_run = isinstance(p3_rows, list) and len(p3_rows) == 4 and all(
        isinstance(row, dict) and row.get("status") == "ok" for row in p3_rows)
    p3_v6 = json.loads(P3_REPORT_V6.read_text(encoding="utf-8")) if P3_REPORT_V6.is_file() else {}
    p3_v6_rows = p3_v6.get("results") if isinstance(p3_v6, dict) else []
    p3_v6_run = (isinstance(p3_v6_rows, list) and len(p3_v6_rows) == 4
                 and all(isinstance(row, dict) and row.get("status") == "ok"
                         for row in p3_v6_rows)
                 and 0 < int(p3_v6.get("model_calls") or 0) <= 4)
    p3_v7 = json.loads(P3_REPORT_V7_TASK3.read_text(encoding="utf-8")) \
        if P3_REPORT_V7_TASK3.is_file() else {}
    p3_v7_rows = p3_v7.get("results") if isinstance(p3_v7, dict) else []
    p3_v7_run = (isinstance(p3_v7_rows, list) and len(p3_v7_rows) == 1
                 and p3_v7_rows[0].get("status") == "ok"
                 and int(p3_v7.get("model_calls") or 0) == 1)
    p3_v8 = json.loads(P3_REPORT_V8.read_text(encoding="utf-8")) \
        if P3_REPORT_V8.is_file() else {}
    p3_v8_rows = p3_v8.get("results") if isinstance(p3_v8, dict) else []
    p3_v8_run = (isinstance(p3_v8_rows, list) and len(p3_v8_rows) == 1
                 and p3_v8_rows[0].get("status") == "ok"
                 and int(p3_v8.get("model_calls") or 0) == 1)
    p3_v10 = json.loads(P3_REPORT_V10.read_text(encoding="utf-8")) \
        if P3_REPORT_V10.is_file() else {}
    p3_v10_rows = p3_v10.get("results") if isinstance(p3_v10, dict) else []
    p3_v10_run = (isinstance(p3_v10_rows, list) and len(p3_v10_rows) == 1
                  and p3_v10_rows[0].get("status") == "ok"
                  and int(p3_v10.get("model_calls") or 0) == 1)
    owner_v10 = json.loads(P3_OWNER_V10.read_text(encoding="utf-8")) if P3_OWNER_V10.is_file() else {}
    owner_v10_ok = bool(owner_v10.get("tasks") and
                        owner_v10["tasks"][0].get("verdict") == "accepted") if p3_v10_run else False
    p3_v10_four = json.loads(P3_REPORT_V10_FOUR.read_text(encoding="utf-8")) \
        if P3_REPORT_V10_FOUR.is_file() else {}
    p3_v10_four_rows = p3_v10_four.get("results") if isinstance(p3_v10_four, dict) else []
    p3_v10_four_run = (isinstance(p3_v10_four_rows, list) and len(p3_v10_four_rows) == 4
                       and all(row.get("status") == "ok" for row in p3_v10_four_rows)
                       and int(p3_v10_four.get("model_calls") or 0) == 4)
    owner_v10_four = json.loads(P3_OWNER_V10_FOUR.read_text(encoding="utf-8")) \
        if P3_OWNER_V10_FOUR.is_file() else {}
    owner_v10_four_overall = owner_v10_four.get("overall") if p3_v10_four_run else None
    p3_v11_four = json.loads(P3_REPORT_V11_FOUR.read_text(encoding="utf-8")) \
        if P3_REPORT_V11_FOUR.is_file() else {}
    p3_v11_four_rows = p3_v11_four.get("results") if isinstance(p3_v11_four, dict) else []
    p3_v11_four_run = (isinstance(p3_v11_four_rows, list) and len(p3_v11_four_rows) == 4
                       and all(row.get("status") == "ok" for row in p3_v11_four_rows)
                       and int(p3_v11_four.get("model_calls") or 0) == 4)
    owner_v11 = json.loads(P3_OWNER_V11.read_text(encoding="utf-8")) \
        if P3_OWNER_V11.is_file() else {}
    owner_v11_overall = owner_v11.get("overall") if p3_v11_four_run else None
    p3_v14_task4 = json.loads(P3_REPORT_V14_TASK4.read_text(encoding="utf-8")) \
        if P3_REPORT_V14_TASK4.is_file() else {}
    p3_v14_task4_rows = p3_v14_task4.get("results") if isinstance(p3_v14_task4, dict) else []
    p3_v14_task4_run = (isinstance(p3_v14_task4_rows, list) and len(p3_v14_task4_rows) == 1
                        and p3_v14_task4_rows[0].get("status") == "ok"
                        and int(p3_v14_task4.get("model_calls") or 0) == 1)
    p3_v15_task4 = json.loads(P3_REPORT_V15_TASK4.read_text(encoding="utf-8")) \
        if P3_REPORT_V15_TASK4.is_file() else {}
    p3_v15_task4_rows = p3_v15_task4.get("results") if isinstance(p3_v15_task4, dict) else []
    p3_v15_task4_run = (isinstance(p3_v15_task4_rows, list) and len(p3_v15_task4_rows) == 1
                        and p3_v15_task4_rows[0].get("status") == "ok"
                        and int(p3_v15_task4.get("model_calls") or 0) == 1)
    p3_v16_task4 = json.loads(P3_REPORT_V16_TASK4.read_text(encoding="utf-8")) \
        if P3_REPORT_V16_TASK4.is_file() else {}
    p3_v16_task4_rows = p3_v16_task4.get("results") if isinstance(p3_v16_task4, dict) else []
    p3_v16_task4_run = (isinstance(p3_v16_task4_rows, list) and len(p3_v16_task4_rows) == 1
                        and p3_v16_task4_rows[0].get("status") == "ok"
                        and int(p3_v16_task4.get("model_calls") or 0) == 1)
    p3_v20_task4 = json.loads(P3_REPORT_V20_TASK4.read_text(encoding="utf-8")) \
        if P3_REPORT_V20_TASK4.is_file() else {}
    p3_v20_task4_rows = p3_v20_task4.get("results") if isinstance(p3_v20_task4, dict) else []
    p3_v20_task4_run = (isinstance(p3_v20_task4_rows, list) and len(p3_v20_task4_rows) == 1
                        and p3_v20_task4_rows[0].get("status") == "ok"
                        and int(p3_v20_task4.get("model_calls") or 0) == 1)
    owner_v20 = json.loads(P3_OWNER_V20.read_text(encoding="utf-8")) \
        if P3_OWNER_V20.is_file() else {}
    owner_v20_ok = bool(owner_v20.get("tasks") and
                        owner_v20["tasks"][0].get("verdict") == "accepted") if p3_v20_task4_run else False
    owner_blind = json.loads(P3_OWNER_BLIND_V3.read_text(encoding="utf-8")) \
        if P3_OWNER_BLIND_V3.is_file() else {}
    owner_blind_ok = owner_blind.get("overall") == "accepted"
    owner = json.loads(P3_OWNER.read_text(encoding="utf-8")) if P3_OWNER.is_file() else {}
    owner_verdict = owner.get("overall") if p3_run else None
    owner_v6 = json.loads(P3_OWNER_V6.read_text(encoding="utf-8")) if P3_OWNER_V6.is_file() else {}
    owner_v6_verdict = owner_v6.get("overall") if p3_v6_run else None
    owner_v7 = json.loads(P3_OWNER_V7.read_text(encoding="utf-8")) if P3_OWNER_V7.is_file() else {}
    owner_v7_ok = bool(owner_v7.get("tasks") and
                       owner_v7["tasks"][0].get("verdict") == "accepted") if p3_v7_run else False
    owner_v8 = json.loads(P3_OWNER_V8.read_text(encoding="utf-8")) if P3_OWNER_V8.is_file() else {}
    owner_v8_ok = bool(owner_v8.get("tasks") and
                       owner_v8["tasks"][0].get("verdict") in
                       ("accepted", "accepted_with_followup")) if p3_v8_run else False
    latest_report = P3_REPORT_V6 if p3_v6_run else P3_REPORT
    latest_run = p3_v6_run or p3_run
    latest_rows = p3_v6_rows if p3_v6_run else p3_rows
    latest_verdict = (owner_v6_verdict or "owner_review_pending") if p3_v6_run else (
        owner_verdict or ("owner_review_pending" if p3_run else "not_run"))
    owner_path = (P3_OWNER_V6 if owner_v6_verdict else None) if p3_v6_run else (
        P3_OWNER if owner_verdict else None)
    owner_sha = (hashlib.sha256(owner_path.read_bytes()).hexdigest()
                 if owner_path is not None else None)
    contract_report = derivative_contract.audit()
    return {"schema": "kdiy.ai-review-coverage/2",
            "scope": "30 existing reference decks; name-based archetype classification; no quality score",
            "source_sha256": hashlib.sha256(context_value.OCCUPANCY.read_bytes()).hexdigest(),
            "decks": len(rows), "unique_cards": len(card_ids),
            "country_pairs": dict(sorted(nations.items())),
            "archetypes": dict(sorted(archetypes.items())),
            "legality": dict(sorted(legality.items())),
            "card_complexity": dict(sorted(complexity.items())),
            "derivative_types_in_decks": dict(sorted(event_types.items())),
            "supplemental_probes": [random_probe],
            "derivative_event_pool": all_events,
            "derivative_event_theory": theoretical_events,
            "four_decision_task_evidence": {
                "path": str(latest_report.relative_to(ROOT)).replace("\\", "/") if latest_run else None,
                "sha256": hashlib.sha256(latest_report.read_bytes()).hexdigest() if latest_run else None,
                "runs": len(latest_rows) if isinstance(latest_rows, list) else 0,
                "prompt_version": p3_v6.get("prompt_version") if p3_v6_run else ("ai-review/5" if p3_run else None),
                "model_calls": p3_v6.get("model_calls") if p3_v6_run else None,
                "wall_seconds": p3_v6.get("wall_seconds") if p3_v6_run else None,
                "quality_verdict": latest_verdict,
                "owner_review_path": str(owner_path.relative_to(ROOT)).replace("\\", "/")
                if owner_path is not None else None,
                "owner_review_sha256": owner_sha,
                "v5b": {"path": "artifacts/ai-review/p3-real-v5b.json" if p3_run else None,
                        "quality_verdict": owner_verdict or
                        ("owner_review_pending" if p3_run else "not_run")},
                "v7_task3": {
                    "path": str(P3_REPORT_V7_TASK3.relative_to(ROOT)).replace("\\", "/")
                    if p3_v7_run else None,
                    "sha256": hashlib.sha256(P3_REPORT_V7_TASK3.read_bytes()).hexdigest()
                    if p3_v7_run else None,
                    "prompt_version": p3_v7.get("prompt_version") if p3_v7_run else None,
                    "model_calls": p3_v7.get("model_calls") if p3_v7_run else None,
                    "quality_verdict": "accepted" if owner_v7_ok else
                    ("owner_review_pending" if p3_v7_run else "not_run"),
                    "owner_review_path": str(P3_OWNER_V7.relative_to(ROOT)).replace("\\", "/")
                    if owner_v7_ok else None,
                    "owner_review_sha256": hashlib.sha256(P3_OWNER_V7.read_bytes()).hexdigest()
                    if owner_v7_ok else None},
                "v8_generalization": {
                    "path": str(P3_REPORT_V8.relative_to(ROOT)).replace("\\", "/")
                    if p3_v8_run else None,
                    "sha256": hashlib.sha256(P3_REPORT_V8.read_bytes()).hexdigest()
                    if p3_v8_run else None,
                    "prompt_version": p3_v8.get("prompt_version") if p3_v8_run else None,
                    "model_calls": p3_v8.get("model_calls") if p3_v8_run else None,
                    "quality_verdict": "accepted_with_followup" if owner_v8_ok else
                    ("owner_review_pending" if p3_v8_run else "not_run"),
                    "owner_review_path": str(P3_OWNER_V8.relative_to(ROOT)).replace("\\", "/")
                    if owner_v8_ok else None,
                    "owner_review_sha256": hashlib.sha256(P3_OWNER_V8.read_bytes()).hexdigest()
                    if owner_v8_ok else None},
                "high_cost_unit_generalization": "accepted_context_followup"
                if owner_v8_ok else ("real_run_pending_owner" if p3_v8_run else
                                     "implemented_local_untested"),
                "combo_nation_context": "accepted" if owner_v10_ok else
                ("real_run_pending_owner" if p3_v10_run else "implemented_local_untested"),
                "board_width_context": "accepted" if owner_v10_ok else
                ("real_run_pending_owner" if p3_v10_run else "implemented_local_untested"),
                "v10_board_width": {
                    "path": str(P3_REPORT_V10.relative_to(ROOT)).replace("\\", "/")
                    if p3_v10_run else None,
                    "sha256": hashlib.sha256(P3_REPORT_V10.read_bytes()).hexdigest()
                    if p3_v10_run else None,
                    "prompt_version": p3_v10.get("prompt_version") if p3_v10_run else None,
                    "model_calls": p3_v10.get("model_calls") if p3_v10_run else None,
                    "quality_verdict": "accepted" if owner_v10_ok else
                    ("owner_review_pending" if p3_v10_run else "not_run"),
                    "owner_review_path": str(P3_OWNER_V10.relative_to(ROOT)).replace("\\", "/")
                    if owner_v10_ok else None,
                    "owner_review_sha256": hashlib.sha256(P3_OWNER_V10.read_bytes()).hexdigest()
                    if owner_v10_ok else None},
                "v10_four_tasks": {
                    "path": str(P3_REPORT_V10_FOUR.relative_to(ROOT)).replace("\\", "/")
                    if p3_v10_four_run else None,
                    "sha256": hashlib.sha256(P3_REPORT_V10_FOUR.read_bytes()).hexdigest()
                    if p3_v10_four_run else None,
                    "prompt_version": p3_v10_four.get("prompt_version")
                    if p3_v10_four_run else None,
                    "model_calls": p3_v10_four.get("model_calls")
                    if p3_v10_four_run else None,
                    "quality_verdict": owner_v10_four_overall or
                    ("owner_review_pending" if p3_v10_four_run else "not_run"),
                    "owner_review_path": str(P3_OWNER_V10_FOUR.relative_to(ROOT)).replace("\\", "/")
                    if owner_v10_four_overall else None,
                    "owner_review_sha256": hashlib.sha256(P3_OWNER_V10_FOUR.read_bytes()).hexdigest()
                    if owner_v10_four_overall else None},
                "v11_four_tasks": {
                    "path": str(P3_REPORT_V11_FOUR.relative_to(ROOT)).replace("\\", "/")
                    if p3_v11_four_run else None,
                    "sha256": hashlib.sha256(P3_REPORT_V11_FOUR.read_bytes()).hexdigest()
                    if p3_v11_four_run else None,
                    "prompt_version": p3_v11_four.get("prompt_version")
                    if p3_v11_four_run else None,
                    "model_calls": p3_v11_four.get("model_calls")
                    if p3_v11_four_run else None,
                    "quality_verdict": owner_v11_overall or
                    ("owner_review_pending" if p3_v11_four_run else "not_run"),
                    "owner_review_path": str(P3_OWNER_V11.relative_to(ROOT)).replace("\\", "/")
                    if owner_v11_overall else None,
                    "owner_review_sha256": hashlib.sha256(P3_OWNER_V11.read_bytes()).hexdigest()
                    if owner_v11_overall else None},
                "v14_task4": {
                    "path": str(P3_REPORT_V14_TASK4.relative_to(ROOT)).replace("\\", "/")
                    if p3_v14_task4_run else None,
                    "sha256": hashlib.sha256(P3_REPORT_V14_TASK4.read_bytes()).hexdigest()
                    if p3_v14_task4_run else None,
                    "prompt_version": p3_v14_task4.get("prompt_version")
                    if p3_v14_task4_run else None,
                    "model_calls": p3_v14_task4.get("model_calls")
                    if p3_v14_task4_run else None,
                    "quality_verdict": "owner_review_pending" if p3_v14_task4_run else "not_run"},
                "v15_task4": {
                    "path": str(P3_REPORT_V15_TASK4.relative_to(ROOT)).replace("\\", "/")
                    if p3_v15_task4_run else None,
                    "sha256": hashlib.sha256(P3_REPORT_V15_TASK4.read_bytes()).hexdigest()
                    if p3_v15_task4_run else None,
                    "prompt_version": p3_v15_task4.get("prompt_version")
                    if p3_v15_task4_run else None,
                    "model_calls": p3_v15_task4.get("model_calls")
                    if p3_v15_task4_run else None,
                    "quality_verdict": "owner_review_pending" if p3_v15_task4_run else "not_run"},
                "v16_task4": {
                    "path": str(P3_REPORT_V16_TASK4.relative_to(ROOT)).replace("\\", "/")
                    if p3_v16_task4_run else None,
                    "sha256": hashlib.sha256(P3_REPORT_V16_TASK4.read_bytes()).hexdigest()
                    if p3_v16_task4_run else None,
                    "prompt_version": p3_v16_task4.get("prompt_version")
                    if p3_v16_task4_run else None,
                    "model_calls": p3_v16_task4.get("model_calls")
                    if p3_v16_task4_run else None,
                    "quality_verdict": "owner_review_pending" if p3_v16_task4_run else "not_run"},
                "v20_task4": {
                    "path": str(P3_REPORT_V20_TASK4.relative_to(ROOT)).replace("\\", "/")
                    if p3_v20_task4_run else None,
                    "sha256": hashlib.sha256(P3_REPORT_V20_TASK4.read_bytes()).hexdigest()
                    if p3_v20_task4_run else None,
                    "prompt_version": p3_v20_task4.get("prompt_version")
                    if p3_v20_task4_run else None,
                    "model_calls": p3_v20_task4.get("model_calls")
                    if p3_v20_task4_run else None,
                    "quality_verdict": "accepted" if owner_v20_ok else
                    ("owner_review_pending" if p3_v20_task4_run else "not_run"),
                    "owner_review_path": str(P3_OWNER_V20.relative_to(ROOT)).replace("\\", "/")
                    if owner_v20_ok else None,
                    "owner_review_sha256": hashlib.sha256(P3_OWNER_V20.read_bytes()).hexdigest()
                    if owner_v20_ok else None}},
            "g5_1_derivative_contract": {
                "status": "passed" if contract_report["ok"] else "failed",
                "events": contract_report["events"],
                "kinds": contract_report["kinds"],
                "violations": len(contract_report["violations"]),
                "warnings": len(contract_report["warnings"]),
            },
            "g4_derivative_overlay": {
                "status": "applied_safe_subset" if G4_REPORT.is_file() else
                ("safe_writeback_preview_ready" if G4_SAFE.is_file() else
                 ("writeback_preview_ready" if G4_DIFF.is_file() else
                  ("preview_ready" if G4_OVERLAY.is_file() else "not_run"))),
                "path": str(G4_OVERLAY.relative_to(ROOT)).replace("\\", "/")
                if G4_OVERLAY.is_file() else None,
                "sha256": hashlib.sha256(G4_OVERLAY.read_bytes()).hexdigest()
                if G4_OVERLAY.is_file() else None,
                "writeback_preview": str(G4_DIFF.relative_to(ROOT)).replace("\\", "/")
                if G4_DIFF.is_file() else None,
                "safe_writeback_preview": str(G4_SAFE.relative_to(ROOT)).replace("\\", "/")
                if G4_SAFE.is_file() else None,
                "writeback_report": str(G4_REPORT.relative_to(ROOT)).replace("\\", "/")
                if G4_REPORT.is_file() else None,
                "writeback": "partial_123_of_216" if G4_REPORT.is_file() else False,
                "unpriced_ledger": str(G4_UNPRICED.relative_to(ROOT)).replace("\\", "/")
                if G4_UNPRICED.is_file() else None,
                "unpriced": 93 if G4_UNPRICED.is_file() else 0,
                "silent_null": 0,
                "prior_decomposition_preview": {
                    "status": "preview_not_safe" if G4_PRIOR_PREVIEW.is_file() else "not_run",
                    "path": str(G4_PRIOR_PREVIEW.relative_to(ROOT)).replace("\\", "/")
                    if G4_PRIOR_PREVIEW.is_file() else None,
                    "outliers": 15 if G4_PRIOR_PREVIEW.is_file() else 0,
                },
                "three_value_preview": {
                    "status": "preview_ready" if G4_THREE_VALUE.is_file() else "not_run",
                    "path": str(G4_THREE_VALUE.relative_to(ROOT)).replace("\\", "/")
                    if G4_THREE_VALUE.is_file() else None,
                    "cards": 54 if G4_THREE_VALUE.is_file() else 0,
                    "writeback": False,
                },
                "hq_segmented_preview": {
                    "status": "preview_ready" if HQ_SEGMENTED.is_file() else "not_run",
                    "path": str(HQ_SEGMENTED.relative_to(ROOT)).replace("\\", "/")
                    if HQ_SEGMENTED.is_file() else None,
                    "writeback": False,
                },
            },
            "g3_axis_weights": {
                "status": "owner_pairwise_recorded" if G3_WEIGHTS.is_file() else "not_run",
                "path": str(G3_WEIGHTS.relative_to(ROOT)).replace("\\", "/")
                if G3_WEIGHTS.is_file() else None,
                "calibration": "ordinal_and_conditional_not_numeric",
            },
            "gaps": {"archetypes": sorted(ARCHETYPES - set(archetypes)),
                     "derivative_types_in_reference": sorted(KINDS - set(event_types)),
                     "derivative_types": sorted(KINDS - covered_with_probe),
                     "owner_blind_review": "passed" if owner_blind_ok else "not_run",
                     "owner_blind_review_path": str(P3_OWNER_BLIND_V3.relative_to(ROOT)).replace("\\", "/")
                     if owner_blind_ok else None,
                     "four_decision_tasks": (
                         "accepted" if owner_v20_ok else
                         "v20_task4_owner_review_pending" if p3_v20_task4_run else
                         "v16_task4_owner_review_pending" if p3_v16_task4_run else
                         "v15_task4_owner_review_pending" if p3_v15_task4_run else
                         "v14_task4_owner_review_pending" if p3_v14_task4_run else
                         owner_v11_overall or
                         ("v11_owner_review_pending" if p3_v11_four_run else
                          owner_v10_four_overall or
                          ("owner_review_pending" if p3_v10_four_run else latest_verdict)))},
            "rows": rows}


def main(argv=None):
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    raw = (json.dumps(build(), ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    if args.write:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(raw)
    elif args.check and (not OUTPUT.exists() or OUTPUT.read_bytes() != raw):
        raise SystemExit("COVERAGE_MATRIX_STALE")
    data = json.loads(raw)
    print("COVERAGE_MATRIX_%s decks=%d cards=%d gaps=%s" % (
        "WROTE" if args.write else "PASS" if args.check else "PREVIEW",
        data["decks"], data["unique_cards"], data["gaps"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
