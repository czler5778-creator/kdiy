# -*- coding: utf-8 -*-
"""Unified damage-card model, phase 1: fixed scopes.

Read-only. Computes damage-only floor/expected/ceiling for fixed
single-unit / all-units / all-targets / HQ cards. Random-allocation and
conditional/variable cards are left explicitly pending.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from tools.card_analysis.damage_pending_ledger import classify as classify_pending

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "artifacts/card-analysis/damage-card-inventory-20261201.json"
DEFAULT_OUT = ROOT / "artifacts/card-analysis/damage-card-model-20261201.json"

UNIT_VALUE = 6.3
UNIT_HP_DIST = {1: 85, 2: 105, 3: 91, 4: 84, 5: 44, 6: 15, 7: 6, 8: 7, 9: 3, 10: 2}
TOTAL_UNITS = sum(UNIT_HP_DIST.values())
EXPECTED_UNITS = 3.25
MAX_UNITS = 9
GROUND_FRACTION = 0.785
AIR_FRACTION = 0.215
HQ_STATES = [(20, 0.25), (15, 0.30), (10, 0.25), (5, 0.15), (1, 0.05)]
DAMAGE_VALUE_PER_POINT = 1.0

NUMBER = {
    "all_type_choice": r"对所有陆军\s*或\s*空军造成\s*(\d+)\s*点伤害",
    "all_targets": r"对所有(?:敌方)?目标造成\s*(\d+)\s*点伤害",
    "all_units": r"对(?:敌方)?(?:前线|支援阵线)?所有(?:敌方)?单位造成\s*(\d+)\s*点伤害",
    "hq": r"对\s*(?:敌方)?\s*(?:1\s*个)?\s*总部造成\s*(\d+)\s*点伤害",
    "single_unit": r"对\s*(?:敌方)?\s*(?:前线|支援阵线)?\s*1\s*个(?:敌方)?(?:单位|陆军|空军|坦克|步兵|炮兵)造成\s*(\d+)\s*点伤害",
    "single_target": r"对(?:敌方[^，。]*?)?\s*1\s*个(?:敌方)?目标造成\s*(\d+)\s*点伤害",
    "random_all_targets": r"造成\s*(\d+)\s*点伤害，随机分配至所有敌方目标",
}

TARGETED_OVERRIDES = {
    "a6m2_zero": {"status": "modeled", "scope": "single_unit", "damage": 1},
    "shibata_regiment": {"status": "per_trigger", "scope": "hq", "damage": 1},
    "aerosani": {"status": "modeled", "scope": "multi_target", "damage": 2},
    "type_92_jyushokosha": {"status": "not_damage_instance",
                            "reason": "trigger_on_damage"},
    "type_94_tk_early": {"status": "not_damage_instance",
                         "reason": "trigger_on_damage"},
    "panzer_ib": {"status": "not_damage_instance",
                  "reason": "trigger_on_damage"},
    "shelling": {"status": "modeled", "scope": "all_units", "damage": 1},
    "naval_operation": {"status": "modeled", "scope": "all_units", "damage": 1},
    "maelstrom": {"status": "modeled", "scope": "all_units", "damage": 4},
    "enemy_at_the_gates": {"status": "modeled", "scope": "all_units", "damage": 2},
    "strategic_bombing": {"status": "modeled", "scope": "all_units", "damage": 3},
    "surazh_gate": {"status": "modeled", "scope": "multi_target", "damage": 2},
    "through_the_ice": {"status": "modeled", "scope": "multi_target", "damage": 2},
    "under_fire": {"status": "modeled", "scope": "multi_target", "damage": 1},
    "185th_brigade": {"status": "not_damage_instance", "reason": "damage_modifier"},
    "pak_38": {"status": "not_damage_instance", "reason": "damage_modifier"},
    "the_rangers": {"status": "not_damage_instance", "reason": "damage_modifier"},
    "turning_point": {"status": "not_damage_instance", "reason": "damage_modifier"},
    "uusimaa_regiment": {"status": "not_damage_instance", "reason": "damage_modifier"},
    "a34_comet": {"status": "not_damage_instance", "reason": "trigger_effect"},
    "farman_f_222": {"status": "not_damage_instance", "reason": "trigger_effect"},
    "ju_87_b_stuka": {"status": "not_damage_instance", "reason": "trigger_effect"},
    "qf_40mm_mk_iii": {"status": "not_damage_instance", "reason": "trigger_effect"},
    "stz5_katyusha": {"status": "not_damage_instance", "reason": "generation_effect"},
    "24th_uan": {"status": "not_damage_instance", "reason": "self_damage"},
    "cannone_da_47": {"status": "not_damage_instance", "reason": "self_damage"},
    "cyclone": {"status": "not_damage_instance", "reason": "self_damage"},
    "overrun": {"status": "not_damage_instance", "reason": "damage_modifier"},
    "carrier_battle": {"status": "modeled", "scope": "single_target", "damage": 3},
    "case_yellow": {"status": "modeled", "scope": "single_target", "damage": 1},
    "commando_raid": {"status": "modeled", "scope": "single_target", "damage": 1},
    "molotov_cocktail": {"status": "modeled", "scope": "single_target", "damage": 2},
    "planned_attack": {"status": "modeled", "scope": "single_target", "damage": 2},
    "retribution_i": {"status": "modeled", "scope": "hq", "damage": 3},
    "swift_victory": {"status": "modeled", "scope": "single_unit", "damage": 3},
    "133rd_ironman": {"status": "per_trigger", "scope": "hq", "damage": 3},
    "push": {"status": "modeled", "scope": "single_target", "damage": 3},
    "retaliation": {"status": "per_trigger", "scope": "hq", "damage": 3},
    "bryansk_irregulars": {"status": "modeled", "scope": "multi_target", "damage": 3},
    "3_7_inch_mountain_howitzer": {"status": "per_trigger", "scope": "multi_target", "damage": 1},
}


def hq_weight(hq):
    if hq > 10:
        return 0.7
    if hq >= 6:
        return 1.0
    return 2.5


def segmented_damage_value(damage, hq):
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
    return value


def hq_bounds(damage):
    floor = segmented_damage_value(damage, 20)
    expected = sum(segmented_damage_value(damage, hq) * weight
                   for hq, weight in HQ_STATES)
    ceiling = max(segmented_damage_value(damage, hq) for hq in range(1, 21))
    return floor, expected, ceiling


def per_unit_value(damage):
    total = 0.0
    for hp, count in UNIT_HP_DIST.items():
        if hp <= damage:
            total += UNIT_VALUE * count
        else:
            total += damage * DAMAGE_VALUE_PER_POINT * count
    return round(total / TOTAL_UNITS, 6)


def _damage(scope, text):
    pattern = NUMBER.get(scope)
    if not pattern:
        return None
    match = re.search(pattern, text)
    return int(match.group(1)) if match else None


def _infer_scope(text):
    if "总部" in text:
        return "hq"
    if "所有敌方单位" in text or "所有单位" in text:
        return "all_units"
    if "所有敌方目标" in text or "所有目标" in text:
        return "all_targets"
    if "相邻" in text or "对其" in text or "1 个" in text or "1个单位" in text:
        return "single_unit"
    return None


def _fixed_damage(text):
    match = re.search(r"造成\s*(\d+)\s*点伤害", text)
    return int(match.group(1)) if match else None


def _value_for_scope(scope, damage):
    unit = per_unit_value(damage)
    if scope == "hq":
        return hq_bounds(damage)[1]
    if scope == "all_units":
        return EXPECTED_UNITS * unit
    if scope == "all_targets":
        return hq_bounds(damage)[1] + EXPECTED_UNITS * unit
    if scope == "single_unit":
        return unit
    return None


def build():
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    rows = []
    counts = {"modeled": 0, "random_pending": 0, "conditional_pending": 0,
              "not_damage_instance": 0, "per_trigger": 0, "conditional_value": 0}
    for item in inventory["items"]:
        scope = item["scope"]
        text = item["text"]
        card_id = item["card_id"]
        override = TARGETED_OVERRIDES.get(card_id)
        if override:
            if override["status"] == "not_damage_instance":
                rows.append({**item, "status": "not_damage_instance",
                             "reason": override["reason"]})
                counts["not_damage_instance"] += 1
                continue
            damage = override["damage"]
            unit = per_unit_value(damage)
            if override["scope"] == "hq":
                value = hq_bounds(damage)
                if override["status"] == "per_trigger":
                    rows.append({**item, "status": "per_trigger", "damage": damage,
                                 "subscope": "hq",
                                 "per_trigger_value": round(value[1], 6),
                                 "note": "value per trigger; occurrence rate not modeled"})
                    counts["per_trigger"] += 1
                else:
                    rows.append({**item, "status": "modeled", "damage": damage,
                                 "floor": round(value[0], 6),
                                 "expected": round(value[1], 6),
                                 "ceiling": round(value[2], 6)})
                    counts["modeled"] += 1
            elif override["scope"] == "multi_target":
                if override["status"] == "per_trigger":
                    rows.append({**item, "status": "per_trigger", "damage": damage,
                                 "subscope": "multi_target",
                                 "per_trigger_value": round(2 * unit, 6),
                                 "note": "value per trigger; occurrence rate not modeled"})
                    counts["per_trigger"] += 1
                else:
                    rows.append({**item, "status": "modeled", "damage": damage,
                                 "model": "two_adjacent_targets",
                                 "floor": 0.0, "expected": round(2 * unit, 6),
                                 "ceiling": round(2 * UNIT_VALUE, 6)})
                    counts["modeled"] += 1
            elif override["scope"] == "all_units":
                rows.append({**item, "status": "modeled", "damage": damage,
                             "model": "all_units",
                             "floor": 0.0,
                             "expected": round(EXPECTED_UNITS * unit, 6),
                             "ceiling": round(MAX_UNITS * unit, 6)})
                counts["modeled"] += 1
            else:
                rows.append({**item, "status": "modeled", "damage": damage,
                             "floor": unit, "expected": unit, "ceiling": unit})
                counts["modeled"] += 1
            continue
        if scope in ("damage_modifier", "self_damage"):
            rows.append({**item, "status": "not_damage_instance",
                         "reason": scope})
            counts["not_damage_instance"] += 1
            continue
        if scope in ("trigger_damage", "conditional_damage"):
            damage = _fixed_damage(text)
            subscope = _infer_scope(text)
            value = _value_for_scope(subscope, damage) if damage else None
            if value is None:
                rows.append({**item, "status": "conditional_pending",
                             "reason": "unparsed_trigger_or_condition"})
                counts["conditional_pending"] += 1
                continue
            key = "per_trigger_value" if scope == "trigger_damage" else "per_condition_value"
            status = "per_trigger" if scope == "trigger_damage" else "conditional_value"
            rows.append({**item, "status": status, "damage": damage,
                         "subscope": subscope, key: round(value, 6),
                         "note": "value per trigger/condition; occurrence rate not modeled"})
            counts["per_trigger" if scope == "trigger_damage" else "conditional_value"] += 1
            continue
        damage = _damage(scope, text)
        if scope == "random_all_targets":
            if damage is None:
                rows.append({**item, "status": "random_pending",
                             "reason": "random_damage_value_unparsed"})
                counts["random_pending"] += 1
                continue
            targets = 1 + EXPECTED_UNITS
            expected_damage = damage / targets
            hq_floor, hq_expected, hq_ceiling = hq_bounds(expected_damage)
            expected = hq_expected + EXPECTED_UNITS * per_unit_value(expected_damage)
            rows.append({**item, "status": "modeled", "damage": damage,
                         "model": "random_allocation_mean_split",
                         "unit_value": per_unit_value(expected_damage),
                         "floor": 0.0, "expected": round(expected, 6),
                         "ceiling": round(hq_bounds(damage)[2], 6)})
            counts["modeled"] += 1
            continue
        if scope == "other_damage" or damage is None:
            rows.append({**item, "status": "conditional_pending",
                         "reason": "variable_or_conditional_damage"})
            counts["conditional_pending"] += 1
            continue
        unit = per_unit_value(damage)
        if scope == "hq":
            floor, expected, ceiling = hq_bounds(damage)
        elif scope == "all_targets":
            hq_floor, hq_expected, hq_ceiling = hq_bounds(damage)
            floor = hq_floor
            expected = hq_expected + EXPECTED_UNITS * unit
            ceiling = hq_ceiling + MAX_UNITS * unit
        elif scope == "all_units":
            floor = 0.0
            expected = EXPECTED_UNITS * unit
            ceiling = MAX_UNITS * unit
        elif scope == "single_unit":
            floor = expected = ceiling = unit
        elif scope == "single_target":
            hq_floor, hq_expected, hq_ceiling = hq_bounds(damage)
            floor = min(unit, hq_floor)
            expected = max(unit, hq_expected)
            ceiling = max(unit, hq_ceiling)
        elif scope == "all_type_choice":
            units = max(EXPECTED_UNITS * GROUND_FRACTION,
                        EXPECTED_UNITS * AIR_FRACTION)
            fraction = max(GROUND_FRACTION, AIR_FRACTION)
            floor = 0.0
            expected = units * unit
            ceiling = MAX_UNITS * fraction * unit
        else:
            rows.append({**item, "status": "conditional_pending",
                         "reason": "unknown_scope"})
            counts["conditional_pending"] += 1
            continue
        rows.append({**item, "status": "modeled", "damage": damage,
                     "unit_value": unit, "floor": round(floor, 6),
                     "expected": round(expected, 6), "ceiling": round(ceiling, 6)})
        counts["modeled"] += 1
    for row in rows:
        if row.get("status") != "conditional_pending":
            continue
        category = classify_pending(row)
        if category == "non_damage_effect":
            row["status"] = "not_damage_instance"
            row["reason"] = "non_damage_effect"
            continue
        if category == "trigger_rate":
            damage = _fixed_damage(row["text"])
            scope = _infer_scope(row["text"])
            value = _value_for_scope(scope, damage) if damage else None
            if value is not None:
                row.update({"status": "per_trigger", "damage": damage,
                            "subscope": scope, "per_trigger_value": round(value, 6),
                            "note": "value per trigger; occurrence rate not modeled"})
    keys = ["modeled", "random_pending", "conditional_pending",
            "not_damage_instance", "per_trigger", "conditional_value"]
    counts = {key: sum(1 for row in rows if row.get("status") == key) for key in keys}
    return {
        "schema": "kdiy.damage-card-model/1",
        "phase": "fixed_scopes",
        "counts": counts,
        "unit_value": UNIT_VALUE,
        "unit_hp_distribution": {str(k): v for k, v in UNIT_HP_DIST.items()},
        "expected_units": EXPECTED_UNITS,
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
    print("DAMAGE_MODEL phase=%s counts=%s writeback=false out=%s"
          % (data["phase"], data["counts"], out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
