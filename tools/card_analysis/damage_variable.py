# -*- coding: utf-8 -*-
"""Read-only scenario model for variable damage expressions.

Example: "造成等同于友方单位数的伤害" gets a min/expected/max damage
from an explicit variable registry, then the existing damage-value model.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from tools.card_analysis import damage_model

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "artifacts/card-analysis/damage-card-model-20261201.json"
DEFAULT_OUT = ROOT / "artifacts/card-analysis/damage-variable-scenarios-20261201.json"

VARIABLES = {
    "hand": {"min": 0, "expected": 4, "max": 10, "source": "hand_size_assumption"},
    "units": {"min": 0, "expected": 3.25, "max": 9, "source": "observed_board_width"},
    "unit_types": {"min": 1, "expected": 3, "max": 5, "source": "type_count_assumption"},
    "air": {"min": 0, "expected": 1.5, "max": 6, "source": "deck_air_fraction"},
    "bombers": {"min": 0, "expected": 1, "max": 4, "source": "deck_bomber_fraction"},
    "tanks": {"min": 0, "expected": 2, "max": 6, "source": "deck_tank_fraction"},
    "attack": {"min": 0, "expected": 4, "max": 12, "source": "unit_attack_assumption"},
    "defense": {"min": 0, "expected": 4, "max": 12, "source": "unit_defense_assumption"},
    "cost": {"min": 0, "expected": 4, "max": 12, "source": "card_cost_assumption"},
    "cp": {"min": 0, "expected": 5, "max": 12, "source": "command_point_assumption"},
    "revealed": {"min": 0, "expected": 2, "max": 6, "source": "revealed_cards_assumption"},
    "lost_cp": {"min": 0, "expected": 2, "max": 8, "source": "lost_cp_slots_assumption"},
    "killed_polish": {"min": 0, "expected": 3, "max": 12, "source": "killed_polish_assumption"},
    "navy": {"min": 0, "expected": 2, "max": 8, "source": "navy_cards_assumption"},
    "explicit_0_2": {"min": 0, "expected": 1, "max": 2, "source": "card_text_range"},
    "explicit_0_1": {"min": 0, "expected": 0.5, "max": 1, "source": "card_text_range"},
    "frontline_units": {"min": 0, "expected": 2.5, "max": 5,
                        "source": "frontline_width_assumption"},
    "hq_damage_taken": {"min": 0, "expected": 3, "max": 10,
                        "source": "friendly_hq_damage_assumption"},
}


def _key(text):
    if re.search(r"造成\s*0\s*-\s*2\s*点", text):
        return "explicit_0_2"
    if re.search(r"造成\s*0\s*-\s*1\s*点", text):
        return "explicit_0_1"
    if "此前友方总部所受伤害" in text:
        return "hq_damage_taken"
    if "该阵线单位数" in text:
        return "frontline_units"
    if "非法国单位数" in text:
        return "units"
    if "额外造成 0-1" in text:
        return "explicit_0_1"
    if "单位类型数" in text:
        return "unit_types"
    if "友方空军数" in text or "其他友方空军数" in text:
        return "air"
    if "友方轰炸机数" in text:
        return "bombers"
    if "德国坦克花费之和" in text:
        return "tanks"
    if "友方单位数" in text or "多控制单位数" in text:
        return "units"
    if "攻击力" in text:
        return "attack"
    if "防御力" in text:
        return "defense"
    if "花费" in text:
        return "cost"
    if "指挥点数" in text:
        return "cp"
    if "明牌" in text:
        return "revealed"
    if "失去的指挥点槽数" in text:
        return "lost_cp"
    if "波兰单位数" in text:
        return "killed_polish"
    if "海军牌数" in text:
        return "navy"
    if "手牌数" in text:
        return "hand"
    return None


def _bounds(scope, damage):
    unit = damage_model.per_unit_value(damage)
    if scope == "hq":
        f, e, c = damage_model.hq_bounds(damage)
    elif scope == "single_unit":
        f = e = c = unit
    elif scope == "single_target":
        hf, he, hc = damage_model.hq_bounds(damage)
        f, e, c = min(unit, hf), max(unit, he), max(unit, hc)
    elif scope == "all_units":
        f, e, c = 0.0, damage_model.EXPECTED_UNITS * unit, damage_model.MAX_UNITS * unit
    elif scope == "all_targets":
        hf, he, hc = damage_model.hq_bounds(damage)
        f = hf
        e = he + damage_model.EXPECTED_UNITS * unit
        c = hc + damage_model.MAX_UNITS * unit
    elif scope == "trigger_damage":
        f, e, c = 0.0, unit, unit
    else:
        return None
    return f, e, c


def build():
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    rows = []
    counts = Counter()
    for item in model["items"]:
        if item["status"] != "conditional_pending":
            continue
        if "友方总部" in item["text"]:
            continue
        if "陆军攻击时" in item["text"]:
            continue
        key = _key(item["text"])
        if key is None:
            continue
        variable = VARIABLES[key]
        scope = item["scope"]
        bounds = _bounds(scope, variable["expected"])
        if bounds is None:
            continue
        fmin = _bounds(scope, variable["min"])
        fmax = _bounds(scope, variable["max"])
        rows.append({
            "card_id": item["card_id"], "name": item["name"], "scope": scope,
            "variable": key, "assumption": variable,
            "floor": round(fmin[0], 6), "expected": round(bounds[1], 6),
            "ceiling": round(fmax[2], 6),
            "status": "scenario_modeled", "writeback": False,
            "note": "variable scenario; assumptions are explicit and uncalibrated",
        })
        counts["scenario_modeled"] += 1
    return {
        "schema": "kdiy.damage-variable-scenarios/1",
        "counts": dict(counts),
        "writeback": False,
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
    print("DAMAGE_VARIABLE_SCENARIOS modeled=%d writeback=false out=%s"
          % (data["counts"].get("scenario_modeled", 0), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
