# -*- coding: utf-8 -*-
"""G4 derivative overlay preview.

Reads the current occupancy + derivative records, computes a source-card
overlay, and writes a preview file only. It never writes back to
platform/local/card-occupancy-v0.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from tools.card_analysis import common, context_value

ROOT = Path(__file__).resolve().parents[2]
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"
DEFAULT_OUT = ROOT / "artifacts/card-analysis/derivative-overlay-preview-20261201.json"


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build():
    records, generated = context_value.load()
    items = []
    violations = []
    event_count = 0
    for card_id, record in sorted(records.items()):
        events = (record.get("derivatives") or {}).get("events") or []
        if not events:
            continue
        ledger = context_value.source_value(card_id, records=records,
                                            generated=generated, theoretical=True)
        rows = []
        for index, row in enumerate(ledger.get("events") or []):
            event_count += 1
            value = row.get("value")
            reason = row.get("unpriced_reason")
            if value is None and not reason:
                violations.append({"card_id": card_id, "event": index,
                                   "reason": "silent_null"})
            rows.append({"index": index, "kind": row.get("kind"),
                         "candidate_ids": row.get("candidate_ids") or [],
                         "value": value, "unpriced_reason": reason})
        items.append({
            "card_id": card_id,
            "legacy_included_points": ledger.get("legacy_included_points"),
            "derivative_contribution": ledger.get("derivative_contribution"),
            "combined_value": ledger.get("combined_value"),
            "combined_unpriced_reason": ledger.get("combined_unpriced_reason"),
            "priced_events": ledger.get("priced_events"),
            "events": rows,
            "applied": False,
        })
    return {
        "schema": "kdiy.derivative-overlay/1",
        "base": str(OCCUPANCY.relative_to(ROOT)),
        "base_sha256": _sha(OCCUPANCY) if OCCUPANCY.is_file() else None,
        "source_cards": len(items),
        "events": event_count,
        "violations": violations,
        "writeback": False,
        "note": "preview only; card-occupancy-v0.json is not modified",
        "items": items,
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--preview", action="store_true", default=True)
    args = parser.parse_args(argv)
    data = build()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print("DERIVATIVE_OVERLAY_PREVIEW cards=%d events=%d violations=%d out=%s"
          % (data["source_cards"], data["events"], len(data["violations"]), out))
    return 0 if not data["violations"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
