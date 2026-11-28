# -*- coding: utf-8 -*-
"""卡组起手/曲线概率（P1a）。

只做无放回抽牌的静态概率，不模拟对手、不模拟换牌、不推导胜率。
"""
from __future__ import annotations

from math import comb


def at_least_one(population, successes, draws):
    """从 population 张中抽 draws 张，至少 1 张属于 successes 的概率。"""
    population = int(population or 0)
    successes = max(0, min(int(successes or 0), population))
    draws = max(0, min(int(draws or 0), population))
    if population <= 0 or draws <= 0 or successes <= 0:
        return 0.0
    if successes >= population:
        return 1.0
    if draws > population - successes:
        return 1.0
    return 1.0 - comb(population - successes, draws) / comb(population, draws)


def at_least(population, successes, draws, minimum):
    """至少 minimum 张命中的概率。"""
    population = int(population or 0)
    successes = max(0, min(int(successes or 0), population))
    draws = max(0, min(int(draws or 0), population))
    minimum = max(0, int(minimum or 0))
    if minimum <= 0:
        return 1.0
    if population <= 0 or successes < minimum or draws < minimum:
        return 0.0
    total = comb(population, draws)
    good = 0
    for hits in range(minimum, min(successes, draws) + 1):
        good += comb(successes, hits) * comb(population - successes, draws - hits)
    return good / total


def _percent(value):
    return round(float(value) * 100, 1)


def opening_report(cards, hand=4, max_turn=6):
    """返回起手/曲线概率。

    hand: 起手张数（KARDS 默认按 4 张假设，未计换牌/先后手差异）
    max_turn: 计算到第几回合；第 N 回合累计抽 hand + N - 1 张。
    """
    hand = max(1, int(hand or 4))
    max_turn = max(1, int(max_turn or 6))
    costs = []
    total = 0
    for card in cards or []:
        count = int(card.get("count") or 1)
        total += count
        cost = card.get("cost")
        if isinstance(cost, int):
            costs.extend([cost] * count)
    costs = costs[:total]
    by_turn = []
    for turn in range(1, max_turn + 1):
        draws = min(total, hand + turn - 1)
        playable = sum(1 for cost in costs if cost <= turn)
        by_turn.append({
            "turn": turn,
            "draws": draws,
            "playable_cards": playable,
            "p_playable": _percent(at_least_one(total, playable, draws)),
        })

    early = sum(1 for cost in costs if cost <= 2)
    high = sum(1 for cost in costs if cost >= 6)
    p_no_early = 1.0 - at_least_one(total, early, hand)
    p_high_clump = at_least(total, high, hand, 3)
    role_access = {}
    for role in ("removal", "draw", "ramp"):
        count = sum(
            int(card.get("count") or 1)
            for card in cards or []
            if (card.get("primary_role") or "") == role
        )
        role_access[role] = {
            "cards": count,
            "p_opening": _percent(at_least_one(total, count, hand)),
            "p_turn4": _percent(at_least_one(total, count, min(total, hand + 3))),
        }

    return {
        "assumptions": {
            "deck": total,
            "hand": hand,
            "draws": "第 N 回合累计抽 hand + N - 1 张",
            "mulligan": "未计换牌",
            "note": "无放回静态概率；不模拟对手/费用/卡组互动",
        },
        "by_turn": by_turn,
        "p_no_early": _percent(p_no_early),
        "p_high_clump": _percent(p_high_clump),
        "early_cards": early,
        "high_cost_cards": high,
        "role_access": role_access,
    }
