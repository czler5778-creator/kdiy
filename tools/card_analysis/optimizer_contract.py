# -*- coding: utf-8 -*-
"""Optimizer contracts: deterministic, valid, improving, dominated alternatives."""
from __future__ import annotations

import argparse
import json

from . import deck_optimizer, deck_review

SAMPLE = "%%38|5ChHjQp2s0zjzq;5Z6wpetFzw;5Bp1p6pczpzs;zi"
PAYLOAD = {"code": SAMPLE, "mode": "standard", "goal": "控制慢速", "max_changes": 1}


def run():
    first = deck_optimizer.optimize(dict(PAYLOAD))
    second = deck_optimizer.optimize(dict(PAYLOAD))
    checks = {}
    if first.get("status") != "ok":
        return {"ok": False, "checks": {"status": first.get("status")}}
    suggestions = first.get("suggestions") or []
    checks["has_suggestion"] = bool(suggestions)
    if not suggestions:
        return {"ok": False, "checks": checks}
    suggestion = suggestions[0]
    before_score = float((first.get("before") or {}).get("score") or 0)
    after_score = float(suggestion.get("score") or 0)
    checks["score_improves"] = after_score >= before_score
    checks["delta_positive"] = float(suggestion.get("delta") or 0) >= 0
    checks["valid"] = bool((suggestion.get("validation") or {}).get("valid"))
    checks["after_code_changes"] = suggestion.get("after_code") != (first.get("before") or {}).get("code")
    checks["deterministic"] = bool(second.get("suggestions")) and (
        second["suggestions"][0].get("after_code") == suggestion.get("after_code")
        and second["suggestions"][0].get("changes") == suggestion.get("changes")
    )
    grade_before = ((suggestion.get("deck_review") or {}).get("grade_before") or {}).get("score")
    grade_after = ((suggestion.get("deck_review") or {}).get("grade_after") or {}).get("score")
    checks["grade_not_lower"] = (grade_before is None or grade_after is None
                                  or float(grade_after) >= float(grade_before))
    primary_delta = float(suggestion.get("delta") or 0)
    alternatives = first.get("alternatives") or []
    checks["alternatives_not_better"] = all(
        float(alt.get("delta") or 0) <= primary_delta + 1e-9 for alt in alternatives)
    checks["alternatives_have_codes"] = all(bool(alt.get("after_code")) for alt in alternatives)
    # No immediate reversal: re-optimizing the suggested deck must not swap the
    # same two cards straight back.
    after_result = deck_optimizer.optimize({
        "code": suggestion.get("after_code"), "mode": "standard",
        "goal": "控制慢速", "max_changes": 1})
    after_suggestions = after_result.get("suggestions") or []
    reversed_ids = {change.get("remove", {}).get("card_id")
                    for change in (after_suggestions[0].get("changes") if after_suggestions else [])}
    added_ids = {change.get("add", {}).get("card_id") for change in suggestion.get("changes") or []}
    checks["no_immediate_cycle"] = not (reversed_ids & added_ids)
    # Applying the suggestion must not silently remove a partial-valued card.
    removed = [change.get("remove", {}).get("card_id") for change in suggestion.get("changes") or []]
    checks["removed_cards_present"] = all(bool(card_id) for card_id in removed)
    ok = all(checks.values())
    return {"ok": ok, "checks": checks,
            "before_score": before_score, "after_score": after_score,
            "primary_delta": primary_delta,
            "alternatives": len(alternatives),
            "changes": suggestion.get("changes")}


def main():
    parser = argparse.ArgumentParser()
    args = parser.parse_args()
    result = run()
    print(json.dumps(result, ensure_ascii=False, indent=1))
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
