#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出桌面只读卡图地址（card_id → thumb/image 相对路径）。

只读官方库 ``cards.raw_json`` 里的 ``thumbUrl`` / ``imageUrl``，不下载图片、不写库。
界面按 ``base + 相对路径`` 直接加载；加载失败由前端显示占位，不编造卡图。

用法：
  python tools/mvp/export_card_images.py --db <sqlite 绝对路径> \
      -o desktop/data/cards-images.json --expect-total 1646
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

SCHEMA = 1
BASE = "https://www.kards.com"


def rel_url(raw, key):
    """从 raw_json 里取相对地址；只接受 /images/ 开头的站内路径。"""
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return ""
    value = data.get(key)
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if value.startswith("http://") or value.startswith("https://"):
        return value
    if value.startswith("/images/"):
        return value
    return ""


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 卡图地址导出")
    parser.add_argument("--db", required=True, help="官方库 sqlite 路径（只读）")
    parser.add_argument("-o", "--out", required=True, help="输出 JSON 路径")
    parser.add_argument("--expect-total", type=int, default=0, help="校验卡数（可选）")
    args = parser.parse_args(argv)

    db = Path(args.db).expanduser().resolve()
    if not db.is_file():
        print("ERROR: 库不存在: %s" % db, file=sys.stderr)
        return 2
    con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    rows = con.execute("select card_id, raw_json from cards order by card_id").fetchall()
    con.close()
    if args.expect_total and len(rows) != args.expect_total:
        print("ERROR: 卡数 %s != %s" % (len(rows), args.expect_total), file=sys.stderr)
        return 3

    items = {}
    missing = 0
    for card_id, raw in rows:
        thumb = rel_url(raw, "thumbUrl")
        image = rel_url(raw, "imageUrl")
        if not thumb and not image:
            missing += 1
        items[str(card_id)] = {"thumb": thumb, "image": image}

    payload = {
        "schema": SCHEMA,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "官方库 cards.raw_json（thumbUrl / imageUrl）",
        "base": BASE,
        "total": len(items),
        "missing": missing,
        "items": items,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("CARD_IMAGES_OK total=%d missing=%d -> %s" % (len(items), missing, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
