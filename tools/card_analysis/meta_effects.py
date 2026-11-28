#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""元效果库 v0：把模板还原成“动词 + 数量 + 目标/时机”的原子效果。

draw(1) 与 draw(2) 不是同一效果；damage(2) 与 damage(6) 也不是。
模板层只给类别，元效果层给可比较的原子签名，供占模/替代分析使用。
"""
from __future__ import annotations

import re

from .pricing_semantics import COST_DELTA_TEMPLATES, cost_benefit, keyword_grant_evidence, temporary_buff_overlap

# 动词 → 基础价值函数（单位：身材点）
VERBS = {
    "draw": lambda n: 1.8 * n - 0.2 * n * (n - 1),
    "damage": lambda n: 0.9 * n + (0.3 if n >= 3 else 0),
    "grant_cp": lambda n: 1.2 * n,
    "heal": lambda n: 0.7 * n,
    "buff": lambda n: 0.5 * n,
    "destroy": lambda n: 3.0 * n,
    "summon": lambda n: 1.5 * n,
    "grant_keyword": lambda n: 2.0 * n,
    "discard": lambda n: 1.3 * n,
    "choice": lambda n: 1.0 * n,
    "weather": lambda n: 0.0,  # 天气效果有识别，价值未校准
    "forecast": lambda n: 0.0,  # 预报不是固定强度
    "weather_cost_discount": lambda n: 0.0,  # 依赖天气使用机会
    "conditional_cost_discount": lambda n: 0.0,  # 依赖当回合天气条件
    "hand_join_cost_discount": lambda n: 0.0,  # 单位加入手牌时的持续减费，频率未校准
    "grant_death_trigger": lambda n: 0.0,  # 授予亡计触发器，触发收益未校准
    "mitigate": lambda n: 0.0,  # 持续减伤有识别，价值未校准
    "select_from_hand": lambda n: 0.5 * n,  # 选择已有手牌的低置信灵活性先验，不是抽牌
    "set_defense": lambda n: 0.0,  # 设为固定值，收益取决于旧防御力
    "unknown": lambda n: 0.0,
}


def _number(value, default=1.0):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return default


def _buff_amount(name, value, text):
    if name.startswith(("self_buff", "temporary_buff", "aoe_buff", "group_temporary_stat", "buff")):
        match = re.search(r"\+(\d+)\s*[+＋]\s*(\d+)", text or "")
        if match:
            return float(match.group(1)) + float(match.group(2))
        match = re.search(r"\+(\d+)", text or "")
        if match:
            return float(match.group(1))
    return _number(value)


def meta_from_template(template, card):
    name = str(template.get("name") or "")
    value = template.get("value")
    text = str(card.get("effect") or "")
    if name == "promote" and "友方单位升为老兵时" in text and "使其升为老兵" not in text:
        return None
    if name == "devdeck_german_join_hand_cost_floor":
        return {"verb": "hand_join_cost_discount", "quantity": 1.0,
                "target": "german_unit_joining_hand", "uncalibrated": True}
    if name == "death_grant_persian_corridor":
        return {"verb": "grant_death_trigger", "quantity": 1.0,
                "target": "friendly_british_or_us_unit", "uncalibrated": True}
    if name == "select_from_hand":
        return {"verb": "select_from_hand", "quantity": 1.0,
                "target": "own_hand", "uncalibrated": True}
    if name == "defense_set":
        return {"verb": "set_defense", "quantity": _number(value), "uncalibrated": True}
    if name.startswith("draw"):
        return {"verb": "draw", "quantity": _number(value)}
    if name.startswith("damage"):
        target = "hq" if "hq" in name else ("aoe" if ("all" in name or "aoe" in name) else "unit")
        return {"verb": "damage", "quantity": _number(value), "target": target}
    if name.startswith("grant_cp"):
        return {"verb": "grant_cp", "quantity": _number(value)}
    if name.startswith("lose_cp"):
        return {"verb": "grant_cp", "quantity": -_number(value)}
    if name.startswith(("heal", "repair", "hq_defense")):
        return {"verb": "heal", "quantity": _number(value)}
    if name.startswith(("self_buff", "temporary_buff", "aoe_buff", "group_temporary_stat", "buff", "attack_delta")):
        return {"verb": "buff", "quantity": _buff_amount(name, value, text)}
    if name.startswith(("destroy", "kill", "random_destroy")):
        return {"verb": "destroy", "quantity": 1.0}
    if name.startswith(("summon", "create", "add_named", "shuffle_named", "select_", "copy_", "spawn_")):
        return {"verb": "summon", "quantity": 1.0}
    if name.startswith("grant_keyword"):
        if not keyword_grant_evidence(text):
            return None
        keyword = str(value or "")
        return {"verb": "grant_keyword", "quantity": 1.0, "keyword": keyword}
    if name.startswith(("discard", "enemy_discard")):
        return {"verb": "discard", "quantity": 1.0}
    if name == "choice":
        return {"verb": "choice", "quantity": 1.0}
    # 按机制族补可辨认模板。动态倍率/条件触发/未知张数不造固定价值。
    exact = {
        "end_turn_hand_join": ("summon", 1.0),
        "hand_self_to_frontline_on_claim": ("summon", 1.0),
        "named_fill_support_until_full": ("summon", 0.0),
        "replace_removal_with_battlefield": ("summon", 1.0),
        "take_deck_top_to_support": ("summon", 1.0),
        "grant_veteran_fury_shock": ("grant_keyword", 2.0),
        "panel_double": ("buff", 0.0),
        "passive_group_combat_multiplier": ("buff", 0.0),
        "supply_drop_guard_tank_infantry": ("buff", 0.0),
        "zimmerit_action_count_growth": ("buff", 0.0),
        "passive_hq_reduction_per_unit": ("mitigate", _number(value)),
        "passive_unit_reduction_per_neighbor": ("mitigate", _number(value)),
        "set_weather_rain": ("weather", 0.0),
        "set_weather_storm": ("weather", 0.0),
        "set_weather_sunny": ("weather", 0.0),
    }
    if name in exact:
        verb, quantity = exact[name]
        return {"verb": verb, "quantity": quantity, "uncalibrated": True}
    # 天气相关模板优先于宽泛 cost/forecast 回退，避免把折扣当 CP、预报当增益。
    if name in ("weather_forecast_marker", "deploy_forecast_only"):
        return {"verb": "forecast", "quantity": 1.0, "uncalibrated": True}
    if name == "cost_delta" and "天气牌" in text and "花费" in text:
        return {"verb": "weather_cost_discount", "quantity": abs(_number(value)),
                "uncalibrated": True}
    if name == "cost_delta" and "花费" in text and any(
            term in text for term in ("晴天牌", "降雨牌", "风暴牌")):
        return {"verb": "conditional_cost_discount", "quantity": abs(_number(value)),
                "uncalibrated": True}
    if name in COST_DELTA_TEMPLATES:
        benefit = cost_benefit(_number(value), text)
        if benefit is not None:
            return {"verb": "grant_cp", "quantity": benefit[0],
                    "target": benefit[1], "uncalibrated": True}
    # 宽泛回退：先求覆盖，再标 fallback；未知仍然返回 None
    low = name.lower()
    if "damage" in low:
        target = "hq" if "hq" in low else ("aoe" if ("all" in low or "aoe" in low or "zone" in low) else "unit")
        return {"verb": "damage", "quantity": _number(value), "target": target, "fallback": True}
    if any(token in low for token in ("destroy", "kill", "remove")):
        return {"verb": "destroy", "quantity": 1.0, "fallback": True}
    if "draw" in low:
        return {"verb": "draw", "quantity": _number(value), "fallback": True}
    if any(token in low for token in ("cp", "cost", "resource")):
        return {"verb": "grant_cp", "quantity": _number(value), "fallback": True}
    if any(token in low for token in ("heal", "repair", "armor", "immun", "shield")):
        return {"verb": "heal", "quantity": _number(value), "fallback": True}
    if any(token in low for token in ("buff", "attack", "defense", "aura", "stat")):
        return {"verb": "buff", "quantity": _buff_amount(name, value, text), "fallback": True}
    if any(token in low for token in ("summon", "create", "add", "shuffle", "copy", "spawn", "convert", "develop")):
        return {"verb": "summon", "quantity": 1.0, "fallback": True}
    if any(token in low for token in ("discard", "bounce", "suppress", "inhibit", "retreat", "control", "move")):
        return {"verb": "discard", "quantity": 1.0, "fallback": True}
    if "keyword" in low:
        return {"verb": "grant_keyword", "quantity": 1.0, "fallback": True}
    if any(token in low for token in ("choice", "select")):
        return {"verb": "choice", "quantity": 1.0, "fallback": True}
    if any(token in low for token in ("marker", "static", "restriction", "cannot", "allow", "turn_end", "phase")):
        return {"verb": "buff", "quantity": 0.5, "fallback": True}
    if "aoe_both" in low or "aoe_scaled" in low:
        return {"verb": "damage", "quantity": _number(value), "target": "aoe", "fallback": True}
    if any(token in low for token in ("deploy_fill", "corps_command")):
        return {"verb": "draw", "quantity": _number(value), "fallback": True}
    if any(token in low for token in ("death_grant", "deathrattle", "devdeck", "compile", "deploy_replay")):
        return {"verb": "summon", "quantity": 1.0, "fallback": True}
    if any(token in low for token in ("counter", "cancel_", "activate_")):
        return {"verb": "discard", "quantity": 1.0, "fallback": True}
    if "forecast" in low or "store_target" in low:
        return {"verb": "buff", "quantity": 1.0, "fallback": True}
    return None


def meta_effects(template_details, card):
    out = []
    names = {str(item.get("name") or "") for item in template_details or []}
    for template in template_details or []:
        name = str(template.get("name") or "")
        if temporary_buff_overlap(template, template_details, str(card.get("effect") or "")):
            continue
        if (name in ("damage_any_unit", "damage_typed") and "damage_enemy_unit" in names):
            continue
        if name == "damage_multiplier_vs" and "double_damage_vs_type" in names:
            continue
        meta = meta_from_template(template, card)
        if not meta:
            continue
        meta["source_template"] = template.get("name")
        meta["points"] = round(VERBS.get(meta["verb"], VERBS["unknown"])(meta["quantity"]), 2)
        meta["meta_id"] = "%s:%s" % (meta["verb"], meta["quantity"])
        out.append(meta)
    return out


def meta_points(metas):
    return round(sum(meta.get("points") or 0.0 for meta in metas), 2)


# v2 classification is deliberately separate from the v0 pricing path.  M1 can
# be audited without silently changing live occupancy, deck values or bands.
_V2_EXACT = {
    "turn_start_group_buff_non_french": ("compound", None, "friendly_non_french_units", "own_turn_start", "source_in_play"),
    "static_stat_aura": ("buff_attack", None, "filtered_friendly_units", "continuous", None),
    "aoe_defense_friendly": ("buff_defense", None, "filtered_friendly_units", None, None),
    "control_unit": ("take_control", 1, "enemy_unit", None, None),
    "pincer_ability_marker": ("conditional_wrapper", None, "self", "trigger", "pincer_active"),
    "pincer_bonus_marker": ("conditional_wrapper", None, "self", "continuous", "pincer_active"),
    "aoe_damage_all": ("damage", None, "all_affected_targets", None, None),
    "random_damage_split": ("split_damage", None, "random_enemy_targets", None, None),
    "bounce_to_hand": ("return_to_hand", None, "unit", None, None),
    "suppress_target": ("suppress", 1, "unit", None, None),
    "suppress": ("suppress", None, "unit_or_group", None, None),
    "inhibit_unit": ("inhibit", None, "unit_or_group", None, None),
    "counter": ("counter_action", 1, "enemy_order_or_deploy", "reaction", None),
    "immunity": ("grant_immunity", None, "unit_or_hq", "continuous", None),
    "cannot_attack_hq": ("restrict_attack_hq", 1, "self", "continuous", None),
    "cannot_be_targeted_by_order": ("restrict_order_targeting", 1, "self", "continuous", None),
    "develop_named": ("develop_card", 1, "own_hand", None, "named_pool"),
    "develop_filtered": ("develop_card", 1, "own_hand", None, "filtered_pool"),
    "double_damage_vs_type": ("damage_multiplier", 2, "specified_unit_type", "combat", None),
    "aoe_enemy_support_then_enemy_lose_slot": ("compound", None, "enemy_support", "play", None),
    "duplicate_random_hand_unit": ("copy_card", 1, "own_hand_unit", "play", "random"),
    "deploy_leftmost_extra_cp_slot": ("gain_cp_slot", 1, "self", "deploy", "leftmost_hand"),
    "fight_enemy_unit": ("fight", 1, "enemy_unit", "deploy", None),
    "named_into_enemy_deck": ("create_in_deck", 1, "enemy_deck", "deploy", None),
    "named_to_deck_top": ("create_on_deck_top", None, "own_deck", "play", None),
    "observer_t34_deploy_random_fight": ("fight", 1, "random_enemy_unit", "trigger", "friendly_t34_deploy_or_join"),
    "pin_enemy_air_on_deploy_while_frontline": ("pin", 1, "enemy_air", "trigger", "self_in_frontline"),
    "pincer_self_death_to_owner_deck_top": ("return_to_deck_top", 1, "owner_deck", "death", "pincer"),
    "promote": ("promote", 1, "self", "trigger", None),
    "put_on_deck_top": ("return_to_deck_top", 1, "owner_deck", "play", None),
    "random_two_named_tokens": ("create_in_hand", 2, "own_hand", "play", "random_split"),
    "retribution_compound": ("compound", None, "mixed", "play", None),
    "return_enemy_hand_and_board_to_deck_top": ("return_to_deck_top", None, "enemy_deck", "play", "cost_at_most_5"),
    "steal_target_into_deck": ("move_to_deck", 1, "own_deck", "play", "enemy_unit"),
    "timed_no_deploy": ("restrict_deploy", 1, "enemy", "next_enemy_turn", None),
    "timed_no_orders": ("restrict_orders", 1, "enemy", "next_enemy_turn", None),
    "timed_reichsbank_next_turn": ("compound", None, "self", "next_own_turn", None),
    "trigger_all_nontargeted_deploys": ("replay_deploy", None, "all_friendly_units", "play", "non_targeted"),
    "trigger_one_nontargeted_deploy": ("replay_deploy", 1, "friendly_unit", "deploy", "non_targeted"),
    "turnmod_enemy_targeting_surcharge": ("cost_surcharge", 2, "enemy_targeting", "until_next_own_turn", None),
    "zone_modifier_batch": ("compound", None, "own_hand_or_deck", "play", None),
}

_V2_COST_DELTA = {
    "cost_delta": ("card_cost_delta", None, None),
    "hand_cost_delta": ("card_cost_delta", "hand", None),
    "in_hand_cost_delta": ("card_cost_delta", "self_in_hand", "trigger"),
    "revealed_cost_delta": ("card_cost_delta", "revealed_card", "play"),
    "action_cost_delta": ("action_cost_delta", None, None),
    "action_cost_aura_marker": ("action_cost_delta", None, "continuous"),
    "action_cost_aura_temporary": ("action_cost_delta", None, "until_turn_end"),
}

_V2_UNITS = {
    "draw": "card", "create_in_hand": "card", "copy_card": "card",
    "create_in_deck": "card", "create_on_deck_top": "card",
    "develop_card": "card", "return_to_hand": "card",
    "return_to_deck_top": "card", "move_to_deck": "card",
    "damage": "damage", "split_damage": "damage",
    "grant_cp": "cp", "lose_cp": "cp", "cost_surcharge": "cp",
    "card_cost_delta": "cp", "action_cost_delta": "cp",
    "set_cost": "cp", "set_action_cost": "cp",
    "gain_cp_slot": "slot", "lose_cp_slot": "slot",
    "buff_attack": "attack", "buff_defense": "defense",
    "damage_multiplier": "multiplier", "counter_action": "action",
    "promote": "unit", "fight": "fight", "replay_deploy": "trigger",
    "restrict_attack_hq": "flag", "restrict_order_targeting": "flag",
    "restrict_orders": "turn", "restrict_deploy": "turn",
}


def _v2_cost_override(template, card):
    name = str(template.get("name") or "")
    if name in _V2_COST_DELTA:
        verb, target, timing = _V2_COST_DELTA[name]
        raw = template.get("value")
        source = "template_value"
        if not isinstance(raw, (int, float)) or isinstance(raw, bool):
            phrase = "行动花费" if verb == "action_cost_delta" else "花费"
            match = re.search(r"([+-]\d+)\s*" + phrase,
                              str(card.get("effect") or ""))
            raw = int(match.group(1)) if match else None
            source = "card_text" if match else "unknown"
        return {"verb": verb, "quantity": abs(float(raw)) if raw is not None else None,
                "quantity_source": source, "sign": -1 if raw is not None and raw < 0 else 1,
                "target": target, "timing": timing, "condition": None,
                "classification_source": "explicit", "confidence": "medium" if raw is not None else "low"}
    fixed = {
        "set_cost_zero": ("set_cost", 0, None, None),
        "action_cost_zero_self": ("set_action_cost", 0, "self", "deploy"),
        "action_cost_zero_target": ("set_action_cost", 0, "friendly_unit", "trigger"),
        "scorched_earth_action_cost_four": ("set_action_cost", 4, "all_units", "play"),
        "turnmod_op_cost_set_four": ("set_action_cost", 4, "all_units", "until_next_own_turn"),
        "timed_enemy_cp_loss_next_turn": ("lose_cp", 2, "enemy", "next_turn"),
        "timed_enemy_hand_cost_plus": ("card_cost_delta", 2, "enemy_hand", "next_enemy_turn"),
        "action_cp_refund": ("grant_cp", None, "self", "after_friendly_action"),
    }
    if name not in fixed:
        return None
    verb, quantity, target, timing = fixed[name]
    return {"verb": verb, "quantity": quantity, "quantity_source": "semantic_rule" if quantity is not None else "unknown",
            "target": target, "timing": timing, "condition": None,
            "classification_source": "explicit", "confidence": "medium" if quantity is not None else "low"}


def _v2_card_specific_override(template, card):
    """Disambiguate reused template names with a different subject."""
    name = str(template.get("name") or "")
    cid = str(card.get("id") or "")
    group_auras = {
        "214th_amur": ("friendly_t34_units", [
            {"verb": "buff_heavy_armor", "quantity": 1, "unit": "armor"},
            {"verb": "action_cost_delta", "quantity": 1, "unit": "cp", "sign": -1}]),
        "panzer_iiif": ("friendly_german_tanks", [
            {"verb": "grant_keyword", "quantity": 1, "unit": "keyword", "keyword": "blitz"}]),
        "royal_west_kents": ("other_friendly_guard_units", [
            {"verb": "buff_attack", "quantity": 2, "unit": "attack"},
            {"verb": "grant_keyword", "quantity": 1, "unit": "keyword", "keyword": "blitz"}]),
        "type_4_chito": ("friendly_shock_units", [
            {"verb": "buff_attack", "quantity": 2, "unit": "attack"}]),
        "yak_9_pl": ("friendly_exile_units", [
            {"verb": "grant_keyword", "quantity": 1, "unit": "keyword", "keyword": "blitz"}]),
        "909th_roslavl": ("friendly_infantry_units", [
            {"verb": "grant_keyword", "quantity": 1, "unit": "keyword", "keyword": "blitz"}]),
    }
    if name == "group_aura_modifier" and cid in group_auras:
        target, components = group_auras[cid]
        return {"verb": "compound" if len(components) > 1 else components[0]["verb"],
                "quantity": None, "quantity_source": "dynamic_target_count",
                "target": target, "timing": "continuous",
                "condition": "source_in_play", "duration": "while_in_play",
                "components": [{**part, "target": target} for part in components],
                "uncertainty_reason": "受影响单位数依场面变化；定价未校准",
                "classification_source": "explicit", "confidence": "medium"}
    if name == "retreat_one" and cid in {
            "panzer_iv_f2", "pursuit", "u16", "zamo_uprising"}:
        # Actions.retreat may move frontline -> support rather than into hand.
        return {"verb": "retreat", "quantity": 1, "unit": "unit",
                "quantity_source": "semantic_rule", "target": "chosen_unit",
                "timing": "deploy" if cid == "panzer_iv_f2" else "play",
                "condition": None, "duration": "instant",
                "classification_source": "explicit", "confidence": "medium"}
    if name == "adjacent_filter_attack_aura" and cid in {
            "10th_engineers_battalion", "31e_algriens", "sd_kfz_222"}:
        match = re.search(r"([+-]\d+)\s*攻击力", str(card.get("effect") or ""))
        raw = int(match.group(1)) if match else None
        target = ("adjacent_friendly_non_french_units" if cid == "31e_algriens"
                  else "adjacent_friendly_land_units")
        return {"verb": "buff_attack", "quantity": abs(raw) if raw is not None else None,
                "unit": "attack", "quantity_source": "card_text" if match else "unknown",
                "sign": -1 if raw is not None and raw < 0 else 1,
                "target": target, "timing": "continuous",
                "condition": "same_lane_adjacent", "duration": "while_in_play",
                "classification_source": "explicit", "confidence": "medium" if match else "low"}
    double_damage_conditions = {
        "22nd_marines_vet": "top_deck_card_is_naval",
        "238th_regiment": "own_cp_slots_at_most_3",
        "blenheim_mk_i": "enemy_frontline_empty",
    }
    if name == "double_damage_conditional" and cid in double_damage_conditions:
        uncertain = cid in ("238th_regiment", "blenheim_mk_i")
        row = {"verb": "damage_multiplier", "quantity": 2,
                "unit": "multiplier", "quantity_source": "semantic_rule",
                "target": "self_combat_damage", "timing": "combat",
                "condition": double_damage_conditions[cid],
                "duration": "while_in_play", "classification_source": "explicit",
                "confidence": "low" if uncertain else "medium"}
        if uncertain:
            row["uncertainty_reason"] = "前线主体或指挥点槽归属按模拟器假设，未有官方条文核实"
        return row
    dispatch_rules = {
        "114th_infantry_regiment": ("trigger_multiplier", 2, "multiplier",
                                    "friendly_deathrattle"),
        "b26_marauder": ("trigger_multiplier", 2, "multiplier",
                         "friendly_nontargeted_deploy"),
        "petlyakov_pe2ft": ("suppress_trigger", 1, "flag",
                             "both_players_deploy"),
    }
    if name == "dispatch_marker" and cid in dispatch_rules:
        verb, quantity, unit, target = dispatch_rules[cid]
        return {"verb": verb, "quantity": quantity, "unit": unit,
                "quantity_source": "semantic_rule", "target": target,
                "timing": "continuous", "condition": "source_in_play",
                "duration": "while_in_play", "classification_source": "explicit",
                "confidence": "medium"}
    if name == "static_rule_passthrough":
        static_rules = {
            "60th_cavalry_regiment": ("limit_orders_per_turn", 1, "order", "both_players", None),
            "a6m221_zero": ("first_card_cost_multiplier", 2, "multiplier", "enemy_first_card_each_turn", None),
            "big_red_one": ("set_card_cost", 4, "cp", "own_hand", None),
            "finnish_boys": ("protect_from_discard", 1, "flag", "own_hand", None),
            "kagoshima_regiment": ("block_hq_defense_gain", 1, "flag", "both_hq", None),
            "m26_pershing": ("hq_defense_floor", 1, "defense", "own_hq", "self_in_frontline"),
            "no_3_commando": ("restrict_attack", 4, "attack_threshold", "units_with_attack_at_least_4", None),
            "pzl_p_11": ("card_cost_delta", 1, "cp", "own_hand_exiled_cards", None),
            "stug_iiig": ("ignore_heavy_armor", 1, "flag", "self_damage", None),
            "t3485_1945": ("compound", None, None, "self", None),
            "tottori_regiment": ("block_repair", 1, "flag", "all_units", None),
        }
        if cid in static_rules:
            verb, quantity, unit, target, condition = static_rules[cid]
            row = {"verb": verb, "quantity": quantity, "unit": unit,
                   "quantity_source": "semantic_rule" if quantity is not None else "unknown",
                   "target": target, "timing": "continuous", "condition": condition,
                   "duration": "while_in_play", "classification_source": "explicit",
                   "confidence": "medium"}
            if cid == "pzl_p_11":
                row["sign"] = -1
            if cid == "t3485_1945":
                row["components"] = [
                    {"verb": "suppress_immunity", "quantity": 1, "unit": "flag", "target": "self"},
                    {"verb": "retain_shock", "quantity": 1, "unit": "flag", "target": "self"}]
            return row
    if name == "cannot_attack_hq" and cid == "fw_200_condor":
        return {"verb": "restrict_attack_hq", "quantity": 1,
                "quantity_source": "semantic_rule", "target": "self",
                "timing": "deploy", "condition": None,
                "duration": "until_turn_end",
                "classification_source": "explicit", "confidence": "medium"}
    if name == "promote" and cid == "heinkel_he_59":
        # promotion.py fires promote_deploy_face on a *friendly unit* promotion;
        # this card observes that event and draws/earns CP in separate templates.
        return {"verb": "observe_promotion", "quantity": 1,
                "quantity_source": "semantic_rule", "target": "friendly_unit",
                "timing": "on_friendly_promotion", "condition": "once_per_turn",
                "classification_source": "explicit", "confidence": "medium"}
    promotion_targets = {
        "179th_tomahawks": ("generated_copy", "death", None),
        "266th_guard_rifles_vet": ("deployed_friendly_unit", "on_friendly_deploy", "if_possible"),
        "battle_valor": ("chosen_unit", "play", "if_possible"),
    }
    if name == "promote" and cid in promotion_targets:
        target, timing, condition = promotion_targets[cid]
        return {"verb": "promote", "quantity": 1,
                "quantity_source": "semantic_rule", "target": target,
                "timing": timing, "condition": condition,
                "classification_source": "explicit", "confidence": "medium"}
    return None


def _v2_components(name, card):
    """Known multi-clause templates; quantities stay null when card text varies."""
    cid = str(card.get("id") or "")
    if name == "turn_start_group_buff_non_french":
        return [{"verb": "buff_attack", "quantity": 1, "unit": "attack",
                 "target": "each_friendly_non_french_unit"},
                {"verb": "buff_defense", "quantity": 1, "unit": "defense",
                 "target": "each_friendly_non_french_unit"}]
    if name == "aoe_enemy_support_then_enemy_lose_slot":
        return [{"verb": "damage", "quantity": 3, "unit": "health", "target": "all_enemy_support_units"},
                {"verb": "lose_cp_slot", "quantity": 1, "unit": "slot", "target": "enemy"}]
    if name == "retribution_compound":
        return [{"verb": "damage", "quantity": 3, "unit": "health", "target": "chosen_target"},
                {"verb": "draw", "quantity": 3, "unit": "card", "target": "self"},
                {"verb": "gain_cp_slot", "quantity": 3, "unit": "slot", "target": "self"},
                {"verb": "buff", "quantity": [3, 3], "unit": "attack_defense", "target": "all_friendly_units"}]
    if name == "timed_reichsbank_next_turn":
        return [{"verb": "grant_cp", "quantity": 5, "unit": "cp", "target": "self"},
                {"verb": "restrict_orders", "quantity": 1, "unit": "turn", "target": "self"}]
    if name == "zone_modifier_batch":
        if cid == "175th_motorized":
            return [{"verb": "cost_discount", "quantity": 1, "unit": "cp", "target": "own_hand_and_deck_soviet_tanks"}]
        if cid == "national_service":
            return [{"verb": "buff_defense", "quantity": 2, "unit": "defense", "target": "own_deck_british_units"},
                    {"verb": "cost_discount", "quantity": 1, "unit": "cp", "target": "own_deck_british_orders_and_counters"}]
        if cid == "standard_ammo":
            return [{"verb": "cost_discount", "quantity": 1, "unit": "cp", "target": "own_hand_and_deck_units"},
                    {"verb": "action_cost_discount", "quantity": 1, "unit": "cp", "target": "own_hand_and_deck_units"}]
    return None


def _v2_legacy_quantity(template, card, verb):
    """Do not carry v0's implicit quantity=1 into the semantic contract."""
    value = template.get("value")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value), "template_value"
    text = str(card.get("effect") or "")
    patterns = {
        "draw": r"抽\s*(\d+)\s*张",
        "damage": r"造成\s*(\d+)\s*点",
        "grant_cp": r"(?:获得|失去)\s*(\d+)\s*个指挥点",
        "heal": r"(?:恢复|修复|获得)\s*(\d+)\s*点",
    }
    match = re.search(patterns[verb], text) if verb in patterns else None
    if match:
        return float(match.group(1)), "card_text"
    if verb == "choice":
        return 1.0, "semantic_rule"
    return None, "unknown"


def meta_from_template_v2(template, card):
    """Return a versioned semantic record without changing live v0 pricing."""
    name = str(template.get("name") or "")
    exact_override = _v2_card_specific_override(template, card) or _v2_cost_override(template, card)
    if name == "grant_keyword" and not keyword_grant_evidence(card.get("effect")):
        record = {"verb": "false_positive_template", "quantity": 0,
                  "quantity_source": "text_guard", "target": None,
                  "timing": None, "condition": "keyword_only_in_condition",
                  "classification_source": "explicit", "confidence": "medium"}
        review_status = "candidate"
    elif exact_override is not None:
        record = exact_override
        review_status = "candidate"
        if record["quantity"] is None:
            record.setdefault("uncertainty_reason", "数量依局面变化或模板没有数量")
    elif name in _V2_EXACT:
        review_status = "candidate"
        verb, quantity, target, timing, condition = _V2_EXACT[name]
        quantity_source = "semantic_rule" if quantity is not None else "unknown"
        if name in ("aoe_damage_all", "random_damage_split"):
            raw = template.get("value")
            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                quantity, quantity_source = float(raw), "template_value"
        elif name == "bounce_to_hand" and re.search(r"\b1\s*个", str(card.get("effect") or "")):
            quantity, quantity_source = 1, "card_text"
        elif name == "aoe_defense_friendly":
            raw = template.get("value")
            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                quantity, quantity_source = abs(float(raw)), "template_value"
        elif name == "static_stat_aura":
            match = re.search(r"\+(\d+)\s*攻击力", str(card.get("effect") or ""))
            if match:
                quantity, quantity_source = float(match.group(1)), "card_text"
        if name == "named_to_deck_top":
            quantity = 4 if str(card.get("id") or "") == "imperial_weapon_no_2" else 1
        record = {"verb": verb, "quantity": quantity, "target": target,
                  "timing": timing, "condition": condition,
                  "classification_source": "explicit", "confidence": "medium",
                  "quantity_source": quantity_source}
        components = _v2_components(name, card)
        if components is not None:
            record["components"] = components
        if name == "turn_start_group_buff_non_french":
            record["duration"] = "match"
            record["uncertainty_reason"] = "受影响单位数依回合开始时的场面变化；定价未校准"
        if quantity is None and components is None:
            record["uncertainty_reason"] = "数量依局面变化，未设固定值"
    else:
        review_status = "unreviewed"
        legacy = meta_from_template(template, card)
        if legacy is None:
            record = {"verb": "unknown", "quantity": None, "target": None,
                      "timing": None, "condition": None,
                      "classification_source": "unknown", "confidence": "low",
                      "quantity_source": "unknown",
                      "uncertainty_reason": "无归类规则"}
        else:
            quantity, quantity_source = _v2_legacy_quantity(template, card, legacy["verb"])
            record = {"verb": legacy["verb"], "quantity": quantity,
                      "target": legacy.get("target"), "timing": None, "condition": None,
                      "classification_source": "fallback" if legacy.get("fallback") else "explicit",
                      "confidence": "low" if legacy.get("fallback") else "medium",
                      "quantity_source": quantity_source}
            if legacy.get("fallback"):
                record["uncertainty_reason"] = "名称回退，目标/时机/条件待核"
            if legacy.get("uncalibrated") and record["quantity"] == 0:
                record["quantity"] = None
                record["quantity_source"] = "unknown"
                record["uncertainty_reason"] = "动态数量或纯机制标记"
            elif record["quantity"] is None:
                record["uncertainty_reason"] = "模板与卡文均无可确认的数量"
    duration = record.get("duration")
    if record["verb"] in ("restrict_attack_hq", "restrict_order_targeting"):
        duration = duration or "while_in_play"
    elif record["verb"] in ("restrict_orders", "restrict_deploy"):
        duration = "next_enemy_turn"
    elif record["verb"] == "gain_cp_slot":
        duration = "match"
    record.update({"schema": "kdiy.meta-effect/2", "source_template": name,
                   "card_id": str(card.get("id") or ""),
                   "unit": record.get("unit") or _V2_UNITS.get(record["verb"]),
                   "duration": duration, "sign": record.get("sign", 1), "pricing_source": "unpriced",
                   "points": None, "review_status": review_status})
    return record
