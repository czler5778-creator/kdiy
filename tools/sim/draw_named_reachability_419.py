# -*- coding: utf-8 -*-
"""W67 之外的另一条：DRAW-NAMED 三项取牌口径的**可达性枚举**（轮 419）。

背景（承接 ITEM-0091-DRAW-NAMED-UNSTATED 原文）：
  ①「抽 N 张“X”」同名多张时取牌库哪一张、取牌后是否洗切；
  ②「将 N 张“X”洗入卡组」的洗切方式；
  ③「将 N 张“X”加入手牌/支援阵线」遇**同名不同卡**时取哪一张。

本脚本不写实现，只回答一个可判定问题：**这三种歧义在真实 1646 卡池里是否可达**
（`docs/rules/ITEM-0091-牌文取牌口径.md` 的规范据此定稿）。
  · 可达 = 至少存在一张牌同时满足「触发形状」与「歧义成立条件」；
  · 不可达 = 该形状命中为空，或所有命中的具名目标在卡池里唯一且牌库最多 4 张
    （`tools/mvp/test_build.py`：count=5 被拒 ⇒ 单卡最多 4 张，故同名多张可达）。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/draw-named-reachability-419.json"
CONSUMER = ROOT / "data/provenance/consumer.json"
MAX_COPIES = 4  # tools/mvp/test_build.py: core count=5 → rejected

SHAPES = {
    "draw_named": re.compile(r'抽\s*(\d+)\s*张[“"]([^”"]+)[”"]'),
    "shuffle_named_into_deck": re.compile(r'将\s*(\d+)\s*张[“"]([^”"]+)[”"]洗入'),
    "add_named": re.compile(r'将\s*(\d+)\s*张[“"]([^”"]+)[”"]加入'),
}


def main() -> int:
    consumer = json.loads(CONSUMER.read_text(encoding="utf-8"))
    release_id = consumer["release"]
    release = json.loads((ROOT / "data/provenance/releases" / ("%s.json" % release_id)).read_text(encoding="utf-8"))
    cards = release["cards"]

    by_name: dict[str, list[str]] = {}
    for card_id, node in cards.items():
        name = ((node.get("json") or {}).get("title") or {}).get("zh-Hans")
        if name:
            by_name.setdefault(name, []).append(card_id)

    hits: dict[str, list[dict]] = {key: [] for key in SHAPES}
    missing_names: dict[str, list[str]] = {}
    for card_id in sorted(cards):
        text = (((cards[card_id].get("json") or {}).get("text") or {}).get("zh-Hans")) or ""
        if not text:
            continue
        for shape, pattern in SHAPES.items():
            for match in pattern.finditer(text):
                count, name = match.group(1), match.group(2)
                targets = sorted(by_name.get(name, []))
                if not targets:
                    missing_names.setdefault(name, []).append(card_id)
                hits[shape].append({
                    "card_id": card_id,
                    "count": int(count),
                    "named": name,
                    "target_card_ids": targets,
                    "target_count": len(targets),
                    "same_name_multi_card": len(targets) > 1,
                })

    summary = {shape: len(rows) for shape, rows in hits.items()}
    multi_card = [row for rows in hits.values() for row in rows if row["same_name_multi_card"]]
    unresolved = [row for rows in hits.values() for row in rows if row["target_count"] == 0]

    # 可达性判定
    reachable = {
        "draw_named_same_name_multi_copy": {
            "reachable": summary["draw_named"] > 0 and MAX_COPIES > 1,
            "why": "牌库允许单卡最多 %d 张（test_build 拒 count=5）；抽具名牌命中 %d 条"
                   % (MAX_COPIES, summary["draw_named"]),
        },
        "shuffle_named_into_deck_method": {
            "reachable": summary["shuffle_named_into_deck"] > 0,
            "why": "洗入形状命中 %d 条；洗切方式必须定义" % summary["shuffle_named_into_deck"],
        },
        "add_named_same_name_different_card": {
            "reachable": bool(multi_card),
            "why": "同名映射到多个卡 id 的命中 %d 条" % len(multi_card),
        },
    }
    report = {
        "result": "PASS" if not unresolved else "FAIL",
        "task": "DRAW-NAMED-reachability",
        "round": 419,
        "release": release_id,
        "cards_total": len(cards),
        "max_copies_per_card": MAX_COPIES,
        "shape_counts": summary,
        "reachable": reachable,
        "same_name_multi_card_rows": multi_card,
        "unresolved_named_rows": unresolved,
        "missing_names": {k: sorted(set(v)) for k, v in missing_names.items()},
        "hits": hits,
        "note": "本文件只证明可达性，不是规范文本；规范见 docs/rules/ITEM-0091-牌文取牌口径.md",
    }
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "hits"}, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
