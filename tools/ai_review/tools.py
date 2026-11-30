# -*- coding: utf-8 -*-
"""Read-only tools exposed to the AI review orchestrator.

Every tool returns a compact, JSON-serializable envelope:

    {"ok": True, "data": {...}, "error": None}
    {"ok": False, "data": None, "error": {"code": "...", "message": "..."}}

No tool writes files, calls the network, or reads secrets.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from tools.card_analysis import (common, context_value, deck_optimizer, deck_review,
                                 deck_service, unit_viability)
from desktop.theory_review import evaluate as evaluate_theory

OCCUPANCY = common.LOCAL / "card-occupancy-v0.json"
OVERLAY = common.LOCAL / "prior-overlay-v1.json"
CARD_NOTES = common.ROOT / "tools" / "card_analysis" / "card_notes.json"
MAX_TEXT = 500
UNITS = {"infantry", "tank", "artillery", "fighter", "bomber"}
_NOTES = None


class ToolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _ok(data):
    return {"ok": True, "data": data, "error": None}


def _fail(code, message):
    return {"ok": False, "data": None, "error": {"code": code, "message": str(message)[:500]}}


def _records():
    return {str(card.get("id")): card for card in common.read_json(OCCUPANCY, {}).get("cards") or []}


def _catalog():
    return common.load_catalog()


def _notes():
    global _NOTES
    if _NOTES is None:
        data = common.read_json(CARD_NOTES, {})
        _NOTES = data.get("notes") if isinstance(data, dict) else {}
    return _NOTES or {}


def owner_note(card_id):
    """Owner ruling attached to a card, or None. Read-only."""
    return _notes().get(str(card_id or ""))


def _require_text(value, name, limit=20000):
    text = str(value or "").strip()
    if not text:
        raise ToolError("INVALID_ARGUMENT", "缺少 %s" % name)
    if len(text) > limit:
        raise ToolError("INVALID_ARGUMENT", "%s 过长" % name)
    return text


def _compact_card(card, record=None):
    card_id = card.get("card_id") or card.get("id")
    try:
        details = common.card_facts(_catalog(), card_id)
    except Exception:  # noqa: BLE001 - facts are optional for non-unit cards
        details = {}
    text = str((record or {}).get("effect") or card.get("effect") or "")
    out = {
        "card_id": card_id,
        "name": card.get("name"),
        "cost": card.get("cost"),
        "type": card.get("type"),
        "nation": card.get("faction") or card.get("nation"),
        "rarity": card.get("rarity"),
        "collectible": card.get("collectible"),
        "copy_limit": (_catalog().profile.get("rules", {}).get("copy_limits", {})
                       .get(card.get("rarity"), 4)),
        "attack": details.get("attack"),
        "defense": details.get("defense"),
        "operation_cost": details.get("operation_cost"),
        "keywords": list(details.get("attributes") or []),
        "text": text[:MAX_TEXT],
    }
    note = owner_note(card_id)
    if note:
        out["owner_note"] = note
    unit_profile = unit_viability.profile(card_id, card=card, record=record)
    if unit_profile:
        out["unit_viability"] = unit_profile
    if record:
        theory = evaluate_theory(record)
        out.update({
            "theory": {
                "status": theory.get("status"),
                "band": theory.get("band"),
                "confidence": theory.get("confidence"),
                "points": theory.get("theoretical_points"),
                "included_points": theory.get("included_points"),
                "interval": theory.get("interval"),
                "assumptions": theory.get("assumption_flags") or [],
                "unpriced": theory.get("unpriced_templates") or [],
                "assumed": theory.get("assumed_templates") or [],
            },
            "components": {
                "stats": record.get("stat_points"),
                "keywords": record.get("keyword_points"),
                "effects": record.get("effect_points"),
            },
            "meta": record.get("effects_detail") or [],
            "derivatives": record.get("derivatives") or {"events": []},
        })
    return out


def get_card(card_id):
    card_id = _require_text(card_id, "card_id", 120)
    catalog = _catalog()
    card = catalog.cards.get(card_id)
    if not card:
        raise ToolError("CARD_NOT_FOUND", "未知卡牌 ID：%s" % card_id)
    return _ok(_compact_card(card, _records().get(card_id)))


def search_cards(query="", nation="", type="", cost_min=None, cost_max=None, limit=20):
    catalog = _catalog()
    text = str(query or "").lower()
    try:
        limit = max(1, min(50, int(limit or 20)))
    except (TypeError, ValueError):
        limit = 20
    out = []
    for card in catalog.cards.values():
        if not card.get("collectible"):
            continue
        if nation and str(card.get("faction") or "") != str(nation):
            continue
        if type and str(card.get("type") or "") != str(type):
            continue
        cost = card.get("cost")
        if cost_min is not None and (not isinstance(cost, int) or cost < int(cost_min)):
            continue
        if cost_max is not None and (not isinstance(cost, int) or cost > int(cost_max)):
            continue
        haystack = " ".join([str(card.get("name") or ""), str(card.get("effect") or ""),
                             str(card.get("card_id") or "")]).lower()
        if text and text not in haystack:
            continue
        out.append({"card_id": card.get("card_id"), "name": card.get("name"),
                    "cost": cost, "type": card.get("type"),
                    "nation": card.get("faction"), "rarity": card.get("rarity")})
        if len(out) >= limit:
            break
    return _ok({"items": out, "count": len(out)})


def review_card(card_id):
    card_id = _require_text(card_id, "card_id", 120)
    catalog = _catalog()
    card = catalog.cards.get(card_id)
    if not card:
        raise ToolError("CARD_NOT_FOUND", "未知卡牌 ID：%s" % card_id)
    record = _records().get(card_id)
    if not record:
        raise ToolError("CARD_NOT_REVIEWED", "卡牌缺少评审记录：%s" % card_id)
    result = _compact_card(card, record)
    records, generated = context_value.load()
    if (record.get("derivatives") or {}).get("events"):
        ledger = context_value.source_value(card_id, records=records, generated=generated,
                                            theoretical=True)
        result["derivative_context"] = {
            "scope": "theoretical_uncalibrated", "legacy_included_points": ledger["legacy_included_points"],
            "derivative_contribution": ledger["derivative_contribution"],
            "combined_value": ledger["combined_value"],
            "combined_unpriced_reason": ledger["combined_unpriced_reason"],
            "events": [{"kind": event["kind"], "value": event["value"],
                        "unpriced_reason": event["unpriced_reason"],
                        "candidate_count": len(event["candidate_ids"])}
                       for event in ledger["events"]],
        }
    return _ok(result)


def get_effect_ast(card_id):
    card_id = _require_text(card_id, "card_id", 120)
    record = _records().get(card_id)
    if not record:
        raise ToolError("CARD_NOT_REVIEWED", "卡牌缺少评审记录：%s" % card_id)
    return _ok({
        "card_id": card_id,
        "text": str(record.get("effect") or "")[:MAX_TEXT],
        "functions": record.get("effects_detail") or [],
        "derivatives": record.get("derivatives") or {"events": []},
        "confidence": record.get("confidence"),
        "unpriced": [item.get("template") for item in record.get("effects_detail") or []
                     if item.get("unpriced")],
    })


def validate_deck(code, mode="standard", goal=""):
    code = _require_text(code, "code")
    try:
        result = deck_service.analyze(code, mode, goal)
    except Exception as exc:  # noqa: BLE001 - tool boundary
        raise ToolError("DECK_INVALID", str(exc))
    return _ok({"valid": bool((result.get("validation") or {}).get("valid")),
                "validation": result.get("validation")})


def review_deck(code, mode="standard", goal=""):
    code = _require_text(code, "code")
    try:
        result = deck_review.review({"code": code, "mode": mode, "goal": goal})
    except Exception as exc:  # noqa: BLE001 - tool boundary
        raise ToolError("DECK_INVALID", str(exc))
    records, generated = context_value.load()
    axes = context_value.deck_context(result.get("cards") or [],
                                      records=records, generated=generated)
    deck_cards = []
    catalog = _catalog()
    copy_limits = catalog.profile.get("rules", {}).get("copy_limits", {})
    for card in result.get("cards") or []:
        card_id = card.get("card_id")
        rarity = (catalog.cards.get(card_id) or {}).get("rarity")
        entry = {"card_id": card_id, "name": card.get("name"),
                 "count": card.get("count"), "cost": card.get("cost"),
                 "type": card.get("type"), "rarity": rarity,
                 "copy_limit": copy_limits.get(rarity, 4),
                 "primary_role": card.get("primary_role"),
                 "roles": card.get("roles"),
                 "band": card.get("band"), "confidence": card.get("confidence")}
        record = records.get(card_id) or {}
        entry["effect"] = str(card.get("effect") or record.get("effect") or "")[:240]
        entry["meta_effects"] = [
            {"verb": meta.get("verb"), "source_template": meta.get("source_template"),
             "points": meta.get("points")}
            for meta in (record.get("meta_effects") or [])[:8]
        ]
        entry["role_detail"] = card.get("role_detail")
        if any(meta.get("source_template") == "remove_self_until_next_friendly_turn"
               for meta in (record.get("meta_effects") or [])):
            entry["temporary_return"] = "next_friendly_turn"
            entry["recurring_attack"] = True
            entry["recurring_note"] = "攻击后离场，下个友方回合回来，可反复攻击/触发"
        events = (record.get("derivatives") or {}).get("events") or []
        if events:
            entry["derivatives"] = [
                {"output_name": event.get("output_name"),
                 "card_id": event.get("resolved_id"),
                 "candidate_ids": event.get("candidate_ids") or [],
                 "destination": event.get("destination"),
                 "timing": event.get("timing"),
                 "quantity": event.get("quantity"),
                 "value": event.get("value"),
                 "status": event.get("status"),
                 "stats": {
                     "cost": ((catalog.cards.get(event.get("resolved_id")) or
                               generated.get(event.get("resolved_id")) or {}).get("cost")),
                     "attack": ((catalog.cards.get(event.get("resolved_id")) or
                                 generated.get(event.get("resolved_id")) or {}).get("attack")),
                     "defense": ((catalog.cards.get(event.get("resolved_id")) or
                                  generated.get(event.get("resolved_id")) or {}).get("defense")),
                     "type": ((catalog.cards.get(event.get("resolved_id")) or
                               generated.get(event.get("resolved_id")) or {}).get("type")),
                 },
                 "text": str(((catalog.cards.get(event.get("resolved_id")) or
                               generated.get(event.get("resolved_id")) or {}).get("effect") or
                              (catalog.cards.get(event.get("resolved_id")) or
                               generated.get(event.get("resolved_id")) or {}).get("text") or ""))[:160]}
                for event in events[:3]
            ]
        if (record.get("derivatives") or {}).get("events"):
            ledger = context_value.source_value(card_id, records=records,
                                                generated=generated, theoretical=True)
            entry["derivative_value"] = ledger.get("derivative_contribution")
            entry["derivative_combined_value"] = ledger.get("combined_value")
            entry["derivative_unpriced_reason"] = ledger.get("combined_unpriced_reason")
            entry["derivative_events"] = len(ledger.get("events") or [])
        deck_cards.append(entry)
    derivative_cards = [entry for entry in deck_cards if entry.get("derivative_events")]
    derivative_summary = {
        "cards_with_events": len(derivative_cards),
        "priced_cards": sum(1 for entry in derivative_cards
                            if entry.get("derivative_combined_value") is not None),
        "partial_cards": sum(1 for entry in derivative_cards
                             if entry.get("derivative_value") is not None
                             and entry.get("derivative_combined_value") is None),
        "unpriced_cards": sum(1 for entry in derivative_cards
                              if entry.get("derivative_value") is None),
        "scope": "theoretical_uncalibrated",
    }
    return _ok({
        "summary": result.get("summary"),
        "grade": result.get("grade"),
        "confidence": result.get("confidence"),
        "findings": result.get("findings"),
        "top_changes": result.get("top_changes"),
        "role_primary_counts": result.get("role_primary_counts"),
        "packages": result.get("packages"),
        "package_graph": result.get("package_graph"),
        "threat_coverage": result.get("threat_coverage"),
        "curve": result.get("curve"),
        "validation": result.get("validation"),
        "archetype": result.get("archetype"),
        "context_state": axes,
        "derivative_summary": derivative_summary,
        "cards": deck_cards,
    })


def get_deck_signals(code, mode="standard", goal=""):
    code = _require_text(code, "code")
    try:
        result = deck_review.review({"code": code, "mode": mode, "goal": goal})
    except Exception as exc:  # noqa: BLE001 - tool boundary
        raise ToolError("DECK_INVALID", str(exc))
    return _ok({
        "summary": result.get("summary"),
        "role_primary_counts": result.get("role_primary_counts"),
        "packages": result.get("packages"),
        "package_graph": result.get("package_graph"),
        "threat_coverage": result.get("threat_coverage"),
        "findings": [item.get("code") for item in result.get("findings") or []],
        "confidence": result.get("confidence"),
    })


def optimize_deck(code, mode="standard", goal="", max_changes=2):
    code = _require_text(code, "code")
    try:
        max_changes = max(1, min(3, int(max_changes or 2)))
    except (TypeError, ValueError):
        max_changes = 2
    try:
        result = deck_optimizer.optimize({"code": code, "mode": mode, "goal": goal,
                                          "max_changes": max_changes})
    except Exception as exc:  # noqa: BLE001 - tool boundary
        raise ToolError("OPTIMIZE_FAILED", str(exc))
    suggestions = []
    for item in (result.get("suggestions") or [])[:3]:
        suggestions.append({
            "changes": item.get("changes"),
            "after_code": item.get("after_code"),
            "delta": item.get("delta"),
            "validation": item.get("validation"),
            "deck_review": item.get("deck_review"),
        })
    return _ok({"status": result.get("status"), "suggestions": suggestions,
                "alternatives": result.get("alternatives") or [],
                "scope": result.get("scope")})


def get_prior_overlay(card_id=""):
    data = common.read_json(OVERLAY, {})
    items = data.get("items") if isinstance(data.get("items"), list) else []
    if card_id:
        items = [item for item in items if item.get("card_id") == card_id]
    return _ok({"version": data.get("version") or "", "items": items[:50],
                "count": len(items), "occupancy_modified": False})


TOOLS = {
    "get_card": get_card,
    "get_prior_overlay": get_prior_overlay,
    "search_cards": search_cards,
    "review_card": review_card,
    "review_deck": review_deck,
    "optimize_deck": optimize_deck,
    "validate_deck": validate_deck,
    "get_deck_signals": get_deck_signals,
    "get_effect_ast": get_effect_ast,
}
