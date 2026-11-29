# -*- coding: utf-8 -*-
"""Internal review contract: arithmetic, overlap, unmodeled, monotonicity.

No external match or human rating is used. These checks only prove that the
model is internally coherent and responds in the expected direction.
"""
from __future__ import annotations

import argparse
import json

from . import ability_model, common

OCCUPANCY = common.LOCAL / "card-occupancy-v0.json"

def _card_rows():
    return common.read_json(OCCUPANCY, {}).get("cards") or []

def run():
    rows = _card_rows()
    sum_bad = []
    effect_bad = []
    unmodeled_bad = []
    overlap_bad = []
    unknown = []
    for card in rows:
        total = card.get("total_points")
        parts = [card.get("stat_points"), card.get("keyword_points"), card.get("effect_points")]
        if any(not isinstance(value, (int, float)) for value in parts + [total]):
            sum_bad.append(card.get("id"))
        elif abs(sum(parts) - total) > 0.051:
            sum_bad.append(card.get("id"))
        detail = card.get("effects_detail") or []
        effect_sum = sum(float(item.get("points") or 0) for item in detail)
        if abs(effect_sum - float(card.get("effect_points") or 0)) > 0.051:
            effect_bad.append(card.get("id"))
        if card.get("unknown_templates"):
            unknown.append(card.get("id"))
        names = {str(item.get("template") or "") for item in detail}
        for item in detail:
            if item.get("unpriced") and not item.get("assumption"):
                unmodeled_bad.append(card.get("id"))
            if item.get("overlap_of"):
                if item.get("points") not in (0, 0.0):
                    overlap_bad.append(card.get("id"))
                if str(item.get("overlap_of")) not in names:
                    overlap_bad.append(card.get("id"))
    # Directional checks using the same pricing entry points as the catalogue.
    attack_low = ability_model.stat_points({"type": "infantry", "attack": 2,
                                            "defense": 2, "operation_cost": 1})
    attack_high = ability_model.stat_points({"type": "infantry", "attack": 3,
                                             "defense": 2, "operation_cost": 1})
    op_low = ability_model.stat_points({"type": "infantry", "attack": 2,
                                        "defense": 2, "operation_cost": 1})
    op_high = ability_model.stat_points({"type": "infantry", "attack": 2,
                                         "defense": 2, "operation_cost": 2})
    buff_low, _, _ = ability_model.effect_points(
        [{"name": "self_buff", "value": 2}], [], 2, 2, "获得 +2+2。")
    buff_high, _, _ = ability_model.effect_points(
        [{"name": "self_buff", "value": 4}], [], 2, 2, "获得 +4+4。")
    unknown_points, unknown_detail, unknown_names = ability_model.effect_points(
        [{"name": "totally_unknown_template"}], [], 2, 2, "某种未建模效果。")
    directional = {
        "attack_up_non_decrease": attack_high >= attack_low,
        "operation_cost_up_non_increase": op_high <= op_low,
        "buff_up_non_decrease": buff_high >= buff_low,
        "unmodeled_not_silent_zero": bool(unknown_detail and unknown_detail[0].get("unpriced")),
        "unmodeled_not_unknown": not unknown_names,
    }
    checks = {
        "cards": len(rows),
        "sum_bad": len(sum_bad),
        "effect_sum_bad": len(effect_bad),
        "unknown_templates": len(unknown),
        "unmodeled_missing_assumption": len(unmodeled_bad),
        "overlap_bad": len(overlap_bad),
        "directional": directional,
    }
    ok = (not sum_bad and not effect_bad and not unknown and not unmodeled_bad
          and not overlap_bad and all(directional.values()))
    return {"ok": ok, "checks": checks,
            "samples": {"sum_bad": sum_bad[:10], "effect_bad": effect_bad[:10],
                        "unknown": unknown[:10], "unmodeled_bad": unmodeled_bad[:10],
                        "overlap_bad": overlap_bad[:10]}}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = run()
    print(json.dumps(result, ensure_ascii=False, indent=1))
    raise SystemExit(0 if result["ok"] else 1)

if __name__ == "__main__":
    main()
