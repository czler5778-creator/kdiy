# -*- coding: utf-8 -*-
"""Merge variable-scenario rows into the damage model (read-only)."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "artifacts/card-analysis/damage-card-model-20261201.json"
VARIABLE = ROOT / "artifacts/card-analysis/damage-variable-scenarios-20261201.json"
RANDOM = ROOT / "artifacts/card-analysis/damage-random-variable-scenarios-20261201.json"
DEFAULT_OUT = ROOT / "artifacts/card-analysis/damage-card-model-merged-20261201.json"


def build():
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    variable = json.loads(VARIABLE.read_text(encoding="utf-8"))
    scenarios = {row["card_id"]: row for row in variable.get("items") or []}
    random_rows = {}
    if RANDOM.is_file():
        random_rows = {row["card_id"]: row for row in
                       json.loads(RANDOM.read_text(encoding="utf-8")).get("items") or []}
    rows = []
    for row in model["items"]:
        scenario = scenarios.get(row["card_id"])
        if scenario and row["status"] == "conditional_pending":
            rows.append({**row, "status": "variable_scenario",
                         "variable": scenario["variable"],
                         "assumption": scenario["assumption"],
                         "floor": scenario["floor"],
                         "expected": scenario["expected"],
                         "ceiling": scenario["ceiling"],
                         "note": "variable scenario; assumptions explicit and uncalibrated"})
            continue
        random_row = random_rows.get(row["card_id"])
        if random_row and row["status"] == "random_pending":
            rows.append({**row, "status": "random_scenario",
                         "variable": random_row["variable"],
                         "floor": random_row["floor"],
                         "expected": random_row["expected"],
                         "ceiling": random_row["ceiling"],
                         "note": "random scenario; assumptions explicit and uncalibrated"})
            continue
        rows.append(row)
    counts = Counter(row["status"] for row in rows)
    return {
        "schema": "kdiy.damage-card-model-merged/1",
        "counts": dict(sorted(counts.items())),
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
    print("DAMAGE_MODEL_MERGED counts=%s writeback=false out=%s"
          % (data["counts"], out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
