# -*- coding: utf-8 -*-
"""Inventory damage-card scopes before building the unified damage model.

Read-only: classifies card text, never changes occupancy.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from tools.card_analysis import common

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "artifacts/card-analysis/damage-card-inventory-20261201.json"

RULES = [
    ("random_all_targets", r"随机分配至所有敌方目标"),
    ("all_type_choice", r"对所有陆军\s*或\s*空军造成"),
    ("all_targets", r"对所有(?:敌方)?目标造成"),    ("all_units", r"对(?:敌方)?(?:前线|支援阵线)?所有(?:敌方)?单位造成"),
    ("all_ground", r"对所有陆军造成"),
    ("all_air", r"对所有空军造成"),
    ("single_target", r"对(?:敌方[^，。]*?)?\s*1\s*个(?:敌方)?目标造成"),
    ("single_unit", r"对\s*(?:敌方)?\s*(?:前线|支援阵线)?\s*1\s*个(?:敌方)?(?:单位|陆军|空军|坦克|步兵|炮兵)造成"),
    ("hq", r"对\s*(?:敌方)?\s*(?:1\s*个)?\s*总部造成"),
]


def classify(text):
    for label, pattern in RULES:
        if re.search(pattern, text):
            return label
    if "造成" not in text:
        return None
    if "等同于" in text:
        return "variable_damage"
    if any(token in text for token in ("造成的伤害", "造成的对战伤害", "改为造成", "翻倍", "双倍")):
        return "damage_modifier"
    if "友方总部" in text:
        return "self_damage"
    if "若" in text:
        return "conditional_damage"
    if "攻击时" in text or "部署：" in text:
        return "trigger_damage"
    return "other_damage"


def build():
    catalog = common.load_catalog()
    counts = Counter()
    rows = []
    for card_id, card in catalog.cards.items():
        text = str(card.get("effect") or "")
        scope = classify(text)
        if not scope:
            continue
        counts[scope] += 1
        rows.append({"card_id": card_id, "name": card.get("name"),
                     "cost": card.get("cost"), "scope": scope, "text": text})
    return {
        "schema": "kdiy.damage-card-inventory/1",
        "counts": dict(sorted(counts.items())),
        "total": len(rows),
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
    print("DAMAGE_INVENTORY total=%d counts=%s out=%s"
          % (data["total"], data["counts"], out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
