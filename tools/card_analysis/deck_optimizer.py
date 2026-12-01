# -*- coding: utf-8 -*-
"""确定性卡组优化/组建 v1。

- 合法性：官方 Catalog.candidates + validator（只做硬约束）
- 评分：新单卡体系 card-occupancy-v0（deck_value/confidence/consistency/slots）
- 结构：DeckReview.findings（缺口码）、替代性、研发 access_tax
- 不调用 LLM；不推导胜率
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from desktop.theory_review import evaluate as evaluate_theory

from . import common, deck_review

ROLE_BY_VERB = {
    "draw": "draw", "grant_cp": "resource", "damage": "removal", "destroy": "removal",
    "buff": "buff", "heal": "defense", "summon": "generation",
    "grant_keyword": "buff", "discard": "denial", "choice": "flex",
}
STYLE_TARGET = {"aggro": 2.0, "balanced": 4.0, "control": 6.0}
UNIT_TYPES = {"infantry", "tank", "artillery", "fighter", "bomber"}
ANALYSIS = {
    "engine": "kdiy-deck-optimizer-v1",
    "sources": [
        "platform/local/card-occupancy-v0.json（新单卡占模/档位/置信度/卡组值）",
        "tools/card_analysis/meta_effects.py（元效果角色）",
        "tools/card_analysis/deck_axes.py（稳定性/卡位/时机）",
        "tools/card_analysis/deck_review.py（卡组级 findings）",
        "替代性（meta/effect 签名近似）",
        "天气来源/条件仅作诊断；天气变体未定价，不设固定包奖励",
        "研发链 access_tax（阶段/产物税）",
    ],
    "legality": "官方 validator + Catalog.candidates（只做合法性与候选池）",
    "valuation_gate": "部分估值/缺占模记录的卡不参与自动删除或加入；用户指定的核心卡可保留",
}


def _occupancy():
    data = common.read_json(common.LOCAL / "card-occupancy-v0.json", {})
    return {item.get("id"): item for item in data.get("cards", [])}


def _card_roles(record):
    roles = set()
    for meta in (record or {}).get("meta_effects") or []:
        role = ROLE_BY_VERB.get(meta.get("verb"))
        if role:
            roles.add(role)
    return roles


def _signature(record):
    verbs = {m.get("verb") for m in (record or {}).get("meta_effects") or [] if m.get("verb")}
    classes = {e.get("class") for e in (record or {}).get("effects_detail") or []
               if e.get("class") not in (None, "unknown", "text")}
    return verbs | classes


def _replaceability_map(occ):
    """近似替代性：签名 Jaccard≥0.5 的卡数，归一化到 0..1。"""
    records = [(cid, _signature(record)) for cid, record in occ.items()
               if record.get("form") == "base" and record.get("id")]
    result = {}
    for index, (card_id, sig) in enumerate(records):
        if not sig:
            result[card_id] = 0.0
            continue
        count = 0
        for other_index, (_, other) in enumerate(records):
            if index == other_index or not other:
                continue
            union = len(sig | other)
            if union and len(sig & other) / union >= 0.5:
                count += 1
        result[card_id] = min(1.0, count / 10.0)
    return result


def _weather_flags(catalog, card_id):
    text = str((catalog.cards.get(card_id) or {}).get("effect") or "")
    return {
        "forecast": "预报" in text,
        "payoff": any(token in text for token in ("天气牌", "晴天", "降雨", "风暴")),
    }


def _quality(record, replaceability=0.0):
    if not record:
        return 0.0
    theory = evaluate_theory(record)
    if theory["status"] == "partial":
        return 0.0
    deck = record.get("deck") or {}
    value = float(deck.get("deck_value") if deck.get("deck_value") is not None
                  else record.get("total_points") or 0)
    conf = {"high": 1.0, "medium": 0.8, "low": 0.55}.get(theory["confidence"], 0.55)
    unique = (1.0 - float(replaceability or 0.0)) * 0.4
    tax = float(record.get("access_tax") or 0) * 0.08
    return (value + float(deck.get("consistency") or 0) * 0.3
            + float(deck.get("slots_saved") or 0) * 0.2 + unique - tax) * conf


def _rankable(record):
    """Only complete priors may be ranked as automatic additions/removals."""
    return bool(record) and evaluate_theory(record)["status"] != "partial"


def _validate(catalog, deck, mode, constraints):
    from validator import validate
    body = {"game_version": catalog.profile["game_version"], "mode": mode,
            "deck": deck, "original_deck": deck, "constraints": constraints or {}}
    return validate(body, catalog.profile)


def _stats(catalog, deck, occ, replaceability):
    counts = Counter({e["card_id"]: e["count"] for e in deck.get("cards", [])})
    records = [(card_id, occ.get(card_id) or {}) for card_id in counts]
    total = sum(counts.values())
    qualities = 0.0
    low = 0
    consistency = 0.0
    slots = 0.0
    replace = 0.0
    tax = 0.0
    forecast = 0
    payoff = 0
    high_cost = 0
    roles = Counter()
    curve = Counter()
    for card_id, record in records:
        count = counts[card_id]
        quality = _quality(record, replaceability.get(card_id, 0.0))
        qualities += quality * count
        low += count if record and evaluate_theory(record)["confidence"] == "low" else 0
        consistency += float((record.get("deck") or {}).get("consistency") or 0) * count
        slots += float((record.get("deck") or {}).get("slots_saved") or 0) * count
        replace += float(replaceability.get(card_id, 0.0)) * count
        tax += float(record.get("access_tax") or 0) * count
        for role in _card_roles(record):
            roles[role] += count
        flags = _weather_flags(catalog, card_id)
        forecast += count if flags["forecast"] else 0
        payoff += count if flags["payoff"] else 0
        cost = catalog.cards[card_id].get("cost")
        if isinstance(cost, int):
            curve[cost] += count
            if cost >= 6:
                high_cost += count
    avg_cost = round(sum(cost * count for cost, count in curve.items()) / total, 2) if total else 0
    findings = deck_review.quick_findings(total, sum(c for cost, c in curve.items() if cost <= 2),
                                          roles, low, high_cost)
    return {
        "total": total,
        "avg_quality": round(qualities / total, 3) if total else 0,
        "low_confidence": low,
        "consistency": round(consistency / total, 3) if total else 0,
        "slots_saved": round(slots / total, 3) if total else 0,
        "avg_replaceability": round(replace / total, 3) if total else 0,
        "research_tax": round(tax, 3),
        "weather": {"forecast": forecast, "payoff": payoff},
        "roles": dict(roles),
        "curve": dict(sorted(curve.items())),
        "early": sum(c for cost, c in curve.items() if cost <= 2),
        "high_cost": high_cost,
        "avg_cost": avg_cost,
        "findings": findings,
    }


def _score(catalog, deck, mode, constraints, occ, replaceability, style=None):
    stats = _stats(catalog, deck, occ, replaceability)
    target = STYLE_TARGET.get(style or "balanced", 4.0)
    curve_penalty = abs(stats["avg_cost"] - target) * 0.8
    role_score = sum(min(4, stats["roles"].get(role, 0))
                     for role in ("removal", "draw", "ramp", "buff"))
    low_ratio = stats["low_confidence"] / max(1, stats["total"])
    weather_bonus = 0.0
    tax_penalty = min(2.0, stats["research_tax"] * 0.08)
    finding_penalty = 0.45 * len(stats.get("findings") or [])
    redundancy = max(0.0, stats["avg_replaceability"] - 0.55) * 0.5
    score = (stats["avg_quality"] + role_score * 0.35 - curve_penalty
             - low_ratio * 1.5 + weather_bonus - tax_penalty - finding_penalty - redundancy)
    return {
        "score": round(score, 3),
        "stats": stats,
        "curve_penalty": round(curve_penalty, 3),
        "weather_bonus": round(weather_bonus, 3),
        "tax_penalty": round(tax_penalty, 3),
        "finding_penalty": round(finding_penalty, 3),
    }


def _deck(catalog, main, ally, cards, hq=None):
    return {
        "main": main, "ally": ally,
        "hq": hq or (catalog.profile.get("nations", {}).get(main) or {}).get("hq"),
        "cards": [{"card_id": card_id, "count": count} for card_id, count in sorted(cards.items()) if count],
    }


def _moves(catalog, deck, mode, constraints, occ, replaceability, style, locked):
    """当前卡组的所有单卡正向换卡，按 Δ 排序。"""
    counts = Counter({e["card_id"]: e["count"] for e in deck.get("cards", [])})
    candidates = catalog.candidates(deck, mode, constraints)
    base = _score(catalog, deck, mode, constraints, occ, replaceability, style)
    moves = []
    for remove_id in sorted(counts):
        if remove_id in locked or counts.get(remove_id, 0) < 1:
            continue
        if not _rankable(occ.get(remove_id)):
            continue
        for card in candidates:
            add_id = card["card_id"]
            if not _rankable(occ.get(add_id)):
                continue
            if add_id == remove_id:
                continue
            if counts.get(add_id, 0) >= catalog.profile["rules"]["copy_limits"].get(card["rarity"], 4):
                continue
            next_counts = counts.copy()
            next_counts[remove_id] -= 1
            next_counts[add_id] = next_counts.get(add_id, 0) + 1
            adjusted = _deck(catalog, deck["main"], deck.get("ally"), next_counts, deck.get("hq"))
            verdict = _validate(catalog, adjusted, mode, constraints)
            if not verdict.get("valid"):
                continue
            scored = _score(catalog, adjusted, mode, constraints, occ, replaceability, style)
            delta = round(scored["score"] - base["score"], 3)
            if delta <= 0:
                continue
            moves.append({
                "remove": {"card_id": remove_id, "name": catalog.cards[remove_id].get("name")},
                "add": {"card_id": add_id, "name": card.get("name")},
                "delta": delta,
                "_counts": next_counts,
                "_deck": adjusted,
                "_scored": scored,
            })
    moves.sort(key=lambda item: (-item["delta"], item["add"]["card_id"]))
    return moves


def optimize(payload):
    catalog = common.load_catalog()
    mode = payload.get("mode") or "standard"
    code = str(payload.get("code") or "").strip()
    goal = str(payload.get("goal") or "")
    style = payload.get("style") or "balanced"
    if style == "balanced":
        if any(token in goal for token in ("控制", "慢速", "防守", "后期")):
            style = "control"
        elif any(token in goal for token in ("快攻", "进攻", "节奏", "抢血")):
            style = "aggro"
    constraints = payload.get("constraints") or {}
    if not code:
        raise ValueError("缺少卡组代码")
    original = catalog.parse(code)
    initial = _validate(catalog, original, mode, constraints)
    if not initial.get("valid"):
        return {"status": "rejected", "message": "原卡组未通过校验", "validation": initial}
    occ = _occupancy()
    replaceability = _replaceability_map(occ)
    base_review = deck_review.review({"code": code, "mode": mode, "goal": goal})
    locked = set(constraints.get("locked_cards") or [])
    max_changes = int(payload.get("max_changes") or constraints.get("max_replacements") or 2)
    max_changes = max(1, min(3, max_changes))

    current = original
    base = _score(catalog, original, mode, constraints, occ, replaceability, style)
    original_stats = base["stats"]
    changes = []
    first_moves = None
    current_review = base_review
    for _ in range(max_changes):
        moves = _moves(catalog, current, mode, constraints, occ, replaceability, style, locked)
        if not moves:
            break
        if first_moves is None:
            first_moves = list(moves[:3])
        best = None
        best_review = None
        for move in moves:
            candidate_code = catalog.export(move["_deck"])
            candidate_review = deck_review.review(
                {"code": candidate_code, "mode": mode, "goal": goal})
            before_score = (current_review.get("grade") or {}).get("score")
            after_score = (candidate_review.get("grade") or {}).get("score")
            if before_score is None or after_score is None or after_score >= before_score:
                best = move
                best_review = candidate_review
                break
        if best is None:
            break
        changes.append({
            "remove": best["remove"], "add": best["add"], "delta": best["delta"],
            "reason": _reason(base["stats"], best["_scored"]["stats"]),
        })
        current = best["_deck"]
        current_review = best_review or current_review
        base = best["_scored"]
    if not changes:
        return {
            "status": "ok", "mode": mode, "goal": goal, "style": style,
            "before": {"code": catalog.export(original), "score": base["score"],
                       "stats": base["stats"], "validation": initial},
            "deck_review": {"summary": base_review.get("summary"),
                             "findings": base_review.get("findings"),
                             "grade": base_review.get("grade"),
                             "confidence": base_review.get("confidence")},
            "suggestions": [],
            "alternatives": [],
            "analysis": ANALYSIS,
            "scope": "没有找到正向多卡换卡；不等于无解",
        }
    final = current
    final_score = _score(catalog, final, mode, constraints, occ, replaceability, style)
    final_verdict = _validate(catalog, final, mode, constraints)
    final_review = deck_review.review({"code": catalog.export(final), "mode": mode, "goal": goal})
    alternatives = []
    for move in (first_moves or [])[1:]:
        alt_code = catalog.export(move["_deck"])
        alt_review = deck_review.review({"code": alt_code, "mode": mode, "goal": goal})
        alternatives.append({
            "remove": move["remove"], "add": move["add"], "delta": move["delta"],
            "after_code": alt_code,
            "grade": alt_review.get("grade"),
            "confidence": alt_review.get("confidence"),
            "reason": _reason(original_stats, move["_scored"]["stats"]),
        })
    suggestion = {
        "changes": changes,
        "remove": changes[0]["remove"], "add": changes[0]["add"],
        "delta": round(final_score["score"] - _score(catalog, original, mode, constraints,
                                                     occ, replaceability, style)["score"], 3),
        "score": final_score["score"],
        "after": final_score["stats"],
        "after_code": catalog.export(final),
        "validation": {"valid": bool(final_verdict.get("valid")), "issues": final_verdict.get("issues") or []},
        "reason": "；".join(change["reason"] for change in changes),
        "deck_review": {"summary": final_review.get("summary"),
                         "findings": final_review.get("findings"),
                         "grade_before": base_review.get("grade"),
                         "grade_after": final_review.get("grade"),
                         "confidence_before": base_review.get("confidence"),
                         "confidence_after": final_review.get("confidence")},
    }
    return {
        "status": "ok", "mode": mode, "goal": goal, "style": style,
        "before": {"code": catalog.export(original), "score": _score(
            catalog, original, mode, constraints, occ, replaceability, style)["score"],
                   "stats": _score(catalog, original, mode, constraints, occ,
                                   replaceability, style)["stats"], "validation": initial},
        "deck_review": {"summary": base_review.get("summary"),
                        "findings": base_review.get("findings"),
                        "grade": base_review.get("grade"),
                        "confidence": base_review.get("confidence")},
        "suggestions": [suggestion],
        "alternatives": alternatives,
        "analysis": ANALYSIS,
        "scope": "确定性多卡结构建议（默认最多2张，步进贪心）；不推导胜率",
    }


def _reason(before, after):
    changed = []
    for role in ("removal", "draw", "ramp", "buff"):
        delta = after["roles"].get(role, 0) - before["roles"].get(role, 0)
        if delta:
            changed.append("%s %+d" % (role, delta))
    if after["avg_cost"] != before["avg_cost"]:
        changed.append("平均费 %.2f→%.2f" % (before["avg_cost"], after["avg_cost"]))
    if after["weather"] != before["weather"]:
        changed.append("天气来源/条件计数 %s→%s（收益未估值）" % (
            before["weather"], after["weather"]))
    if after["research_tax"] != before["research_tax"]:
        changed.append("研发税 %.2f→%.2f" % (before["research_tax"], after["research_tax"]))
    if len(after["findings"]) != len(before["findings"]):
        changed.append("缺口 %d→%d" % (len(before["findings"]), len(after["findings"])))
    return "；".join(changed) or "结构质量提升"


AXIS_ROLES = {
    "removal": "removal", "draw": "draw", "ramp": "ramp",
    "buff": "buff", "generation": "generation", "weather": "weather",
}
AXIS_LABELS = {
    "removal": "解场/去除", "draw": "补牌/资源", "ramp": "跳费",
    "buff": "增益/站场", "generation": "铺场/生成", "weather": "天气/预报",
}
AXIS_PREFERENCES = {
    "control": ["removal", "draw", "ramp", "buff"],
    "slow": ["removal", "draw", "ramp", "buff"],
    "aggro": ["buff", "draw", "removal", "ramp"],
    "weather": ["weather", "draw", "removal"],
    "research": ["draw", "ramp", "removal", "buff"],
}


def _axis_counts(stats):
    roles = stats.get("roles") or {}
    weather = stats.get("weather") or {}
    return {
        "removal": roles.get("removal", 0),
        "draw": roles.get("draw", 0),
        "ramp": roles.get("ramp", 0),
        "buff": roles.get("buff", 0),
        "generation": roles.get("generation", 0),
        "weather": weather.get("forecast", 0) + weather.get("payoff", 0),
    }


def _card_axis(catalog, card_id, record):
    roles = set(_card_roles(record))
    flags = _weather_flags(catalog, card_id)
    if flags["forecast"] or flags["payoff"]:
        roles.add("weather")
    if (record or {}).get("chain_role") in ("research_base", "research_stage", "product"):
        roles.add("research")
    return roles


def _fill_to_39(catalog, main, ally, counts, mode, constraints, style, target_axis, hq, occ, replaceability):
    deck = _deck(catalog, main, ally, counts, hq)
    while sum(counts.values()) < 39:
        candidates = [card for card in catalog.candidates(deck, mode, constraints)
                      if _rankable(occ.get(card["card_id"]))]
        stats = _stats(catalog, deck, occ, replaceability)
        target = STYLE_TARGET.get(style or "balanced", 4.0)
        ally_ids = {cid for cid, count in counts.items() if count and
                    catalog.cards[cid].get("faction") not in (main, catalog.cards[cid].get("exile"))}
        ally_count = sum(counts[cid] for cid in ally_ids)

        def rank(card):
            card_id = card["card_id"]
            record = occ.get(card_id) or {}
            roles = _card_axis(catalog, card_id, record)
            cost = card.get("cost") if isinstance(card.get("cost"), int) else 9
            axis_bonus = 3.0 if target_axis in roles else 0.0
            gap_bonus = 1.5 if target_axis in roles and stats["roles"].get(target_axis, 0) == 0 else 0.0
            return (
                axis_bonus + gap_bonus + abs(cost - target) * -1.0
                + _quality(record, replaceability.get(card_id, 0.0)) * 0.4,
                -cost,
                card_id,
            )

        candidates = sorted(candidates, key=rank, reverse=True)
        chosen = None
        for card in candidates:
            card_id = card["card_id"]
            if counts.get(card_id, 0) >= catalog.profile["rules"]["copy_limits"].get(card["rarity"], 4):
                continue
            card_nation = catalog.cards[card_id].get("faction")
            if card_nation not in (main, catalog.cards[card_id].get("exile")) and ally_count >= 12:
                continue
            counts[card_id] += 1
            deck = _deck(catalog, main, ally, counts, hq)
            if card_nation not in (main, catalog.cards[card_id].get("exile")):
                ally_count += 1
            chosen = card
            break
        if chosen is None:
            return None
    return deck


def _axis_label(axis):
    return AXIS_LABELS.get(axis, axis)


def _preferred_axes(goal, style):
    text = str(goal or "")
    keys = []
    if any(token in text for token in ("控制", "慢速", "防守", "解场", "后期")):
        keys += AXIS_PREFERENCES["control"]
    if any(token in text for token in ("快攻", "进攻", "节奏", "抢血")):
        keys += AXIS_PREFERENCES["aggro"]
    if any(token in text for token in ("天气", "预报")):
        keys += AXIS_PREFERENCES["weather"]
    if any(token in text for token in ("研发", "开发")):
        keys += AXIS_PREFERENCES["research"]
    if not keys:
        keys = AXIS_PREFERENCES.get(style, ["removal", "draw", "ramp", "buff"])
    result = []
    for axis in keys:
        if axis not in result:
            result.append(axis)
    return result


def _axis_reason(axis, goal, style):
    label = _axis_label(axis)
    if any(token in str(goal or "") for token in ("控制", "慢速", "防守", "解场", "后期")):
        return "目标偏控制/慢速，优先补%s，提升解场、续航与后期兑现" % label
    if any(token in str(goal or "") for token in ("快攻", "进攻", "节奏", "抢血")):
        return "目标偏快攻/节奏，优先补%s，提升前期压力与连续动作" % label
    if any(token in str(goal or "") for token in ("天气", "预报")):
        return "目标包含天气/预报，优先补%s，形成预报与收益的包" % label
    return "按当前风格补%s，改善角色覆盖与曲线" % label


def rebuild(payload):
    """轴/包重构：保留锁定基础，移除弱轴牌，按目标轴重新补齐。"""
    catalog = common.load_catalog()
    code = str(payload.get("code") or "").strip()
    if not code:
        raise ValueError("缺少卡组代码")
    mode = payload.get("mode") or "standard"
    style = payload.get("style") or "balanced"
    goal = str(payload.get("goal") or "")
    constraints = payload.get("constraints") or {}
    original = catalog.parse(code)
    initial = _validate(catalog, original, mode, constraints)
    if not initial.get("valid"):
        return {"status": "rejected", "message": "原卡组未通过校验", "validation": initial}
    occ = _occupancy()
    replaceability = _replaceability_map(occ)
    counts = Counter({e["card_id"]: e["count"] for e in original["cards"]})
    locked = set(constraints.get("locked_cards") or [])
    max_changes = max(1, min(5, int(payload.get("max_changes") or 3)))
    requested = str(payload.get("target_axis") or "").strip()
    preferred = _preferred_axes(goal, style)
    if requested in AXIS_ROLES or requested == "research":
        axes = [requested]
    else:
        axes = preferred + [axis for axis in ("removal", "draw", "ramp", "buff", "weather")
                            if axis not in preferred]
    base_stats = _stats(catalog, original, occ, replaceability)
    variants = []
    for axis in axes:
        if axis == "research":
            continue
        # 优先移除：不属于目标轴、质量最低、未锁定。
        removable = []
        for card_id, count in counts.items():
            if card_id in locked:
                continue
            record = occ.get(card_id) or {}
            if not _rankable(record):
                continue
            card_axes = _card_axis(catalog, card_id, record)
            if axis in card_axes:
                continue
            removable.append((_quality(record, replaceability.get(card_id, 0.0)), card_id, count))
        removable.sort()
        remove_ids = []
        used = 0
        for _, card_id, count in removable:
            for _ in range(count):
                if used >= max_changes:
                    break
                remove_ids.append(card_id)
                used += 1
            if used >= max_changes:
                break
        if not remove_ids:
            continue
        next_counts = counts.copy()
        for card_id in remove_ids:
            next_counts[card_id] -= 1
        deck = _fill_to_39(catalog, original["main"], original.get("ally"), next_counts,
                           mode, constraints, style, axis, original.get("hq"), occ, replaceability)
        if not deck:
            continue
        verdict = _validate(catalog, deck, mode, constraints)
        if not verdict.get("valid"):
            continue
        stats = _stats(catalog, deck, occ, replaceability)
        score = _score(catalog, deck, mode, constraints, occ, replaceability, style)
        before_axis = _axis_counts(base_stats).get(axis, 0)
        after_axis = _axis_counts(stats).get(axis, 0)
        removed = Counter(remove_ids)
        added = Counter()
        for entry in deck["cards"]:
            delta = entry["count"] - counts.get(entry["card_id"], 0)
            if delta > 0:
                added[entry["card_id"]] += delta
        action = "增强" if after_axis > before_axis else ("削弱" if after_axis < before_axis else "调整")
        operation = "增加" if before_axis == 0 and after_axis > 0 else (
            "删除" if after_axis < before_axis else "修改")
        variants.append({
            "target_axis": axis,
            "axis_label": _axis_label(axis),
            "action": action,
            "operation": operation,
            "reason": _axis_reason(axis, goal, style),
            "before_axis": before_axis,
            "after_axis": after_axis,
            "removed": [{"card_id": cid, "name": catalog.cards[cid].get("name"), "count": n}
                        for cid, n in removed.items()],
            "added": [{"card_id": cid, "name": catalog.cards[cid].get("name"), "count": n}
                      for cid, n in added.items()],
            "changes": [{"remove": {"card_id": cid, "name": catalog.cards[cid].get("name")},
                         "add": {"card_id": cid2, "name": catalog.cards[cid2].get("name")}}
                        for cid, cid2 in zip(removed, added)],
            "after_code": catalog.export(deck),
            "score": score["score"],
            "delta": round(score["score"] - _score(
                catalog, original, mode, constraints, occ, replaceability, style)["score"], 3),
            "stats": stats,
            "validation": {"valid": True},
        })
    order = {axis: index for index, axis in enumerate(preferred)}
    variants.sort(key=lambda item: (order.get(item["target_axis"], 99), -item["delta"]))
    variants = variants[:int(payload.get("limit") or 4)]
    labels = "、".join(_axis_label(axis) for axis in preferred)
    if requested in AXIS_LABELS:
        recommendation = "按你选择的轴：%s。%s" % (
            _axis_label(requested), _axis_reason(requested, goal, style))
    else:
        recommendation = "根据你对%s的期望，我推荐优先增强：%s。" % (
            goal or style, labels)
    return {
        "status": "ok", "mode": mode, "style": style,
        "before": {"code": catalog.export(original), "stats": base_stats},
        "recommendation": {
            "text": recommendation,
            "preferred_axes": preferred,
            "axis_choices": [{"axis": item["target_axis"], "label": item["axis_label"],
                              "action": item["action"], "operation": item["operation"],
                              "before": item["before_axis"],
                              "after": item["after_axis"], "delta": item["delta"]}
                             for item in variants],
        },
        "variants": variants,
        "analysis": ANALYSIS,
        "scope": "轴/包重构 v0：保留锁定基础，移除弱轴牌并按目标轴补齐；不是胜率最优",
    }


def build(payload):
    catalog = common.load_catalog()
    main = payload.get("main")
    ally = payload.get("ally")
    mode = payload.get("mode") or "standard"
    style = payload.get("style") or "balanced"
    goal = str(payload.get("goal") or "")
    constraints = payload.get("constraints") or {}
    core = payload.get("core") or []
    if not main:
        raise ValueError("缺少主国")
    counts = Counter()
    for entry in core:
        card_id = entry.get("card_id")
        count = int(entry.get("count") or 0)
        if card_id not in catalog.cards or count < 1:
            raise ValueError("核心卡非法")
        if not catalog.cards[card_id].get("collectible"):
            raise ValueError("核心卡不可构筑：%s（衍生卡/老兵形态不能放入卡组）" % card_id)
        counts[card_id] += count
    if sum(counts.values()) > 39:
        raise ValueError("核心超过 39 张")
    occ = _occupancy()
    replaceability = _replaceability_map(occ)
    hq = (catalog.profile.get("nations", {}).get(main) or {}).get("hq")
    deck = _deck(catalog, main, ally, counts, hq)
    while sum(counts.values()) < 39:
        candidates = [card for card in catalog.candidates(deck, mode, constraints)
                      if _rankable(occ.get(card["card_id"]))]
        stats = _stats(catalog, deck, occ, replaceability)
        target = STYLE_TARGET.get(style, 4.0)
        roles = stats["roles"]
        ally_ids = {cid for cid, count in counts.items() if count and
                    catalog.cards[cid].get("faction") not in (main, catalog.cards[cid].get("exile"))}
        ally_count = sum(counts[cid] for cid in ally_ids)

        def rank(card):
            card_id = card["card_id"]
            record = occ.get(card_id) or {}
            card_roles = _card_roles(record)
            cost = card.get("cost") if isinstance(card.get("cost"), int) else 9
            role_bonus = sum(1 for role in ("removal", "draw", "ramp", "buff") if role in card_roles)
            gap_bonus = sum(1 for role in ("removal", "draw", "ramp", "buff")
                            if roles.get(role, 0) == 0 and role in card_roles)
            flags = _weather_flags(catalog, card_id)
            weather_bonus = 0.8 if flags["forecast"] or flags["payoff"] else 0.0
            return (
                abs(cost - target) * -1.0 + role_bonus * 1.2 + gap_bonus * 2.0
                + _quality(record, replaceability.get(card_id, 0.0)) * 0.4
                + weather_bonus,
                -cost,
                card_id,
            )

        candidates = sorted(candidates, key=rank, reverse=True)
        chosen = None
        for card in candidates:
            card_id = card["card_id"]
            if counts.get(card_id, 0) >= catalog.profile["rules"]["copy_limits"].get(card["rarity"], 4):
                continue
            card_nation = catalog.cards[card_id].get("faction")
            if card_nation not in (main, catalog.cards[card_id].get("exile")) and ally_count >= 12:
                continue
            counts[card_id] += 1
            deck = _deck(catalog, main, ally, counts, hq)
            if card_nation not in (main, catalog.cards[card_id].get("exile")):
                ally_count += 1
            chosen = card
            break
        if chosen is None:
            return {"status": "infeasible", "message": "候选池无法补齐 39 张", "deck": deck}
    verdict = _validate(catalog, deck, mode, constraints)
    if not verdict.get("valid"):
        return {"status": "invalid", "message": "生成的卡组未通过校验",
                "validation": verdict, "deck": deck}
    stats = _stats(catalog, deck, occ, replaceability)
    cards = []
    for entry in deck["cards"]:
        card = catalog.cards.get(entry["card_id"]) or {}
        record = occ.get(entry["card_id"]) or {}
        cards.append({
            "card_id": entry["card_id"], "count": entry["count"],
            "name": card.get("name"), "cost": card.get("cost"), "type": card.get("type"),
            "nation": card.get("faction"), "band": record.get("band"),
            "confidence": record.get("confidence"), "roles": sorted(_card_roles(record)),
        })
    code = catalog.export(deck)
    review = deck_review.review({"code": code, "mode": mode, "goal": goal})
    return {
        "status": "ok", "main": main, "ally": ally, "mode": mode, "style": style, "goal": goal,
        "code": code, "deck": deck, "cards": cards,
        "validation": verdict, "stats": stats, "analysis": ANALYSIS,
        "deck_review": {"summary": review.get("summary"), "findings": review.get("findings")},
        "scope": "确定性合法种子；已接 DeckReview/替代性/天气/研发税；不是胜率最优",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 卡组优化/组建")
    parser.add_argument("--op", choices=("optimize", "build", "rebuild"), required=True)
    parser.add_argument("--stdin", action="store_true")
    args = parser.parse_args(argv)
    raw = sys.stdin.read() if args.stdin else "{}"
    payload = json.loads(raw or "{}")
    try:
        if args.op == "optimize":
            result = optimize(payload)
        elif args.op == "rebuild":
            result = rebuild(payload)
        else:
            result = build(payload)
    except Exception as exc:  # noqa: BLE001
        result = {"status": "error", "error": "%s: %s" % (type(exc).__name__, str(exc)[:300])}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") in ("ok", "rejected", "infeasible", "invalid") else 2


if __name__ == "__main__":
    raise SystemExit(main())
