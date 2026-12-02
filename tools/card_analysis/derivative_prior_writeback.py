# -*- coding: utf-8 -*-
"""Write verified legacy-prior decompositions as combined_value only.

A row is eligible only when:
  new_total == current context_value.card_value (<=0.001)
and the decomposition status is balanced.
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from tools.card_analysis import context_value

ROOT = Path(__file__).resolve().parents[2]
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"
DECOMP = ROOT / "artifacts/card-analysis/derivative-prior-decomposition-preview-20261201.json"
DEFAULT_PREVIEW = ROOT / "artifacts/card-analysis/derivative-prior-writeback-preview-20261202.json"
DEFAULT_REPORT = ROOT / "artifacts/card-analysis/derivative-prior-writeback-report-20261202.json"


def _sha(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build():
    decomp = json.loads(DECOMP.read_text(encoding="utf-8"))
    occupancy = json.loads(OCCUPANCY.read_text(encoding="utf-8"))
    cards = {card["id"]: card for card in occupancy.get("cards") or []}
    records, generated = context_value.load()
    eligible, held = [], []
    recurring_ids = {"yank"}
    for row in decomp.get("items") or []:
        if row.get("status") != "balanced":
            held.append({"card_id": row["card_id"], "reason": row["status"]})
            continue
        if row["card_id"] in recurring_ids:
            held.append({"card_id": row["card_id"], "reason": "recurring_engine"})
            continue
        card = cards.get(row["card_id"])
        if card is None:
            held.append({"card_id": row["card_id"], "reason": "missing_card"})
            continue
        current = context_value.card_value(
            row["card_id"], records=records, generated=generated,
            theoretical=True).get("value")
        target = float(row["new_total_points"])
        if current is None or abs(float(current) - target) > 0.001:
            held.append({"card_id": row["card_id"],
                         "reason": "partial_theory_prior" if current is None else "value_mismatch",
                         "current": current, "target": target})
            continue
        eligible.append({"card_id": row["card_id"],
                         "before_combined": card.get("combined_value"),
                         "after_combined": target,
                         "total_points": card.get("total_points"),
                         "effect_points": card.get("effect_points"),
                         "generation_prior": row.get("generation_prior"),
                         "event_sum": row.get("event_sum")})
    return {"schema": "kdiy.derivative-prior-writeback-preview/1",
            "base_sha256": _sha(OCCUPANCY),
            "eligible": len(eligible), "held": len(held),
            "writeback": False, "items": eligible, "held_items": held}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--preview-out", default=str(DEFAULT_PREVIEW))
    args = parser.parse_args(argv)
    data = build()
    out = Path(args.preview_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print("PRIOR_WRITEBACK eligible=%d held=%d out=%s"
          % (data["eligible"], data["held"], out))
    if not args.apply:
        return 0
    if not data["items"]:
        raise SystemExit("no eligible rows")
    backup = OCCUPANCY.with_name("card-occupancy-v0-before-prior-20261202.json")
    shutil.copy2(OCCUPANCY, backup)
    before = _sha(OCCUPANCY)
    raw = json.loads(OCCUPANCY.read_text(encoding="utf-8"))
    cards = {card["id"]: card for card in raw.get("cards") or []}
    before_totals = {cid: card.get("total_points") for cid, card in cards.items()}
    for row in data["items"]:
        card = cards[row["card_id"]]
        card["combined_value"] = row["after_combined"]
        card["derivative_model"] = "prior_decomposition"
    after_totals = {cid: card.get("total_points") for cid, card in cards.items()}
    if before_totals != after_totals:
        shutil.copy2(backup, OCCUPANCY)
        raise SystemExit("total_points changed; rolled back")
    fd, tmp = tempfile.mkstemp(prefix="occupancy-", suffix=".json", dir=str(OCCUPANCY.parent))
    try:
        with open(fd, "w", encoding="utf-8") as fh:
            json.dump(raw, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        Path(tmp).replace(OCCUPANCY)
    except Exception:
        if Path(tmp).exists():
            Path(tmp).unlink()
        shutil.copy2(backup, OCCUPANCY)
        raise
    after = _sha(OCCUPANCY)
    report = {"schema": "kdiy.derivative-prior-writeback-report/1",
              "status": "applied_prior_decomposition",
              "cards": len(data["items"]), "held": data["held"],
              "before_sha256": before, "after_sha256": after,
              "backup": str(backup.relative_to(ROOT)).replace("\\", "/"),
              "total_points_changed": False,
              "writeback": True,
              "note": "combined_value=new_total; total/effect/derivative_contribution untouched"}
    Path(DEFAULT_REPORT).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                                    encoding="utf-8")
    print("PRIOR_WRITEBACK_OK cards=%d before=%s after=%s" % (len(data["items"]), before, after))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
