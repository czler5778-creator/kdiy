"""Read-only, assumption-bound card and derivative valuation.

The same ``card_value`` entry point handles collectible cards and generated
cards.  A numerical event value requires an explicit scenario; missing game
state is a named refusal, never an implicit zero.  This module does not mutate
the occupancy prior or claim empirical calibration.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from desktop.theory_review import evaluate as evaluate_theory
from . import derivative_value


ROOT = Path(__file__).resolve().parents[2]
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"
CATALOGUE = ROOT / "platform/local/derived-cards-v1.json"


def load():
    records = {card["id"]: card for card in json.loads(OCCUPANCY.read_text(encoding="utf-8"))["cards"]}
    generated = json.loads(CATALOGUE.read_text(encoding="utf-8"))["cards"]
    return records, generated


def marginal_edges(card_id, context):
    """Marginal value of declared pair/axis/package edges, counted once.

    Each edge has one identity and one weight. ``axis`` and ``package`` are
    labels on that edge, not extra bonuses. ``target_count`` can cap payoff
    when an effect has a finite target group. No edge weight is inferred.
    """
    counts = Counter(context.get("deck_counts") or {})
    before = 0.0
    after = 0.0
    seen = set()
    for edge in context.get("edges") or []:
        edge_id = edge["id"]
        if edge_id in seen:
            raise ValueError("duplicate context edge: " + edge_id)
        seen.add(edge_id)
        left, right = edge["cards"]
        weight = edge["weight"]
        if type(weight) not in (int, float) or not math.isfinite(weight):
            raise ValueError("edge weight must be finite")
        cap = edge.get("target_count", 1)
        if type(cap) is not int or cap < 1:
            raise ValueError("target_count must be positive integer")
        def edge_value(pool):
            return float(weight) * min(pool[left], pool[right], cap)
        before += edge_value(counts)
        added = counts.copy()
        added[card_id] += 1
        after += edge_value(added)
    return round(after - before, 6)


def card_value(card_id, *, records, generated, context=None):
    """Return one valuation contract for an ordinary or generated card.

    ``context`` may contain explicit marginal deltas keyed by card ID.  A
    generated card uses the same ordinary-card prior when it is in occupancy.
    Weather has verified identity/text but no compatible effect prior yet.
    """
    record = records.get(card_id)
    candidate = generated.get(card_id)
    if record is None and candidate is None:
        return {"card_id": card_id, "value": None, "unpriced_reason": "unknown_card_id"}
    supplied = (context or {}).get("assumed_single_values", {}).get(card_id)
    if supplied is not None:
        if (not isinstance(supplied, dict) or type(supplied.get("value")) not in (int, float)
                or not math.isfinite(supplied["value"]) or not supplied.get("evidence")):
            raise ValueError("assumed single value requires finite value and evidence")
        base = supplied["value"]
        marginal = marginal_edges(card_id, context) if context else 0
        return {"card_id": card_id, "value": round(base + marginal, 6),
                "single_value": base, "context_delta": marginal,
                "scope": "deck_context_assumption", "confidence": "low",
                "calibration": "未校准", "source": supplied["evidence"]}
    if record is None:
        return {"card_id": card_id, "value": None, "unpriced_reason": "effect_model_missing",
                "source": candidate["source"]["path"], "calibration": "未校准"}
    theory = evaluate_theory(record)
    if theory["status"] == "partial":
        return {"card_id": card_id, "value": None, "unpriced_reason": "partial_theory_prior",
                "included_points": theory["included_points"],
                "missing": theory["unpriced_templates"], "calibration": "未校准"}
    if (record.get("derivatives") or {}).get("events"):
        return {"card_id": card_id, "value": None,
                "unpriced_reason": "recursive_derivative_prior",
                "included_points": theory["included_points"], "calibration": "未校准"}
    marginal = marginal_edges(card_id, context) if context else 0
    if type(marginal) not in (int, float):
        raise ValueError("marginal card points must be numeric")
    return {"card_id": card_id, "value": round(theory["theoretical_points"] + marginal, 6),
            "single_value": theory["theoretical_points"], "context_delta": marginal,
            "scope": "deck_context" if context else "single_theory",
            "confidence": theory["confidence"], "calibration": "未校准",
            "source": "platform/local/card-occupancy-v0.json"}


def event_value(source_id, event_index, *, records, generated, scenario=None, context=None):
    events = (records[source_id].get("derivatives") or {}).get("events") or []
    event = events[event_index]
    ref = {"source_card_id": source_id, "event_index": event_index,
           "kind": event["kind"], "candidate_ids": event.get("candidate_ids") or []}
    if event.get("resolution") in derivative_value.BLOCKED:
        return {**ref, "value": None,
                "unpriced_reason": "unresolved_" + event["resolution"]}
    if scenario is None:
        return {**ref, "value": None,
                "unpriced_reason": "scenario_required"}
    utilities = {}
    for card_id in ref["candidate_ids"]:
        candidate = card_value(card_id, records=records, generated=generated,
                               context=context)
        if candidate["value"] is None:
            return {**ref, "value": None,
                    "unpriced_reason": "candidate_" + candidate["unpriced_reason"],
                    "blocked_candidate_id": card_id}
        utilities[card_id] = candidate["value"]
    supplied = dict(scenario)
    supplied["utilities"] = utilities
    costs = {card_id: row.get("printed_cost", row.get("cost"))
             for card_id, row in records.items()}
    costs.update({card_id: row["cost"] for card_id, row in generated.items()
                  if card_id not in costs})
    try:
        result = derivative_value.evaluate_event(event, supplied, costs)
    except (ValueError, KeyError, TypeError) as exc:
        return {**ref, "value": None, "unpriced_reason": "scenario_incomplete",
                "detail": str(exc)[:200]}
    return {**ref, "value": result["expected_contribution"],
            "unpriced_reason": None, "scenario": result,
            "candidate_valuation": "card_value", "calibration": "未校准"}


def source_value(source_id, *, records, generated, scenarios=None, context=None):
    """Credit each priced event once; keep the old total separate.

    The old effect prior may already include generated output.  Until its
    component can be decomposed, an additive *total* would double count, so
    only the explicit derivative ledger is returned.
    """
    record = records[source_id]
    events = (record.get("derivatives") or {}).get("events") or []
    scenarios = scenarios or {}
    results = [event_value(source_id, i, records=records, generated=generated,
                           scenario=scenarios.get(i), context=context)
               for i in range(len(events))]
    priced = [row["value"] for row in results if row["value"] is not None]
    return {"card_id": source_id, "legacy_included_points": record.get("total_points"),
            "derivative_contribution": round(sum(priced), 6) if priced else None,
            "priced_events": len(priced), "events": results,
            "combined_value": None,
            "combined_unpriced_reason": "legacy_generation_prior_not_decomposed",
            "occupancy_modified": False}


def coverage(*, records, generated):
    rows = [source_value(card_id, records=records, generated=generated)
            for card_id, record in records.items()
            if (record.get("derivatives") or {}).get("events")]
    events = [event for row in rows for event in row["events"]]
    assert len(rows) == 216 and len(events) == 248
    assert all(event["value"] is not None or event.get("unpriced_reason") for event in events)
    return {"schema": "kdiy.derivative-coverage/1", "source_cards": len(rows),
            "events": len(events), "priced": sum(e["value"] is not None for e in events),
            "unpriced_reasons": dict(Counter(e["unpriced_reason"] for e in events
                                             if e["value"] is None)),
            "occupancy_modified": False}
