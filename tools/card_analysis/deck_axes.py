#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""卡组维度工具：副本上限、抽到率、稳定性、时机与卡位压缩（v1 近似）。"""
from __future__ import annotations

import math

COPY_LIMIT = {"Standard": 4, "Limited": 3, "Special": 2, "Elite": 1}
DECK_SIZE = 39
START_HAND = 4
DRAW_PER_TURN = 1
DEFAULT_TURN = 8
SLOT_VALUE = 1.5


def draw_probability(copies, turns=DEFAULT_TURN):
    copies = max(0, min(int(copies or 0), DECK_SIZE))
    draws = min(DECK_SIZE, START_HAND + DRAW_PER_TURN * max(0, turns - 1))
    if copies <= 0 or draws <= 0:
        return 0.0
    total = math.comb(DECK_SIZE, draws)
    miss = math.comb(DECK_SIZE - copies, draws) if DECK_SIZE - copies >= draws else 0
    return 1.0 - miss / total


def consistency_score(rarity, turns=DEFAULT_TURN):
    copies = COPY_LIMIT.get(str(rarity), 1)
    baseline = draw_probability(4, turns) or 1.0
    return round(min(1.0, draw_probability(copies, turns) / baseline), 3)


def timing_penalty(cost):
    cost = float(cost or 0)
    return round(min(0.6, max(0.0, (cost - 2.0) * 0.06)), 2)


def slot_compression(meta_effects, choice_value=0.0):
    """粗略：多类效果/抉择视为替玩家省卡位；v1 近似，不是严格等价。"""
    classes = {item.get("verb") for item in (meta_effects or []) if item.get("verb")}
    extra = max(0, len(classes) - 1)
    slots = min(1.5, 0.5 * extra + (0.5 if choice_value else 0.0))
    return round(slots, 2)


def deck_value(total_points, rarity, meta_effects, choice_value, cost):
    slots = slot_compression(meta_effects, choice_value)
    consistency = consistency_score(rarity)
    timing = timing_penalty(cost)
    value = float(total_points or 0) + SLOT_VALUE * slots - (1.0 - consistency) * 2.0 - timing
    return {
        "copy_limit": COPY_LIMIT.get(str(rarity), 1),
        "draw_probability": round(draw_probability(COPY_LIMIT.get(str(rarity), 1)), 3),
        "consistency": consistency,
        "slots_saved": slots,
        "slot_value": SLOT_VALUE,
        "timing_penalty": timing,
        "deck_value": round(value, 2),
    }
