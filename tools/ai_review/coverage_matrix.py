"""Reproducible G5 coverage matrix; coverage is not a quality verdict."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from desktop.theory_review import evaluate as evaluate_theory
from tools.ai_review.multi_deck_eval import load_decks
from tools.card_analysis import context_value, deck_service


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "artifacts/ai-review/coverage-matrix-v2.json"
P3_REPORT = ROOT / "artifacts/ai-review/p3-real-v5b.json"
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


def build():
    records, generated = context_value.load()
    decks = load_decks(30)
    if len(decks) != 30:
        raise ValueError("expected 30 reference decks")
    rows = []
    card_ids = set()
    nations = Counter()
    archetypes = Counter()
    legality = Counter()
    for deck in decks:
        analyzed = deck_service.analyze(deck["code"], "standard", "")
        profile = analyzed["deck"]
        combo = profile["main"] + "/" + profile["ally"]
        arch = _archetype(deck["name"])
        legal = bool(analyzed["validation"]["valid"])
        ids = [card["card_id"] for card in analyzed["cards"]]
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
    p3_rows = json.loads(P3_REPORT.read_text(encoding="utf-8")) if P3_REPORT.is_file() else []
    p3_run = isinstance(p3_rows, list) and len(p3_rows) == 4 and all(
        isinstance(row, dict) and row.get("status") == "ok" for row in p3_rows)
    return {"schema": "kdiy.ai-review-coverage/2",
            "scope": "30 existing reference decks; name-based archetype classification; no quality score",
            "source_sha256": hashlib.sha256(context_value.OCCUPANCY.read_bytes()).hexdigest(),
            "decks": len(rows), "unique_cards": len(card_ids),
            "country_pairs": dict(sorted(nations.items())),
            "archetypes": dict(sorted(archetypes.items())),
            "legality": dict(sorted(legality.items())),
            "card_complexity": dict(sorted(complexity.items())),
            "derivative_types_in_decks": dict(sorted(event_types.items())),
            "derivative_event_pool": all_events,
            "derivative_event_theory": theoretical_events,
            "four_decision_task_evidence": {
                "path": "artifacts/ai-review/p3-real-v5b.json" if p3_run else None,
                "sha256": hashlib.sha256(P3_REPORT.read_bytes()).hexdigest() if p3_run else None,
                "runs": len(p3_rows) if isinstance(p3_rows, list) else 0,
                "quality_verdict": "owner_review_pending" if p3_run else "not_run"},
            "gaps": {"archetypes": sorted(ARCHETYPES - set(archetypes)),
                     "derivative_types": sorted(KINDS - set(event_types)),
                     "owner_blind_review": "not_run",
                     "four_decision_tasks": "owner_review_pending" if p3_run else "not_run"},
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
