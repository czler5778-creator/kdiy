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
DEFAULT_DIFF = ROOT / "artifacts/card-analysis/derivative-overlay-writeback-preview-20261201.json"
DEFAULT_SAFE_DIFF = ROOT / "artifacts/card-analysis/derivative-overlay-safe-writeback-preview-20261201.json"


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
            "derivative_floor": ledger.get("derivative_floor"),
            "derivative_expected": ledger.get("derivative_expected"),
            "derivative_ceiling": ledger.get("derivative_ceiling"),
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


def build_diff(safe_only=False):
    overlay = build()
    occupancy = json.loads(OCCUPANCY.read_text(encoding="utf-8"))
    cards = {card["id"]: card for card in occupancy.get("cards") or []}
    items = []
    for item in overlay["items"]:
        card = cards.get(item["card_id"]) or {}
        before = {
            "derivative_contribution": card.get("derivative_contribution"),
            "combined_value": card.get("combined_value"),
            "total_points": card.get("total_points"),
        }
        after = {
            "derivative_contribution": item["derivative_contribution"],
            "combined_value": item["combined_value"],
            # Keep the legacy total; total_points is only rewritten after a
            # full component decomposition, which this overlay does not do.
            "total_points": card.get("total_points"),
        }
        if safe_only and after["combined_value"] is None:
            continue
        items.append({"card_id": item["card_id"], "before": before, "after": after,
                      "changed": before != after, "applied": False})
    changed = [item for item in items if item["changed"]]
    return {
        "schema": "kdiy.derivative-overlay-writeback-preview/1",
        "base": overlay["base"],
        "base_sha256": overlay["base_sha256"],
        "preview_sha256": _sha(DEFAULT_OUT) if DEFAULT_OUT.is_file() else None,
        "source_cards": len(items),
        "events": overlay["events"],
        "changed_cards": len(changed),
        "safe_only": safe_only,
        "writeback": False,
        "note": "diff preview only; card-occupancy-v0.json is not modified",
        "items": items,
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--diff-out", default=str(DEFAULT_DIFF))
    parser.add_argument("--preview", action="store_true", default=True)
    args = parser.parse_args(argv)
    data = build()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    diff = build_diff()
    diff_out = Path(args.diff_out)
    diff_out.parent.mkdir(parents=True, exist_ok=True)
    diff_out.write_text(json.dumps(diff, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    safe_diff = build_diff(safe_only=True)
    safe_out = Path(DEFAULT_SAFE_DIFF)
    safe_out.parent.mkdir(parents=True, exist_ok=True)
    safe_out.write_text(json.dumps(safe_diff, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    print("DERIVATIVE_OVERLAY_PREVIEW cards=%d events=%d violations=%d out=%s"
          % (data["source_cards"], data["events"], len(data["violations"]), out))
    print("DERIVATIVE_WRITEBACK_PREVIEW changed=%d writeback=false out=%s"
          % (diff["changed_cards"], diff_out))
    print("DERIVATIVE_SAFE_WRITEBACK_PREVIEW changed=%d cards=%d out=%s"
          % (safe_diff["changed_cards"], safe_diff["source_cards"], safe_out))
    return 0 if not data["violations"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
