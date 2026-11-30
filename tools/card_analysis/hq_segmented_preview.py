# -*- coding: utf-8 -*-
"""Read-only segmented HQ-damage preview.

Owner-approved HQ weights:
  HQ > 10  -> 0.7 per damage
  HQ 6-10  -> 1.0 per damage
  HQ <= 5  -> 2.5 per damage (lethal zone)

Preview only; no occupancy change.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "artifacts/card-analysis/hq-segmented-preview-20261201.json"

HQ_STATES = [(20, 0.25), (15, 0.30), (10, 0.25), (5, 0.15), (1, 0.05)]
UNIT_VALUE = 6.3  # median total_points of unit copies in 20 valid owner decks
UNIT_KILL_PROBABILITY = 0.9592760180995475  # HP <= 6 in 442 unit copies
UNIT_UNKILLED_DAMAGE_VALUE = 6.0  # a >6 HP unit still takes 6 damage
UNIT_EFFECTIVE_VALUE = round(UNIT_KILL_PROBABILITY * UNIT_VALUE +
                             (1 - UNIT_KILL_PROBABILITY) * UNIT_UNKILLED_DAMAGE_VALUE, 6)
BOARD_CATEGORY_UNITS = {"weak": 2, "medium": 3, "strong": 4}
BOARD_CATEGORY_COUNTS = {"weak": 3, "medium": 9, "strong": 8}
EXPECTED_UNITS = round(sum(BOARD_CATEGORY_UNITS[key] * count
                           for key, count in BOARD_CATEGORY_COUNTS.items())
                       / sum(BOARD_CATEGORY_COUNTS.values()), 6)
CARDS = {
    "air_blitz": {"name": "空中闪击", "cost": 3, "hq_damage": 3, "unit_damage": 0},
    "km_bismarck": {"name": "KM 俾斯麦号", "cost": 10, "hq_damage": 8, "unit_damage": 0},
    "manhattan_project": {"name": "曼哈顿计划", "cost": 6, "hq_damage": 6,
                          "unit_damage": 6, "units": [0, 1, 2, 3, 4]},
}


def hq_weight(hq):
    if hq > 10:
        return 0.7
    if hq >= 6:
        return 1.0
    return 2.5


def segmented_damage_value(damage, hq):
    """Apply weight changes as damage crosses 10 and 6."""
    remaining = float(damage)
    current = float(hq)
    value = 0.0
    while remaining > 0 and current > 0:
        if current > 10:
            step = min(remaining, current - 10)
            weight = 0.7
        elif current > 6:
            step = min(remaining, current - 6)
            weight = 1.0
        else:
            step = min(remaining, current)
            weight = 2.5
        value += step * weight
        remaining -= step
        current -= step
    return round(value, 6)


def build():
    rows = []
    for card_id, card in CARDS.items():
        hq_floor = segmented_damage_value(card["hq_damage"], max(hq for hq, _ in HQ_STATES))
        hq_ceiling = max(segmented_damage_value(card["hq_damage"], hq)
                         for hq in range(1, 21))
        hq_expected = round(sum(segmented_damage_value(card["hq_damage"], hq) * weight
                                for hq, weight in HQ_STATES), 6)
        row = {
            "card_id": card_id, "name": card["name"], "cost": card["cost"],
            "hq_damage": card["hq_damage"],
            "hq_floor": hq_floor, "hq_expected": hq_expected, "hq_ceiling": hq_ceiling,
            "hq_weight_bands": {"gt10": 0.7, "6to10": 1.0, "le5": 2.5},
            "unit_damage": card.get("unit_damage", 0),
            "writeback": False,
        }
        if card.get("units"):
            row["unit_component_per_unit"] = UNIT_EFFECTIVE_VALUE
            row["unit_base_value"] = UNIT_VALUE
            row["unit_kill_probability"] = UNIT_KILL_PROBABILITY
            row["expected_units"] = EXPECTED_UNITS
            row["unit_scenarios"] = [
                {"units": units, "unit_value": round(units * UNIT_EFFECTIVE_VALUE, 6)}
                for units in range(0, 10)
            ]
            row["floor"] = round(hq_floor, 6)
            row["ceiling"] = round(hq_ceiling + 9 * UNIT_EFFECTIVE_VALUE, 6)
            row["expected"] = round(hq_expected + EXPECTED_UNITS * UNIT_EFFECTIVE_VALUE, 6)
        else:
            row["floor"] = hq_floor
            row["expected"] = hq_expected
            row["ceiling"] = hq_ceiling
        rows.append(row)
    return {
        "schema": "kdiy.hq-segmented-preview/1",
        "hq_state_model": [{"hq": hq, "weight": weight} for hq, weight in HQ_STATES],
        "unit_value": UNIT_VALUE,
        "unit_effective_value": UNIT_EFFECTIVE_VALUE,
        "unit_kill_probability": UNIT_KILL_PROBABILITY,
        "unit_hp_distribution": {"1": 85, "2": 105, "3": 91, "4": 84, "5": 44,
                                 "6": 15, "7": 6, "8": 7, "9": 3, "10": 2},
        "expected_units": EXPECTED_UNITS,
        "target_count_source": "board_width categories of 20 valid owner decks: weak=2, medium=3, strong=4; counts 3/9/8",
        "writeback": False,
        "note": "read-only; unit value 6.3 is the median unit total_points; target counts are a category proxy",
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
    print("HQ_SEGMENTED_PREVIEW cards=%d writeback=false out=%s"
          % (len(data["items"]), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
