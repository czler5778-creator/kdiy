# -*- coding: utf-8 -*-
"""卡组评审 v0：卡组级结构 + 每张卡的评审摘要。

边界：
- 卡牌评审是 CardReview（单卡内容/强度/使用方向/研发链/拼凑）；
- 卡组评审是 DeckReview（组合、曲线、角色、资源、稳定性、缺口）；
- DeckReview **包含**每张卡的摘要，但不复制完整 CardReview，点击卡片再取完整版。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

from . import common, deck_service

ROLE_BY_VERB = {
    "draw": "draw", "grant_cp": "ramp", "damage": "removal", "destroy": "removal",
    "buff": "buff", "heal": "defense", "summon": "generation",
    "grant_keyword": "buff", "discard": "denial", "choice": "flex",
}
ROLE_LABELS = {
    "removal": "解场/去除", "draw": "补牌/资源", "ramp": "跳费",
    "buff": "增益/站场", "generation": "铺场/生成", "defense": "防守/恢复",
    "denial": "断水/干扰", "weather": "天气/预报", "research": "研发/产物",
}


def _occ():
    data = common.read_json(common.LOCAL / "card-occupancy-v0.json", {})
    return {item.get("id"): item for item in data.get("cards", [])}


def _roles(record):
    roles = set()
    for meta in (record or {}).get("meta_effects") or []:
        role = ROLE_BY_VERB.get(meta.get("verb"))
        if role:
            roles.add(role)
    return sorted(roles)


def quick_findings(total, early, role_counts, low, high_cost):
    """与 review() 同码的轻量缺口，供优化器对候选卡组复用。"""
    findings = []
    if total and early == 0:
        findings.append({"code": "NO_EARLY", "severity": "warn",
                         "message": "没有部署费≤2的卡；前期可能没有可执行动作"})
    for role, label in (("removal", "解场/去除"), ("draw", "补牌/资源"), ("ramp", "跳费")):
        if total and role_counts.get(role, 0) == 0:
            findings.append({"code": "NO_" + role.upper(), "severity": "warn",
                             "message": "未识别%s角色" % label})
    if total and low / total > 0.5:
        findings.append({"code": "LOW_CONFIDENCE", "severity": "warn",
                         "message": "低置信卡占比 %d/%d；结论只用于筛查" % (low, total)})
    if total and high_cost > total * 0.45:
        findings.append({"code": "HIGH_CURVE", "severity": "warn",
                         "message": "6费以上 %d/%d，费用偏高" % (high_cost, total)})
    return findings


def review(payload):
    code = str(payload.get("code") or "").strip()
    mode = payload.get("mode") or "standard"
    goal = str(payload.get("goal") or "")
    base = deck_service.analyze(code, mode, goal)
    catalog = common.load_catalog()
    occ = _occ()
    cards = []
    role_counts = Counter()
    type_counts = Counter()
    bands = Counter()
    low = 0
    deck_values = []
    consistencies = []
    slots = 0
    weather_forecast = 0
    weather_payoff = 0
    research_tax = 0.0
    for card in base.get("cards") or []:
        record = occ.get(card.get("card_id")) or {}
        deck = record.get("deck") or {}
        roles = _roles(record)
        count = int(card.get("count") or 1)
        type_counts[card.get("type") or "unknown"] += count
        for role in roles:
            role_counts[role] += count
        band = record.get("band") or "数据不足"
        bands[band] += count
        if record.get("confidence") == "low":
            low += count
        if deck.get("deck_value") is not None:
            deck_values.append(float(deck["deck_value"]))
        if deck.get("consistency") is not None:
            consistencies.append(float(deck["consistency"]))
        slots += float(deck.get("slots_saved") or 0) * count
        text = str(card.get("effect") or (catalog.cards.get(card.get("card_id")) or {}).get("effect") or "")
        if "预报" in text:
            weather_forecast += count
        if any(token in text for token in ("天气牌", "晴天", "降雨", "风暴")):
            weather_payoff += count
        research_tax += float(record.get("access_tax") or 0) * count
        cards.append({
            "card_id": card.get("card_id"), "count": count,
            "name": card.get("name"), "cost": card.get("cost"),
            "type": card.get("type"), "nation": card.get("nation"),
            "band": band, "confidence": record.get("confidence") or "low",
            "total_points": record.get("total_points"),
            "deck_value": deck.get("deck_value"),
            "consistency": deck.get("consistency"),
            "chain_role": record.get("chain_role") or "normal",
            "roles": roles,
        })

    findings = []
    for issue in base.get("issues") or []:
        findings.append({
            "code": issue.get("code"), "severity": "error" if issue.get("code") == "DECK_INVALID" else "warn",
            "message": issue.get("message"), "evidence": issue.get("evidence"),
        })
    total = sum(c.get("count") or 0 for c in cards)
    early = (base.get("curve") or {}).get("early_le2") or 0
    high_cost = sum(c["count"] for c in cards if isinstance(c.get("cost"), int) and c["cost"] >= 6)
    findings.extend(quick_findings(total, early, role_counts, low, high_cost))

    def status(count):
        if count <= 0:
            return "缺失"
        if count <= 2:
            return "薄弱"
        if count <= 5:
            return "可用"
        return "充足"

    packages = []
    for role in ("removal", "draw", "ramp", "buff", "generation"):
        packages.append({"axis": role, "label": ROLE_LABELS[role],
                         "count": role_counts.get(role, 0),
                         "status": status(role_counts.get(role, 0))})
    packages.append({"axis": "weather", "label": ROLE_LABELS["weather"],
                     "count": weather_forecast + weather_payoff,
                     "status": status(weather_forecast + weather_payoff)})
    if research_tax:
        packages.append({"axis": "research", "label": ROLE_LABELS["research"],
                         "count": round(research_tax, 2), "status": "有额外获取成本"})
    avg_cost = (base.get("curve") or {}).get("mean_cost")
    pace = "快攻/节奏" if avg_cost is not None and avg_cost <= 2.5 else (
        "中速" if avg_cost is not None and avg_cost <= 4.5 else "控制/后期")
    strengths = []
    weaknesses = []
    target_pace = None
    if any(token in goal for token in ("控制", "慢速", "防守", "后期")):
        target_pace = "控制/慢速"
    elif any(token in goal for token in ("快攻", "进攻", "节奏", "抢血")):
        target_pace = "快攻/节奏"
    if target_pace and target_pace != pace:
        weaknesses.append("目标偏%s，但当前平均费 %s 偏%s" % (
            target_pace, avg_cost if avg_cost is not None else "?", pace))
    if (base.get("validation") or {}).get("valid"):
        strengths.append("构筑合法：39 张、国家/盟国与复制上限通过")
    if early:
        strengths.append("前期动作：%d 张≤2 费，具备开局动作" % early)
    else:
        weaknesses.append("前期动作不足：没有≤2 费卡")
    for role in ("removal", "draw", "ramp", "buff", "generation"):
        count = role_counts.get(role, 0)
        if count >= 3:
            strengths.append("%s：%d 张" % (ROLE_LABELS[role], count))
        elif count == 0:
            weaknesses.append("缺少%s" % ROLE_LABELS[role])
        elif count <= 2:
            weaknesses.append("%s偏薄：%d 张" % (ROLE_LABELS[role], count))
    if weather_forecast and weather_payoff:
        strengths.append("天气包：预报 %d / 收益 %d，有组合基础" % (weather_forecast, weather_payoff))
    elif weather_forecast or weather_payoff:
        weaknesses.append("天气包不完整：预报 %d / 收益 %d" % (weather_forecast, weather_payoff))
    if research_tax:
        weaknesses.append("研发链额外获取成本 %.1fK" % research_tax)
    if total and low / total > 0.5:
        weaknesses.append("低置信 %d/%d，结论只适合筛查" % (low, total))
    if not findings:
        findings.append({"code": "NO_STRUCTURAL_FLAG", "severity": "info",
                         "message": "没有触发预设结构问题；不代表策略或实战已通过"})

    verdict = "整体是%s结构。" % pace
    if strengths:
        verdict += "优势：%s。" % "；".join(strengths[:4])
    if weaknesses:
        verdict += "短板：%s。" % "；".join(weaknesses[:4])
    else:
        verdict += "未识别明显结构短板。"

    opening = []
    for card in sorted(cards, key=lambda item: (item.get("cost") or 99, -(item.get("count") or 1))):
        if isinstance(card.get("cost"), int) and card["cost"] <= 2:
            opening.append({"card_id": card["card_id"], "name": card["name"],
                            "count": card["count"], "cost": card["cost"]})
        if len(opening) >= 6:
            break
    key_cards = sorted(cards, key=lambda item: (
        float(item.get("deck_value") or 0) * {"high": 1.0, "medium": 0.8, "low": 0.55}.get(
            item.get("confidence"), 0.55)), reverse=True)[:5]

    return {
        "status": "ok",
        "deck": {**base.get("deck"), "code": base.get("code"), "mode": mode},
        "goal": goal,
        "validation": base.get("validation"),
        "curve": base.get("curve"),
        "coverage": base.get("coverage"),
        "roles": base.get("roles"),
        "role_counts": dict(role_counts),
        "type_counts": dict(type_counts),
        "packages": packages,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "verdict": verdict,
        "direction": {
            "pace": pace,
            "target_pace": target_pace,
            "plan": "前期：%s；中期：按主轴与角色覆盖展开；后期：%s" % (
                "低费动作" if early else "缺少低费动作",
                "看资源与关键卡兑现" if role_counts.get("draw", 0) else "补牌不足，兑现不稳定"),
        },
        "opening": opening,
        "key_cards": key_cards,
        "cards": cards,
        "summary": {
            "total": total,
            "distinct": len(cards),
            "bands": dict(bands),
            "low_confidence": low,
            "avg_deck_value": round(sum(deck_values) / len(deck_values), 3) if deck_values else None,
            "avg_consistency": round(sum(consistencies) / len(consistencies), 3) if consistencies else None,
            "slot_total": round(slots, 3),
            "weather": {"forecast": weather_forecast, "payoff": weather_payoff},
            "research_tax": round(research_tax, 3),
        },
        "findings": findings,
        "analysis": {
            "engine": "kdiy-deck-review-v0",
            "card_review": "每张卡只带摘要；完整 CardReview 由 /api/card/review 提供",
            "sources": ["deck_service（合法性/曲线/模板）", "card-occupancy-v0（新单卡评审摘要）",
                        "meta_effects（角色）"],
        },
        "scope": "卡组级结构审查；包含每张卡的评审摘要，不复制完整 CardReview，不推导胜率",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 卡组评审")
    parser.add_argument("--stdin", action="store_true")
    args = parser.parse_args(argv)
    raw = sys.stdin.read() if args.stdin else "{}"
    try:
        result = review(json.loads(raw or "{}"))
    except Exception as exc:  # noqa: BLE001
        result = {"status": "error", "error": "%s: %s" % (type(exc).__name__, str(exc)[:300])}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
