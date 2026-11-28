#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出“可衍生卡”关系：来源卡 → 它能在卡文中明确生成/加入手牌的卡。

只认卡文里带引号的卡名（如“合成机油”）；通用“开发 1 张某类牌”无法映射，不导出。
单卡卡图显示可衍生卡；卡组卡图只显示最初的那张。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_GLOB = "data/cards/official-*.sqlite3"


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 衍生卡关系导出")
    parser.add_argument("--db", default="")
    parser.add_argument("-o", "--out", default=str(ROOT / "desktop/data/cards-derived.json"))
    args = parser.parse_args(argv)
    db = Path(args.db) if args.db else sorted(ROOT.glob(DB_GLOB))[0]
    con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    rows = con.execute("select card_id, name_zh, effect from cards").fetchall()
    con.close()
    name_to_id = {str(name): str(cid) for cid, name, _ in rows}
    items = {}
    for cid, _name, effect in rows:
        text = str(effect or "")
        if not any(token in text for token in ("抉择", "开发", "加入手牌", "加入手中", "加入支援阵线")):
            continue
        children = []
        for name in __import__("re").findall(r"[“\"「]([^”\"」]+)[”\"」]", text):
            child = name_to_id.get(name)
            if child and child != cid and child not in [c["id"] for c in children]:
                children.append({"id": child, "name": name})
        if children:
            items[str(cid)] = children
    payload = {
        "schema": "kdiy.derived/1",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total_sources": len(items),
        "total_children": sum(len(v) for v in items.values()),
        "items": dict(sorted(items.items())),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # 根卡映射：衍生卡不能被当成“可独立存在”的主卡
    usage_path = ROOT / "platform/local/card-usage.json"
    try:
        usage = json.loads(usage_path.read_text(encoding="utf-8"))["items"]
    except (OSError, ValueError, KeyError):
        usage = {}
    parents = {}
    for source, children in items.items():
        for child in children:
            parents.setdefault(child["id"], []).append(source)
    roots = {}
    for cid in name_to_id.values():
        if usage.get(cid, {}).get("collectible", True):
            roots[cid] = {"root": cid, "chain": []}
            continue
        chain = []
        current = cid
        seen = set()
        while current not in seen:
            seen.add(current)
            options = parents.get(current) or []
            if not options:
                break
            parent = options[0]
            chain.append(parent)
            if usage.get(parent, {}).get("collectible", True):
                break
            current = parent
        root = chain[-1] if chain and usage.get(chain[-1], {}).get("collectible", True) else cid
        roots[cid] = {"root": root, "chain": chain}
    roots_payload = {
        "schema": "kdiy.roots/1",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total": len(roots),
        "items": dict(sorted(roots.items())),
    }
    roots_out = ROOT / "desktop/data/cards-roots.json"
    roots_out.write_text(json.dumps(roots_payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("CARD_DERIVED_OK sources=%d children=%d roots=%d -> %s" % (
        payload["total_sources"], payload["total_children"], len(roots), out))


if __name__ == "__main__":
    main()
