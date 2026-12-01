# -*- coding: utf-8 -*-
"""卡组评审 v1：卡组级结构 + 每张卡的评审摘要 + 置信度/评级骨架。

边界：
- 卡牌评审是 CardReview（单卡内容/强度/使用方向/研发链/拼凑）；
- 卡组评审是 DeckReview（组合、曲线、角色、资源、稳定性、缺口）；
- DeckReview **包含**每张卡的摘要，但不复制完整 CardReview，点击卡片再取完整版。

v1 新增（P0）：
- 未收录卡显式 finding；
- 低置信卡不直接算入“优势”；
- 结论置信度（证据覆盖）；
- 主角色/副角色去重；
- 五维结构评级；
- 优先修改建议。

评分仍是结构评级，不是胜率；低置信/未收录会明确降低结论置信。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from desktop.theory_review import evaluate as evaluate_theory

from . import (axis_weights, common, deck_archetype, deck_packages,
               deck_probability, deck_service, deck_threats)

ROLE_BY_VERB = {
    "draw": "draw", "grant_cp": "resource", "damage": "removal", "destroy": "removal",
    "buff": "buff", "heal": "defense", "summon": "generation",
    "grant_keyword": "buff", "discard": "denial", "choice": "flex",
}
ROLE_LABELS = {
    "removal": "解场/去除", "draw": "补牌/资源", "ramp": "跳费",
    "resource": "指挥点/爆费", "buff": "增益/站场", "generation": "铺场/生成",
    "defense": "防守/恢复", "pressure": "压力/单卡强化",
    "mobility": "机动/回场",
    "denial": "断水/干扰", "weather": "天气/预报", "research": "研发/产物",
}
ROLE_PRIORITY = {
    "removal": 0, "draw": 1, "ramp": 2, "resource": 3, "generation": 4,
    "buff": 5, "pressure": 5.5, "mobility": 5.7, "defense": 6, "denial": 7, "flex": 8,
    "research": 8.5,
}
CONF_WEIGHT = {"high": 1.0, "medium": 0.7, "low": 0.35, "unknown": 0.0}
CONF_LABEL = {"high": "高", "medium": "中", "low": "低", "unknown": "未知"}


def _occ():
    data = common.read_json(common.LOCAL / "card-occupancy-v0.json", {})
    return {item.get("id"): item for item in data.get("cards", [])}


def _role_profile(record):
    """按 meta_effects 的 points 归并角色，返回 role -> {points,label}。"""
    scores = Counter()
    effect = str((record or {}).get("effect") or "")
    for meta in (record or {}).get("meta_effects") or []:
        role = ROLE_BY_VERB.get(meta.get("verb"))
        if (meta.get("verb") == "grant_cp"
                and meta.get("source_template") == "grant_cp_slot"):
            # Permanent command-point slot is ramp; temporary grant_cp stays
            # "resource". The verb alone cannot distinguish them.
            role = "ramp"
        if (meta.get("verb") == "buff"
                and meta.get("source_template") in ("attack_delta", "self_buff", "defense_delta")
                and "友方" not in effect):
            # Self stat changes are pressure, not team-wide buff enablers.
            role = "pressure"
        if meta.get("source_template") == "select_from_deck_top":
            # "Look at top N, choose one, draw it" is card selection/draw,
            # not generic summon/generation.
            role = "draw"
        if meta.get("source_template") == "remove_self_until_next_friendly_turn":
            # Temporary self-exile; the unit returns next friendly turn. It is
            # not a permanent removal/loss of board presence.
            role = "mobility"
        if not role:
            continue
        if role == "ramp" and meta.get("fallback"):
            continue
        try:
            points = float(meta.get("points") or meta.get("quantity") or 0)
        except (TypeError, ValueError):
            points = 0.0
        scores[role] += abs(points)
    for role in (record or {}).get("roles") or []:
        if role in ROLE_LABELS:
            scores.setdefault(role, 0.0)
    if str((record or {}).get("chain_role") or "").startswith("research"):
        scores.setdefault("research", 0.0)
    if any(meta.get("source_template") == "remove_self_until_next_friendly_turn"
           for meta in (record or {}).get("meta_effects") or []):
        # The stored roles may still say "removal"; temporary self-exile is not
        # permanent removal.
        scores.pop("removal", None)
        scores.setdefault("mobility", 0.0)
    return {
        role: {"role": role, "label": ROLE_LABELS.get(role, role), "points": round(points, 2)}
        for role, points in scores.items()
    }


def _primary_role(profile):
    if not profile:
        return ""
    return sorted(
        profile,
        key=lambda role: (-profile[role]["points"], ROLE_PRIORITY.get(role, 99)),
    )[0]


def _letter(score):
    if score >= 90:
        return "S"
    if score >= 85:
        return "A+"
    if score >= 80:
        return "A"
    if score >= 74:
        return "A-"
    if score >= 68:
        return "B+"
    if score >= 62:
        return "B"
    if score >= 55:
        return "B-"
    if score >= 48:
        return "C+"
    if score >= 42:
        return "C"
    if score >= 35:
        return "C-"
    return "D"


def _clamp(value):
    return max(0, min(100, int(round(value))))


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


def _composition_cap(unit_total, expensive5, distinct, draw_count, removal_count):
    """Structure-only caps learned from the 24-case calibration seed.

    These are guardrails, not win-rate calibration: a deck with no line, a
    top-heavy curve, or 30+ distinct cards should not receive an A structural
    grade just because its legality and role totals look fine.
    """
    cap = 100.0
    if unit_total < 12:
        cap = min(cap, 60.0)
    if expensive5 >= 5:
        cap = min(cap, 72.0)
    if distinct >= 30:
        cap = min(cap, 68.0)
    if draw_count <= 2:
        cap = min(cap, 72.0)
    if removal_count <= 2:
        cap = min(cap, 72.0)
    return cap


def _grade(primary_counts, credible, early, high_cost, total, low, unknown_total,
           avg_consistency, target_pace, pace, valid, confidence_level,
           unit_total=0, expensive5=0, distinct=0):
    structure = 100.0
    if not valid:
        structure = 0.0
    else:
        if early == 0:
            structure -= 15
        if total and high_cost / total > 0.45:
            structure -= 10
        if unit_total == 0:
            structure -= 30
        elif unit_total < 12:
            structure -= 12
        if expensive5 >= 2:
            structure -= 5
        if expensive5 >= 5:
            structure -= 5
        if distinct >= 30:
            structure -= 10
        for role in ("removal", "draw", "ramp"):
            count = primary_counts.get(role, 0)
            if count == 0:
                structure -= 12
            elif count <= 2:
                structure -= 6
        if total and low / total > 0.3:
            structure -= 8
        if unknown_total:
            structure -= 10
    structure = _clamp(structure)

    synergy = 55.0
    if primary_counts.get("buff", 0) >= 3 and primary_counts.get("generation", 0) >= 3:
        synergy += 10
    if primary_counts.get("ramp", 0) >= 3 and high_cost >= 3:
        synergy += 10
    if primary_counts.get("removal", 0) >= 5 and primary_counts.get("draw", 0) >= 5:
        synergy += 5
    synergy = _clamp(synergy)

    consistency = 50.0 if avg_consistency is None else float(avg_consistency) * 100
    if total:
        consistency -= (low / total) * 20
        consistency -= (unknown_total / total) * 30
    consistency = _clamp(consistency)

    direction = 65.0
    if not target_pace:
        direction = 65.0
    elif target_pace == pace:
        direction = 100.0
    else:
        direction = 55.0

    legality = 100.0 if valid else 0.0
    overall = _clamp(
        legality * 0.15 + structure * 0.30 + synergy * 0.20
        + consistency * 0.20 + direction * 0.15
    )
    if not valid:
        overall = 0
    overall = min(overall, _composition_cap(unit_total, expensive5, distinct,
                                            primary_counts.get("draw", 0),
                                            primary_counts.get("removal", 0)))
    dimensions = {
        "legality": {"score": _clamp(legality), "letter": "通过" if valid else "失败"},
        "structure": {"score": structure, "letter": _letter(structure)},
        "synergy": {"score": synergy, "letter": _letter(synergy)},
        "consistency": {"score": consistency, "letter": _letter(consistency)},
        "direction": {"score": direction, "letter": _letter(direction)},
    }
    return {
        "letter": _letter(overall),
        "score": overall,
        "dimensions": dimensions,
        "confidence": confidence_level,
        "note": "结构评级，不是胜率；低置信/未收录会降低结论置信",
    }


def _top_changes(findings, primary_counts, early, high_cost, total, target_pace, pace,
                 confidence_level, weather_forecast, weather_payoff, threat_coverage=None):
    changes = []

    def add(priority, action, reason, severity="warn"):
        changes.append({"priority": priority, "action": action,
                        "reason": reason, "severity": severity})

    codes = {finding.get("code") for finding in findings or []}
    if "DECK_INVALID" in codes:
        add(100, "先修复合法性", "非法卡组不进入结构评级", "error")
    if "OUT_OF_SNAPSHOT" in codes:
        add(96, "先确认未收录卡", "未收录卡会让占模/角色/评级不完整")
    if not early:
        add(90, "补 1–2 张≤2 费动作", "没有前期动作，容易空过")
    for role in ("removal", "draw", "ramp", "buff", "generation"):
        count = primary_counts.get(role, 0)
        label = ROLE_LABELS[role]
        if count == 0:
            add(78, "补%s" % label, "主角色缺失")
        elif count <= 2:
            add(68, "%s补到 3+" % label, "主角色偏薄（当前 %d）" % count)
    if target_pace and target_pace != pace:
        add(72, "按目标调整曲线", "目标%s，当前%s" % (target_pace, pace))
    if "NO_UNITS" in codes:
        add(86, "补单位到 12+", "当前没有单位，无法形成阵线")
    elif "LOW_UNITS" in codes:
        add(70, "补单位到 12+", "单位偏薄")
    if "HIGH_CURVE_5" in codes:
        add(64, "降 1–2 张 5 费+", "费用重心偏高")
    if "FRAGMENTED" in codes:
        add(56, "压缩到 24–28 种", "单卡种类过多，稳定性下降")
    if total and high_cost / total > 0.45:
        add(60, "降 1–2 张 6 费+", "6 费以上 %d/%d，费用偏高" % (high_cost, total))
    if weather_payoff and not weather_forecast:
        add(58, "补天气预报或去掉天气收益", "只有显式天气收益，没有预报")
    if confidence_level == "low":
        add(52, "复核低置信/未收录卡", "当前结论置信低，先补证据")
    if threat_coverage:
        for row in threat_coverage.get("matrix") or []:
            if row.get("threat") in ("air", "order", "wide") and row.get("status") == "未识别":
                add(45, "补%s答案或确认规则" % row.get("label"),
                    "威胁矩阵未识别候选；未识别不等于无法回答")
    if not changes:
        add(10, "结构没有硬缺口", "下一步用优化器做单卡质量替换", "info")
    changes.sort(key=lambda item: -item["priority"])
    return changes[:3]


def review(payload):
    code = str(payload.get("code") or "").strip()
    mode = payload.get("mode") or "standard"
    goal = str(payload.get("goal") or "")
    base = deck_service.analyze(code, mode, goal)
    catalog = common.load_catalog()
    occ = _occ()
    cards = []
    role_counts = Counter()
    role_unique = Counter()
    role_primary_counts = Counter()
    role_primary_unique = Counter()
    role_primary_weighted = Counter()
    type_counts = Counter()
    bands = Counter()
    unknown_cards = []
    unknown_total = 0
    partial_total = 0
    low = 0
    known_total = 0
    evidence_weight = 0.0
    deck_values = []
    consistencies = []
    slots = 0
    weather_forecast = 0
    weather_payoff = 0
    weather_forecast_cards = []
    weather_payoff_cards = []
    research_tax = 0.0
    slot_ramp_count = 0

    for card in base.get("cards") or []:
        record = occ.get(card.get("card_id")) or {}
        unknown = not bool(record)
        if unknown:
            unknown_total += int(card.get("count") or 1)
        else:
            known_total += int(card.get("count") or 1)
        profile = _role_profile(record)
        roles = sorted(profile)
        primary = _primary_role(profile)
        if any(meta.get("verb") == "grant_cp" and not meta.get("fallback")
               and meta.get("source_template") == "grant_cp_slot"
               for meta in (record.get("meta_effects") or [])):
            slot_ramp_count += int(card.get("count") or 1)
        count = int(card.get("count") or 1)
        theory = evaluate_theory(record) if not unknown else None
        confidence = "unknown" if unknown else theory["confidence"]
        partial = bool(theory and theory["status"] == "partial")
        if partial:
            partial_total += count
        type_counts[card.get("type") or "unknown"] += count
        for role in roles:
            role_counts[role] += count
            role_unique[role] += 1
        if primary:
            role_primary_counts[primary] += count
            role_primary_unique[primary] += 1
            role_primary_weighted[primary] += count * CONF_WEIGHT.get(confidence, 0.35)
        deck = record.get("deck") or {}
        band = "未收录" if unknown else (record.get("band") or "数据不足")
        bands[band] += count
        if confidence == "low":
            low += count
        if not partial and deck.get("deck_value") is not None:
            deck_values.append(float(deck["deck_value"]))
        if deck.get("consistency") is not None:
            consistencies.append(float(deck["consistency"]))
        slots += float(deck.get("slots_saved") or 0) * count
        text = str(card.get("effect") or (catalog.cards.get(card.get("card_id")) or {}).get("effect") or "")
        if "预报" in text:
            weather_forecast += count
            weather_forecast_cards.append({"card_id": card.get("card_id"),
                                           "name": card.get("name"), "count": count})
        if any(token in text for token in ("天气牌", "晴天", "降雨", "风暴")):
            weather_payoff += count
            weather_payoff_cards.append({"card_id": card.get("card_id"),
                                         "name": card.get("name"), "count": count})
        research_tax += float(record.get("access_tax") or 0) * count
        evidence_weight += count * CONF_WEIGHT.get(confidence, 0)
        if unknown:
            unknown_cards.append({"card_id": card.get("card_id"), "name": card.get("name"),
                                  "count": count, "cost": card.get("cost")})
        cards.append({
            "card_id": card.get("card_id"), "count": count,
            "name": card.get("name"), "cost": card.get("cost"),
            "type": card.get("type"), "nation": card.get("nation"),
            "band": band, "confidence": confidence,
            "unknown": unknown,
            "theory_status": theory["status"] if theory else "unknown",
            "total_points": None if partial else record.get("total_points"),
            "deck_value": None if partial else deck.get("deck_value"),
            "consistency": deck.get("consistency"),
            "chain_role": record.get("chain_role") or "normal",
            "roles": roles,
            "role_detail": list(profile.values()),
            "primary_role": primary,
            "effect": text,
            "access_tax": record.get("access_tax") or 0,
        })

    # 指挥点槽是跳费，不论它是不是该卡的主角色；
    # 护理队/澳新军团精神这类“主补牌/主防守、副跳费”的牌也必须计入。
    if slot_ramp_count > role_primary_counts.get("ramp", 0):
        role_primary_counts["ramp"] = slot_ramp_count

    findings = []
    for issue in base.get("issues") or []:
        findings.append({
            "code": issue.get("code"),
            "severity": "error" if issue.get("code") == "DECK_INVALID" else "warn",
            "message": issue.get("message"), "evidence": issue.get("evidence"),
        })
    total = sum(c.get("count") or 0 for c in cards)
    early = (base.get("curve") or {}).get("early_le2") or 0
    high_cost = sum(c["count"] for c in cards if isinstance(c.get("cost"), int) and c["cost"] >= 6)
    expensive5 = sum(c["count"] for c in cards if isinstance(c.get("cost"), int) and c["cost"] >= 5)
    unit_total = sum(c["count"] for c in cards
                     if c.get("type") in ("infantry", "tank", "artillery", "fighter", "bomber"))
    distinct = len(cards)
    opening_probability = deck_probability.opening_report(cards)
    package_graph = deck_packages.build(cards)
    threat_coverage = deck_threats.build(cards)
    findings.extend(quick_findings(total, early, role_counts, low, high_cost))
    if unit_total == 0:
        findings.append({"code": "NO_UNITS", "severity": "warn",
                         "message": "没有任何单位；结构评级不能按正常卡组处理"})
    elif unit_total < 12:
        findings.append({"code": "LOW_UNITS", "severity": "warn",
                         "message": "单位仅 %d 张；阵线与交换能力偏薄" % unit_total})
    if expensive5 >= 5:
        findings.append({"code": "HIGH_CURVE_5", "severity": "warn",
                         "message": "5 费以上 %d 张；费用重心偏高" % expensive5})
    if distinct >= 30:
        findings.append({"code": "FRAGMENTED", "severity": "warn",
                         "message": "共 %d 种牌；单卡上限被摊薄，稳定性下降" % distinct})
    for package in package_graph:
        if package["status"] == "不完整" and package["axis"] != "weather":
            findings.append({
                "code": "PACKAGE_INCOMPLETE", "severity": "warn",
                "message": "包不完整：%s（%s）" % (package["label"], package["note"]),
            })
    if opening_probability["p_no_early"] >= 35:
        findings.append({
            "code": "OPENING_RISK", "severity": "warn",
            "message": "起手无≤2费动作概率 %.1f%%（按 4 张起手估算）" % opening_probability["p_no_early"],
        })
    if opening_probability["p_high_clump"] >= 30:
        findings.append({
            "code": "HIGH_COST_CLUMP", "severity": "warn",
            "message": "起手≥3张6费+概率 %.1f%%；高费卡可能卡手" % opening_probability["p_high_clump"],
        })
    if unknown_total:
        findings.insert(0, {
            "code": "OUT_OF_SNAPSHOT", "severity": "warn",
            "message": "有 %d 张卡未收录于当前占模：%s；相关结论需降置信" % (
                unknown_total, "、".join("%s×%d" % (item["name"], item["count"]) for item in unknown_cards[:5])),
            "evidence": {"cards": unknown_cards},
        })
    if partial_total:
        findings.append({"code": "PARTIAL_THEORY", "severity": "warn",
                         "message": "%d 张卡只有部分理论估值；不计算完整卡组平均价值" % partial_total})

    coverage = (evidence_weight / total) if total else 0.0
    if total and not (base.get("validation") or {}).get("valid"):
        confidence_level = "low"
    elif unknown_total == 0 and coverage >= 0.85 and low / max(total, 1) <= 0.15:
        confidence_level = "high"
    elif coverage >= 0.6 and unknown_total <= max(1, total * 0.15):
        confidence_level = "medium"
    else:
        confidence_level = "low"
    confidence = {
        "level": confidence_level,
        "label": CONF_LABEL[confidence_level],
        "evidence_coverage": round(coverage, 3),
        "known": known_total,
        "unknown": unknown_total,
        "low_confidence": low,
        "reason": "证据覆盖 %.0f%%；未收录 %d 张；低置信 %d 张" % (
            coverage * 100, unknown_total, low),
    }

    def status(count, raw_count=0):
        if count <= 0:
            return "仅副角色" if raw_count else "缺失"
        if count <= 2:
            return "薄弱"
        if count <= 5:
            return "可用"
        return "充足"

    packages = []
    for role in ("removal", "draw", "ramp", "buff", "generation"):
        packages.append({
            "axis": role, "label": ROLE_LABELS[role],
            "count": role_primary_counts.get(role, 0),
            "unique": role_primary_unique.get(role, 0),
            "raw_count": role_counts.get(role, 0),
            "raw_unique": role_unique.get(role, 0),
            "quality": round(role_primary_weighted.get(role, 0), 1),
            "status": status(role_primary_counts.get(role, 0), role_counts.get(role, 0)),
        })
    packages.append({
        "axis": "weather", "label": ROLE_LABELS["weather"],
        "count": weather_forecast + weather_payoff,
        "unique": 0, "raw_count": weather_forecast + weather_payoff,
        "raw_unique": 0,
        "quality": weather_forecast + weather_payoff,
        "status": status(weather_forecast + weather_payoff),
    })
    if research_tax:
        packages.append({
            "axis": "research", "label": ROLE_LABELS["research"],
            "count": round(research_tax, 2), "unique": 0,
            "raw_count": round(research_tax, 2), "raw_unique": 0,
            "quality": round(research_tax, 2), "status": "有额外获取成本",
        })

    avg_cost = (base.get("curve") or {}).get("mean_cost")
    pace = "快攻/节奏" if avg_cost is not None and avg_cost <= 2.5 else (
        "中速" if avg_cost is not None and avg_cost <= 4.5 else "控制/后期")
    target_pace = None
    if any(token in goal for token in ("控制", "慢速", "防守", "后期")):
        target_pace = "控制/慢速"
    elif any(token in goal for token in ("快攻", "进攻", "节奏", "抢血")):
        target_pace = "快攻/节奏"
    if target_pace and target_pace != pace:
        findings.append({
            "code": "DIRECTION_MISMATCH", "severity": "warn",
            "message": "目标偏%s，当前曲线偏%s" % (target_pace, pace),
        })
    if confidence_level != "high" and not any(
        item.get("code") in ("LOW_CONFIDENCE", "OUT_OF_SNAPSHOT") for item in findings
    ):
        findings.append({
            "code": "EVIDENCE_GAP", "severity": "warn",
            "message": "结论置信%s：证据覆盖 %d%%，低置信 %d 张；结论只用于筛查" % (
                confidence["label"], round(coverage * 100), low),
        })
    if weather_payoff and not weather_forecast:
        findings.append({"code": "WEATHER_INCOMPLETE", "severity": "warn",
                         "message": "天气包不完整：有显式天气收益，无预报"})

    archetype_key, archetype_source = deck_archetype.detect(pace, goal, avg_cost)
    archetype = deck_archetype.fit(archetype_key, role_primary_counts, early)
    archetype["source"] = archetype_source
    deck_speed = "fast" if pace == "快攻/节奏" else "slow"
    axis_weighted = axis_weights.weighted_axis_score(
        role_primary_counts, archetype["checks"], deck_speed, "slow", "")
    gaps = [item for item in archetype["checks"] if item["status"] == "低于目标"]
    if gaps:
        findings.append({
            "code": "ARCHETYPE_GAP", "severity": "warn",
            "message": "%s原型低于目标：%s" % (
                archetype["label"], "、".join("%s %d（目标 %d–%d）" % (
                    item["label"], item["count"], item["target"][0], item["target"][1])
                    for item in gaps)),
        })
    if archetype["early_status"] == "不足":
        findings.append({
            "code": "ARCHETYPE_EARLY_GAP", "severity": "warn",
            "message": "%s原型前期动作不足：%d 张（目标 ≥%d）" % (
                archetype["label"], archetype["early"], archetype["early_min"]),
        })

    strengths = []
    weaknesses = []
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
        count = role_primary_counts.get(role, 0)
        credible = role_primary_weighted.get(role, 0)
        if count >= 3 and credible >= 2:
            strengths.append("%s：主角色 %d 张" % (ROLE_LABELS[role], count))
        elif count == 0:
            weaknesses.append("缺少%s" % ROLE_LABELS[role])
        elif count <= 2:
            weaknesses.append("%s偏薄：主角色 %d 张" % (ROLE_LABELS[role], count))
        else:
            weaknesses.append("%s主要靠低置信卡：主角色 %d 张，可信覆盖 %.1f" % (
                ROLE_LABELS[role], count, credible))
    if weather_forecast:
        strengths.append("衍生来源：预报 %d 张；天气实际收益仍需按变体与目标核算" % weather_forecast)
    elif weather_payoff:
        weaknesses.append("天气条件卡 %d 张，但无预报来源" % weather_payoff)
    if research_tax:
        weaknesses.append("研发链额外获取成本 %.1fK" % research_tax)
    if low:
        weaknesses.append("低置信 %d/%d；低置信卡不计入优势" % (low, total))
    if unknown_total:
        weaknesses.append("未收录 %d 张，结论置信下降" % unknown_total)
    if not findings:
        findings.append({"code": "NO_STRUCTURAL_FLAG", "severity": "info",
                         "message": "没有触发预设结构问题；不代表策略或实战已通过"})

    grade = _grade(
        role_primary_counts | {"weather": weather_forecast + weather_payoff,
                               "weather_payoff": weather_payoff},
        role_primary_weighted, early, high_cost, total, low, unknown_total,
        (sum(consistencies) / len(consistencies)) if consistencies else None,
        target_pace, pace, bool((base.get("validation") or {}).get("valid")),
        confidence_level, unit_total, expensive5, distinct,
    )
    grade["evidence_coverage"] = round(coverage, 3)
    grade["stability"] = ("low" if confidence_level == "low" or coverage < 0.5
                          else "medium" if coverage < 0.8 else "high")
    if confidence_level == "low":
        grade["note"] += "；低置信，分数仅作筛查"

    verdict = "整体是%s结构。" % pace
    verdict += "结构评级 %s（置信%s）。" % (grade["letter"], confidence["label"])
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
            item.get("confidence"), 0.35)), reverse=True)[:5]
    top_changes = _top_changes(
        findings, role_primary_counts, early, high_cost, total, target_pace, pace,
        confidence_level, weather_forecast, weather_payoff, threat_coverage,
    )

    return {
        "status": "ok",
        "deck": {**base.get("deck"), "code": base.get("code"), "mode": mode},
        "goal": goal,
        "validation": base.get("validation"),
        "curve": base.get("curve"),
        "coverage": base.get("coverage"),
        "roles": base.get("roles"),
        "role_counts": dict(role_counts),
        "role_unique": dict(role_unique),
        "role_primary_counts": dict(role_primary_counts),
        "role_primary_unique": dict(role_primary_unique),
        "role_primary_weighted": {key: round(value, 1) for key, value in role_primary_weighted.items()},
        "type_counts": dict(type_counts),
        "packages": packages,
        "axis_weighted": axis_weighted,
        "package_graph": package_graph,
        "threat_coverage": threat_coverage,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "verdict": verdict,
        "grade": grade,
        "archetype": archetype,
        "confidence": confidence,
        "top_changes": top_changes,
        "unknown_cards": unknown_cards,
        "direction": {
            "pace": pace,
            "target_pace": target_pace,
            "plan": "前期：%s；中期：按主轴与角色覆盖展开；后期：%s" % (
                "低费动作" if early else "缺少低费动作",
                "看资源与关键卡兑现" if role_primary_counts.get("draw", 0) else "补牌不足，兑现不稳定"),
        },
        "opening": opening,
        "opening_probability": opening_probability,
        "key_cards": key_cards,
        "cards": cards,
        "summary": {
            "total": total,
            "distinct": len(cards),
            "bands": dict(bands),
            "low_confidence": low,
            "known": known_total,
            "unknown": unknown_total,
            "partial_theory": partial_total,
            "evidence_coverage": round(coverage, 3),
            "avg_deck_value": (round(sum(deck_values) / len(deck_values), 3)
                               if deck_values and not partial_total and not unknown_total else None),
            "avg_consistency": round(sum(consistencies) / len(consistencies), 3) if consistencies else None,
            "slot_total": round(slots, 3),
            "weather": {"forecast": weather_forecast, "payoff": weather_payoff,
                        "forecast_cards": weather_forecast_cards,
                        "payoff_cards": weather_payoff_cards,
                        "payoff_scope": "explicit_text_only",
                        "note": "payoff 只统计显式提到天气牌/晴天/降雨/风暴的卡；预报本身仍会产生天气，不等于无效"},
            "research_tax": round(research_tax, 3),
        },
        "findings": findings,
        "analysis": {
            "engine": "kdiy-deck-review-v1",
            "card_review": "每张卡只带摘要；完整 CardReview 由 /api/card/review 提供",
            "sources": ["deck_service（合法性/曲线/模板）", "card-occupancy-v0（新单卡评审摘要）",
                        "meta_effects（角色/主角色）"],
            "grade": "五维结构评级，不是胜率；低置信/未收录会降低置信",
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
