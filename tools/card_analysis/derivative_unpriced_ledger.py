# -*- coding: utf-8 -*-
"""G4 unpriced disposition ledger.

For every source card whose combined_value is null, record an explicit
category/reason/action. This is a ledger, not a numeric estimate.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OVERLAY = ROOT / "artifacts/card-analysis/derivative-overlay-preview-20261201.json"
DEFAULT_OUT = ROOT / "artifacts/card-analysis/derivative-unpriced-ledger-20261201.json"


def build():
    overlay = json.loads(OVERLAY.read_text(encoding="utf-8"))
    rows = []
    for item in overlay["items"]:
        if item.get("combined_value") is not None:
            continue
        reason = item.get("combined_unpriced_reason")
        events = item.get("events") or []
        event_reasons = sorted({event.get("unpriced_reason")
                                for event in events if event.get("unpriced_reason")})
        if reason == "legacy_generation_prior_not_decomposed":
            category = "legacy_prior_not_decomposed"
            action = "decompose_generation_prior"
        elif reason == "event_unpriced":
            category = "event_unpriced"
            action = "add_scenario_or_accept_explicit"
        else:
            category = "unknown"
            action = "manual_review"
        rows.append({
            "card_id": item["card_id"],
            "category": category,
            "reason": reason,
            "event_reasons": event_reasons,
            "derivative_contribution": item.get("derivative_contribution"),
            "events": [{"kind": event.get("kind"), "value": event.get("value"),
                         "unpriced_reason": event.get("unpriced_reason")}
                        for event in events],
            "action": action,
            "applied": False,
        })
    return {
        "schema": "kdiy.derivative-unpriced-ledger/1",
        "source_overlay": str(OVERLAY.relative_to(ROOT)).replace("\\", "/"),
        "counts": {
            "source_cards": len(overlay["items"]),
            "applied_combined": sum(1 for item in overlay["items"]
                                    if item.get("combined_value") is not None),
            "unpriced": len(rows),
            "legacy_prior": sum(1 for row in rows
                                if row["category"] == "legacy_prior_not_decomposed"),
            "event_unpriced": sum(1 for row in rows
                                  if row["category"] == "event_unpriced"),
        },
        "event_reason_counts": dict(sorted(Counter(
            reason for row in rows for reason in row["event_reasons"]).items())),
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
    print("DERIVATIVE_UNPRICED_LEDGER unpriced=%d legacy=%d event=%d out=%s"
          % (data["counts"]["unpriced"], data["counts"]["legacy_prior"],
             data["counts"]["event_unpriced"], out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
