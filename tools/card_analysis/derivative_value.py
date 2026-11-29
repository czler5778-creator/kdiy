"""Exact scenario arithmetic for derivative outputs, never a default price.

The caller supplies gross utility in the same point scale as its CP shadow
price, plus trigger, delivery, capacity, and use assumptions. No empirical
accuracy is implied. This result is deliberately not added to v0 card points.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from . import weather_eval


BLOCKED = {"ambiguous_refused", "missing", "partial_pool",
           "pool_or_target_not_enumerated", "state_required", "delivery_conflict"}
CHOICE = {"show_three_choose_one", "show_up_to_three_then_choose_one"}
RANDOM_ONE = {"random_one", "random_one_copy",
              "uniform_random_one_simulator_assumption", "copy_one"}
DETERMINISTIC = {"named", "named_pool", "same_card"}


def _finite(value, name, *, lower=None, upper=None):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    result = float(value)
    if lower is not None and result < lower or upper is not None and result > upper:
        raise ValueError(f"{name} outside allowed range")
    return result


def _probabilities(scenario):
    names = ("trigger_probability", "space_probability", "delivery_probability",
             "use_probability")
    return {name: _finite(scenario[name], name, lower=0, upper=1) for name in names}


def _choice_expected(values, shown):
    """E[max] for a uniform sample without replacement, in O(n log n)."""
    ordered = sorted(values)
    n = len(ordered)
    k = min(shown, n)
    denominator = math.comb(n, k)
    return sum(value * math.comb(rank, k - 1) / denominator
               for rank, value in enumerate(ordered) if rank >= k - 1)


def evaluate_event(event, scenario, printed_costs):
    """Compute a separate, assumption-bound marginal contribution.

    `utilities` are *gross* per-output scenario values before output play
    cost. The source card's own cost is not subtracted here. Hand outputs may
    be left unplayed; forced board outputs can have negative value.
    """
    resolution = event.get("resolution")
    if resolution in BLOCKED:
        raise ValueError(f"candidate identity or state unresolved: {resolution}")
    utilities = scenario["utilities"]
    if not isinstance(utilities, dict):
        raise ValueError("utilities must map candidate ids to gross utility")
    cp_price = _finite(scenario["cp_shadow_price"], "cp_shadow_price", lower=0)
    probs = _probabilities(scenario)
    triggers = _finite(scenario["expected_trigger_count"], "expected_trigger_count", lower=0)
    hand_cost = _finite(scenario["hand_space_cost"], "hand_space_cost", lower=0)
    if event.get("kind") == "forecast":
        if event.get("resolution") != "direction_and_random_tier_pool":
            raise ValueError("forecast pool unavailable")
        direction = scenario["direction"]
        detail = weather_eval.evaluate_direction(
            direction, utilities, cp_shadow_price=cp_price,
            hand_space_probability=probs["space_probability"],
            use_probability=probs["use_probability"],
            delay_factor=probs["delivery_probability"],
            weather_cost_discount=_finite(scenario["weather_cost_discount"],
                                          "weather_cost_discount", lower=0))
        value = (detail["expected_after_constraints"] - hand_cost
                 * probs["space_probability"] * probs["delivery_probability"])
        value *= probs["trigger_probability"] * triggers
        return {"schema": "kdiy.derivative-scenario/1", "kind": "forecast",
                "expected_contribution": round(value, 6), "selection_detail": detail,
                "assumptions": {key: scenario[key] for key in scenario if key != "utilities"},
                "included_in_card_total": False, "calibration": "情景输入；未校准"}
    ids = list(event.get("candidate_ids") or [])
    if not ids:
        raise ValueError("empty candidate pool")
    missing = [card_id for card_id in ids if card_id not in utilities]
    if missing:
        raise ValueError("missing utilities: " + ", ".join(missing[:8]))
    destination = event.get("destination")
    if destination not in ("hand", "board", "deck"):
        raise ValueError(f"unsupported output destination: {destination}")
    if event.get("kind") == "transform" and destination != "board":
        raise ValueError("transform destination must be board")
    replaced_utility = (_finite(scenario["replaced_utility"], "replaced_utility")
                        if event.get("kind") == "transform" else 0.0)
    draw_probability = (_finite(scenario["draw_probability"], "draw_probability",
                                lower=0, upper=1) if destination == "deck" else 1.0)
    values = []
    for card_id in ids:
        gross = _finite(utilities[card_id], card_id)
        if destination == "board":
            play_cost = 0.0
        elif event.get("output_cost_delta") == "set_to_zero":
            play_cost = 0.0
        else:
            if card_id not in printed_costs:
                raise ValueError(f"missing printed cost: {card_id}")
            play_cost = _finite(printed_costs[card_id], f"cost:{card_id}", lower=0)
        net = gross - cp_price * play_cost
        values.append(max(0.0, net) if destination == "hand" else net)
    selection = event.get("selection")
    if selection in CHOICE:
        per_output = _choice_expected(values, 3)
    elif selection in RANDOM_ONE:
        per_output = sum(values) / len(values)
    elif selection in DETERMINISTIC and len(values) == 1:
        per_output = values[0]
    else:
        raise ValueError(f"unsupported selection: {selection}")
    quantity = event.get("quantity")
    if quantity is None:
        quantity = 1 if len(ids) == 1 else None
    if type(quantity) is not int or quantity <= 0:
        raise ValueError("unknown output quantity")
    before_constraints = quantity * per_output
    if event.get("kind") == "transform":
        before_constraints -= replaced_utility * quantity
    benefit = before_constraints * math.prod(probs.values()) * triggers * draw_probability
    hand_penalty = (quantity * hand_cost * probs["trigger_probability"]
                    * probs["space_probability"] * probs["delivery_probability"]
                    * triggers if destination == "hand" else 0.0)
    value = benefit - hand_penalty
    return {"schema": "kdiy.derivative-scenario/1", "kind": event.get("kind"),
            "selection": selection, "candidate_count": len(ids),
            "expected_per_output": round(per_output, 6),
            "expected_before_constraints": round(before_constraints, 6),
            "hand_space_penalty": round(hand_penalty, 6),
            "expected_contribution": round(value, 6),
            "assumptions": {key: scenario[key] for key in scenario if key != "utilities"},
            "included_in_card_total": False, "calibration": "情景输入；未校准"}


def main(argv=None):
    parser = argparse.ArgumentParser(description="衍生物情景贡献计算（不写回单卡总分）")
    parser.add_argument("--card", required=True)
    parser.add_argument("--event", type=int, default=0)
    parser.add_argument("--scenario", type=Path, required=True)
    args = parser.parse_args(argv)
    cards = json.loads((weather_eval.ROOT / "platform/local/card-occupancy-v0.json")
                       .read_text(encoding="utf-8"))["cards"]
    by_id = {card["id"]: card for card in cards}
    if args.card not in by_id:
        parser.error("unknown card id")
    events = (by_id[args.card].get("derivatives") or {}).get("events") or []
    if not 0 <= args.event < len(events):
        parser.error("event index out of range")
    scenario = json.loads(args.scenario.read_text(encoding="utf-8"))
    prices = {card["id"]: card.get("printed_cost", card.get("cost")) for card in cards}
    result = evaluate_event(events[args.event], scenario, prices)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
