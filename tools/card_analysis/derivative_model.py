"""Shared structural lens for generated cards and derivative effects.

This module resolves known named outputs and records selection, delivery and
uncertainty. It does not add an uncalibrated output card's full score to its
source card. Weather is one selection operator in the same contract.
"""
from __future__ import annotations

import re
from collections import defaultdict

from . import derivative_pools


QUOTED = re.compile(r'[“「"]([^”」“「"]{1,24})[”」"]')
NAMED_DEVELOP = re.compile(r'从(?P<body>[^。；]{1,90}?)中开发\s*(?P<count>\d+)\s*张')
GENERATION_TEMPLATES = ("develop", "devdeck", "add_named", "random_add", "summon",
                        "spawn", "copy_self", "copy_unit", "copy_random", "copy_dead",
                        "copy_killed", "shuffle_named", "forecast")


def name_index(cards):
    result = defaultdict(list)
    for card in cards:
        result[str(card.get("name") or "")].append(card)
    return result


def _is_veteran(card):
    card_id = str(card.get("id") or "")
    return card_id.endswith(("_vet", "_veteran")) or any(
        str(keyword).startswith("VeteranOf:") for keyword in card.get("keywords") or [])


def _operation(text, match):
    before = text[max(0, match.start() - 28):match.start()]
    after = text[match.end():match.end() + 30]
    if re.search(r"开发\s*\d+\s*张\s*$", before):
        return "develop_counted", "hand"
    if re.search(r"开发\s*$", before):
        return "develop", "hand"
    if re.search(r"洗入(?:友方)?卡组", after) or re.search(r"加入卡组", after):
        return "shuffle_or_add_deck", "deck"
    if re.search(r"(?:洗入|加入卡组)\s*$", before):
        return "shuffle_or_add_deck", "deck"
    if "加入手牌" in after or "加入手中" in after:
        return "add_named", "hand"
    if any(word in after for word in ("加入支援阵线", "加入战场", "加入前线",
                                      "加入同一阵线", "加入相邻处", "加入本单位相邻处")):
        return "add_named", "board"
    if re.search(r"(?:转化为|转换为)\s*$", before):
        return "transform", "board"
    return None, None


def named_events(card, indexed):
    text = str(card.get("effect") or "")
    events = []
    group_spans = []
    for group in NAMED_DEVELOP.finditer(text):
        quoted = [match.group(1).strip() for match in QUOTED.finditer(group.group("body"))]
        if len(quoted) < 2:
            continue
        group_spans.append(group.span())
        choices = []
        missing = []
        for name in quoted:
            candidates = sorted(indexed.get(name, []), key=lambda row: (
                _is_veteran(row), str(row.get("id") or "")))
            if candidates:
                choices.append(candidates[0]["id"])
            else:
                missing.append(name)
        turn_start = "友方回合开始时" in text[:group.start()]
        events.append({
            "kind": "develop_named_pool", "output_name": "／".join(quoted),
            "destination": "hand", "candidate_ids": choices,
            "candidate_count": len(choices), "resolved_id": None,
            "resolution": "partial_pool" if missing else "named_pool",
            "missing_names": missing,
            "selection": ("uniform_random_one_simulator_assumption" if turn_start
                          else "show_up_to_three_then_choose_one"),
            "timing": "friendly_turn_start" if turn_start else "on_trigger",
            "quantity": int(group.group("count")), "value": None,
            "evidence": "card_text_and_sim_develop_named",
        })
    for match in QUOTED.finditer(text):
        if any(start <= match.start() < end for start, end in group_spans):
            continue
        operation, destination = _operation(text, match)
        if operation is None:
            continue
        granted_develop = (operation == "develop_counted"
                           and "使友方总部获得" in text[:match.start()]
                           and "友方首次开发时" in text[:match.start()])
        if granted_develop:
            operation = "granted_develop"
        name = match.group(1).strip()
        candidates = sorted(indexed.get(name, []), key=lambda row: (
            _is_veteran(row), str(row.get("id") or "")))
        ids = [row["id"] for row in candidates]
        # develop_counted has an explicit zero-change ambiguity refusal in the
        # simulator. NAMED-1 applies to ordinary quoted generation routes.
        ambiguous = operation == "develop_counted" and len(ids) > 1
        chosen = ids[0] if ids and not ambiguous else None
        amount = re.search(r"(?:将|开发)\s*(\d+)\s*(?:张|个)\s*$",
                           text[max(0, match.start() - 18):match.start()])
        events.append({
            "kind": operation,
            "output_name": name,
            "destination": destination,
            "candidate_ids": ids,
            "resolved_id": chosen,
            "resolution": ("ambiguous_refused" if ambiguous else
                           "missing" if not ids else
                           "simulator_assumption" if granted_develop else
                           "named_rule" if len(ids) > 1 else "unique"),
            "selection": "named_pool" if operation.startswith("develop") else "named",
            "timing": "after_first_friendly_develop_each_turn" if granted_develop else "on_trigger",
            "quantity": int(amount.group(1)) if amount else None,
            "output_play_cost": (next((row.get("cost") for row in candidates
                                       if row.get("id") == chosen), None)
                                 if destination == "hand" else 0 if destination == "board" else None),
            "value": None,
            "evidence": "card_text",
        })
    return events


def source_edges(cards, usage):
    """Only a definite in-hand route may enter the existing access-cost chain.

    Board generation, transformation, and deck shuffle have different costs
    and timing; treating them as a played card plus its source is misleading.
    """
    indexed = name_index(cards)
    edges = {}
    for card in cards:
        for event in named_events(card, indexed):
            child = event["resolved_id"]
            if (event["destination"] == "hand" and event["kind"] != "granted_develop"
                    and child and child != card["id"]
                    and not usage.get(child, {}).get("collectible", True)):
                edges.setdefault(child, []).append(card["id"])
    return edges


def describe(card, indexed, weather=None):
    events = named_events(card, indexed)
    text = str(card.get("effect") or "")
    templates = [str(item or "") for item in card.get("templates") or []]
    events.extend(derivative_pools.events_for(card, indexed))
    has_forecast = bool(weather and "forecast_source" in weather.get("roles", []))
    if has_forecast:
        from tools.sim import weather_cards
        variants = weather_cards.all_weather_cards()
        events.append({
            "kind": "forecast", "output_name": "天气变体", "destination": "hand",
            "candidate_ids": [row["id"] for row in variants],
            "candidate_count": len(variants), "resolved_id": None,
            "resolution": "direction_and_random_tier_pool",
            "selection": "choose_direction_then_one_of_three_shown_tiers",
            "timing": "next_friendly_turn_after_draw",
            "trigger": weather.get("forecast_trigger"),
            "deck_slots": 0, "max_plays_per_turn": 1,
            "value": None, "evidence": "weather_cards_R53",
        })
    if (not events and card.get("id") not in derivative_pools.NO_OUTPUT
            and any(name.startswith(GENERATION_TEMPLATES) for name in templates)):
        self_copy = any(name.startswith("copy_self") for name in templates)
        destination = ("deck" if "卡组" in text else "hand" if "手牌" in text
                       else "board" if self_copy or any(name.startswith(("summon", "spawn"))
                                                  for name in templates) else "unknown")
        events.append({
            "kind": "copy_self" if self_copy else "unresolved_generation",
            "output_name": card.get("name") if self_copy else None,
            "destination": destination,
            "candidate_ids": [card["id"]] if self_copy else [],
            "resolved_id": card["id"] if self_copy else None,
            "resolution": "self_copy" if self_copy else "pool_or_target_not_enumerated",
            "selection": "same_card" if self_copy else "depends_on_card_text_and_game_state",
            "timing": "on_trigger", "value": None,
            "evidence": "l1_template_and_card_text",
        })
    roles = list((weather or {}).get("roles") or [])
    modifiers = [role for role in roles if role in (
        "forecast_observer", "weather_cost_modifier", "weather_payoff")]
    direction_entry = "direction_entry" in roles
    if not events and not modifiers and not direction_entry:
        return None
    return {
        "schema": "kdiy.derivative-contribution/1",
        "events": events,
        "modifiers": modifiers,
        "direction_entry": direction_entry,
        "direction": (weather or {}).get("direction"),
        "payoff_directions": (weather or {}).get("payoff_directions") or [],
        "payoff_this_turn": bool((weather or {}).get("payoff_this_turn")),
        "contribution_points": None,
        "calibration": "未校准",
        "status": ("unresolved" if any(event["resolution"] in (
            "ambiguous_refused", "missing", "pool_or_target_not_enumerated",
            "state_required", "partial_pool", "delivery_conflict") for event in events)
                   else "scenario_required"),
        "value_components": ["output_utility", "selection", "trigger_frequency",
                             "delivery_delay", "hand_or_board_space", "play_cost",
                             "lifetime", "synergy"],
    }
