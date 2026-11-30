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

HQ_STATES = [(20, 0.30), (15, 0.30), (10, 0.20), (5, 0.15), (1, 0.05)]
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
            row["unit_component_per_unit"] = 5.0
            row["unit_scenarios"] = [
                {"units": units, "unit_value": round(units * 5.0, 6)}
                for units in card["units"]
            ]
            row["floor"] = round(hq_floor, 6)
            row["ceiling"] = round(hq_ceiling + max(card["units"]) * 5.0, 6)
            row["expected"] = round(hq_expected + 2 * 5.0, 6)
        else:
            row["floor"] = hq_floor
            row["expected"] = hq_expected
            row["ceiling"] = hq_ceiling
        rows.append(row)
    return {
        "schema": "kdiy.hq-segmented-preview/1",
        "hq_state_model": [{"hq": hq, "weight": weight} for hq, weight in HQ_STATES],
        "writeback": False,
        "note": "read-only; unit component is 5 per killed unit, N=2 assumed for expected",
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
