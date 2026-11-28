#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""K2：导出桌面只读卡牌详情（带卡文/关键词/攻防/来源）。

与 ``export_cards_index.py`` 的分工：
- 索引（cards-index.json）保持轻量，只有 id/name/set/type/nation/cost，用于列表与筛选；
- 详情（cards-detail.json）按 card_id 提供卡文与数值，供单卡/卡组六段展示。

只读官方库，不写库。字段来源：
  cards.card_id / name_zh / set / type / nation / deployment_cost /
  attack / defense / effect / keywords / source
``keywords`` 是 JSON 字符串（如 ``["ambush"]``），解析失败按空列表并记入 ``flags``；
缺失字段一律留空（界面显示「未知」），不编造。

用法：
  python tools/mvp/export_cards_detail.py --db <sqlite 绝对路径> -o desktop/data/cards-detail.json --expect-total 1646
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

SCHEMA = 1


def number(value):
    if value is None or value == "":
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    return int(num) if num.is_integer() else num


def keyword_list(value):
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()], ""
    text = (value or "").strip()
    if not text:
        return [], ""
    try:
        parsed = json.loads(text)
    except ValueError:
        return [], "keywords_not_json"
    if isinstance(parsed, list):
        return [str(item) for item in parsed if str(item).strip()], ""
    return [], "keywords_not_list"


def export(db_path, out_path, expect_total=0):
    db = Path(db_path).resolve()
    if not db.is_file():
        raise SystemExit("找不到数据库：%s" % db)
    conn = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    try:
        rows = conn.execute(
            'SELECT card_id, name_zh, "set", "type", nation, deployment_cost,'
            ' attack, defense, effect, keywords, "source" FROM cards ORDER BY card_id'
        ).fetchall()
    finally:
        conn.close()
    items = {}
    flagged = 0
    for (card_id, name, set_, type_, nation, cost, attack, defense,
         effect, keywords, source) in rows:
        key = str(card_id or "").strip()
        if not key:
            continue
        kws, flag = keyword_list(keywords)
        if flag:
            flagged += 1
        items[key] = {
            "id": key,
            "name": str(name or ""),
            "set": str(set_ or ""),
            "type": str(type_ or ""),
            "nation": str(nation or ""),
            "cost": number(cost),
            "attack": number(attack),
            "defense": number(defense),
            "text": str(effect or ""),
            "keywords": kws,
            "source": str(source or ""),
            **({"flags": [flag]} if flag else {}),
        }
    payload = {
        "schema": SCHEMA,
        "total": len(items),
        "source": db.name,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "items": items,
    }
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
                      encoding="utf-8")
    print("DETAIL_OK total=%d flagged_keywords=%d bytes=%d out=%s"
          % (len(items), flagged, target.stat().st_size, target))
    if expect_total and len(items) != expect_total:
        print("DETAIL_MISMATCH expect=%d actual=%d" % (expect_total, len(items)))
        return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="K2 卡牌详情只读导出")
    parser.add_argument("--db", required=True, help="官方库 sqlite 绝对路径（只读打开）")
    parser.add_argument("-o", "--out", default="desktop/data/cards-detail.json")
    parser.add_argument("--expect-total", type=int, default=0)
    args = parser.parse_args(argv)
    return export(args.db, args.out, args.expect_total)


if __name__ == "__main__":
    raise SystemExit(main())
