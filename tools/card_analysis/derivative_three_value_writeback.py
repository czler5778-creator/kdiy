# -*- coding: utf-8 -*-
"""Apply the 54 three-value preview rows as derivative metadata only.

Writes derivative_floor/expected/ceiling. Never writes combined_value,
total_points, or effects_detail: the preview value is a derivative
contribution, not a combined card value.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"
PREVIEW = ROOT / "artifacts/card-analysis/derivative-three-value-preview-20261201.json"
BACKUP_DIR = ROOT / "artifacts/card-analysis/backups"
REPORT = ROOT / "artifacts/card-analysis/derivative-three-value-writeback-report-20261201.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--preview-out", default="")
    args = parser.parse_args(argv)
    preview = json.loads(PREVIEW.read_text(encoding="utf-8"))
    items = [row for row in preview.get("items") or [] if row.get("status") == "ok"]
    if not items:
        raise SystemExit("no three-value rows to apply")
    before = sha(OCCUPANCY)
    print("THREE_VALUE_WRITEBACK_PLAN cards=%d before=%s" % (len(items), before))
    if args.preview_out:
        data = json.loads(OCCUPANCY.read_text(encoding="utf-8"))
        cards = {card["id"]: card for card in data.get("cards") or []}
        rows = []
        for row in items:
            card = cards[row["card_id"]]
            before_values = {
                "combined_value": card.get("combined_value"),
                "derivative_floor": card.get("derivative_floor"),
                "derivative_expected": card.get("derivative_expected"),
                "derivative_ceiling": card.get("derivative_ceiling"),
                "total_points": card.get("total_points"),
            }
            after_values = {
                "combined_value": card.get("combined_value"),
                "derivative_floor": row["floor"],
                "derivative_expected": row["expected"],
                "derivative_ceiling": row["ceiling"],
                "total_points": card.get("total_points"),
            }
            rows.append({"card_id": row["card_id"], "before": before_values,
                         "after": after_values,
                         "changed": before_values != after_values})
        payload = {"schema": "kdiy.derivative-three-value-writeback-preview/1",
                   "base": str(OCCUPANCY.relative_to(ROOT)).replace("\\", "/"),
                   "base_sha256": before,
                   "cards": len(rows),
                   "changed_cards": sum(1 for row in rows if row["changed"]),
                   "total_points_changed": any(
                       row["before"]["total_points"] != row["after"]["total_points"]
                       for row in rows),
                   "writeback": False,
                   "note": "preview only; occupancy is not modified",
                   "items": rows}
        out = Path(args.preview_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
        print("THREE_VALUE_WRITEBACK_PREVIEW cards=%d changed=%d total_changed=%s out=%s"
              % (payload["cards"], payload["changed_cards"],
                 payload["total_points_changed"], out))
        return 0
    if not args.apply:
        print("DRY_RUN only; pass --apply to write")
        return 0
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup = BACKUP_DIR / ("card-occupancy-v0-before-three-value-%s.json"
                           % time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(OCCUPANCY, backup)
    data = json.loads(OCCUPANCY.read_text(encoding="utf-8"))
    cards = {card["id"]: card for card in data.get("cards") or []}
    before_totals = {card_id: card.get("total_points") for card_id, card in cards.items()}
    missing = [row["card_id"] for row in items if row["card_id"] not in cards]
    if missing:
        raise SystemExit("missing cards: %s" % missing[:5])
    for row in items:
        card = cards[row["card_id"]]
        card["derivative_floor"] = row["floor"]
        card["derivative_expected"] = row["expected"]
        card["derivative_ceiling"] = row["ceiling"]
        card["derivative_model"] = row["method"]
    after_totals = {card_id: card.get("total_points") for card_id, card in cards.items()}
    if before_totals != after_totals:
        shutil.copy2(backup, OCCUPANCY)
        raise SystemExit("total_points changed; rolled back")
    fd, tmp_name = tempfile.mkstemp(prefix="occupancy-", suffix=".json",
                                    dir=str(OCCUPANCY.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
        os.replace(tmp_name, OCCUPANCY)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    after = sha(OCCUPANCY)
    report = {
        "schema": "kdiy.derivative-three-value-writeback-report/1",
        "status": "applied_three_value_metadata",
        "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "cards": len(items),
        "before_sha256": before,
        "after_sha256": after,
        "backup": str(backup.relative_to(ROOT)).replace("\\", "/"),
        "backup_sha256": sha(backup),
        "preview": str(PREVIEW.relative_to(ROOT)).replace("\\", "/"),
        "preview_sha256": sha(PREVIEW),
        "total_points_changed": False,
        "note": "metadata only: derivative floor/expected/ceiling; combined/total/effects untouched",
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    print("THREE_VALUE_WRITEBACK_OK cards=%d after=%s backup=%s"
          % (len(items), after, backup))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
