# -*- coding: utf-8 -*-
"""L1：把一张卡的牌文编译成效果模板（复用 tools/sim/effect_lang）。

产物只写卡牌档案，不改引擎；模板是"静态解释"，是否真的执行由 probe（L2）验证。
"""
from __future__ import annotations

import argparse
import json

from . import common, dossier

TEMPLATE_ROLES = (
    ("draw", "draw"), ("generation", "generation"), ("develop", "generation"),
    ("ramp", "ramp"), ("cost", "ramp"), ("damage", "removal"),
    ("destroy", "removal"), ("remove", "removal"), ("heal", "defense"),
    ("buff", "buff"), ("grant", "buff"), ("discard", "denial"),
    ("move", "mobility"), ("promote", "pressure"),
)


def roles_from_templates(templates):
    roles = []
    for item in templates:
        name = str(item.get("name") or "").lower()
        for token, role in TEMPLATE_ROLES:
            if token in name and role not in roles:
                roles.append(role)
    return roles


def compile_facts(card_id, catalog=None):
    catalog = catalog or common.load_catalog()
    facts = common.card_facts(catalog, card_id)
    text = facts.get("text") or ""
    templates = []
    if text.strip():
        import effect_lang
        for item in effect_lang.compile_all(text) or []:
            if not isinstance(item, dict):
                continue
            templates.append({
                "name": item.get("name"),
                "value": item.get("value"),
                "requires_target": bool(item.get("requires_target")),
                "assumption": item.get("assumption") or "",
                "basis": item.get("basis") or "",
            })
    if not text.strip():
        coverage = "no_effect"
    elif templates:
        coverage = "complete"
    else:
        coverage = "unmatched"
    return {
        "templates": [t["name"] for t in templates],
        "template_details": templates,
        "coverage": coverage,
        "roles": roles_from_templates(templates),
        "text": text,
    }


def record_compile(card_id, catalog=None):
    catalog = catalog or common.load_catalog()
    facts = compile_facts(card_id, catalog)
    result = dossier.record(
        card_id, source="effect_snapshot", kind="compile", facts=facts,
        evidence="tools/sim/effect_lang.py", confidence="static", catalog=catalog)
    return facts, result


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY L1 效果模板编译")
    parser.add_argument("--card", default="", help="单卡 id")
    parser.add_argument("--all", action="store_true", help="全池编译")
    parser.add_argument("--changed-only", action="store_true", help="只补缺失/过期")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args(argv)
    catalog = common.load_catalog()
    if args.card:
        facts, result = record_compile(args.card, catalog)
        print(json.dumps({"card_id": args.card, "facts": facts,
                          "appended": result["appended"], "changed": result["changed"]},
                         ensure_ascii=False, indent=1))
        return 0
    ids = list(catalog.cards)
    if args.changed_only:
        store = dossier.load()
        ids = [cid for cid in ids
               if cid not in store.get("cards", {})
               or store["cards"][cid].get("version", {}).get("text_sha") != common.card_text_sha(catalog, cid)]
    if args.limit:
        ids = ids[:args.limit]
    items = []
    for card_id in ids:
        items.append({"card_id": card_id, "source": "effect_snapshot", "kind": "compile",
                      "facts": compile_facts(card_id, catalog),
                      "evidence": "tools/sim/effect_lang.py", "confidence": "static"})
    result = dossier.record_many(items, catalog)
    print("L1_OK compiled=%d appended=%d" % (len(items), result["appended"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
