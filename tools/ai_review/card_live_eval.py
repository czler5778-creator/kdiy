# -*- coding: utf-8 -*-
"""Optional live single-card evaluation. Not part of CI."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from desktop import ai_review
from tools.card_analysis import common

REPORT = Path("artifacts/ai-review/card-live-eval.json")


def pick_cards(limit=30):
    catalog = common.load_catalog()
    ids = sorted(catalog.cards)
    if not ids:
        return []
    step = max(1, len(ids) // limit)
    picked = ids[::step][:limit]
    while len(picked) < limit:
        picked.append(ids[len(picked) % len(ids)])
    return picked


def run(limit=10):
    rows = []
    for index, card_id in enumerate(pick_cards(limit), 1):
        started = time.perf_counter()
        result = ai_review.review_card({
            "card_id": card_id,
            "question": "解释这张卡的功能、适用卡组，并批判或补充现有先验。",
        }, use_cache=False)
        elapsed = round((time.perf_counter() - started) * 1000, 1)
        review = result.get("review") or {}
        rows.append({
            "index": index, "card_id": card_id,
            "status": result.get("status"),
            "error": (result.get("error") or {}).get("code"),
            "schema": review.get("schema"),
            "verdict": review.get("verdict"),
            "confidence": review.get("confidence"),
            "evidence": len(review.get("evidence") or []),
            "ms": elapsed,
        })
    passed = sum(1 for row in rows if row["status"] == "ok"
                 and row["schema"] == "kdiy.ai-card-review/1")
    return {"schema": "kdiy.ai-card-live-eval/1", "total": len(rows),
            "passed": passed, "rows": rows, "scope": "单卡真实模型；非胜率"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = run(max(1, min(30, args.limit)))
    if args.write:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                          encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("total", "passed", "scope")},
                     ensure_ascii=False, indent=1))
    for row in report["rows"]:
        print("%s %s -> %s %s evidence=%s %sms" % (
            row["index"], row["card_id"], row["status"], row["error"],
            row["evidence"], row["ms"]))


if __name__ == "__main__":
    main()
