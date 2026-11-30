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


def _targets(context):
    # deck_counts alone cannot tell type; callers may pass explicit target counts.
    supplied = (context or {}).get("target_counts") or {}
    return {
        "ground": int(supplied.get("ground", 3)),
        "air": int(supplied.get("air", 1)),
        "units": int(supplied.get("units", 3)),
        "enemy_units": int(supplied.get("enemy_units", 2)),
        "deployments": int(supplied.get("deployments", 2)),
        "hand_units": int(supplied.get("hand_units", 2)),
        "hand_size": int(supplied.get("hand_size", 5)),
    }


def weather_utility(card, context=None):
    """Theoretical, uncalibrated utility for a generated weather variant.

    This is a point-scale heuristic from the simulator's effect components. It
    is *not* empirical calibration and must not be presented as such.
    """
    state_required = {
        "stats_by_type_temp",  # card text says all land/air; simulator currently touches friendly units
        "all_units_attack_temp_pin_unattacked", "both_shuffle_hands_draw",
        "all_units_retreat", "remove_two_expensive_both",
        "all_units_stats_and_op_2", "draw_then_hq_damage_by_hand",
        "hand_cost_swap",
    }
    components = (card.get("effects") or {}).get("components") or []
    if any(component.get("kind") in state_required for component in components):
        return {"card_id": card.get("card_id"), "value": None,
                "unpriced_reason": "opposing_or_hand_state_required",
                "required_inputs": ["friendly_and_enemy_board", "both_hands", "effect_timing"],
                "calibration": "未校准"}
    targets = _targets(context)
    total = 0.0
    notes = []
    for component in components:
        kind = component.get("kind")
        if kind == "friendly_stats_and_op_temp":
            value = (component.get("attack", 0) * targets["units"] * 0.8
                     - component.get("op_cost", 0) * targets["units"] * 0.5)
            total += value
            notes.append("friendly stats/op")
        elif kind == "deploy_random_damage":
            total += targets["deployments"] * 3 * 0.8
            notes.append("deploy damage")
        elif kind == "deploy_rule_blitz_stats":
            total += targets["deployments"] * (component.get("attack", 0) * 0.8 + 1.5)
            notes.append("deploy blitz/stats")
        elif kind == "copy_friendly_to_support_pin":
            total += 4.0 - 1.0
            notes.append("copy pinned unit")
        elif kind == "hand_units_to_battlefield_pinned":
            total += targets["hand_units"] * 3.0
            notes.append("hand units to board, pinned")
        elif kind == "friendly_stats_perm":
            total += targets["units"] * (component.get("attack", 0) * 0.8
                                         + component.get("defense", 0) * 0.4)
            notes.append("permanent friendly stats")
        elif kind == "air_free_and_hq_hit":
            total += targets["air"] * 4.0
            notes.append("air free/hq pressure")
        elif kind == "damage_distribute_enemies":
            total += min(component.get("amount", 0), targets["enemy_units"] + 1) * 1.0
            notes.append("distributed damage")
        elif kind == "random_enemy_unit_damage":
            total += min(component.get("amount", 0), 5) * 1.0
            notes.append("random unit damage")
        elif kind == "friendly_defense_distribute":
            total += component.get("amount", 0) * 0.4
            notes.append("defense distribution")
        elif kind == "inhibit_target_draw_one":
            total += 1.0 + 1.5
            notes.append("inhibit + draw")
        elif kind == "enemy_attack_temp":
            total += abs(component.get("attack", 0)) * targets["enemy_units"] * 0.8
            notes.append("enemy attack debuff")
        elif kind == "damage_then_repeat_random_enemies":
            total += component.get("target", 3) + 2 * 1.0
            notes.append("target + repeat damage")
        elif kind == "retreat_then_destroy_random_enemy":
            total += 2.0 + 4.0
            notes.append("retreat + destroy")
        elif kind == "damage_target_and_adjacent":
            total += component.get("amount", 0) + 2 * component.get("adjacent", 0)
            notes.append("target + adjacent damage")
        elif kind == "friendly_infantry_extra_action":
            total += min(targets["ground"], 2) * 3.0
            notes.append("infantry extra action")
        elif kind == "pin_all_enemies":
            total += targets["enemy_units"] * 1.0
            notes.append("pin enemies")
        elif kind == "draw_then_discard":
            total += component.get("draw", 0) * 1.5 - 1.0
            notes.append("draw then discard")
        elif kind == "friendly_defense_by_type":
            total += (targets["ground"] * component.get("other", 0) * 0.4
                      + component.get("hq", 0) * 0.4)
            notes.append("defense by type")
        else:
            return {"card_id": card.get("card_id"), "value": None,
                    "unpriced_reason": "unsupported_weather_effect_kind",
                    "effect_kind": kind, "calibration": "未校准"}
    return {"card_id": card.get("card_id"), "value": round(total, 6),
            "scope": "theoretical_weather_utility", "confidence": "low",
            "calibration": "未校准", "assumptions": targets, "notes": notes,
            "evidence": "weather_effects.VARIANTS + simulator component descriptions"}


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


def deck_context(cards, *, records, generated):
    """Evidence-only axis state from a deck list, with no invented weights."""
    counts = {row["card_id"]: int(row.get("count") or 1) for row in cards}
    forecasts = []
    payoff = []
    ramp = []
    command_points = []
    high_cost = []
    unit_types = {"infantry", "tank", "artillery", "fighter", "bomber"}
    targets = Counter()
    for card_id, count in counts.items():
        record = records.get(card_id) or {}
        if any(event.get("kind") == "forecast" for event in
               (record.get("derivatives") or {}).get("events") or []):
            forecasts.append({"card_id": card_id, "count": count})
        if (record.get("derivatives") or {}).get("payoff_directions"):
            payoff.append({"card_id": card_id, "count": count,
                           "directions": record["derivatives"]["payoff_directions"]})
        if any(item.get("verb") == "grant_cp" and not item.get("fallback")
               and item.get("source_template") == "grant_cp_slot"
               for item in record.get("meta_effects") or []):
            ramp.append({"card_id": card_id, "count": count})
        elif any(item.get("verb") == "grant_cp" and not item.get("fallback")
                 for item in record.get("meta_effects") or []):
            command_points.append({"card_id": card_id, "count": count})
        if (record.get("printed_cost", record.get("cost")) or 0) >= 6:
            high_cost.append({"card_id": card_id, "count": count})
        if record.get("type") in unit_types:
            targets[record["type"]] += count
    weather_ids = [card_id for card_id, card in generated.items()
                   if card["source"]["kind"] == "weather_variant"]
    return {"schema": "kdiy.deck-context/1", "deck_counts": counts,
            "axes": {
                "weather": {"derivative_sources": forecasts, "payoffs": payoff,
                            "generated_candidate_ids": weather_ids if forecasts else [],
                            "target_group_in_deck": dict(targets),
                            "saturation_rule": "at_most_one_weather_play_per_turn",
                            "value": None, "unpriced_reason": "variant_utility_and_game_state_missing"},
                "ramp_high": {"direct_supply": ramp, "payoffs": high_cost,
                              "command_points": command_points,
                              "value": None, "unpriced_reason": "timing_and_draw_state_missing"},
            },
            "pair_accounting": "one_edge_one_weight; axis/package are labels",
            "calibration": "未校准"}


def card_value(card_id, *, records, generated, context=None, theoretical=False,
               ignore_derivatives=False, _stack=()):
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
    if record is None and candidate is not None and candidate.get("source", {}).get("kind") == "weather_variant":
        base = weather_utility(candidate, context)
        if base["value"] is None:
            return base
        marginal = marginal_edges(card_id, context) if context else 0
        base["value"] = round(base["value"] + marginal, 6)
        base["context_delta"] = marginal
        base["scope"] = "weather_utility_with_deck_context" if context else "theoretical_weather_utility"
        return base
    if record is None:
        return {"card_id": card_id, "value": None, "unpriced_reason": "effect_model_missing",
                "source": candidate["source"]["path"], "calibration": "未校准"}
    theory = evaluate_theory(record)
    access_only = (candidate is not None and theory["status"] == "partial"
                   and record.get("access_unpriced")
                   and not theory["unpriced_templates"] and not record.get("no_l1"))
    if theory["status"] == "partial" and not access_only:
        return {"card_id": card_id, "value": None, "unpriced_reason": "partial_theory_prior",
                "included_points": theory["included_points"],
                "missing": theory["unpriced_templates"], "calibration": "未校准"}
    if (record.get("derivatives") or {}).get("events") and ignore_derivatives:
        base = theory["included_points"] if access_only else theory["theoretical_points"]
        marginal = marginal_edges(card_id, context) if context else 0
        return {"card_id": card_id, "value": round(base + marginal, 6),
                "single_value": base, "context_delta": marginal,
                "scope": "base_only_derivative", "derivative_excluded": True,
                "confidence": theory["confidence"], "calibration": "未校准",
                "source": "platform/local/card-occupancy-v0.json"}
    if (record.get("derivatives") or {}).get("events"):
        bundles = (context or {}).get("event_scenarios") or {}
        if card_id in _stack:
            return {"card_id": card_id, "value": None,
                    "unpriced_reason": "derivative_cycle", "calibration": "未校准"}
        if card_id in bundles:
            nested = source_value(card_id, records=records, generated=generated,
                                  scenarios=bundles[card_id], context=context,
                                  theoretical=theoretical,
                                  _stack=_stack + (card_id,))
            if nested["combined_value"] is not None:
                marginal = marginal_edges(card_id, context)
                return {"card_id": card_id,
                        "value": round(nested["combined_value"] + marginal, 6),
                        "single_value": nested["combined_value"],
                        "context_delta": marginal, "scope": "nested_derivative_scenario",
                        "confidence": "low", "calibration": "未校准",
                        "source": "platform/local/card-occupancy-v0.json"}
        if theoretical:
            nested = source_value(card_id, records=records, generated=generated,
                                  context=context, theoretical=True,
                                  _stack=_stack + (card_id,))
            if nested["combined_value"] is not None:
                marginal = marginal_edges(card_id, context) if context else 0
                return {"card_id": card_id,
                        "value": round(nested["combined_value"] + marginal, 6),
                        "single_value": nested["combined_value"],
                        "context_delta": marginal, "scope": "nested_theoretical_derivative",
                        "confidence": "low", "calibration": "未校准",
                        "source": "platform/local/card-occupancy-v0.json"}
            contribution = nested.get("derivative_contribution")
            if isinstance(contribution, (int, float)):
                # The legacy prior may not be decomposable, but the explicit
                # derivative ledger still gives a lower-bound estimate. Use it
                # instead of falling back to 0 solely because the old generation
                # prior was not split.
                estimate = float(nested.get("legacy_included_points") or 0) + float(contribution)
                marginal = marginal_edges(card_id, context) if context else 0
                return {"card_id": card_id,
                        "value": round(estimate + marginal, 6),
                        "single_value": round(estimate, 6),
                        "context_delta": marginal, "scope": "nested_derivative_estimate",
                        "combined_estimate": True,
                        "estimate_basis": "legacy_included_points+derivative_contribution",
                        "confidence": "low", "calibration": "未校准",
                        "source": "platform/local/card-occupancy-v0.json"}
        return {"card_id": card_id, "value": None,
                "unpriced_reason": "recursive_derivative_prior",
                "included_points": theory["included_points"], "calibration": "未校准"}
    marginal = marginal_edges(card_id, context) if context else 0
    if type(marginal) not in (int, float):
        raise ValueError("marginal card points must be numeric")
    single = theory["included_points"] if access_only else theory["theoretical_points"]
    return {"card_id": card_id, "value": round(single + marginal, 6),
            "single_value": single, "context_delta": marginal,
            "scope": "deck_context" if context else "single_theory",
            "confidence": theory["confidence"], "calibration": "未校准",
            "access_path": "source_event" if access_only else "ordinary",
            "source": "platform/local/card-occupancy-v0.json"}


def theoretical_scenario(event):
    """A full-chain theoretical assumption set, never empirical calibration."""
    scenario = {
        "trigger_probability": 1.0, "space_probability": 1.0,
        "delivery_probability": 1.0, "use_probability": 1.0,
        "expected_trigger_count": 1.0, "hand_space_cost": 0.0,
        "cp_shadow_price": 1.0, "draw_probability": 1.0,
        "weather_cost_discount": 0.0,
    }
    if event.get("kind") == "forecast":
        scenario["direction"] = "blue_sky"
    return scenario


def event_value(source_id, event_index, *, records, generated, scenario=None, context=None,
                theoretical=False, _stack=()):
    events = (records[source_id].get("derivatives") or {}).get("events") or []
    event = events[event_index]
    ref = {"source_card_id": source_id, "event_index": event_index,
           "kind": event["kind"], "candidate_ids": event.get("candidate_ids") or []}
    if event.get("resolution") in derivative_value.BLOCKED:
        return {**ref, "value": None,
                "unpriced_reason": "unresolved_" + event["resolution"]}
    if scenario is None and theoretical:
        scenario = dict(theoretical_scenario(event))
        if event.get("kind") == "transform":
            source_record = records.get(source_id) or {}
            theory = evaluate_theory(source_record)
            scenario["replaced_utility"] = float(
                theory.get("included_points") or theory.get("theoretical_points") or 0.0)
            scenario["replaced_utility_assumption"] = "theoretical_source_card_value"
    if scenario is None:
        return {**ref, "value": None,
                "unpriced_reason": "scenario_required"}
    selected = event
    if event.get("selection") == "named" and len(ref["candidate_ids"]) > 1:
        chosen = event.get("resolved_id")
        if chosen not in ref["candidate_ids"]:
            return {**ref, "value": None,
                    "unpriced_reason": "named_candidate_not_resolved"}
        selected = {**event, "candidate_ids": [chosen]}
    utilities = {}
    base_fallbacks = []
    for card_id in selected["candidate_ids"]:
        candidate = card_value(card_id, records=records, generated=generated,
                               context=context, theoretical=theoretical,
                               _stack=_stack or (source_id,))
        if candidate["value"] is None and theoretical:
            fallback = card_value(card_id, records=records, generated=generated,
                                  context=context, theoretical=theoretical,
                                  ignore_derivatives=True,
                                  _stack=_stack or (source_id,))
            if fallback["value"] is not None:
                candidate = fallback
                base_fallbacks.append(card_id)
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
        result = derivative_value.evaluate_event(selected, supplied, costs)
    except (ValueError, KeyError, TypeError) as exc:
        return {**ref, "value": None, "unpriced_reason": "scenario_incomplete",
                "detail": str(exc)[:200]}
    result["base_fallbacks"] = base_fallbacks
    return {**ref, "value": result["expected_contribution"],
            "unpriced_reason": None, "scenario": result,
            "candidate_valuation": "card_value", "calibration": "未校准"}


def source_value(source_id, *, records, generated, scenarios=None, context=None,
                 theoretical=False, _stack=()):
    """Credit each priced event once; keep the old total separate.

    The old effect prior may already include generated output.  Until its
    component can be decomposed, an additive *total* would double count, so
    only the explicit derivative ledger is returned.
    """
    record = records[source_id]
    events = (record.get("derivatives") or {}).get("events") or []
    scenarios = scenarios or (context or {}).get("event_scenarios", {}).get(source_id) or {}
    results = [event_value(source_id, i, records=records, generated=generated,
                           scenario=scenarios.get(i, scenarios.get(str(i))), context=context,
                           theoretical=theoretical,
                           _stack=_stack or (source_id,))
               for i in range(len(events))]
    if record.get("combined_value") is not None:
        marginal = marginal_edges(source_id, context) if context else 0
        return {"card_id": source_id,
                "legacy_included_points": record.get("total_points"),
                "derivative_contribution": record.get("derivative_contribution"),
                "priced_events": len(events),
                "events": results,
                "combined_value": record.get("combined_value"),
                "derivative_floor": record.get("derivative_floor"),
                "derivative_expected": record.get("derivative_expected"),
                "derivative_ceiling": record.get("derivative_ceiling"),
                "combined_unpriced_reason": None,
                "occupancy_modified": True,
                "value": round(float(record["combined_value"]) + marginal, 6),
                "single_value": record.get("combined_value"),
                "scope": "written_derivative_overlay",
                "confidence": "low", "calibration": "未校准",
                "source": "platform/local/card-occupancy-v0.json"}
    priced = [row["value"] for row in results if row["value"] is not None]
    details = record.get("effects_detail") or []
    generation_prior = sum(float(item.get("points") or 0) for item in details
                           if item.get("class") == "summon")
    effect_points = sum(float(item.get("points") or 0) for item in details)
    opaque_generation = any(event.get("kind") != "forecast" for event in events) and not any(
        item.get("class") == "summon" for item in details)
    mixed_generation = any(item.get("class") != "summon" and any(
        token in str(item.get("template") or "") for token in
        ("add_named", "develop", "shuffle", "copy_", "summon", "spawn", "convert_"))
        for item in details)
    decomposable = (not opaque_generation and not mixed_generation
                    and not record.get("unknown_templates")
                    and all(not item.get("unpriced") for item in details)
                    and abs(effect_points - float(record.get("effect_points") or 0)) < 1e-6)
    combined = (round(float(record["total_points"]) - generation_prior + sum(priced), 6)
                if decomposable and len(priced) == len(events) and events else None)
    return {"card_id": source_id, "legacy_included_points": record.get("total_points"),
            "derivative_contribution": round(sum(priced), 6) if priced else None,
            "priced_events": len(priced), "events": results,
            "generation_prior_removed": round(generation_prior, 6) if decomposable else None,
            "combined_value": combined,
            "combined_unpriced_reason": None if combined is not None else (
                "event_unpriced" if len(priced) != len(events) else
                "legacy_generation_prior_not_decomposed"),
            "occupancy_modified": False}


def coverage(*, records, generated, theoretical=False):
    rows = [source_value(card_id, records=records, generated=generated,
                         theoretical=theoretical)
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
