# -*- coding: utf-8 -*-
"""Read-only audit: do the 54 three-value cards depend on pending damage cards?"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.card_analysis import context_value

ROOT = Path(__file__).resolve().parents[2]
PREVIEW = ROOT / "artifacts/card-analysis/derivative-three-value-preview-20261201.json"
DAMAGE = ROOT / "artifacts/card-analysis/damage-card-model-20261201.json"
DEFAULT_OUT = ROOT / "artifacts/card-analysis/p3-54-damage-audit-20261201.json"


def build():
    preview = json.loads(PREVIEW.read_text(encoding="utf-8"))
    damage = json.loads(DAMAGE.read_text(encoding="utf-8"))
    pending = {row["card_id"] for row in damage["items"]
               if row["status"] in ("conditional_pending", "random_pending")}
    records, _ = context_value.load()
    rows = []
    for item in preview["items"]:
        if item.get("method") in ("recurring_engine", "written_metadata"):
            rows.append({"card_id": item["card_id"], "status": item["status"],
                         "pending_dependencies": []})
            continue
        found = set()
        for event in ((records.get(item["card_id"], {}).get("derivatives") or {}).get("events") or []):
            for candidate in event.get("candidate_ids") or []:
                if candidate in pending:
                    found.add(candidate)
                for nested in ((records.get(candidate, {}) or {}).get("derivatives") or {}).get("events") or []:
                    for leaf in nested.get("candidate_ids") or []:
                        if leaf in pending:
                            found.add(leaf)
        rows.append({"card_id": item["card_id"], "status": item["status"],
                     "pending_dependencies": sorted(found)})
    with_pending = [row for row in rows if row["pending_dependencies"]]
    return {
        "schema": "kdiy.p3-damage-audit/1",
        "cards": len(rows),
        "numeric": sum(1 for row in rows if row["status"] == "ok"),
        "unpriced": sum(1 for row in rows if row["status"] != "ok"),
        "with_pending_dependencies": with_pending,
        "writeback": False,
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
    print("P3_DAMAGE_AUDIT cards=%d numeric=%d unpriced=%d pending_deps=%d out=%s"
          % (data["cards"], data["numeric"], data["unpriced"],
             len(data["with_pending_dependencies"]), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
