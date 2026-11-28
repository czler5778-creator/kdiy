# -*- coding: utf-8 -*-
"""卡组原型与目标区间（P1a，启发式）。

只用于把 DeckReview 的角色/曲线放到一个原型坐标里看，
不是胜率模型，也不是官方分类。
"""
from __future__ import annotations

PROFILES = {
    "aggro": {
        "label": "快攻/节奏",
        "removal": (2, 6), "draw": (4, 10), "ramp": (0, 3),
        "early_min": 8, "avg_max": 2.8,
    },
    "midrange": {
        "label": "中速",
        "removal": (4, 9), "draw": (6, 12), "ramp": (2, 6),
        "early_min": 4, "avg_max": 4.2,
    },
    "control": {
        "label": "控制",
        "removal": (6, 12), "draw": (8, 15), "ramp": (3, 10),
        "early_min": 3, "avg_max": 5.5,
    },
    "combo": {
        "label": "组合技",
        "removal": (3, 8), "draw": (8, 15), "ramp": (3, 9),
        "early_min": 3, "avg_max": 5.0,
    },
    "package": {
        "label": "包/天气/研发",
        "removal": (4, 10), "draw": (7, 13), "ramp": (2, 7),
        "early_min": 3, "avg_max": 5.0,
    },
}


def detect(pace, goal, avg_cost=None):
    """按目标关键词优先，其次按曲线判定。"""
    text = str(goal or "")
    if any(token in text for token in ("组合", "combo", "OTK", "otk", "连招")):
        return "combo", "目标关键词"
    if any(token in text for token in ("控制", "慢速", "防守", "后期")):
        return "control", "目标关键词"
    if any(token in text for token in ("快攻", "进攻", "节奏", "抢血")):
        return "aggro", "目标关键词"
    if any(token in text for token in ("天气", "研发", "包")):
        return "package", "目标关键词"
    if pace == "快攻/节奏":
        return "aggro", "曲线"
    if pace == "中速":
        return "midrange", "曲线"
    if pace == "控制/后期":
        return "control", "曲线"
    if avg_cost is not None and avg_cost <= 2.8:
        return "aggro", "平均费"
    if avg_cost is not None and avg_cost >= 4.8:
        return "control", "平均费"
    return "midrange", "默认"


def fit(profile_key, primary_counts, early):
    key = profile_key if profile_key in PROFILES else "midrange"
    profile = PROFILES[key]
    checks = []
    for role, label in (("removal", "解场/去除"), ("draw", "补牌/资源"), ("ramp", "跳费")):
        low, high = profile[role]
        count = int(primary_counts.get(role, 0) or 0)
        if count < low:
            status = "低于目标"
        elif count > high:
            status = "高于目标"
        else:
            status = "区间内"
        checks.append({
            "axis": role, "label": label, "count": count,
            "target": [low, high], "status": status,
        })
    early_status = "不足" if early < profile["early_min"] else "达标"
    return {
        "key": key,
        "label": profile["label"],
        "early_min": profile["early_min"],
        "early": int(early or 0),
        "early_status": early_status,
        "checks": checks,
        "note": "启发式目标区间，不是胜率；版本/环境变化后需校准",
    }
