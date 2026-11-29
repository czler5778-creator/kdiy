#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出具名衍生关系：来源卡 → 卡文明确指向的候选卡。

只认卡文里带引号的卡名及具名开发组；可筛选的通用池在单卡
`derivatives` 中呈现，避免把全部合格候选误当作确定的图谱边。
单卡卡图显示可衍生卡；卡组卡图只显示最初的那张。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import deque
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_GLOB = "data/cards/official-*.sqlite3"
sys.path.insert(0, str(ROOT))
from tools.card_analysis import derivative_model


def build_payloads(cards, usage, generated_at=None):
    generated_at = generated_at or datetime.now().astimezone().isoformat(timespec="seconds")
    indexed = derivative_model.name_index(cards)
    by_id = {row["id"]: row for row in cards}
    items = {}
    unresolved = {}
    for card in cards:
        cid = card["id"]
        children = []
        for event in derivative_model.named_events(card, indexed):
            if event["kind"] == "develop_named_pool":
                for option in event["candidate_ids"]:
                    if option != cid and option not in [c["id"] for c in children]:
                        children.append({"id": option, "name": by_id[option]["name"],
                                         "kind": event["kind"], "resolution": event["resolution"]})
                if event["missing_names"]:
                    unresolved.setdefault(cid, []).append({
                        "name": event["output_name"], "kind": event["kind"],
                        "reason": "partial_pool", "missing_names": event["missing_names"],
                        "candidate_ids": event["candidate_ids"]})
                continue
            child = event["resolved_id"]
            if child and child != cid and child not in [c["id"] for c in children]:
                children.append({"id": child, "name": event["output_name"],
                                 "kind": event["kind"], "resolution": event["resolution"]})
            elif event["resolution"] in ("missing", "ambiguous_refused"):
                unresolved.setdefault(cid, []).append({
                    "name": event["output_name"], "kind": event["kind"],
                    "reason": event["resolution"], "candidate_ids": event["candidate_ids"]})
        if children:
            items[str(cid)] = children
    payload = {
        "schema": "kdiy.derived/1",
        "generated_at": generated_at,
        "total_sources": len(items),
        "total_children": sum(len(v) for v in items.values()),
        "unresolved": dict(sorted(unresolved.items())),
        "items": dict(sorted(items.items())),
    }
    # A card can have multiple possible sources. Pick the shortest path to a
    # collectible root; never call an arbitrary first parent the only root.
    parents = {}
    for source, children in items.items():
        for child in children:
            parents.setdefault(child["id"], []).append(source)
    roots = {}
    for card in cards:
        cid = card["id"]
        if usage.get(cid, {}).get("collectible", True):
            roots[cid] = {"root": cid, "chain": []}
            continue
        queue = deque([(cid, [])])
        seen = {cid}
        path = []
        while queue:
            current, chain = queue.popleft()
            for parent in sorted(parents.get(current) or []):
                if parent in seen:
                    continue
                next_chain = chain + [parent]
                if usage.get(parent, {}).get("collectible", True):
                    path = next_chain
                    queue.clear()
                    break
                seen.add(parent)
                queue.append((parent, next_chain))
        roots[cid] = {"root": path[-1] if path else cid, "chain": path}
    roots_payload = {
        "schema": "kdiy.roots/1",
        "generated_at": generated_at,
        "total": len(roots),
        "items": dict(sorted(roots.items())),
    }
    return payload, roots_payload


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 衍生卡关系导出")
    parser.add_argument("--db", default="")
    parser.add_argument("-o", "--out", default=str(ROOT / "desktop/data/cards-derived.json"))
    args = parser.parse_args(argv)
    db = Path(args.db) if args.db else sorted(ROOT.glob(DB_GLOB))[0]
    con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    rows = con.execute("select card_id, name_zh, effect from cards order by card_id").fetchall()
    con.close()
    cards = [{"id": str(cid), "name": str(name), "effect": str(effect or "")}
             for cid, name, effect in rows]
    usage_path = ROOT / "platform/local/card-usage.json"
    try:
        usage = json.loads(usage_path.read_text(encoding="utf-8"))["items"]
    except (OSError, ValueError, KeyError):
        usage = {}
    payload, roots_payload = build_payloads(cards, usage)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(payload, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    roots_out = ROOT / "desktop/data/cards-roots.json"
    roots_out.write_bytes((json.dumps(roots_payload, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    print("CARD_DERIVED_OK sources=%d children=%d roots=%d -> %s" % (
        payload["total_sources"], payload["total_children"], roots_payload["total"], out))


if __name__ == "__main__":
    main()
