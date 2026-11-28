"""Full-pool accounting checks and an exception queue for theory reviews.

Structural failures are hard errors. Large residuals and assumptions are
review candidates, not evidence that a card is objectively too strong.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter

from desktop.theory_review import OCCUPANCY, evaluate
from .pricing_semantics import COST_DELTA_TEMPLATES, cost_benefit, temporary_buff_overlap


def audit_cards(cards: list[dict]) -> dict:
    problems = []
    seen = set()
    statuses = Counter()
    review_queue = []
    for card in cards:
        card_id = str(card.get("id") or "")
        if not card_id or card_id in seen:
            problems.append({"id": card_id, "rule": "unique_nonempty_id"})
        seen.add(card_id)
        theory = evaluate(card)
        statuses[theory["status"]] += 1
        checks = (
            ("effect_subtotal", sum(part.get("points") or 0 for part in card.get("effects_detail") or []),
             card.get("effect_points")),
            ("keyword_subtotal", sum(part.get("points") or 0 for part in card.get("keywords_detail") or []),
             card.get("keyword_points")),
            ("meta_subtotal", sum(part.get("points") or 0 for part in card.get("meta_effects") or []),
             card.get("meta_points")),
            ("total_points", sum(card.get(key) or 0 for key in
                                 ("stat_points", "keyword_points", "effect_points")),
             card.get("total_points")),
            ("residual", (card.get("total_points") or 0) - (card.get("budget") or 0),
             card.get("residual")),
        )
        for rule, expected, actual in checks:
            if not isinstance(actual, (int, float)) or abs(expected - actual) > 0.021:
                problems.append({"id": card_id, "rule": rule, "expected": round(expected, 2),
                                 "actual": actual})
        if theory["status"] == "partial" and (
                theory["theoretical_points"] is not None or theory["band"] != "数据不足"):
            problems.append({"id": card_id, "rule": "partial_must_abstain"})
        if theory["status"] != "decomposed" and theory["confidence"] == "high":
            problems.append({"id": card_id, "rule": "assumptions_not_high_confidence"})
        names = [str(item.get("source_template") or "") for item in card.get("meta_effects") or []]
        if "damage_enemy_unit" in names and ({"damage_any_unit", "damage_typed"} & set(names)):
            problems.append({"id": card_id, "rule": "duplicate_damage_meta"})
        if "double_damage_vs_type" in names and "damage_multiplier_vs" in names:
            problems.append({"id": card_id, "rule": "duplicate_multiplier_meta"})
        details = card.get("effects_detail") or []
        if any(row.get("template") == "choice_premium" for row in details) and any(
                row.get("template") == "choice" and (row.get("points") or 0) != 0
                for row in details):
            problems.append({"id": card_id, "rule": "duplicate_choice_premium"})
        source_templates = [{"name": row.get("template"), "value": row.get("value")}
                            for row in details]
        for row in details:
            name = row.get("template")
            if name == "temporary_buff" and (row.get("points") or 0) > 0 and \
                    temporary_buff_overlap({"name": name, "value": row.get("value")},
                                           source_templates, str(card.get("effect") or "")):
                problems.append({"id": card_id, "rule": "duplicate_temporary_buff"})
            if name in COST_DELTA_TEMPLATES and isinstance(row.get("value"), (int, float)):
                direction = cost_benefit(row["value"], str(card.get("effect") or ""))
                if direction is None:
                    continue
                expected = round(direction[0] * 1.5, 2)
                if abs((row.get("points") or 0) - expected) > 0.021:
                    problems.append({"id": card_id, "rule": "cost_direction",
                                     "expected": expected, "actual": row.get("points")})
                if row.get("assumption") != "cost_scope_frequency_unpriced":
                    problems.append({"id": card_id, "rule": "cost_scope_must_be_assumed"})
                for meta in card.get("meta_effects") or []:
                    if meta.get("source_template") == name and meta.get("verb") == "grant_cp" and \
                            abs((meta.get("quantity") or 0) - direction[0]) > 0.021:
                        problems.append({"id": card_id, "rule": "meta_cost_direction"})
        if card.get("form") == "base" and (card.get("sample_size") or 0) >= 20:
            review_queue.append({
                "id": card_id, "name": card.get("name"),
                "status": theory["status"], "residual": card.get("residual"),
                "assumed_templates": theory["assumed_templates"],
                "unpriced_templates": theory["unpriced_templates"],
                "reason": "large_theoretical_residual",
            })
    review_queue.sort(key=lambda row: (-abs(row["residual"] or 0), row["id"]))
    return {
        "schema": "kdiy.theory-consistency/1",
        "source_sha256": hashlib.sha256(OCCUPANCY.read_bytes()).hexdigest(),
        "cards_total": len(cards),
        "status_counts": dict(statuses),
        "structural_problems": problems,
        "review_queue_top30": review_queue[:30],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    cards = json.loads(OCCUPANCY.read_text(encoding="utf-8"))["cards"]
    result = audit_cards(cards)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("THEORY_CONSISTENCY %s cards=%s errors=%s statuses=%s" % (
            "PASS" if not result["structural_problems"] else "FAIL",
            result["cards_total"], len(result["structural_problems"]), result["status_counts"]))
    return 0 if result["cards_total"] == 1646 and not result["structural_problems"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
