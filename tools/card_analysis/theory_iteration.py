"""Read-only preview for a single-card theory pricing iteration.

Rebuilds all cards in memory, compares against the selected saved snapshot,
and runs structural checks before any derived file is overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from desktop.theory_review import OCCUPANCY, report
from .ability_model import build
from .theory_consistency import audit_cards


def compare(before: list[dict], after: list[dict]) -> dict:
    old = {card["id"]: card for card in before}
    new = {card["id"]: card for card in after}
    changed = []
    for card_id in sorted(old.keys() & new.keys()):
        previous, current = old[card_id], new[card_id]
        fields = [key for key in previous.keys() | current.keys()
                  if previous.get(key) != current.get(key)]
        if fields:
            changed.append({"id": card_id, "fields": sorted(fields),
                            "old_effect_points": previous.get("effect_points"),
                            "new_effect_points": current.get("effect_points"),
                            "old_band": previous.get("band"),
                            "new_band": current.get("band")})
    return {
        "missing_ids": sorted(old.keys() - new.keys()),
        "added_ids": sorted(new.keys() - old.keys()),
        "changed_records": len(changed),
        "effect_points_changed": sum(old[c]["effect_points"] != new[c]["effect_points"]
                                     for c in old.keys() & new.keys()),
        "meta_effects_changed": sum(old[c]["meta_effects"] != new[c]["meta_effects"]
                                    for c in old.keys() & new.keys()),
        "bands_changed": sum(old[c]["band"] != new[c]["band"]
                             for c in old.keys() & new.keys()),
        "changes": changed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview a full-pool theory change without writing production data")
    parser.add_argument("--baseline", type=Path, default=OCCUPANCY)
    parser.add_argument("--out", type=Path, help="optional JSON evidence path")
    args = parser.parse_args()
    baseline_bytes = args.baseline.read_bytes()
    before = json.loads(baseline_bytes)["cards"]
    after, _ = build()
    diff = compare(before, after)
    audit = audit_cards(after)
    result = {
        "schema": "kdiy.theory-iteration/1",
        "baseline_sha256": hashlib.sha256(baseline_bytes).hexdigest(),
        "cards_total": len(after),
        "status_counts": report(after)["status_counts"],
        "structural_problems": audit["structural_problems"],
        **diff,
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("THEORY_ITERATION %s cards=%s changed=%s effect=%s meta=%s bands=%s errors=%s" % (
        "PASS" if len(after) == 1646 and not diff["missing_ids"] and
        not diff["added_ids"] and not audit["structural_problems"] else "FAIL",
        len(after), diff["changed_records"], diff["effect_points_changed"],
        diff["meta_effects_changed"], diff["bands_changed"],
        len(audit["structural_problems"])))
    return 0 if len(after) == 1646 and not diff["missing_ids"] and \
        not diff["added_ids"] and not audit["structural_problems"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
