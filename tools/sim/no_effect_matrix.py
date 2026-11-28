# -*- coding: utf-8 -*-
"""W-08：无牌文（空效果）单位矩阵——93 张"白板单位"的逐卡状态与聚合读数。

用途：
  · 给完整性报告（W-23）与逐卡边界（W-16）提供"无效果＝无触发面"的可核对矩阵；
  · 作为回归的**唯一口径来源**：矩阵里每张卡必须 `supported_turn_card=True`、编译计划为 None；
  · 反例守卫：任何**有牌文**的卡不得混入矩阵。

输出：`artifacts/sim/full-pool-20261016/no-effect-matrix-349.json`（可重建、确定性）。
"""
import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

OUT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "no-effect-matrix-349.json"
UNIT_TYPES = ("infantry", "tank", "artillery", "fighter", "bomber")


def build(facts=None):
    from facts import CardFacts
    import effect_lang
    import machine_turn_support as mts
    facts = facts or CardFacts()
    units = [cid for cid in facts.catalog.cards
             if facts.get(cid).get("type") in UNIT_TYPES]
    blank_units = [cid for cid in units
                   if not (facts.get(cid).get("effect") or "").strip()]
    blank_others = [cid for cid in facts.catalog.cards
                    if facts.get(cid).get("type") not in UNIT_TYPES
                    and not (facts.get(cid).get("effect") or "").strip()
                    and (facts.get(cid).get("effect") is not None)]
    rows = []
    for cid in sorted(blank_units):
        row = facts.get(cid)
        plan = effect_lang.compile_effect(row.get("effect") or "", row.get("type"))
        rows.append({
            "card_id": cid,
            "name": row.get("name"),
            "type": row.get("type"),
            "faction": row.get("faction"),
            "cost": row.get("cost"),
            "attack": row.get("attack"),
            "defense": row.get("defense"),
            "attributes": sorted(facts.raw_attributes.get(cid, [])),
            "effect": row.get("effect") or "",
            "supported_turn_card": mts.supported_turn_card(facts, cid),
            "compiled_template": (plan or {}).get("name"),
            "verdict": mts.turn_card_verdict(facts, cid)[1],
            "scope": "无牌文＝无触发面；仅内置词条与面板数值",
        })
    matrix = {
        "schema": 1,
        "item": "ITEM-0091",
        "task": "W-08",
        "units_total": len(units),
        "no_effect_units": len(blank_units),
        "by_type": dict(Counter(r["type"] for r in rows)),
        "by_faction": dict(Counter(r["faction"] for r in rows)),
        "by_attribute": dict(Counter(a for r in rows for a in r["attributes"])),
        "supported_count": sum(1 for r in rows if r["supported_turn_card"]),
        "compiled_none_count": sum(1 for r in rows if r["compiled_template"] is None),
        "non_unit_blank_cards": sorted(blank_others),
        "rows": rows,
        "assumption": ("无牌文单位＝`effect` 为空字符串的官方单位；行为完全由兵种/面板/内置词条决定，"
                       "不产生任何触发。矩阵必须与 `machine_turn_support` 的支持面一致（同轮回归守卫）。"),
    }
    return matrix


def write(matrix=None):
    matrix = matrix or build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(matrix, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return OUT


def main():
    matrix = build()
    path = write(matrix)
    print("已写", path.relative_to(ROOT))
    print("单位 %d｜无牌文 %d｜支持 %d｜编译 None %d" % (
        matrix["units_total"], matrix["no_effect_units"],
        matrix["supported_count"], matrix["compiled_none_count"]))
    print("兵种:", matrix["by_type"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
