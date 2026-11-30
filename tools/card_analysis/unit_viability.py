# -*- coding: utf-8 -*-
"""High-cost unit viability profile (heuristic, uncalibrated).

This profile exists so the AI reasons about *any* big unit instead of repeating
one card's owner ruling. It answers three questions with card facts:

- does the unit affect the board immediately (deploy/order/damage/draw/generate)?
- does it have a meaningful positive effect at all, or is it pure stats?
- how much tempo/removal risk does its cost + operation cost + defense imply?

It is a screening heuristic, not a strength score, not a win-rate model, and it
does not override an owner_note. ``slow_deck_fit=not_qualified`` means "do not
present this as a slow-deck finisher without explaining the tempo hole".
"""
from __future__ import annotations

import re

from . import common, context_notes

UNIT_TYPES = {"infantry", "tank", "artillery", "fighter", "bomber"}
IMMEDIATE_TOKENS = ("部署", "进场", "入场", "打出", "立即", "开发", "抽牌",
                    "造成", "消灭", "召唤", "生成")
POSITIVE_EFFECT_TOKENS = ("获得", "具有", "+", "抽", "造成", "消灭", "召唤",
                          "生成", "加入", "复制", "升为", "花费", "攻击力",
                          "防御力", "治疗", "修复", "移动", "撤退", "返回",
                          "压制", "使")
NEGATIVE_STATIC_RE = re.compile(r"(无法[^。；]*|不能[^。；]*|不受[^。；]*)")


def profile(card_id, card=None, record=None, deck_counts=None):
    """Return a JSON-serializable profile, or None for cheap/non-unit cards."""
    card_id = str(card_id or "")
    try:
        catalog = common.load_catalog()
        facts = common.card_facts(catalog, card_id)
    except Exception:  # noqa: BLE001 - unknown card: no profile
        return None
    card = card or (catalog.cards.get(card_id) or {})
    card_type = str(facts.get("type") or card.get("type") or "")
    cost = facts.get("cost")
    if card_type not in UNIT_TYPES or not isinstance(cost, int) or cost < 7:
        return None
    attack = facts.get("attack")
    defense = facts.get("defense")
    operation_cost = facts.get("operation_cost")
    text = str(facts.get("text") or (record or {}).get("effect") or "")
    keywords = [str(item) for item in facts.get("attributes") or card.get("keywords") or []]
    plain = NEGATIVE_STATIC_RE.sub("", text).strip()
    immediate_impact = any(token in text for token in IMMEDIATE_TOKENS)
    meaningful_effect = bool(plain) and any(token in plain for token in POSITIVE_EFFECT_TOKENS)
    pure_stat = not meaningful_effect
    op = operation_cost if isinstance(operation_cost, int) else 0

    if pure_stat and cost >= 8 and op >= 3 and isinstance(defense, int) and defense <= 8:
        tempo_risk = "high"
    elif (pure_stat and cost >= 8 and op >= 2) or (cost >= 8 and not immediate_impact):
        tempo_risk = "medium"
    else:
        tempo_risk = "low"

    if isinstance(defense, int) and defense <= 8:
        removal_risk = "medium_high"
    elif isinstance(defense, int) and defense >= 11:
        removal_risk = "lower"
    else:
        removal_risk = "medium"
    heavy_armor = any("heavyArmor" in keyword for keyword in keywords)

    if tempo_risk == "high":
        slow_deck_fit = "not_qualified"
    elif tempo_risk == "medium" and pure_stat:
        slow_deck_fit = "questionable"
    elif tempo_risk == "medium":
        slow_deck_fit = "conditional"
    else:
        slow_deck_fit = "neutral"

    reason = (
        "%s 费 %s/%s，油费 %s；%s；%s；%s"
        % (cost, attack if attack is not None else "?",
           defense if defense is not None else "?",
           operation_cost if operation_cost is not None else "?",
           "有立即影响" if immediate_impact else "无立即影响",
           "有正向效果" if meaningful_effect else "纯身材/仅限制性文字",
           "高费空过与解场风险高" if tempo_risk == "high" else
           "高费兑现风险中等" if tempo_risk == "medium" else "高费风险较低")
    )
    if heavy_armor:
        reason += "；重甲降低部分去除风险但不等于免疫"
    return {
        "applicable": True,
        "card_id": card_id,
        "name": facts.get("name") or card.get("name"),
        "cost": cost,
        "operation_cost": operation_cost,
        "attack": attack,
        "defense": defense,
        "keywords": keywords,
        "immediate_impact": immediate_impact,
        "meaningful_effect": meaningful_effect,
        "pure_stat": pure_stat,
        "tempo_risk": tempo_risk,
        "removal_risk": removal_risk,
        "slow_deck_fit": slow_deck_fit,
        "reason": reason,
        "combo_context": context_notes.combo_context(card_id, deck_counts)
        if deck_counts is not None else None,
        "scope": "high_cost_unit_screening; not a strength score; owner_note overrides",
        "source": "heuristic_unit_viability_v1",
        "uncalibrated": True,
    }
