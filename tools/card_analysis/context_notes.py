# -*- coding: utf-8 -*-
"""Deck-context helpers: main-nation prior and owner-reported combos.

These are context labels, not verdicts. A combo is ``active`` when its core
pieces are in the current deck (or the required board width is met), ``near``
when one core piece is missing, and ``not_active`` otherwise. Card mechanics are
owner-reported and not simulated here.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import common

ROOT = common.ROOT
COMBO_PATH = ROOT / "tools" / "card_analysis" / "combo_notes.json"
NATION_PATH = ROOT / "tools" / "card_analysis" / "nation_profiles.json"
_CACHE = {}


def _load(path):
    key = str(path)
    if key not in _CACHE:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        _CACHE[key] = data
    return _CACHE[key]


def nation_context(main, ally=""):
    profiles = (_load(NATION_PATH) or {}).get("profiles") or {}
    def item(name):
        row = profiles.get(str(name)) if name else None
        if not row:
            return None
        return {"nation": name, **row}
    return {
        "schema": "kdiy.nation-context/1",
        "main": item(main),
        "ally": item(ally),
        "caution": "主国倾向只是先验；以卡组证据和组合件为准，不按国籍一刀切",
    }


def _german_units(deck_counts, catalog):
    total = 0
    for card_id, count in (deck_counts or {}).items():
        try:
            facts = common.card_facts(catalog, card_id)
        except Exception:  # noqa: BLE001
            continue
        if (facts.get("nation") or facts.get("faction")) == "Germany" and facts.get("type") in (
                "infantry", "tank", "artillery", "fighter", "bomber"):
            total += int(count or 0)
    return total


def board_width_context(deck_counts=None):
    """Heuristic: can this deck actually put and keep bodies on board?

    Unit count alone is not enough (ramp/control decks can hold many units but
    not stabilize a wide board). Cheap units, cheap ratio and token/buff sources
    are counted explicitly; the result is a screening label, not a win rate.
    """
    deck_counts = {str(key): int(value or 0) for key, value in (deck_counts or {}).items()}
    catalog = common.load_catalog()
    units = cheap = token_sources = buff_sources = 0
    for card_id, count in deck_counts.items():
        try:
            facts = common.card_facts(catalog, card_id)
        except Exception:  # noqa: BLE001
            continue
        card_type = facts.get("type")
        text = str(facts.get("text") or "")
        cost = facts.get("cost") if isinstance(facts.get("cost"), int) else 0
        if card_type in ("infantry", "tank", "artillery", "fighter", "bomber"):
            units += count
            if cost <= 3:
                cheap += count
            if any(token in text for token in ("+1", "+2", "+3", "获得")):
                buff_sources += count
        if any(token in text for token in ("召唤", "生成", "加入", "复制", "开发")):
            token_sources += count
    ratio = round(cheap / units, 3) if units else 0.0
    score = 0
    score += 1 if units >= 24 else 0
    score += 1 if cheap >= 20 else 0
    score += 1 if ratio >= 0.65 else 0
    score += 1 if (token_sources >= 5 or buff_sources >= 8) else 0
    category = "strong" if score >= 3 else "medium" if score == 2 else "weak"
    reasons = []
    if units < 24:
        reasons.append("单位数不足")
    if cheap < 20:
        reasons.append("低费单位不足")
    if ratio < 0.65:
        reasons.append("低费单位占比不足")
    if token_sources < 5 and buff_sources < 8:
        reasons.append("缺少铺场产出或群体增益")
    return {
        "schema": "kdiy.board-width/1",
        "category": category,
        "score": score,
        "max_score": 4,
        "units": units,
        "cheap_units": cheap,
        "cheap_ratio": ratio,
        "token_sources": token_sources,
        "buff_sources": buff_sources,
        "reason": "、".join(reasons) if reasons else "单位数/低费/产出/增益足以支撑铺场",
        "scope": "heuristic board-width screening; not a win rate",
        "uncalibrated": True,
    }


def combo_context(card_id, deck_counts=None):
    combos = [row for row in ((_load(COMBO_PATH) or {}).get("combos") or [])
              if row.get("card_id") == str(card_id)]
    if not combos:
        return None
    deck_counts = {str(key): int(value or 0) for key, value in (deck_counts or {}).items()}
    catalog = common.load_catalog()
    german_units = _german_units(deck_counts, catalog)
    width = board_width_context(deck_counts)
    out = []
    for combo in combos:
        requires = combo.get("requires") or {}
        required_cards = [str(item) for item in requires.get("cards") or []]
        missing = [card for card in required_cards if deck_counts.get(card, 0) <= 0]
        min_units = requires.get("german_units_min")
        units_ok = (not min_units) or german_units >= int(min_units)
        required_width = requires.get("board_width")
        width_ok = (not required_width) or width["category"] == required_width
        if units_ok and width_ok and not missing:
            status = "active"
        elif len(missing) <= 1 and units_ok and width_ok:
            status = "near"
        else:
            status = "not_active"
        reason = combo.get("reason")
        if not width_ok:
            reason = "%s；当前卡组宽度=%s（%s），不能稳定铺场" % (
                reason, width["category"], width["reason"])
        elif not units_ok:
            reason = "%s；当前德国单位数=%d，未达到 %s" % (
                reason, german_units, min_units)
        optional = [str(item) for item in combo.get("optional") or []]
        out.append({
            "id": combo.get("id"),
            "name": combo.get("name"),
            "role": combo.get("role"),
            "status": status,
            "requires": requires,
            "required_present": [card for card in required_cards if card not in missing],
            "missing": missing,
            "optional_present": [card for card in optional if deck_counts.get(card, 0) > 0],
            "optional_missing": [card for card in optional if deck_counts.get(card, 0) <= 0],
            "reason": reason,
            "note": combo.get("note"),
            "source": combo.get("source"),
            "unverified_mechanics": True,
        })
    return {
        "schema": "kdiy.combo-context/1",
        "card_id": str(card_id),
        "german_units_in_deck": german_units,
        "board_width": width,
        "combos": out,
        "caution": "组合技为所有者报告，机制未逐项模拟；只说明组合件与卡组宽度是否匹配",
    }
