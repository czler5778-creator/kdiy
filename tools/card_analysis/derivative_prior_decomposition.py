# -*- coding: utf-8 -*-
"""G4 read-only decomposition preview for legacy generation-prior cards.

For each of the 54 cards with combined_value=null / legacy prior not
decomposed, compute the component rewrite:

    new_effect = effect_points - generation_prior + sum(event values)
    new_total  = total_points  - generation_prior + sum(event values)

and check whether stat+keyword+new_effect == new_total and details can be
re-summed. Writes a preview only; occupancy is not modified.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.card_analysis import context_value

ROOT = Path(__file__).resolve().parents[2]
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"
OVERLAY = ROOT / "artifacts/card-analysis/derivative-overlay-preview-20261201.json"
DEFAULT_OUT = ROOT / "artifacts/card-analysis/derivative-prior-decomposition-preview-20261201.json"


def build():
    overlay = json.loads(OVERLAY.read_text(encoding="utf-8"))
    occupancy = json.loads(OCCUPANCY.read_text(encoding="utf-8"))
    cards = {card["id"]: card for card in occupancy.get("cards") or []}
    rows = []
    for item in overlay["items"]:
        if item.get("combined_unpriced_reason") != "legacy_generation_prior_not_decomposed":
            continue
        card = cards[item["card_id"]]
        details = card.get("effects_detail") or []
        generation_prior = sum(float(detail.get("points") or 0) for detail in details
                               if detail.get("class") == "summon")
        events = item.get("events") or []
        values = [event.get("value") for event in events]
        priced = all(value is not None for value in values)
        event_sum = sum(float(value) for value in values) if priced else None
        effect_points = float(card.get("effect_points") or 0)
        new_effect = round(effect_points - generation_prior + event_sum, 6) if priced else None
        new_total = round(float(card["total_points"]) - generation_prior + event_sum, 6) if priced else None
        stat_keyword = round(float(card.get("stat_points") or 0) +
                             float(card.get("keyword_points") or 0), 6)
        balanced = (priced and new_effect is not None and new_effect >= 0
                    and abs(stat_keyword + new_effect - new_total) <= 0.051)
        rows.append({
            "card_id": item["card_id"],
            "total_points": card.get("total_points"),
            "stat_points": card.get("stat_points"),
            "keyword_points": card.get("keyword_points"),
            "effect_points": card.get("effect_points"),
            "generation_prior": generation_prior,
            "event_values": values,
            "event_sum": event_sum,
            "new_effect_points": new_effect,
            "new_total_points": new_total,
            "balanced": balanced,
            "status": "balanced" if balanced else
            ("unpriced" if not priced else
             ("negative_effect" if new_effect is not None and new_effect < 0 else "mismatch")),
        })
    rows.sort(key=lambda row: abs(float(row["event_sum"] or 0)), reverse=True)
    return {
        "schema": "kdiy.derivative-prior-decomposition-preview/1",
        "base": str(OCCUPANCY.relative_to(ROOT)).replace("\\", "/"),
        "cards": len(rows),
        "balanced": sum(1 for row in rows if row["balanced"]),
        "unpriced": sum(1 for row in rows if row["status"] == "unpriced"),
        "negative_effect": sum(1 for row in rows if row["status"] == "negative_effect"),
        "mismatch": sum(1 for row in rows if row["status"] == "mismatch"),
        "writeback": False,
        "note": "read-only component preview; occupancy is not modified",
        "items": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    data = build()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print("DERIVATIVE_PRIOR_DECOMPOSITION cards=%d balanced=%d unpriced=%d negative=%d mismatch=%d out=%s"
          % (data["cards"], data["balanced"], data["unpriced"],
             data["negative_effect"], data["mismatch"], out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
