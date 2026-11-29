#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIY 单卡占模模型：身材 + 关键词 + 特效 → 同组预算残差。

口径（v0，先验版）：
  总占模 = 身材点 + 关键词点 + 特效点
  同组预算 = 同类型×费用全部卡的总占模中位数
  残差 = 总占模 − 预算；占模率 = 总占模 / 预算

数值分三级置信度：high / medium / low；未识别模板进 unknown 桶并降置信度。
这是“设计/先验”口径，不是实战强度；后续用模拟器校准。

不依赖第三方库；可单独运行：
  python -m tools.card_analysis.ability_model --card 102_grenadier
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict

from . import deck_axes
from . import derivative_model
from . import meta_effects as meta_lib
from .pricing_semantics import COST_DELTA_TEMPLATES, cost_benefit, keyword_grant_evidence, temporary_buff_overlap
from . import weather_eval
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOSSIER = ROOT / "platform/local/card-dossiers.json"
USAGE = ROOT / "platform/local/card-usage.json"
CHOICE_PREMIUM = 0.0  # 抉择不是额外花费：它是同一张卡的模式选择；阶段费用只累加各阶段卡费
DB_GLOB = "data/cards/official-*.sqlite3"

UNIT_TYPES = {"infantry", "tank", "artillery", "fighter", "bomber"}
STRUCTURAL = {"BecomesVeteran", "VeteranOf", "OnlySpawnable"}

# 关键词占模：基础 + 攻击系数×A + 防御系数×D；range 是先验区间，待模拟校准。
KEYWORDS = {
    "blitz":       {"base": 1.0, "atk": 0.30, "def": 0.0, "lo": 1.0, "hi": 2.8, "conf": "medium",
                    "note": "可立即攻击；价值随攻击力上升"},
    "guard":       {"base": 0.8, "atk": 0.0, "def": 0.30, "lo": 0.8, "hi": 2.6, "conf": "medium",
                    "note": "强制被攻击；价值随防御上升"},
    "fury":        {"base": 0.8, "atk": 0.35, "def": 0.0, "lo": 0.8, "hi": 2.8, "conf": "medium",
                    "note": "额外攻击机会；价值随攻击力上升"},
    "ambush":      {"base": 1.2, "atk": 0.0, "def": 0.0, "lo": 1.0, "hi": 2.2, "conf": "medium",
                    "note": "伏击/先手节奏"},
    "smokescreen": {"base": 1.2, "atk": 0.0, "def": 0.0, "lo": 1.0, "hi": 2.2, "conf": "medium",
                    "note": "保护/难以被指定"},
    "covert":      {"base": 1.5, "atk": 0.0, "def": 0.0, "lo": 1.2, "hi": 2.5, "conf": "medium",
                    "note": "隐蔽部署"},
    "shock":       {"base": 0.8, "atk": 0.0, "def": 0.0, "lo": 0.6, "hi": 1.6, "conf": "low",
                    "note": "冲击：先手伤害，具体结算待校准"},
    "bond":        {"base": 1.0, "atk": 0.0, "def": 0.0, "lo": 0.6, "hi": 1.8, "conf": "low",
                    "note": "协同；依赖卡组构成"},
    "alpine":      {"base": 0.8, "atk": 0.0, "def": 0.0, "lo": 0.5, "hi": 1.6, "conf": "low",
                    "note": "山地；依赖地形/卡组"},
    "pincer":      {"base": 1.2, "atk": 0.0, "def": 0.0, "lo": 0.8, "hi": 2.0, "conf": "low",
                    "note": "钳击；依赖两路站位"},
    "salvage":     {"base": 0.8, "atk": 0.0, "def": 0.0, "lo": 0.5, "hi": 1.4, "conf": "low",
                    "note": "回收资源"},
    "mobilize":    {"base": 0.8, "atk": 0.0, "def": 0.0, "lo": 0.5, "hi": 1.4, "conf": "low",
                    "note": "动员/调位"},
    "heavyArmor1": {"base": 0.8, "atk": 0.0, "def": 0.10, "lo": 0.6, "hi": 1.4, "conf": "medium",
                    "note": "重甲 1"},
    "heavyArmor2": {"base": 1.6, "atk": 0.0, "def": 0.15, "lo": 1.2, "hi": 2.4, "conf": "medium",
                    "note": "重甲 2"},
    "heavyArmor3": {"base": 2.4, "atk": 0.0, "def": 0.20, "lo": 1.8, "hi": 3.4, "conf": "medium",
                    "note": "重甲 3"},
    "intel1":      {"base": 0.5, "atk": 0.0, "def": 0.0, "lo": 0.3, "hi": 0.9, "conf": "medium",
                    "note": "情报 1"},
    "intel2":      {"base": 1.0, "atk": 0.0, "def": 0.0, "lo": 0.6, "hi": 1.6, "conf": "medium",
                    "note": "情报 2"},
    "intel3":      {"base": 1.5, "atk": 0.0, "def": 0.0, "lo": 1.0, "hi": 2.2, "conf": "medium",
                    "note": "情报 3"},
}

# 特效类：value 是“每点数值”的占模，mult 是目标数/持续等默认倍率。
EFFECT_CLASSES = {
    "draw":          {"value": 2.0, "mult": 1.0, "conf": "high", "note": "每抽 1 张"},
    "damage_single": {"value": 1.0, "mult": 1.0, "conf": "medium", "note": "每点单体伤害"},
    "damage_hq":     {"value": 0.7, "mult": 1.0, "conf": "medium", "note": "每点总部伤害"},
    "damage_aoe":    {"value": 1.0, "mult": 2.0, "conf": "low", "note": "每点 AoE × 2 目标"},
    "removal":       {"value": 3.0, "mult": 0.6, "conf": "low", "note": "消灭/移除，按平均单位价值 × 命中率"},
    "fight":         {"value": 1.0, "mult": 0.8, "conf": "low", "note": "与敌方单位战斗，暂按己方攻击力×0.8；不建模战损"},
    "buff":          {"value": 1.0, "mult": 1.0, "conf": "medium", "note": "每点攻防增益"},
    "buff_aoe":      {"value": 1.0, "mult": 2.0, "conf": "low", "note": "群体增益 × 2 目标"},
    "keyword_grant": {"value": 2.0, "mult": 1.0, "conf": "low", "note": "授予关键词，按关键词占模"},
    "resource":      {"value": 1.5, "mult": 1.0, "conf": "medium", "note": "每点 CP/费用资源"},
    "summon":        {"value": 1.5, "mult": 1.0, "conf": "low", "note": "加牌/召唤/洗入"},
    "protection":    {"value": 0.8, "mult": 1.0, "conf": "medium", "note": "每点治疗/总部防御"},
    "disruption":    {"value": 1.5, "mult": 1.0, "conf": "low", "note": "弃牌/弹回/压制"},
    "flex":          {"value": 1.0, "mult": 1.0, "conf": "low", "note": "抉择/多选"},
    "promote":       {"value": 1.5, "mult": 1.0, "conf": "medium", "note": "晋升/变老兵"},
    "static":        {"value": 0.5, "mult": 1.0, "conf": "low", "note": "静态规则"},
    "unknown":       {"value": 0.0, "mult": 0.0, "conf": "low", "note": "未量化"},
}

# 模板名前缀 → 特效类；长前缀优先。
TEMPLATE_RULES = [
    # v0 retains a low-confidence placeholder until the turn-start group
    # effect is calibrated; recognition must not become an unknown template.
    ("turn_start_group_buff_non_french", "static"),
    ("aoe_damage", "damage_aoe"),
    ("aoe_buff", "buff_aoe"),
    ("damage_any_unit", "damage_single"),
    ("damage_typed", "damage_single"),
    ("damage_multiplier", "damage_single"),
    ("deal_damage_target", "damage_single"),
    ("fight_enemy_unit", "fight"),
    ("damage_hq", "damage_hq"),
    ("draw", "draw"),
    ("select_from_hand", "draw"),
    ("add_named_to_hand", "summon"),
    ("add_named_to_support", "summon"),
    ("hand_best_cost_to_support", "summon"),
    ("shuffle_named_into_deck", "summon"),
    ("destroy_by_filter", "removal"),
    ("destroy_target", "removal"),
    ("steal_target_into_deck", "removal"),
    ("random_destroy", "removal"),
    ("bounce_to_hand", "disruption"),
    ("both_remove_two_most_expensive", "disruption"),
    ("reset_attack_power", "disruption"),
    ("pin_then_retreat_on_unpin", "disruption"),
    ("cancel_deploy_effect_counter", "disruption"),
    ("suppress_target", "disruption"),
    ("enemy_discard", "disruption"),
    ("self_buff", "buff"),
    ("temporary_buff", "buff"),
    ("attack_delta", "buff"),
    ("defense_delta", "buff"),
    ("grant_keyword", "keyword_grant"),
    ("grant_cp_slot", "resource"),
    ("grant_cp", "resource"),
    ("action_cp_refund", "resource"),
    ("lose_cp_slot", "resource"),
    ("lose_cp", "resource"),
    ("cost_delta", "resource"),
    ("action_cost_delta", "resource"),
    ("promote", "promote"),
    ("heal_or_repair", "protection"),
    ("hq_damage_reduction", "protection"),
    ("defense_distribute_random", "protection"),
    ("hq_defense", "protection"),
    ("repair", "protection"),
    ("choice", "flex"),
    ("static_rule", "static"),
    ("set_weather_sunny", "static"),
    ("set_weather_storm", "static"),
    ("next_damage_order_bonus", "static"),
    ("activate_random_hand_counter", "static"),
    ("enemy_hand_discard_by_unit_filter", "disruption"),
    ("if_friendly_tank_retreat_enemy", "disruption"),
]
NEGATIVE_PREFIXES = ("lose_cp", "damage_own_hq", "self_damage", "discard", "cost_increase", "fatigue", "destroy_self")


def classify_template(name):
    text = str(name or "")
    for prefix, cls in TEMPLATE_RULES:
        if text == prefix or text.startswith(prefix):
            return cls
    if text.startswith("grant_") or text.startswith("gain_"):
        return "keyword_grant" if "keyword" in text else "buff"
    if text.startswith("damage"):
        if any(token in text for token in ("all", "aoe", "random", "split")):
            return "damage_aoe"
        return "damage_hq" if "hq" in text else "damage_single"
    if text.startswith(("destroy", "kill", "remove")):
        return "removal"
    if text.startswith(("heal", "repair", "shield", "immun")):
        return "protection"
    if text.startswith(("summon", "create", "develop", "dispatch")):
        return "summon" if text.startswith(("summon", "create", "develop")) else "static"
    if text.startswith(("group_", "aura", "adjacent", "zone_")):
        return "buff_aoe" if "stat" in text or "buff" in text else "static"
    if text.startswith(("cannot_", "restriction", "static", "marker", "panel", "counter")):
        return "static" if text.startswith(("cannot_", "restriction", "static", "marker", "panel")) else "disruption"
    if text.startswith(("retreat", "bounce", "suppress", "inhibit")):
        return "disruption"
    if text.startswith(("pincer", "double_damage")):
        return "keyword_grant" if text.startswith("pincer") else "damage_single"
    if text.startswith(("set_cost", "in_hand_cost", "cost_", "self_cost", "action_cost", "hand_cost", "cp_")):
        return "resource"
    if text.startswith(("buff_", "self_", "set_attack", "defense_set", "attack_")):
        return "buff"
    if text.startswith("aoe_"):
        return "damage_aoe" if "damage" in text else "buff_aoe"
    if text.startswith(("spawn_", "copy_", "convert_", "replace_", "put_", "take_", "select_", "add_named_", "named_")):
        return "summon"
    if text.startswith(("control_", "move_", "allow_", "retreat_", "suppress_", "inhibit_", "bounce_")):
        return "disruption"
    if text.startswith("random_"):
        return "damage_aoe" if "damage" in text else "static"
    if any(token in text for token in ("aura", "marker", "phase_", "turn_end", "observer", "restriction", "combat", "cap", "modifier", "surcharge", "immunity")):
        return "static"
    return "unknown"


def keyword_points(keywords, attack, defense):
    total = 0.0
    detail = []
    for raw in keywords or []:
        name = str(raw).split(":", 1)[0]
        if name in STRUCTURAL:
            continue
        spec = KEYWORDS.get(name)
        if not spec:
            detail.append({"keyword": name, "points": 0.0, "confidence": "low",
                           "note": "未建关键词占模"})
            continue
        points = spec["base"] + spec["atk"] * (attack or 0) + spec["def"] * (defense or 0)
        total += points
        detail.append({"keyword": name, "points": round(points, 2),
                       "range": [spec["lo"], spec["hi"]], "confidence": spec["conf"],
                       "note": spec["note"]})
    return round(total, 2), detail


def infer_value(name, text):
    """模板缺 value 时，从卡文里抽数量；抽不到返回 None。"""
    text = str(text or "")
    raw = str(name or "")
    if raw in ("self_buff", "temporary_buff", "aoe_buff_friendly", "group_temporary_stat", "buff"):
        match = re.search(r"\+(\d+)\s*[+＋]\s*(\d+)", text)
        if match:
            return float(match.group(1)) + float(match.group(2))
        match = re.search(r"\+(\d+)", text)
        return float(match.group(1)) if match else None
    if raw.startswith("damage") or "damage" in raw:
        match = re.search(r"(\d+)\s*点", text) or re.search(r"造成\s*(\d+)", text)
        return float(match.group(1)) if match else None
    if raw == "draw" or raw.startswith("draw"):
        match = re.search(r"抽\s*(\d+)\s*张", text)
        return float(match.group(1)) if match else None
    if raw.startswith("grant_cp") or raw.startswith("lose_cp"):
        match = re.search(r"指挥点[^0-9]{0,6}(\d+)", text) or re.search(r"(\d+)\s*个指挥点", text)
        return float(match.group(1)) if match else None
    if raw.startswith(("heal", "repair", "hq_defense")):
        match = re.search(r"(\d+)\s*点", text)
        return float(match.group(1)) if match else None
    return None


def _value(detail, text=""):
    value = detail.get("value")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    inferred = infer_value(detail.get("name"), text)
    return inferred if inferred is not None else 1.0


def effect_points(template_details, keywords, attack, defense, text=""):
    total = 0.0
    detail = []
    unknown = []
    names = {str(item.get("name") or "") for item in template_details or []}
    # L1 can emit a broad matcher and a more specific matcher for the same
    # sentence. Keep the facts, but price the event only once.
    overlaps = {}
    if "damage_enemy_unit" in names:
        overlaps.update({"damage_any_unit": "damage_enemy_unit",
                         "damage_typed": "damage_enemy_unit"})
    if "double_damage_vs_type" in names:
        overlaps["damage_multiplier_vs"] = "double_damage_vs_type"
    for item in template_details or []:
        name = str(item.get("name") or "")
        if name == "promote" and "友方单位升为老兵时" in str(text or "") and \
                "使其升为老兵" not in str(text or ""):
            detail.append({"template": name, "class": "unsupported_match", "points": 0.0,
                           "confidence": "low", "assumption": "promotion_observer_not_grant",
                           "note": "仅观察友方晋升事件，本卡不执行晋升"})
            continue
        if name == "grant_keyword" and not keyword_grant_evidence(text):
            detail.append({"template": name, "class": "unsupported_match", "points": 0.0,
                           "confidence": "low", "assumption": "keyword_condition_misread_as_grant",
                           "note": "卡文只有关键词条件，没有可确认的授予动作；模板不计价"})
            continue
        if name == "choice":
            detail.append({"template": name, "class": "overlap", "points": 0.0,
                           "confidence": "low", "overlap_of": "choice_premium",
                           "assumption": "choice_branches_not_fully_priced",
                           "note": "抉择灵活性由 choice_premium 统一计价；各分支效果仍需单独复核"})
            continue
        if name == "temporary_buff":
            overlap = temporary_buff_overlap(item, template_details, str(text or ""))
            if overlap:
                detail.append({"template": name, "class": "overlap", "points": 0.0,
                               "confidence": "low", "overlap_of": overlap,
                               "note": "同一句临时增益已由另一模板计价"})
                continue
        if name == "select_from_hand":
            total += 0.5
            detail.append({"template": name, "class": "selection", "points": 0.5,
                           "confidence": "low", "assumption": "selection_followup_unpriced",
                           "note": "选择已有手牌不等于抽牌；仅给 0.5 点未校准灵活性先验，后续效果另计"})
            continue
        if name in overlaps:
            detail.append({"template": name, "class": "overlap", "points": 0.0,
                           "confidence": "low", "overlap_of": overlaps[name],
                           "note": "同一句效果已由更具体模板计价"})
            continue
        if name == "deal_damage_target":
            pass
        if name in ("order_damage_overflow_hq", "frontline_damage_then_draw",
                    "order_damage_overflow_resistance", "frontline_damage_then_add_named",
                    "order_damage_overflow_random", "carrier_battle_compile"):
            if name == "order_damage_overflow_hq":
                points, assumption = 4.0, "overflow_to_hq_unpriced"
                note = "按 4 点单体伤害；溢出到总部的部分未定价"
            elif name == "frontline_damage_then_draw":
                points, assumption = 2.0, "conditional_draw_unpriced"
                note = "按 2 点前排伤害；击杀后抽牌未定价"
            elif name == "order_damage_overflow_resistance":
                points, assumption = 5.0, "overflow_resistance_unpriced"
                note = "按 5 点单体伤害；溢出加入抵抗未定价"
            elif name == "frontline_damage_then_add_named":
                points, assumption = 3.0, "added_named_card_unpriced"
                note = "按 3 点前排伤害；加入手牌未定价"
            elif name == "order_damage_overflow_random":
                points, assumption = 5.0, "overflow_random_unpriced"
                note = "按 5 点单体伤害；随机溢出分配未定价"
            else:
                points, assumption = 3.0, "self_copy_to_enemy_hand_unpriced"
                note = "按 3 点伤害；塞入敌方手牌/数值 +1 未定价"
            total += points
            detail.append({"template": name, "class": "damage_single",
                           "points": points, "confidence": "low",
                           "assumption": assumption, "note": note})
            continue
        if name == "timed_no_orders":
            total += 2.0
            detail.append({"template": name, "class": "disruption",
                           "points": 2.0, "confidence": "low",
                           "assumption": "order_lock_one_turn",
                           "note": "敌方下回合无法使用指令；按 2 点先验"})
            continue
        if name == "timed_enemy_cp_loss_next_turn":
            total += 3.0
            detail.append({"template": name, "class": "resource",
                           "points": 3.0, "confidence": "low",
                           "assumption": "enemy_cp_loss_two_next_turn",
                           "note": "敌方下回合失去 2 个指挥点；按 2×1.5 先验"})
            continue
        if name == "devdeck_pams":
            total += 1.5
            detail.append({"template": name, "class": "summon", "points": 1.5,
                           "confidence": "low", "assumption": "pams_delivery_conflict_prior",
                           "note": "开发后入卡组与模拟器保留手牌产物的交付歧义未核；仅给 1.5 点占位"})
            continue
        legacy_specific = {
            "devdeck_hq_low_add_named_pair": 5.0,
            "devdeck_japan_deathrattle_hq_damage": 8.0,
            "devdeck_enemy_order_copies_into_friendly_deck": 4.0,
            "devdeck_bomber_mafia": 4.0,
            "death_grant_75th_rifle_regiment": 3.0,
            "devdeck_baker_develop_then_commando_order": 3.0,
            "devdeck_blitz": 2.5,
            "devdeck_named_then_british_naval": 3.0,
            "devdeck_enemy_then_own_deck": 4.0,
            "devdeck_odd_cost_german_discount": 3.0,
            "devdeck_remove_top_air_damage_split": 3.5,
            "death_grant_jungle_warfare": 3.5,
            "devdeck_main_faction_air_with_cost_mods": 3.0,
            "death_grant_second_front": 4.0,
            "death_grant_victory_garden": 3.0,
            "death_grant_way_of_subjects": 3.0,
            "death_grant_t3476d": 3.0,
            "devdeck_german_join_hand_cost_floor": 2.5,
            "death_grant_royal_marine": 2.0,
            "devdeck_air_land_sea": 2.0,
            "death_grant_g4m1_betty": 2.0,
            "death_grant_kokuras_sword": 4.0,
            "death_grant_persian_corridor": 3.0,
            "devdeck_sea_embargo": 2.5,
        }
        if name in legacy_specific:
            points = legacy_specific[name]
            total += points
            detail.append({"template": name, "class": "summon", "points": points,
                           "confidence": "low", "assumption": "legacy_specific_prior",
                           "note": "旧版命名卡逐张先验；仍需人工复核"})
            continue
        if name.startswith(("death_grant_", "devdeck_")):
            has_text_value = any(str(item.get("name") or "") == "text_heuristic"
                                 for item in template_details or [])
            points = 0.0 if has_text_value else 1.5
            total += points
            detail.append({"template": name, "class": "summon", "points": points,
                           "confidence": "low", "assumption": "legacy_named_card_prior",
                           "note": "旧版亡计/开发卡：有卡文启发式时只标假设不重复加点；否则按 1.5 点先验"})
            continue
        if name == "add_two_named_one_frontline":
            total += 3.0
            detail.append({"template": name, "class": "summon", "points": 3.0,
                           "confidence": "low", "assumption": "two_named_units_prior",
                           "note": "2 张轻步兵加入战场；按 2 张召唤先验 3 点"})
            continue
        if name == "corps_command_edge_hand_grant":
            total += 3.0
            detail.append({"template": name, "class": "summon", "points": 3.0,
                           "confidence": "low", "assumption": "edge_hand_grant_destroy_prior",
                           "note": "两张边缘手牌获得随机消灭；按 3 点先验"})
            continue
        if name == "bilateral_order_hq_damage":
            total += 1.5
            detail.append({"template": name, "class": "static", "points": 1.5,
                           "confidence": "low", "assumption": "bilateral_order_hq_damage_prior",
                           "note": "双方使用指令时对各自总部造成 1 点伤害；按 1.5 点先验"})
            continue
        if name == "alpine_buff_then_draw_alpine":
            total += 2.0
            detail.append({"template": name, "class": "draw", "points": 2.0,
                           "confidence": "low", "assumption": "alpine_draw_conditional",
                           "note": "已由 text_heuristic 计 +1+1；这里只补抽 1 张山地，按 2 点先验"})
            continue
        if name == "chinese_draw_by_unit_count":
            total += 2.0
            detail.append({"template": name, "class": "draw", "points": 2.0,
                           "confidence": "low", "assumption": "symmetric_conditional_draw",
                           "note": "双方按手牌单位数条件抽 2；条件与对称性未校准，按 2 点先验"})
            continue
        if name == "betasom_compile":
            total += 1.5
            detail.append({"template": name, "class": "summon", "points": 1.5,
                           "confidence": "low", "assumption": "devdeck_one_card_prior",
                           "note": "开发/加牌按 1.5 点先验；具体卡池与费用修正未定价"})
            continue
        if name == "defense_set":
            detail.append({"template": name, "class": "state_dependent", "points": 0.0,
                           "confidence": "low",
                           "assumption": "defense_set_state_dependent_zero_prior",
                           "note": "设为固定防御值；价值依原防御而变，暂按 0 点并显式标假设，不冒充增益"})
            continue
        if name == "fight_enemy_unit":
            fight_value = max(1.0, float(attack or 1))
            points = round(fight_value * 0.8, 2)
            total += points
            detail.append({"template": name, "class": "fight", "value": fight_value,
                           "points": points, "confidence": "low",
                           "assumption": "fight_uses_attack_no_combat_loss",
                           "note": "按己方攻击力×0.8 的先验；未建模己方战损/目标防御"})
            continue
        cls = classify_template(name)
        spec = EFFECT_CLASSES[cls]
        explicit = isinstance(item.get("value"), (int, float)) and not isinstance(item.get("value"), bool)
        inferred = None if explicit else infer_value(name, text)
        value = float(item["value"]) if explicit else (inferred if inferred is not None else 1.0)
        points = 0.0
        if cls == "keyword_grant":
            target = str(item.get("value") or "")
            kspec = KEYWORDS.get(target)
            if kspec:
                points = kspec["base"] + kspec["atk"] * (attack or 0) + kspec["def"] * (defense or 0)
            else:
                points = spec["value"] * spec["mult"]
        elif cls != "unknown":
            points = value * spec["value"] * spec["mult"]
            if any(token in name for token in ("conditional", "scaled", "random", "filtered", "chance")):
                points *= 0.7
        if cls == "unknown":
            detail.append({"template": name, "class": "unmodeled", "points": 0.0,
                           "confidence": "low", "unpriced": True,
                           "assumption": "effect_not_modeled",
                           "note": "未建模效果；不当作 0 分，完整理论分数弃权"})
            continue
        cost_scope = None
        if name in COST_DELTA_TEMPLATES:
            direction = cost_benefit(value, str(text or ""))
            if direction is not None:
                benefit, cost_scope = direction
                points = benefit * spec["value"] * spec["mult"]
        if name.startswith(NEGATIVE_PREFIXES):
            points = -abs(points)
        if cls == "resource" and "cost" in name and value < 0 and cost_scope is None:
            points = abs(points)
        if name.startswith("damage_bonus_vs") and value < 0:
            points = abs(value) * 2.0
        total += points
        detail.append({"template": name, "class": cls, "value": value,
                       "points": round(points, 2), "confidence": spec["conf"],
                       "note": ("敌方涨费是收益；友方或自身涨费是代价，幅度未校准"
                                if cost_scope and value > 0 else spec["note"]),
                       "default": (not explicit and inferred is None),
                       **({"assumption": "cost_scope_frequency_unpriced"} if cost_scope else {})})
    if "随机触发一项" in str(text or "") and len([row for row in detail if row.get("points", 0) > 0]) > 1:
        options = [row for row in detail if row.get("points", 0) > 0]
        for row in options:
            row["points"] = round(row["points"] / len(options), 2)
            row["confidence"] = "low"
            row["assumption"] = "random_choice_equal_probability"
            row["note"] += "；随机选项按等概率一项估值，触发次数未校准"
        total = sum(row["points"] for row in detail)
    friendly_damage = re.search(r"对\s*1\s*个友方单位造成\s*(\d+)\s*点伤害", str(text or ""))
    if friendly_damage and not any(str(row.get("template") or "").startswith("self_damage") for row in detail):
        loss = float(friendly_damage.group(1))
        total -= loss
        detail.append({"template": "self_damage_text", "class": "drawback",
                       "points": -loss, "confidence": "low",
                       "assumption": "friendly_damage_linear",
                       "note": "卡文中直接伤害友方单位；按每点 -1 的先验扣除"})
    return round(total, 2), detail, unknown


def stat_points(card):
    if card["type"] not in UNIT_TYPES:
        return 0.0
    attack = card.get("attack") or 0
    defense = card.get("defense") or 0
    operation = card.get("operation_cost") or 0
    return round(attack + defense - 0.4 * operation, 2)


def confidence_for(unknown, no_l1, sample, keyword_detail, effect_detail):
    if no_l1 or sample < 20:
        return "low"
    if unknown:
        return "low"
    if any(item.get("confidence") == "low" for item in keyword_detail + effect_detail):
        return "low"
    if any(item.get("confidence") == "medium" for item in keyword_detail + effect_detail):
        return "medium"
    return "high"


def band_for(residual, ratio, sample):
    if sample < 20:
        return "数据不足"
    if residual >= 2 and ratio >= 1.15:
        return "明显高于同组"
    if residual >= 1:
        return "略高"
    if residual <= -2 and ratio <= 0.85:
        return "明显低于同组"
    if residual <= -1:
        return "略低"
    return "同组正常"


def text_points(card, priced_details=()):
    """模板没给数值时，从卡文抽可量化的占模；只做低置信补足。"""
    text = str(card.get("effect") or "")
    attack = card.get("attack") or 0
    defense = card.get("defense") or 0
    points = 0.0
    notes = []
    has_priced_buff = any(item.get("class") in ("buff", "buff_aoe")
                          and (item.get("points") or 0) > 0 and not item.get("default")
                          for item in priced_details)
    for match in re.finditer(r"获得\s*(\d+)\s*个指挥点槽", text):
        points += 3.0 * float(match.group(1))
        notes.append("获得指挥点槽 " + match.group(1))
    for match in re.finditer(r"\+(\d+)\s*[+＋]\s*(\d+)", text):
        if has_priced_buff:
            continue
        points += float(match.group(1)) + float(match.group(2))
        notes.append("+" + match.group(1) + "+" + match.group(2))
    for match in re.finditer(r"具有\s*\+(\d+)\s*攻击力", text):
        if has_priced_buff:
            continue
        points += float(match.group(1))
        notes.append("+" + match.group(1) + " 攻击")
    if "攻击力和防御力翻倍" in text or "攻击力与防御力翻倍" in text:
        points += max(2.0, (attack + defense) * 1.0)
        notes.append("攻防翻倍")
    if "等同于本单位攻击力" in text:
        points += max(1.0, float(attack))
        notes.append("按攻击力造成伤害")
    if "同等攻击力" in text:
        points += max(1.0, float(attack) * 2)
        notes.append("群体同等攻击力")
    if "伤害 -1" in text or "伤害-1" in text:
        points += 2.0
        notes.append("受到伤害 -1")
    if "失去" in text and "指挥点槽" in text:
        points -= 1.5
        notes.append("失去指挥点槽")
    return round(max(-4.0, min(8.0, points)), 2), notes


def load_usage():
    try:
        data = json.loads(USAGE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data.get("items") or {}


def build_sources(cards, usage):
    """Resolve named generation paths; ambiguous counted develops have no edge."""
    return derivative_model.source_edges(cards, usage)


def effective_cost(card_id, by_id, usage, edges, stack=()):
    card = by_id[card_id]
    printed = float(card.get("cost") or 0)
    if usage.get(card_id, {}).get("collectible", True) or not usage:
        return printed, []
    parents = [p for p in (edges.get(card_id) or []) if p not in stack]
    if not parents:
        return printed, []
    best = None
    best_chain = []
    for parent in parents:
        parent_cost, parent_chain = effective_cost(parent, by_id, usage, edges, stack + (card_id,))
        candidate = parent_cost + printed + CHOICE_PREMIUM
        if best is None or candidate < best:
            best = candidate
            best_chain = parent_chain + [parent]
    return round(best, 2), best_chain


def load_cards(db_path):
    con = sqlite3.connect("file:%s?mode=ro" % Path(db_path).as_posix(), uri=True)
    rows = con.execute(
        "select card_id,name_zh,type,nation,deployment_cost,attack,defense,"
        "operation_cost,rarity,keywords,effect,is_reserved from cards order by card_id"
    ).fetchall()
    con.close()
    out = []
    for row in rows:
        cid, name, ctype, nation, cost, attack, defense, operation, rarity, kw, effect, reserved = row
        try:
            keywords = json.loads(kw or "[]")
        except ValueError:
            keywords = []
        out.append({
            "id": cid, "name": name, "type": ctype, "nation": nation,
            "cost": cost, "attack": attack, "defense": defense,
            "operation_cost": operation, "rarity": rarity,
            "keywords": keywords, "effect": effect or "",
            "reserved": bool(reserved),
        })
    return out


def load_templates():
    data = json.loads(DOSSIER.read_text(encoding="utf-8"))
    cards = data.get("cards") or data
    out = {}
    for cid, row in cards.items():
        revisions = [r for r in (row.get("revisions") or []) if r.get("kind") == "compile"]
        if not revisions:
            continue
        facts = revisions[-1].get("facts") or {}
        out[cid] = {
            "templates": facts.get("template_details") or [],
            "roles": facts.get("roles") or [],
            "coverage": facts.get("coverage") or "",
        }
    return out


def build(db_path=None):
    db_path = db_path or sorted(ROOT.glob(DB_GLOB))[0]
    cards = load_cards(db_path)
    templates = load_templates()
    usage = load_usage()
    for card in cards:
        meta = usage.get(card["id"], {})
        card["collectible"] = bool(meta.get("collectible", True))
        card["reserved"] = bool(meta.get("reserved", False))
    edges = build_sources(cards, usage)
    by_id = {card["id"]: card for card in cards}
    indexed = derivative_model.name_index(cards)
    primary = [card for card in cards if card.get("collectible")]
    excluded = len(cards) - len(primary)
    out = []
    for card in cards:
        kwtext = " ".join(card.get("keywords") or [])
        card["form"] = ("veteran" if "VeteranOf:" in kwtext
                        else "token" if "OnlySpawnable" in kwtext
                        else "base" if card.get("collectible") else "derivative")
        card["effective_cost"], card["source_chain"] = effective_cost(
            card["id"], by_id, usage, edges)
        card["printed_cost"] = card.get("cost") or 0
        if not card["collectible"] and not card["source_chain"]:
            card["access_unpriced"] = True
        cid = card["id"]
        stat = stat_points(card)
        kp, kdetail = keyword_points(card["keywords"], card.get("attack"), card.get("defense"))
        facts = templates.get(cid)
        no_l1 = facts is None
        if facts:
            ep, edetail, unknown = effect_points(facts["templates"], card["keywords"],
                                                 card.get("attack"), card.get("defense"),
                                                 card.get("effect"))
            if unknown or any(item.get("default") for item in edetail) or any(
                    item.get("name") == "choice" for item in facts["templates"]):
                bonus, notes = text_points(card, edetail)
                if bonus:
                    ep = round(ep + bonus, 2)
                    edetail.append({"template": "text_heuristic", "class": "text",
                                    "points": bonus, "confidence": "low",
                                    "note": "；".join(notes)})
            roles = facts.get("roles") or []
            metas = meta_lib.meta_effects(facts.get("templates") or [], card)
        else:
            ep, edetail, unknown, roles = 0.0, [], [], []
            metas = []
        # 抉择占模：它是模式选择的价值，不是额外卡费。
        text = card.get("effect") or ""
        choice_value = 0.0
        choice_spread = 0.0
        raw_templates = [str(item.get("name") or "") for item in (facts or {}).get("templates", [])]
        quoted = re.findall(r"[“\"「]([^”\"」]+)[”\"」]", text)
        if "choice" in raw_templates or ("抉择" in text and len(quoted) >= 2):
            # 两个选项 = 1.0K 灵活性；三个及以上 = 1.5K；具体数值待模拟校准
            choice_value = 1.5 if len(quoted) >= 3 else 1.0
            ep = round(ep + choice_value, 2)
            edetail.append({"template": "choice_premium", "class": "flex",
                            "points": choice_value, "confidence": "low",
                            "note": "抉择灵活性占模；不是额外卡费"})

        # 卡文里明确写了关键词、但模板没给出的，补一个低置信关键词点
        known = {str(k).split(":", 1)[0] for k in (card.get("keywords") or [])}
        for zh, name in (("闪击", "blitz"), ("守护", "guard"), ("奋战", "fury"),
                         ("伏击", "ambush"), ("烟幕", "smokescreen"), ("隐蔽", "covert")):
            if name in KEYWORDS and name not in known and zh in text:
                spec = KEYWORDS[name]
                bonus = spec["base"] + spec["atk"] * (card.get("attack") or 0) \
                    + spec["def"] * (card.get("defense") or 0)
                kp = round(kp + bonus, 2)
                kdetail.append({"keyword": name, "points": round(bonus, 2),
                                "range": [spec["lo"], spec["hi"]], "confidence": "low",
                                "note": "卡文推断（未进模板）"})
        # 研发链角色：可独立出的研发卡 / 只能从上一阶段得到的研发阶段 / 产物
        chain_names = [str(by_id[p]["name"]) for p in (card.get("source_chain") or []) if p in by_id]
        is_research = ("研发" in str(card.get("name") or "") or "研发" in text
                       or any("研发" in name for name in chain_names))
        if is_research and ("抉择" in text or "choice" in raw_templates):
            chain_role = "research_base" if card.get("form") == "base" else "research_stage"
        elif card.get("form") == "derivative" and card.get("source_chain"):
            chain_role = "product"
        else:
            chain_role = "normal"
        access_tax = round((card.get("effective_cost") or 0) - (card.get("printed_cost") or 0), 2)
        total = round(stat + kp + ep, 2)
        deck = deck_axes.deck_value(total, card.get("rarity"), metas, choice_value,
                                    card.get("effective_cost") or card.get("cost") or 0)
        weather = weather_eval.classify_card(card)
        derivatives = derivative_model.describe(
            {**card, "templates": raw_templates}, indexed, weather)
        out.append({
            **card,
            "stat_points": stat, "keyword_points": kp, "effect_points": ep,
            "total_points": total,
            "keywords_detail": kdetail, "effects_detail": edetail,
            "choice_value": choice_value, "choice_spread": choice_spread,
            "meta_effects": metas, "meta_points": meta_lib.meta_points(metas),
            "deck": deck,
            **({"derivatives": derivatives} if derivatives else {}),
            "chain_role": chain_role, "access_tax": access_tax,
            "unknown_templates": unknown, "no_l1": no_l1,
            "roles": roles,
            "templates": [item.get("name") for item in (facts or {}).get("templates", [])],
        })

    groups = defaultdict(list)
    for card in out:
        if card.get("form") == "base":
            groups[(card["type"], card["effective_cost"])].append(card["total_points"])
    for card in out:
        values = groups.get((card["type"], card["effective_cost"]), [])
        budget = statistics.median(values) if values else 0.0
        sample = len(values)
        residual = round(card["total_points"] - budget, 2)
        ratio = round(card["total_points"] / budget, 3) if budget else None
        band = band_for(residual, ratio or 0, sample)
        if card.get("chain_role") == "research_stage":
            band = "阶段卡"
        conf = confidence_for(bool(card["unknown_templates"]), card["no_l1"], sample,
                              card["keywords_detail"], card["effects_detail"])
        card.update({
            "budget": round(budget, 2), "residual": residual, "ratio": ratio,
            "band": band, "confidence": conf, "sample_size": sample,
        })
    return out, excluded


def summary(cards):
    bands = Counter(card["band"] for card in cards)
    confs = Counter(card["confidence"] for card in cards)
    unknown = [card for card in cards if card["unknown_templates"]]
    no_l1 = [card for card in cards if card["no_l1"]]
    return {
        "total": len(cards),
        "base": sum(1 for card in cards if card.get("form") == "base"),
        "derivative": sum(1 for card in cards if card.get("form") == "derivative"),
        "research_base": sum(1 for card in cards if card.get("chain_role") == "research_base"),
        "research_stage": sum(1 for card in cards if card.get("chain_role") == "research_stage"),
        "product": sum(1 for card in cards if card.get("chain_role") == "product"),
        "veteran": sum(1 for card in cards if card.get("form") == "veteran"),
        "token": sum(1 for card in cards if card.get("form") == "token"),
        "by_type": dict(Counter(card["type"] for card in cards)),
        "bands": dict(bands),
        "confidence": dict(confs),
        "unknown_cards": len(unknown),
        "no_l1": len(no_l1),
        "over": [card["id"] for card in sorted(
            [c for c in cards if c.get("form") == "base" and c["sample_size"] >= 20],
            key=lambda c: c["residual"], reverse=True)[:30]],
        "under": [card["id"] for card in sorted(
            [c for c in cards if c.get("form") == "base" and c["sample_size"] >= 20],
            key=lambda c: c["residual"])[:30]],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 单卡占模 v0")
    parser.add_argument("--db")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--card")
    args = parser.parse_args(argv)
    cards, excluded = build(args.db)
    if args.card:
        found = next((card for card in cards if card["id"] == args.card), None)
        print(json.dumps(found, ensure_ascii=False, indent=1))
        return 0
    data = {"schema": "kdiy.occupancy/1", "model": "v0-prior",
            "excluded_forms": excluded, "summary": summary(cards), "cards": cards}
    if args.write:
        out = ROOT / "platform/local/card-occupancy-v0.json"
        out.write_bytes((json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        print("WROTE", out)
    print(json.dumps(data["summary"], ensure_ascii=False, indent=1))
    evaluable = [card for card in cards
                 if card.get("form") == "base" and card["sample_size"] >= 20]
    over = sorted(evaluable, key=lambda c: c["residual"], reverse=True)[:args.top]
    under = sorted(evaluable, key=lambda c: c["residual"])[:args.top]
    print("\nTOP OVER")
    for card in over:
        print("%-28s %-10s %2s费 %-8s 总%5.1f 预算%5.1f 残差%+5.1f %s" % (
            card["id"][:28], card["name"][:10], card["cost"], card["band"],
            card["total_points"], card["budget"], card["residual"], card["confidence"]))
    print("\nTOP UNDER")
    for card in under:
        print("%-28s %-10s %2s费 %-8s 总%5.1f 预算%5.1f 残差%+5.1f %s" % (
            card["id"][:28], card["name"][:10], card["cost"], card["band"],
            card["total_points"], card["budget"], card["residual"], card["confidence"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
