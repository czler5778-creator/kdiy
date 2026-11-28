# -*- coding: utf-8 -*-
"""单卡理论评审接管审计（方案 A）。

检查：
- 结构性问题为 0；
- 每张 partial 都有明确原因；
- 每张 assumed 都有假设标签/原因；
- 输出 partial / assumed 的可审计清单与模板统计。

不把 assumed 当成结论，也不把 partial 的 included_points 当成完整卡牌价值。
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from desktop.theory_review import OCCUPANCY, evaluate
from .theory_consistency import audit_cards


def _effect_tags(card):
    tags = set()
    for item in card.get("effects_detail") or []:
        if item.get("default"):
            tags.add("default")
        if item.get("assumption"):
            tags.add("assumption:%s" % item.get("assumption"))
    return sorted(tags)


def build_audit():
    cards = json.loads(OCCUPANCY.read_text(encoding="utf-8")).get("cards") or []
    partial = []
    assumed = []
    missing_reasons = []
    missing_tags = []
    status_counts = Counter()
    partial_templates = Counter()
    assumed_templates = Counter()
    for card in cards:
        theory = evaluate(card)
        status = theory.get("status")
        status_counts[status] += 1
        card_id = card.get("id")
        if status == "partial":
            reasons = list(theory.get("reasons") or [])
            if not reasons:
                missing_reasons.append(card_id)
            for name in theory.get("unpriced_templates") or []:
                partial_templates[name] += 1
            partial.append({
                "id": card_id,
                "name": card.get("name"),
                "no_l1": bool(card.get("no_l1")),
                "unpriced_templates": theory.get("unpriced_templates") or [],
                "reasons": reasons,
                "included_points": theory.get("included_points"),
            })
        elif status == "assumed":
            tags = _effect_tags(card)
            if not theory.get("assumed_templates") and not theory.get("assumption_flags") and not tags:
                missing_tags.append(card_id)
            for name in theory.get("assumed_templates") or []:
                assumed_templates[name] += 1
            assumed.append({
                "id": card_id,
                "name": card.get("name"),
                "assumed_templates": theory.get("assumed_templates") or [],
                "assumption_flags": theory.get("assumption_flags") or [],
                "effect_tags": tags,
                "reasons": theory.get("reasons") or [],
            })
    structural = audit_cards(cards)
    problems = structural.get("structural_problems") or []
    legacy_assumed = [
        {"id": card["id"], "name": card.get("name"),
         "templates": card.get("assumed_templates") or []}
        for card in assumed
        if "assumption:legacy_named_card_prior" in (card.get("effect_tags") or [])
    ]
    return {
        "schema": "kdiy.theory-takeover-audit/1",
        "source_sha256": structural.get("source_sha256"),
        "cards_total": len(cards),
        "status_counts": dict(status_counts),
        "structural_problem_count": len(problems),
        "structural_problems": problems,
        "partial_count": len(partial),
        "partial_missing_reason": missing_reasons,
        "partial_templates": dict(partial_templates.most_common()),
        "partial": partial,
        "assumed_count": len(assumed),
        "assumed_missing_tag": missing_tags,
        "assumed_templates": dict(assumed_templates.most_common()),
        "legacy_assumed_count": len(legacy_assumed),
        "legacy_assumed": legacy_assumed,
        "assumed": assumed,
        "review_queue_top10": (structural.get("review_queue_top30") or [])[:10],
        "ok": not problems and not missing_reasons and not missing_tags,
        "scope": "工程可交付审计；不证明单卡数值已校准",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 单卡评审接管审计")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = build_audit()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("THEORY_TAKEOVER ok=%s total=%s partial=%s assumed=%s structural=%s missing_reason=%s missing_tag=%s legacy=%s" % (
            result["ok"], result["cards_total"], result["partial_count"],
            result["assumed_count"], result["structural_problem_count"],
            len(result["partial_missing_reason"]), len(result["assumed_missing_tag"]),
            result["legacy_assumed_count"]))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
