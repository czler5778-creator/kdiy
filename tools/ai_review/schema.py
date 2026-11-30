# -*- coding: utf-8 -*-
"""Small schema validators shared by the AI review loop."""
from __future__ import annotations


def validate_tool_request(payload):
    if not isinstance(payload, dict) or payload.get("action") != "tool":
        return False, "not a tool request"
    if not isinstance(payload.get("tool"), str) or not payload["tool"]:
        return False, "missing tool"
    if not isinstance(payload.get("args"), dict):
        return False, "args must be an object"
    return True, ""


def validate_card_final(payload):
    if not isinstance(payload, dict):
        return False, "card review must be an object"
    if payload.get("schema") != "kdiy.ai-card-review/1":
        return False, "wrong card schema"
    if payload.get("status") != "ok":
        return False, "card review status must be ok"
    for field in ("card_id", "verdict", "function_reading", "confidence"):
        if not isinstance(payload.get(field), str) or not payload[field].strip():
            return False, "missing %s" % field
    if payload["confidence"] not in ("low", "medium", "high"):
        return False, "invalid confidence"
    if not isinstance(payload.get("evidence"), list) or len(payload["evidence"]) < 2:
        return False, "need at least two evidence entries"
    for audit in payload.get("prior_audit") or []:
        if audit.get("writeback") is not False:
            return False, "prior_audit.writeback must be false"
    return True, ""


def validate_followup(payload):
    if not isinstance(payload, dict):
        return False, "followup must be an object"
    if payload.get("schema") != "kdiy.ai-followup/1":
        return False, "wrong followup schema"
    if payload.get("status") != "ok":
        return False, "followup status must be ok"
    for field in ("answer", "confidence"):
        if not isinstance(payload.get(field), str) or not payload[field].strip():
            return False, "missing %s" % field
    if payload["confidence"] not in ("low", "medium", "high"):
        return False, "invalid confidence"
    if not isinstance(payload.get("evidence"), list):
        return False, "evidence must be a list"
    return True, ""


def validate_final(payload, require_alternatives=False):
    if not isinstance(payload, dict):
        return False, "review must be an object"
    if payload.get("schema") != "kdiy.ai-review/1":
        return False, "wrong schema"
    if payload.get("status") not in ("ok", "error"):
        return False, "wrong status"
    if payload.get("status") == "error":
        return bool(payload.get("error")), "error payload missing error"
    for field in ("verdict", "summary", "confidence"):
        if not isinstance(payload.get(field), str) or not payload[field].strip():
            return False, "missing %s" % field
    if payload["confidence"] not in ("low", "medium", "high"):
        return False, "invalid confidence"
    if not isinstance(payload.get("evidence"), list) or len(payload["evidence"]) < 2:
        return False, "need at least two evidence entries"
    if not isinstance(payload.get("proposed_changes"), list):
        return False, "proposed_changes must be a list"
    alternatives = payload.get("alternatives")
    if require_alternatives and payload.get("proposed_changes") and not alternatives:
        return False, "concrete swap requires at least one alternative with pros/cons/scenarios"
    if alternatives is not None:
        if not isinstance(alternatives, list) or len(alternatives) > 3:
            return False, "alternatives must be a list of at most 3"
        for alt in alternatives:
            if not isinstance(alt, dict):
                return False, "alternative must be an object"
            for field in ("remove", "add", "pros", "cons", "when", "keep_when"):
                if not isinstance(alt.get(field), str) or not alt[field].strip():
                    return False, "alternative missing %s" % field
    for audit in payload.get("prior_audit") or []:
        if audit.get("writeback") is not False:
            return False, "prior_audit.writeback must be false"
    return True, ""
