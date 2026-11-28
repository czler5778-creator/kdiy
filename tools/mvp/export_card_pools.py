#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出卡池状态（active=现役 / reserve=预备），只读官方库。

与 cards-index.json 分开：索引契约保持轻量五字段，卡池状态按需合并。
用法：
  python tools/mvp/export_card_pools.py --db <sqlite> -o desktop/data/cards-pools.json --expect-total 1646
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
    parser = argparse.ArgumentParser(description="KDIY 卡池状态导出")
    parser.add_argument("--db", required=True)
    parser.add_argument("-o", "--out", required=True)
    parser.add_argument("--expect-total", type=int, default=0)
    args = parser.parse_args(argv)
    db = Path(args.db).expanduser().resolve()
    if not db.is_file():
        print("ERROR: 库不存在: %s" % db, file=sys.stderr)
        return 2
    con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    rows = con.execute("select card_id, is_reserved from cards order by card_id").fetchall()
    con.close()
    if args.expect_total and len(rows) != args.expect_total:
        print("ERROR: 卡数 %s != %s" % (len(rows), args.expect_total), file=sys.stderr)
        return 3
    items = {str(card_id): ("reserve" if int(reserved or 0) else "active")
             for card_id, reserved in rows}
    payload = {
        "schema": SCHEMA,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "官方库 cards.is_reserved（0=现役，1=预备）",
        "total": len(items),
        "items": items,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("CARD_POOLS_OK total=%d active=%d reserve=%d -> %s" % (
        len(items), sum(1 for v in items.values() if v == "active"),
        sum(1 for v in items.values() if v == "reserve"), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
