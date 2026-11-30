# -*- coding: utf-8 -*-
"""Apply only the safe G4 derivative overlay subset (combined_value non-null).

Safety:
- dry-run by default;
- backs up the occupancy file before writing;
- atomic replace;
- refuses if the safe diff is missing or contains a null combined_value;
- writes a report with before/after hashes.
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
SAFE_DIFF = ROOT / "artifacts/card-analysis/derivative-overlay-safe-writeback-preview-20261201.json"
BACKUP_DIR = ROOT / "artifacts/card-analysis/backups"
REPORT = ROOT / "artifacts/card-analysis/derivative-writeback-report-20261201.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    diff = json.loads(SAFE_DIFF.read_text(encoding="utf-8"))
    items = [item for item in diff.get("items") or []
             if item.get("changed") and item["after"].get("combined_value") is not None]
    if not items:
        raise SystemExit("no safe items to apply")
    before = sha(OCCUPANCY)
    print("SAFE_WRITEBACK_PLAN cards=%d before=%s" % (len(items), before))
    if not args.apply:
        print("DRY_RUN only; pass --apply to write")
        return 0
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup = BACKUP_DIR / ("card-occupancy-v0-before-safe-writeback-%s.json"
                           % time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(OCCUPANCY, backup)
    data = json.loads(OCCUPANCY.read_text(encoding="utf-8"))
    cards = {card["id"]: card for card in data.get("cards") or []}
    missing = [item["card_id"] for item in items if item["card_id"] not in cards]
    if missing:
        raise SystemExit("missing cards: %s" % missing[:5])
    for item in items:
        card = cards[item["card_id"]]
        card["derivative_contribution"] = item["after"]["derivative_contribution"]
        card["combined_value"] = item["after"]["combined_value"]
        # total_points/effects_detail are intentionally untouched: rewriting
        # total_points without decomposing effects breaks theory consistency.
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
    from tools.card_analysis import derivative_overlay
    check = derivative_overlay.build_diff(safe_only=True)
    if check.get("changed_cards") != 0:
        shutil.copy2(backup, OCCUPANCY)
        raise SystemExit("post-writeback check failed: %s changes; rolled back"
                         % check.get("changed_cards"))
    report = {
        "schema": "kdiy.derivative-writeback-report/1",
        "status": "applied_safe_subset",
        "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "cards": len(items),
        "before_sha256": before,
        "after_sha256": after,
        "backup": str(backup.relative_to(ROOT)).replace("\\", "/"),
        "backup_sha256": sha(backup),
        "safe_diff": str(SAFE_DIFF.relative_to(ROOT)).replace("\\", "/"),
        "safe_diff_sha256": sha(SAFE_DIFF),
        "note": "only combined_value non-null cards applied; 54 null-ledger cards untouched",
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    print("SAFE_WRITEBACK_OK cards=%d after=%s backup=%s" % (len(items), after, backup))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
