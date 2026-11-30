# -*- coding: utf-8 -*-
"""Read-only disposition ledger for pending damage cards."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "artifacts/card-analysis/damage-card-model-20261201.json"
DEFAULT_OUT = ROOT / "artifacts/card-analysis/damage-pending-ledger-20261201.json"


def classify(item):
    text = item["text"]
    status = item["status"]
    if status == "random_pending":
        return "random_variable"
    if "等同于" in text or re.search(r"造成\s*\d+\s*-\s*\d+\s*点伤害", text):
        return "variable_expression"
    if re.search(r"造成\s*\d+\s*点伤害", text) and any(
            token in text for token in ("每", "时", "亡计", "被攻击")):
        return "trigger_rate"
    if "若" in text and re.search(r"造成\s*\d+\s*点伤害", text):
        return "conditional_probability"
    if re.search(r"造成\s*\d+\s*点伤害", text):
        return "target_ambiguous"
    if any(token in text for token in ("获得", "撤退", "指向", "消灭对", "使其")):
        return "non_damage_effect"
    return "other"


def build():
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    rows = []
    for item in model["items"]:
        if item["status"] not in ("conditional_pending", "random_pending"):
            continue
        category = classify(item)
        rows.append({"card_id": item["card_id"], "name": item["name"],
                     "scope": item["scope"], "status": item["status"],
                     "category": category, "text": item["text"],
                     "action": {
                         "variable_expression": "collect_expression_range",
                         "trigger_rate": "estimate_trigger_frequency",
                         "conditional_probability": "estimate_condition_probability",
                         "target_ambiguous": "resolve_target_scope",
                         "non_damage_effect": "exclude_from_damage_model",
                         "random_variable": "collect_random_range",
                         "other": "manual_review",
                     }[category]})
    return {
        "schema": "kdiy.damage-pending-ledger/1",
        "count": len(rows),
        "categories": dict(sorted(Counter(row["category"] for row in rows).items())),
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
    print("DAMAGE_PENDING_LEDGER pending=%d categories=%s out=%s"
          % (data["count"], data["categories"], out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
