#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出老兵形态对应关系（基础卡 → 老兵卡），只读官方库。

来源：cards.keywords 里的 BecomesVeteran:<vet_id>（反向 VeteranOf:<base>）。
界面把两种形态视为同一张卡：一个列表行、两张卡图、两套数值、一份分析。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 老兵形态映射导出")
    parser.add_argument("--db", required=True)
    parser.add_argument("-o", "--out", required=True)
    parser.add_argument("--expect-total", type=int, default=0)
    args = parser.parse_args(argv)
    db = Path(args.db).expanduser().resolve()
    if not db.is_file():
        print("ERROR: 库不存在: %s" % db, file=sys.stderr)
        return 2
    con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    rows = con.execute("select card_id, name_zh, keywords from cards").fetchall()
    con.close()
    ids = {str(r[0]) for r in rows}
    items = {}
    for card_id, _name, raw in rows:
        try:
            keywords = json.loads(raw or "[]")
        except ValueError:
            keywords = []
        for key in keywords if isinstance(keywords, list) else []:
            text = str(key)
            if text.startswith("BecomesVeteran:"):
                vet = text.split(":", 1)[1]
                if vet in ids:
                    items[str(card_id)] = vet
    if args.expect_total and len(items) != args.expect_total:
        print("ERROR: 老兵对 %s != %s" % (len(items), args.expect_total), file=sys.stderr)
        return 3
    payload = {
        "schema": 1,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "官方库 cards.keywords#BecomesVeteran",
        "total": len(items),
        "items": dict(sorted(items.items())),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("CARD_VETERANS_OK pairs=%d -> %s" % (len(items), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
