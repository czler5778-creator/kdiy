#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出官方卡的可用性：collectible / reserved / only_spawnable。

用途：
  - 卡牌库只列“可独立存在”的卡（可构筑＝collectible；衍生卡/老兵形态不可构筑）；
  - 衍生卡/令牌只从单卡“可衍生”区进入，不再单独占一行。

2026-12-02 修正：`OnlySpawnable` 属性同时出现在 44 张老兵单位的基础卡上
（指向其“老兵形态”），不能据此判定可独立存在。可构筑资格只认官方构筑器
列表（collectible / showSpawnables=false，1517 张）；只有不可构筑的卡才可
标为 only_spawnable，否则卡牌库会漏掉这 44 张基础卡。
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/mvp"), str(ROOT / "tools/provenance")]

from engine import Catalog  # noqa: E402

DB_GLOB = "data/cards/official-*.sqlite3"


def main():
    catalog = Catalog()
    db = sorted(ROOT.glob(DB_GLOB))[0]
    con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    keywords = dict(con.execute("select card_id, keywords from cards").fetchall())
    con.close()
    items = {}
    for card_id in catalog.cards:
        details = catalog.official_details(card_id)
        raw = keywords.get(card_id) or ""
        collectible = bool(details.get("collectible"))
        items[card_id] = {
            "collectible": collectible,
            "reserved": bool(details.get("reserved")),
            # 可独立存在 ＝ 可构筑（官方列表）；不可构筑的卡才只能由效果生成/晋升
            "only_spawnable": not collectible,
        }
    payload = {
        "schema": "kdiy.card-usage/1",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "game_version": catalog.profile.get("game_version"),
        "total": len(items),
        "items": items,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=1) + "\n"
    for rel in ("desktop/data/cards-usage.json", "platform/local/card-usage.json"):
        out = ROOT / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    visible = sum(1 for v in items.values() if v["collectible"] and not v["only_spawnable"])
    print("CARD_USAGE_OK total=%d collectible=%d visible=%d -> desktop/data + platform/local" % (
        len(items), sum(1 for v in items.values() if v["collectible"]), visible))


if __name__ == "__main__":
    main()
