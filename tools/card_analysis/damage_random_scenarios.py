# -*- coding: utf-8 -*-
"""Read-only random-variable damage scenarios for the 5 remaining cards."""
from __future__ import annotations

import json
from pathlib import Path

from tools.card_analysis import damage_model

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "artifacts/card-analysis/damage-random-variable-scenarios-20261201.json"

CARDS = {
    "158th_bushmasters": {"name": "第 158 蝮蛇步兵团", "damage": 3.0,
                          "variable": "repair_amount", "source": "repair_0_6_expected3"},
    "flight_to_oblivion": {"name": "终焉之行", "damage": 3.0,
                           "variable": "top_air_attack", "source": "air_attack_0_6_expected3"},
    "ijn_shinano": {"name": "IJN 信浓号", "damage": 3.25,
                    "variable": "unit_count", "source": "observed_board_width"},
    "retribution_c": {"name": "惩戒", "damage": 4.0,
                      "variable": "friendly_unit_attack", "source": "unit_attack_assumption"},
    "sabae_regiment": {"name": "鲭江联队", "damage": 3.25,
                       "variable": "unit_count", "source": "observed_board_width"},
}


def build():
    rows = []
    for card_id, config in CARDS.items():
        targets = 1 + damage_model.EXPECTED_UNITS
        per_target = config["damage"] / targets
        expected = (damage_model.hq_bounds(per_target)[1]
                    + damage_model.EXPECTED_UNITS * damage_model.per_unit_value(per_target))
        rows.append({
            "card_id": card_id, "name": config["name"],
            "damage": config["damage"], "variable": config["variable"],
            "assumption_source": config["source"],
            "floor": 0.0, "expected": round(expected, 6),
            "ceiling": round(damage_model.hq_bounds(config["damage"])[2], 6),
            "model": "random_allocation_mean_split",
            "writeback": False,
        })
    return {"schema": "kdiy.damage-random-variable-scenarios/1",
            "writeback": False, "items": rows}


def main():
    data = build()
    out = Path(DEFAULT_OUT)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print("RANDOM_VARIABLE_SCENARIOS items=%d writeback=false out=%s"
          % (len(data["items"]), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
