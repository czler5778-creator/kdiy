#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""天气评估 v1：保留预报的选择结构；无局面效用输入时不产生强度分。

R53 的入口牌不可打出，27 张 wx_* 变体在构筑之外。方向确定后，
每个费用档各随机展示一张，玩家在三张中选一张，下个友方回合抽牌后入手。
本层只计算 *给定局面效用* 的精确选择期望，不猜测 27 张牌的通用价值。
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from collections import Counter
from pathlib import Path

from tools.sim import weather_cards

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "platform/local/weather-evaluation-v1.json"

DIRECTION_LABELS = {"blue_sky": "蓝天", "mist": "薄雾", "gale": "狂风"}
PAYOFF_TERMS = {"晴天牌": "sunny", "降雨牌": "rain", "风暴牌": "storm"}
FORECAST_SHAPE = {
    "tiers": [2, 4, 6],
    "variants_per_tier": 3,
    "shown_per_forecast": 3,
    "chosen_per_forecast": 1,
    "delivery": "next_friendly_turn_after_draw",
    "max_weather_plays_per_side_turn": 1,
    "deck_slots_for_generated_weather": 0,
}


def _forecast_trigger(text, card_type):
    if "预报" not in text:
        return None
    if "抉择：预报" in text:
        return "optional_choice"
    if "部署：预报" in text:
        return "on_deploy"
    if "攻击敌方总部后，预报" in text:
        return "on_attack_hq"
    if "移至前线时" in text and "预报" in text:
        return "on_move_frontline"
    if "友方预报时" in text and text.count("预报") == 1:
        return None
    if card_type == "order":
        return "on_play"
    return "conditional"


def classify_card(card):
    """给官方卡加天气角色；不改普通占模点数。无天气关联返回 None。"""
    card_id = str(card.get("id") or "")
    text = str(card.get("effect") or "")
    if card_id in weather_cards.ENTRY_CARDS:
        return {
            "schema": "kdiy.weather/1", "roles": ["direction_entry"],
            "direction": card_id, "playable": False, "deck_eligible": False,
            "value": None, "calibration": "未校准",
            "reason": "0 费入口仅选择预报方向，不是可打出的天气牌",
        }

    roles = []
    trigger = _forecast_trigger(text, card.get("type"))
    if trigger:
        roles.append("forecast_source")
    if "友方预报时" in text:
        roles.append("forecast_observer")
    if "天气牌具有" in text and "花费" in text:
        roles.append("weather_cost_modifier")
    payoff = [direction for term, direction in PAYOFF_TERMS.items() if term in text]
    if payoff:
        roles.append("weather_payoff")
    if not roles:
        return None
    return {
        "schema": "kdiy.weather/1", "roles": roles,
        "forecast_trigger": trigger,
        "payoff_directions": payoff,
        "payoff_this_turn": bool(payoff and "本回合" in text),
        "value": None, "calibration": "未校准",
        "reason": "需局面、触发频率、天气变体效用与下一回合手牌/使用机会；不能折成固定单卡点数",
        "forecast_shape": FORECAST_SHAPE if trigger else None,
    }


def catalogue():
    rows = weather_cards.all_weather_cards()
    assert len(rows) == 27 and len({row["id"] for row in rows}) == 27
    for direction in weather_cards.DIRECTIONS:
        for tier in weather_cards.TIERS:
            assert len(weather_cards.variants_for(direction, tier)) == 3
    return {
        "schema": "kdiy.weather.catalogue/1",
        "entry_ids": list(weather_cards.ENTRY_CARDS),
        "forecast_shape": FORECAST_SHAPE,
        "variants": [{"id": row["id"], "direction": row["direction"],
                      "tier": row["tier"], "variant": row["variant"],
                      "name": row["name"], "effect": row["effect"]} for row in rows],
        "calibration": "未校准",
        "value": None,
    }


def _finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} 必须是有限数字")
    return float(value)


def evaluate_direction(direction, utilities, *, cp_shadow_price,
                       hand_space_probability, use_probability, delay_factor,
                       weather_cost_discount=0):
    """枚举 3^3 个等概率展示；utility 是调用方给定的局面边际效用。

    净效用 = utility - CP 影子价格×实际费用。玩家可选择不使用（0）。
    选择价值已经包含在 E[max] 内，不再额外加固定 3 选 1 奖励。
    手牌满、下一回合时机和一回合一天气的影响由显式情景概率承担。
    """
    if direction not in weather_cards.DIRECTIONS:
        raise ValueError("未知天气方向")
    if not isinstance(utilities, dict):
        raise ValueError("utilities 必须按变体 id 提供")
    cp_price = _finite(cp_shadow_price, "cp_shadow_price")
    discount = _finite(weather_cost_discount, "weather_cost_discount")
    if cp_price < 0 or discount < 0:
        raise ValueError("影子价格和费用折扣不得为负")
    probabilities = {}
    for label, raw in (("hand_space_probability", hand_space_probability),
                       ("use_probability", use_probability),
                       ("delay_factor", delay_factor)):
        value = _finite(raw, label)
        if not 0 <= value <= 1:
            raise ValueError(f"{label} 必须在 0 到 1 之间")
        probabilities[label] = value

    tier_rows = [weather_cards.variants_for(direction, tier) for tier in weather_cards.TIERS]
    missing = [row["id"] for rows in tier_rows for row in rows if row["id"] not in utilities]
    if missing:
        raise ValueError("缺少该方向 9 张变体的局面效用: " + ", ".join(missing))
    values = {}
    for rows in tier_rows:
        for row in rows:
            utility = _finite(utilities[row["id"]], row["id"])
            actual_cost = max(0.0, row["tier"] - discount)
            values[row["id"]] = utility - cp_price * actual_cost

    best_total = random_total = 0.0
    tier_choices = Counter()
    outcomes = 0
    for shown in itertools.product(*tier_rows):
        nets = [values[row["id"]] for row in shown]
        best_index = max(range(3), key=lambda i: nets[i])
        best_total += max(0.0, nets[best_index])
        random_total += sum(max(0.0, net) for net in nets) / 3
        tier_choices[str(shown[best_index]["tier"])] += 1
        outcomes += 1
    assert outcomes == 27
    best = best_total / outcomes
    baseline = random_total / outcomes
    multiplier = math.prod(probabilities.values())
    return {
        "schema": "kdiy.weather.scenario/1", "direction": direction,
        "calibration": "情景输入；未校准", "outcomes": outcomes,
        "expected_best_net_before_delivery": round(best, 6),
        "random_choice_net_before_delivery": round(baseline, 6),
        "choice_premium_included": round(best - baseline, 6),
        "expected_after_constraints": round(best * multiplier, 6),
        "chosen_tier_counts": dict(tier_choices),
        "assumptions": {"cp_shadow_price": cp_price,
                        "weather_cost_discount": discount, **probabilities},
        "note": "仅对给定局面效用精确枚举；未估计真实胜率、触发频率或通用卡牌强度",
    }


def build_report(cards):
    linked = {card["id"]: weather for card in cards
              if (weather := classify_card(card)) is not None}
    result = catalogue()
    result["generated_from"] = ["tools/sim/weather_cards.py",
                                "platform/local/card-occupancy-v0.json"]
    result["source_sha256"] = hashlib.sha256(
        (ROOT / "tools/sim/weather_cards.py").read_bytes()).hexdigest()
    result["occupancy_sha256"] = hashlib.sha256(
        (ROOT / "platform/local/card-occupancy-v0.json").read_bytes()).hexdigest()
    result["linked_cards"] = linked
    result["summary"] = {"variants": len(result["variants"]),
                         "linked_cards": len(linked),
                         "roles": dict(Counter(role for value in linked.values()
                                               for role in value["roles"]))}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 天气机制结构与情景评估")
    parser.add_argument("--write", action="store_true", help="生成结构报告，不造默认分数")
    parser.add_argument("--scenario", help="局面效用 JSON，须提供 direction、utilities 与全部显式参数")
    args = parser.parse_args(argv)
    cards = json.loads((ROOT / "platform/local/card-occupancy-v0.json").read_text(encoding="utf-8"))["cards"]
    report = build_report(cards)
    if args.scenario:
        scenario = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
        report["scenario"] = evaluate_direction(**scenario)
    if args.write:
        OUTPUT.write_bytes((json.dumps(report, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        print("WROTE", OUTPUT)
    print(json.dumps(report["summary"], ensure_ascii=False))
    if args.scenario:
        print(json.dumps(report["scenario"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
