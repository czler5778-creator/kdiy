# -*- coding: utf-8 -*-
"""Read-only recurring-engine preview (Yank and family parameters)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "artifacts/card-analysis/recurring-engine-preview-20261201.json"

ENGINES = {
    "yank": {
        "name": "洋基周刊", "per_cycle": 2.812, "expected_cycles": 3.0,
        "trigger_probability": 0.6, "survival_probability": 0.8,
        "floor": 0.0,
        "ceiling_per_cycle": 5.0, "max_cycles": 6,
        "reason": "one Retribution per first develop; requires develop card and turns",
    },
}


def build():
    rows = []
    for card_id, config in ENGINES.items():
        expected = (config["per_cycle"] * config["expected_cycles"]
                    * config["trigger_probability"] * config["survival_probability"])
        rows.append({
            "card_id": card_id, "name": config["name"],
            "per_cycle": config["per_cycle"],
            "expected_cycles": config["expected_cycles"],
            "trigger_probability": config["trigger_probability"],
            "survival_probability": config["survival_probability"],
            "floor": config["floor"], "expected": round(expected, 6),
            "ceiling": round(config["ceiling_per_cycle"] * config["max_cycles"], 6),
            "reason": config["reason"], "writeback": False,
        })
    return {"schema": "kdiy.recurring-engine-preview/1",
            "writeback": False, "items": rows}


def main():
    data = build()
    out = Path(DEFAULT_OUT)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print("RECURRING_ENGINE_PREVIEW items=%d writeback=false out=%s"
          % (len(data["items"]), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
