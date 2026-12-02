# -*- coding: utf-8 -*-
"""G4 read-only three-value preview for the 54 legacy-prior cards.

Phase 1 model:
- immediate outputs only (depth 1);
- choice = max, random = mean, add-all = portfolio-discounted sum;
- floor / expected / ceiling kept separately;
- transform floor = 0, loss recorded separately;
- no occupancy write.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from tools.card_analysis import common, context_value

ROOT = Path(__file__).resolve().parents[2]
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"
OVERLAY = ROOT / "artifacts/card-analysis/derivative-overlay-preview-20261201.json"
DAMAGE_MODEL = ROOT / "artifacts/card-analysis/damage-card-model-merged-20261201.json"
RECURRING = ROOT / "artifacts/card-analysis/recurring-engine-preview-20261201.json"
DECOMP = ROOT / "artifacts/card-analysis/derivative-prior-decomposition-preview-20261201.json"
PRIOR_WRITEBACK = ROOT / "artifacts/card-analysis/derivative-prior-writeback-preview-20261202.json"
DEFAULT_OUT = ROOT / "artifacts/card-analysis/derivative-three-value-preview-20261201.json"

CHOICE_SELECTIONS = {"show_three_choose_one", "show_up_to_three_then_choose_one",
                     "named_pool", "choose_direction_then_one_of_three_shown_tiers"}
RANDOM_SELECTIONS = {"random_one"}
CP_VALUE = 1.0
HAND_ACCESS_FACTOR = 0.6
BOARD_ACCESS_FACTOR = 0.9
DAMAGE_CARD_VALUES = {
    "manhattan_project": 27.085295,
    "air_blitz": 3.155,
    "km_bismarck": 8.85,
}
if DAMAGE_MODEL.is_file():
    catalog = common.load_catalog()
    damage_data = json.loads(DAMAGE_MODEL.read_text(encoding="utf-8"))
    for item in damage_data.get("items") or []:
        if item.get("status") not in ("modeled", "variable_scenario", "random_scenario"):
            continue
        card_type = (catalog.cards.get(item["card_id"]) or {}).get("type")
        if card_type == "order":
            DAMAGE_CARD_VALUES[item["card_id"]] = item["expected"]

RECURRING_VALUES = {}
if RECURRING.is_file():
    for row in json.loads(RECURRING.read_text(encoding="utf-8")).get("items") or []:
        RECURRING_VALUES[row["card_id"]] = row


def _delivered_value(value, event):
    if value is None:
        return None
    value = float(value)
    if event.get("destination") == "hand":
        cost = float(event.get("output_play_cost") or 0)
        return max(0.0, value - cost * CP_VALUE) * HAND_ACCESS_FACTOR
    if event.get("destination") == "board":
        return value * BOARD_ACCESS_FACTOR
    return value


def _quantity_for_event(event, card_text):
    quantity = int(event.get("quantity") or 1)
    name = str(event.get("output_name") or "")
    if name:
        match = re.search(r"(\d+)\s*张[“\"]?" + re.escape(name), card_text)
        if match:
            quantity = max(quantity, int(match.group(1)))
    return quantity


def _base_value(card_id, records, generated):
    result = context_value.card_value(card_id, records=records, generated=generated,
                                      theoretical=True, ignore_derivatives=True)
    return result.get("value")


def _event_bounds(event, records, generated, fallback_value=None):
    kind = event.get("kind")
    selection = event.get("selection") or ""
    candidates = event.get("candidate_ids") or []
    if kind == "transform":
        value = event.get("value")
        if value is None:
            value = fallback_value
        if value is None:
            return None
        # A transform is a loss. Optional transform: worst/expected = loss,
        # best = keep the original card. Never let floor exceed expected.
        return {"floor": min(0.0, float(value)),
                "expected": min(0.0, float(value)),
                "ceiling": 0.0, "method": "transform_optional_loss"}
    values = []
    for card_id in candidates:
        value = DAMAGE_CARD_VALUES.get(card_id)
        if value is None:
            value = _base_value(card_id, records, generated)
        value = _delivered_value(value, event)
        if value is not None:
            values.append(float(value))
    if not values:
        value = event.get("value")
        if value is None:
            value = fallback_value
        value = _delivered_value(value, event)
        if value is None:
            return None
        values = [float(value)]
    if selection in CHOICE_SELECTIONS:
        return {"floor": min(values), "expected": max(values),
                "ceiling": max(values), "method": "choice_max"}
    if selection in RANDOM_SELECTIONS:
        return {"floor": min(values), "expected": sum(values) / len(values),
                "ceiling": max(values), "method": "random_mean"}
    return {"floor": min(values), "expected": sum(values),
            "ceiling": sum(values), "method": "add_all_sum"}


def build():
    overlay = json.loads(OVERLAY.read_text(encoding="utf-8"))
    occupancy = json.loads(OCCUPANCY.read_text(encoding="utf-8"))
    cards = {card["id"]: card for card in occupancy.get("cards") or []}
    records, generated = context_value.load()
    prior_ids = {row["card_id"] for row in
                 json.loads(DECOMP.read_text(encoding="utf-8")).get("items") or []}
    written_ids = {row["card_id"] for row in
                   json.loads(PRIOR_WRITEBACK.read_text(encoding="utf-8")).get("items") or []}
    rows = []
    for item in overlay["items"]:
        if (item["card_id"] not in prior_ids
                and item.get("combined_unpriced_reason") != "legacy_generation_prior_not_decomposed"
                and item.get("derivative_expected") is None):
            continue
        card = cards[item["card_id"]]
        if item.get("derivative_expected") is not None:
            rows.append({"card_id": item["card_id"], "status": "ok",
                         "legacy_total": card.get("total_points"),
                         "floor": item["derivative_floor"],
                         "expected": item["derivative_expected"],
                         "ceiling": item["derivative_ceiling"],
                         "method": "written_metadata",
                         "events": [], "writeback": False})
            continue
        if item["card_id"] in RECURRING_VALUES:
            recurring = RECURRING_VALUES[item["card_id"]]
            rows.append({"card_id": item["card_id"], "status": "ok",
                         "legacy_total": card.get("total_points"),
                         "floor": recurring["floor"],
                         "expected": recurring["expected"],
                         "ceiling": recurring["ceiling"],
                         "method": "recurring_engine",
                         "events": [], "writeback": False})
            continue
        if item["card_id"] in written_ids and item.get("combined_value") is not None:
            rows.append({"card_id": item["card_id"], "status": "ok",
                         "legacy_total": card.get("total_points"),
                         "floor": item["combined_value"],
                         "expected": item["combined_value"],
                         "ceiling": item["combined_value"],
                         "method": "written_combined",
                         "events": [], "writeback": False})
            continue
        if item["card_id"] in RECURRING_VALUES:
            recurring = RECURRING_VALUES[item["card_id"]]
            rows.append({"card_id": item["card_id"], "status": "ok",
                         "legacy_total": card.get("total_points"),
                         "floor": recurring["floor"],
                         "expected": recurring["expected"],
                         "ceiling": recurring["ceiling"],
                         "method": "recurring_engine",
                         "events": [], "writeback": False})
            continue
        source_events = (records[item["card_id"]].get("derivatives") or {}).get("events") or []
        card_text = str((cards[item["card_id"]] or {}).get("effect") or "")
        choice_mode = "抉择" in card_text or "或" in card_text
        details = card.get("effects_detail") or []
        generation_prior = sum(float(detail.get("points") or 0) for detail in details
                               if detail.get("class") == "summon")
        event_rows = []
        for index, event in enumerate(source_events):
            overlay_event = (item.get("events") or [])[index]
            if (event.get("kind") == "granted_develop"
                    and "each_turn" in str(event.get("timing") or "")):
                event_rows.append({"index": index, "kind": event.get("kind"),
                                   "status": "repeatable_unpriced",
                                   "reason": "repeatable_each_turn_duration_required"})
                continue
            bounds = _event_bounds(event, records, generated,
                                   fallback_value=overlay_event.get("value"))
            if bounds is not None:
                quantity = _quantity_for_event(event, card_text)
                for key in ("floor", "expected", "ceiling"):
                    bounds[key] = round(bounds[key] * quantity, 6)
                bounds["quantity"] = quantity
            if bounds is None:
                event_rows.append({"index": index, "kind": event.get("kind"),
                                   "status": "unpriced"})
                continue
            event_rows.append({"index": index, "kind": event.get("kind"),
                               "selection": event.get("selection"),
                               **bounds, "status": "ok"})
        if any(row["status"] != "ok" for row in event_rows):
            rows.append({"card_id": item["card_id"], "status": "unpriced",
                         "events": event_rows})
            continue
        # Additional outputs compete for hand/play resources.
        event_rows.sort(key=lambda row: row["expected"], reverse=True)
        if choice_mode and len(event_rows) > 1:
            expected = max(row["expected"] for row in event_rows)
            floor = min(row["floor"] for row in event_rows)
            ceiling = max(row["ceiling"] for row in event_rows)
            method = "choice_max"
        else:
            discounts = [0.85 ** rank for rank in range(len(event_rows))]
            expected = sum(row["expected"] * discount
                           for row, discount in zip(event_rows, discounts))
            floor = sum(row["floor"] * discount
                        for row, discount in zip(event_rows, discounts))
            ceiling = sum(row["ceiling"] * discount
                          for row, discount in zip(event_rows, discounts))
            method = "depth1_portfolio_0.85"
        base = float(card.get("total_points") or 0) - generation_prior
        rows.append({
            "card_id": item["card_id"],
            "status": "ok",
            "legacy_total": card.get("total_points"),
            "generation_prior": generation_prior,
            "expected": round(max(0.0, base + expected), 6),
            "floor": round(max(0.0, base + floor), 6),
            "ceiling": round(max(0.0, base + ceiling), 6),
            "method": method,
            "events": event_rows,
            "writeback": False,
        })
    return {
        "schema": "kdiy.derivative-three-value-preview/1",
        "depth": 1,
        "portfolio_discount": 0.85,
        "access_model": {"cp_value": CP_VALUE, "hand_factor": HAND_ACCESS_FACTOR,
                         "board_factor": BOARD_ACCESS_FACTOR},
        "damage_card_values": DAMAGE_CARD_VALUES,        "cards": len(rows),
        "ok": sum(1 for row in rows if row["status"] == "ok"),
        "unpriced": sum(1 for row in rows if row["status"] != "ok"),
        "writeback": False,
        "note": "read-only three-value preview; occupancy is not modified",
        "items": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    data = build()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print("DERIVATIVE_THREE_VALUE cards=%d ok=%d unpriced=%d writeback=false out=%s"
          % (data["cards"], data["ok"], data["unpriced"], out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
