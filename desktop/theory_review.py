"""Presentation contract for the existing theoretical single-card model.

The v0 points are retained for traceability. This layer prevents missing
effects and assumed quantities from appearing as complete, high-confidence
strength estimates.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"


def evaluate(record: dict) -> dict:
    unknown = list(record.get("unknown_templates") or [])
    assumed = sorted({str(item.get("template") or "") for item in
                      record.get("effects_detail") or []
                      if item.get("default") or item.get("assumption")})
    inferred = sorted({str(item.get("template") or "") for item in
                       record.get("effects_detail") or []
                       if item.get("template") == "text_heuristic"})
    if unknown or record.get("no_l1"):
        status = "partial"
        reasons = ["存在未量化效果；已计入分数不是完整卡牌总价值"]
    elif assumed:
        status = "assumed"
        reasons = ["部分效果采用默认数量或先验值"]
    else:
        status = "decomposed"
        reasons = []
    if inferred:
        reasons.append("含卡文启发式补值")
    confidence = record.get("confidence") or "low"
    if status != "decomposed":
        confidence = "low"
    return {
        "schema": "kdiy.theory-review/1",
        "status": status,
        "score_scope": "included_components_only" if status == "partial" else "whole_card_prior",
        "theoretical_points": None if status == "partial" else record.get("total_points"),
        "included_points": record.get("total_points"),
        "band": "数据不足" if status == "partial" else record.get("band"),
        "confidence": confidence,
        "unpriced_templates": unknown,
        "assumed_templates": assumed,
        "reasons": reasons,
        "calibrated": False,
    }


def report(cards: list[dict]) -> dict:
    rows = {card["id"]: evaluate(card) for card in cards}
    return {
        "schema": "kdiy.theory-audit/1",
        "cards_total": len(rows),
        "status_counts": dict(Counter(row["status"] for row in rows.values())),
        "uncalibrated": len(rows),
        "high_confidence_capped": sum(1 for card in cards
                                      if card.get("confidence") == "high"
                                      and rows[card["id"]]["confidence"] != "high"),
        "partial_cards": [card_id for card_id, row in rows.items() if row["status"] == "partial"],
        "assumption_cards": [card_id for card_id, row in rows.items() if row["status"] == "assumed"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    cards = json.loads(OCCUPANCY.read_text(encoding="utf-8"))["cards"]
    result = report(cards)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("THEORY_REVIEW_OK total=%s partial=%s assumed=%s decomposed=%s high_capped=%s" % (
            result["cards_total"], result["status_counts"].get("partial", 0),
            result["status_counts"].get("assumed", 0),
            result["status_counts"].get("decomposed", 0),
            result["high_confidence_capped"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
