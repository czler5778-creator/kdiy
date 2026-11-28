# -*- coding: utf-8 -*-
"""单卡接管队列：把 partial / assumed 按模板聚合成可执行批次。

只读 theory_audit，不修改任何占模数据。
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict

from .theory_audit import build_audit


def build_queue(audit=None):
    audit = audit or build_audit()
    partial_groups = defaultdict(lambda: {"template": "", "cards": [], "reasons": Counter()})
    for card in audit.get("partial", []):
        for template in card.get("unpriced_templates") or []:
            group = partial_groups[template]
            group["template"] = template
            group["cards"].append({"id": card["id"], "name": card.get("name")})
            for reason in card.get("reasons") or []:
                group["reasons"][reason] += 1
    assumed_groups = defaultdict(lambda: {"template": "", "cards": [], "flags": Counter()})
    for card in audit.get("assumed", []):
        templates = card.get("assumed_templates") or []
        if not templates and card.get("assumption_flags"):
            templates = ["flag:" + flag for flag in card.get("assumption_flags")]
        for template in templates:
            group = assumed_groups[template]
            group["template"] = template
            group["cards"].append({"id": card["id"], "name": card.get("name")})
            for flag in card.get("assumption_flags") or []:
                group["flags"][flag] += 1
    partial = sorted(partial_groups.values(), key=lambda row: (-len(row["cards"]), row["template"]))
    assumed = sorted(assumed_groups.values(), key=lambda row: (-len(row["cards"]), row["template"]))
    return {
        "schema": "kdiy.theory-queue/1",
        "summary": audit.get("status_counts"),
        "partial_templates": len(partial),
        "assumed_templates": len(assumed),
        "partial": partial,
        "assumed": assumed,
        "hint": "先处理 partial 中多卡模板；assumed 优先处理高频且高影响的模板",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 单卡评审接管队列")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--top", type=int, default=20)
    args = parser.parse_args(argv)
    result = build_queue()
    if args.json:
        result["partial"] = result["partial"][:args.top]
        result["assumed"] = result["assumed"][:args.top]
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("THEORY_QUEUE partial_templates=%s assumed_templates=%s" % (
            result["partial_templates"], result["assumed_templates"]))
        for section in ("partial", "assumed"):
            print("\n%s" % section.upper())
            for row in result[section][:args.top]:
                print("%-36s %3d  %s" % (
                    row["template"], len(row["cards"]),
                    "、".join(card["name"] for card in row["cards"][:4])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
