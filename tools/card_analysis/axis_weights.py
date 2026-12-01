# -*- coding: utf-8 -*-
"""G3 owner pairwise weights v2 (ordinal + magnitude, explainable).

No automatic fitting, no tier-as-winrate, no occupancy writeback.
Magnitudes: slight 1.1x, clear 1.3x, strong 1.6x.
"""
from __future__ import annotations

PAIRWISE = {
    1: {"left": "draw", "right": "ramp", "choice": "draw",
        "note": "补牌略高于跳费，但差距不大"},
    2: {"left": "removal", "right": "draw", "choice": "removal",
        "note": "解场更能稳住场面"},
    3: {"left": "high_cost_terminal", "right": "low_cost_interaction",
        "choice": "context", "note": "按卡组/国家速度与环境决定"},
    4: {"left": "weather", "right": "draw", "choice": "draw",
        "note": "直接补牌优先于天气变体收益"},
    5: {"left": "wide_generation", "right": "single_removal",
        "choice": "single_removal", "note": "单卡去除优先于宽场/生成"},
    6: {"left": "recurring", "right": "hard_removal", "choice": "context",
        "note": "快环境硬解，慢环境回场循环"},
    7: {"left": "cheap_removal", "right": "high_cost_clear",
        "choice": "high_cost_clear", "note": "德日移除前期弱，先砍高费清场保住低费抗快"},
    8: {"left": "combo", "right": "standalone", "choice": "context",
        "note": "看组合整体收益/代价，不设固定权重"},
    9: {"left": "nation_prior", "right": "deck_fit", "choice": "nation_prior",
        "note": "主国倾向略优先，但差距不大"},
    10: {"left": "threat_coverage", "right": "resource", "choice": "context",
         "note": "具体比较，可给近似优先"},
}

GLOBAL_WEIGHTS = {
    "draw": 1.00, "ramp": 0.91,
    "removal": 1.30, "weather": 0.80,
    "wide_generation": 1.00, "single_removal": 1.30,
    "nation_prior": 1.10, "deck_fit": 1.00,
}

SPEED_MATRIX = {
    ("slow", "fast"): {"low_cost_interaction": 1.35, "high_cost_terminal": 0.70,
                       "note": "慢打快：低费互动抗快优先"},
    ("slow", "slow"): {"low_cost_interaction": 1.00, "high_cost_terminal": 1.15,
                       "note": "慢打慢：高低都重要，更好终端略优先"},
    ("fast", "fast"): {"low_cost_interaction": 1.00, "high_cost_terminal": 1.10,
                       "note": "快打快：高低都重要，更快/更持久略优先"},
    ("fast", "slow"): {"low_cost_interaction": 1.30, "high_cost_terminal": 0.80,
                       "note": "快打慢：低费互动抢节奏"},
}

ENVIRONMENT_WEIGHTS = {
    "fast": {"hard_removal": 1.30, "recurring": 1.00,
             "note": "快环境需要硬解立即处理威胁"},
    "slow": {"hard_removal": 1.00, "recurring": 1.30,
             "note": "慢环境回场循环/无限资源更值钱"},
}


def priority_for(removal_copies, draw_copies):
    """Owner Q6: abundant removal with thin draw means draw is the gap."""
    if removal_copies >= 18 and draw_copies <= 6:
        return "draw"
    if draw_copies >= 10 and removal_copies < 10:
        return "removal"
    return "balanced"


def weighted_axis_score(primary_counts, checks, deck_speed="slow",
                        environment_speed="slow", nation=""):
    """G3 weights applied to the three structural axes; screening only."""
    weights = weights_for(deck_speed, environment_speed, nation)["weights"]
    targets = {str(row.get("axis")): row.get("target") or [0, 0]
               for row in (checks or [])}
    components = []
    total = 0.0
    weight_sum = 0.0
    for role in ("removal", "draw", "ramp"):
        low, high = targets.get(role, [0, 0])
        mid = max(1.0, (float(low) + float(high)) / 2.0)
        count = int(primary_counts.get(role, 0) or 0)
        weight = float(weights.get(role, 1.0))
        covered = min(1.5, count / mid)
        total += weight * covered
        weight_sum += weight
        components.append({
            "axis": role, "count": count, "target": [low, high],
            "target_mid": round(mid, 2), "weight": weight,
            "coverage": round(covered, 3),
            "gap": max(0, int(low) - count),
        })
    score = (total / weight_sum * 100.0) if weight_sum else 0.0
    return {
        "score": round(score, 1),
        "deck_speed": deck_speed,
        "environment_speed": environment_speed,
        "weights": weights,
        "components": components,
        "note": "G3 显式幅度权重；筛选分，不是胜率",
    }


def weights_for(deck_speed, environment_speed, nation=""):
    key = (deck_speed, environment_speed)
    if key not in SPEED_MATRIX:
        raise ValueError("unknown speed matchup: %s" % (key,))
    speed = dict(SPEED_MATRIX[key])
    env = dict(ENVIRONMENT_WEIGHTS[environment_speed])
    return {
        "deck_speed": deck_speed,
        "environment_speed": environment_speed,
        "nation": nation,
        "weights": {**GLOBAL_WEIGHTS, **speed, **env},
        "rationale": [PAIRWISE[1]["note"], PAIRWISE[2]["note"],
                      speed["note"], env["note"]],
    }


def cut_priority(deck_speed, environment_speed, nation=""):
    """Which high-level bucket should be cut first.

    For a slow Germany deck facing a fast environment, cheap anti-aggro is the
    bridge to the late game; cut the expensive clear/terminal first. This is the
    owner's #7 answer, not a universal "always cut cheap removal" rule.
    """
    if deck_speed == "slow" and environment_speed == "fast" and nation == "Germany":
        return {"cut_first": "high_cost_clear",
                "keep": "low_cost_interaction",
                "reason": "德国前期疲软；德日移除需要低费抗快过渡，先砍高费清场。"}
    if environment_speed == "slow" and deck_speed == "slow":
        return {"cut_first": "redundant_low_cost_removal",
                "keep": "high_cost_terminal_or_clear",
                "reason": "慢环境更看重高费终端/清场，冗余低费去除可先砍。"}
    return {"cut_first": "contextual",
            "keep": "contextual",
            "reason": "按具体卡组冗余与速度取舍，不能一刀切。"}
