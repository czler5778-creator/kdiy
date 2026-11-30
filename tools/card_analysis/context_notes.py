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


def combo_context(card_id, deck_counts=None):
    combos = [row for row in ((_load(COMBO_PATH) or {}).get("combos") or [])
              if row.get("card_id") == str(card_id)]
    if not combos:
        return None
    deck_counts = {str(key): int(value or 0) for key, value in (deck_counts or {}).items()}
    catalog = common.load_catalog()
    german_units = _german_units(deck_counts, catalog)
    out = []
    for combo in combos:
        requires = combo.get("requires") or {}
        required_cards = [str(item) for item in requires.get("cards") or []]
        missing = [card for card in required_cards if deck_counts.get(card, 0) <= 0]
        min_units = requires.get("german_units_min")
        width_ok = (not min_units) or german_units >= int(min_units)
        if width_ok and not missing:
            status = "active"
        elif len(missing) <= 1 and width_ok:
            status = "near"
        else:
            status = "not_active"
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
            "reason": combo.get("reason"),
            "note": combo.get("note"),
            "source": combo.get("source"),
            "unverified_mechanics": True,
        })
    return {
        "schema": "kdiy.combo-context/1",
        "card_id": str(card_id),
        "german_units_in_deck": german_units,
        "combos": out,
        "caution": "组合技为所有者报告，机制未逐项模拟；只说明组合件是否在场",
    }
