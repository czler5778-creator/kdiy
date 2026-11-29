"""Version-bound candidate pools for derivative effects missed by quoted names.

Selectors mirror the cited simulator families. A static pool is an eligible
catalogue, not a prediction of the random draw or a promise that a trigger
will fire. State-dependent pools remain unresolved until a game state exists.
"""
from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
UNIT = ("infantry", "tank", "artillery", "fighter", "bomber")
AIR = ("fighter", "bomber")

# These four L1 template names look like creation but their official text and
# simulator contracts only change or consume existing instances.
NO_OUTPUT = {
    "27_fsiliers": "hand_entry_cost_modifier",
    "flight_to_oblivion": "consume_deck_top_for_damage",
    "front_and_homeland": "discount_existing_deck_cards",
    "ijn_yamato": "grant_deathrattle_to_existing_units",
}


def _static(kind, destination, selection, label, *, nations=(), types=(),
            rarity=(), cost_le=None, cost_eq=None, attack_le=None,
            collectible=True, special=False, naval=False, quantity=1,
            condition=None, evidence="card_text_and_sim_filter", output_cost_delta=None):
    return {"kind": kind, "destination": destination, "selection": selection,
            "output_name": label, "nations": nations, "types": types,
            "rarity": rarity, "cost_le": cost_le, "cost_eq": cost_eq,
            "attack_le": attack_le, "collectible": collectible,
            "special": special, "naval": naval, "quantity": quantity,
            "condition": condition, "evidence": evidence,
            "output_cost_delta": output_cost_delta}


POOL_CASES = {
    "13th_rifle_regiment": [_static("random_add", "hand", "random_one", "苏联步兵",
        nations=("Soviet",), types=("infantry",))],
    "15_aufklrung": [_static("develop_catalog", "hand", "show_three_choose_one", "德国反制",
        nations=("Germany",), types=("countermeasure",))],
    "a_few_good_men": [_static("develop_catalog", "hand", "show_three_choose_one", "美国精英单位",
        nations=("USA",), types=UNIT, rarity=("Elite",), collectible=False,
        evidence="effects_develop_filtered_R21")],
    "afrika_korps": [_static("develop_catalog", "hand", "show_three_choose_one", "德国精英单位",
        nations=("Germany",), types=UNIT, rarity=("Elite",), collectible=False,
        evidence="effects_develop_filtered_R21")],
    "atlantic_convoy": [
        _static("random_add", "board", "random_one", "美国≤3K单位",
            nations=("USA",), types=UNIT, cost_le=3),
        _static("random_add", "hand", "random_one", "美国≤3K单位",
            nations=("USA",), types=UNIT, cost_le=3)],
    "baker_street_irregulars": [
        _static("develop_catalog", "hand", "show_three_choose_one", "英国特种单位",
            nations=("Britain",), types=UNIT, collectible=False, special=True,
            evidence="develop_capture_R26"),
        _static("develop_catalog", "hand", "show_three_choose_one", "英国指令",
            nations=("Britain",), types=("order",), collectible=False,
            condition="friendly_commando_on_board", evidence="develop_capture")],
    "bomber_mafia": [_static("develop_catalog", "hand", "show_three_choose_one", "美国轰炸机",
        nations=("USA",), types=("bomber",), evidence="effects_develop_category")],
    "bpf": [_static("develop_catalog", "hand", "show_three_choose_one", "英国海军牌",
        nations=("Britain",), collectible=False, naval=True,
        evidence="develop_capture_and_naval_rules_R22")],
    "c47_skytrain": [_static("random_add", "board", "random_one", "美国1K步兵",
        nations=("USA",), types=("infantry",), cost_eq=1)],
    "heroes_of_the_soviet_union": [_static("develop_catalog", "hand", "show_three_choose_one", "苏联精英单位",
        nations=("Soviet",), types=UNIT, rarity=("Elite",), collectible=False,
        evidence="effects_develop_filtered_R21")],
    "his_majestys_chosen": [_static("develop_catalog", "hand", "show_three_choose_one", "英国精英单位",
        nations=("Britain",), types=UNIT, rarity=("Elite",), collectible=False,
        evidence="effects_develop_filtered_R21")],
    "ingenuity": [_static("develop_catalog", "hand", "show_three_choose_one", "英美轰炸机",
        nations=("Britain", "USA"), types=("bomber",))],
    "ki27_nate": [_static("random_add", "hand", "random_one", "日本≤1K单位",
        nations=("Japan",), types=UNIT, cost_le=1)],
    "mass_deployment": [_static("random_add", "board", "three_distinct_sum_to_cp_slots",
        "美国单位（3张总费用=指挥点槽数）", nations=("USA",), types=UNIT,
        quantity=3, condition="cp_slots", evidence="effects_develop_batch3")],
    "pams": [_static("develop_catalog", "deck", "show_three_choose_one", "英国≤4K指令",
        nations=("Britain",), types=("order",), cost_le=4,
        output_cost_delta="set_to_zero", evidence="effects_develop_category")],
    "partnership": [_static("random_add", "board", "random_one", "美国精英单位",
        nations=("USA",), types=UNIT, rarity=("Elite",))],
    "sea_embargo": [_static("develop_catalog", "hand", "show_three_choose_one", "英国攻击≤2空军",
        nations=("Britain",), types=AIR, attack_le=2,
        condition="selected_target_is_air", evidence="effects_develop_category")],
    "soul_of_old_japan": [_static("develop_catalog", "hand", "show_three_choose_one", "日本精英单位",
        nations=("Japan",), types=UNIT, rarity=("Elite",), collectible=False,
        evidence="effects_develop_filtered_R21")],
}


STATE_CASES = {
    "agency_africa": [("enemy_revealed_cards", "hand", "random_one", 1)],
    "air_land_sea": [("friendly_deck", "hand", "show_three_choose_one", 1)],
    "colossus": [("enemy_deck_orders", "deck", "random_three_copies", 3)],
    "double_strength": [("friendly_hand_orders", "deck", "random_one_copy", 1)],
    "ju_88_g6": [("unit_killed_by_this_card", "hand", "copy_one", 1)],
    "mother_russia": [("friendly_units_killed_this_turn", "hand", "copy_all", None)],
    "pilot_escape": [("main_nation_air_from_deck", "hand", "show_three_choose_one", 1)],
    "sherwood_foresters": [("selected_unit", "owner_deck_top", "copy_one", 1)],
    "the_rock_of_gibraltar": [("enemy_deck", "hand", "show_three_choose_one", 1),
                               ("friendly_deck", "hand", "show_three_choose_one", 1)],
}


def _special_ids():
    """Read the existing R26 list without importing the combat simulator."""
    tree = ast.parse((ROOT / "tools/sim/effect_lang.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "SPECIAL_UNIT_IDS"
                for target in node.targets):
            call = node.value
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) \
                    and call.func.id == "frozenset" and len(call.args) == 1:
                return frozenset(ast.literal_eval(call.args[0]))
    raise ValueError("R26 special-unit selector changed shape; do not guess its pool")


def _select(cards, spec):
    from tools.sim import naval_rules
    by_id = {row["id"]: row for row in cards}

    class _Facts:
        def get(self, card_id):
            return by_id.get(card_id)

    specials = _special_ids() if spec["special"] else frozenset()
    result = []
    for row in cards:
        if spec["collectible"] and not row.get("collectible", True):
            continue
        if spec["nations"] and row.get("nation") not in spec["nations"]:
            continue
        if spec["types"] and row.get("type") not in spec["types"]:
            continue
        if spec["rarity"] and row.get("rarity") not in spec["rarity"]:
            continue
        if spec["cost_le"] is not None and (type(row.get("cost")) is not int
                                           or row["cost"] > spec["cost_le"]):
            continue
        if spec["cost_eq"] is not None and row.get("cost") != spec["cost_eq"]:
            continue
        if spec["attack_le"] is not None and (type(row.get("attack")) is not int
                                             or row["attack"] > spec["attack_le"]):
            continue
        if spec["special"] and row["id"] not in specials:
            continue
        if spec["naval"] and not naval_rules.is_naval_card(_Facts(), row["id"]):
            continue
        result.append(row["id"])
    return sorted(result)


def events_for(card, indexed):
    card_id = card["id"]
    if card_id in NO_OUTPUT:
        return []
    cards = [row for group in indexed.values() for row in group]
    events = []
    for spec in POOL_CASES.get(card_id, []):
        ids = _select(cards, spec)
        if not ids:
            raise ValueError(f"{card_id} static derivative pool unexpectedly empty")
        events.append({
            "kind": spec["kind"], "output_name": spec["output_name"],
            "destination": spec["destination"], "candidate_ids": ids,
            "candidate_count": len(ids), "resolved_id": None,
            "resolution": ("delivery_conflict" if card_id == "pams" else
                           "state_required" if spec["selection"] ==
                           "three_distinct_sum_to_cp_slots" else "catalog_filter"),
            "selection": spec["selection"], "timing": "on_trigger",
            "quantity": spec["quantity"], "condition": spec["condition"],
            "output_cost_delta": spec["output_cost_delta"],
            "delivery_note": ("牌文说加入卡组；模拟器另保留开发入手牌并复制入卡组，"
                              "未有客户端证据确认两份产物" if card_id == "pams" else None),
            "pool_basis": "v219_official_snapshot_and_simulator_selector",
            "value": None, "evidence": spec["evidence"],
        })
    for source, destination, selection, quantity in STATE_CASES.get(card_id, []):
        events.append({
            "kind": "state_dependent_copy_or_develop", "output_name": source,
            "destination": destination, "candidate_ids": [], "candidate_count": None,
            "resolved_id": None, "resolution": "state_required",
            "selection": selection, "timing": "on_trigger",
            "quantity": quantity, "state_source": source,
            "value": None, "evidence": "card_text_and_simulator_state_selector",
        })
    return events
