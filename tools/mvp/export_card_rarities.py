#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出卡牌稀有度（社区口径 Standard 普通 / Limited 限定 / Special 特殊 / Elite 精英）。

与 cards-index.json 分开：索引保持轻量，筛选按需合并。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

SCHEMA = 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 稀有度导出")
    parser.add_argument("--db", required=True)
    parser.add_argument("-o", "--out", required=True)
    parser.add_argument("--expect-total", type=int, default=0)
    args = parser.parse_args(argv)
    db = Path(args.db).expanduser().resolve()
    if not db.is_file():
        print("ERROR: 库不存在: %s" % db, file=sys.stderr)
        return 2
    con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    rows = con.execute("select card_id, rarity from cards order by card_id").fetchall()
    con.close()
    if args.expect_total and len(rows) != args.expect_total:
        print("ERROR: 卡数 %s != %s" % (len(rows), args.expect_total), file=sys.stderr)
        return 3
    items = {str(card_id): str(rarity or "") for card_id, rarity in rows}
    payload = {
        "schema": SCHEMA,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "官方库 cards.rarity（中文标签见 data/i18n.json#rarities，社区口径）",
        "total": len(items),
        "items": items,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("CARD_RARITIES_OK total=%d -> %s" % (len(items), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
