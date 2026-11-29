# -*- coding: utf-8 -*-
"""Optional live-model evaluation for the AI review assistant.

Requires DSH/API. This is not part of CI.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from desktop import ai_review

SAMPLE = "%%38|5ChHjQp2s0zjzq;5Z6wpetFzw;5Bp1p6pczpzs;zi"
QUESTIONS = [
    "这套牌的主轴和最大短板是什么？",
    "为什么它是控制目标但曲线偏快？",
    "补牌数量够不够？",
    "解场数量和质量够不够？",
    "给一个合法的具体换卡，并说明代价。",
    "对空军有什么答案？",
    "曲线最大的问题是什么？",
    "这套牌适合快攻吗？",
    "最该换掉哪一张？",
    "为什么置信度这么低？",
    "对指令/反制有什么答案？",
    "对重甲/高防有什么答案？",
    "铺场/宽场如何应对？",
    "起手留牌优先什么？",
    "先手和后手的差异是什么？",
    "4 费曲线是否合理？",
    "1 费牌是否过多？",
    "跳费包是否完整？",
    "天气包是否值得保留？",
    "研发/衍生链是否有效？",
    "哪些卡是低置信？",
    "哪些卡明显低于同组？",
    "哪些卡明显高于同组？",
    "如果目标改成快攻，评价如何？",
    "如果目标是中速，评价如何？",
    "最不该带的 3 张牌是什么？",
    "最该补的 3 个功能是什么？",
    "这套牌最大的协同是什么？",
    "这套牌最大的反协同是什么？",
    "用一句话给新手建议。",
]
REPORT = Path("artifacts/ai-review/live-eval.json")


def run(limit=5, indices=None, schema_retry=True):
    rows = []
    selected = [(index, question) for index, question in enumerate(QUESTIONS, 1)
                if indices is None or index in indices]
    selected = selected[:limit]
    for index, question in selected:
        started = time.perf_counter()
        result = ai_review.review({"code": SAMPLE, "goal": "控制慢速",
                                   "question": question}, use_cache=False,
                                  schema_retry=schema_retry)
        elapsed = round((time.perf_counter() - started) * 1000, 1)
        review = result.get("review") or {}
        rows.append({
            "index": index,
            "question": question,
            "status": result.get("status"),
            "error": (result.get("error") or {}).get("code"),
            "verdict": review.get("verdict"),
            "confidence": review.get("confidence"),
            "evidence": len(review.get("evidence") or []),
            "changes": len(review.get("proposed_changes") or []),
            "validated": all(item.get("validated") for item in review.get("proposed_changes") or []),
            "ms": elapsed,
        })
    passed = sum(1 for row in rows if row["status"] == "ok")
    return {"schema": "kdiy.ai-live-eval/1", "total": len(rows), "passed": passed,
            "rows": rows, "scope": "真实模型；非外部棋手/胜率评估"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--only", default="")
    parser.add_argument("--no-retry", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    indices = None
    if args.only:
        indices = {int(item.strip()) for item in args.only.split(",") if item.strip()}
    report = run(max(1, min(30, args.limit)), indices, not args.no_retry)
    if args.write:
        out = REPORT if indices is None else REPORT.with_name("live-eval-retry.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("total", "passed", "scope")},
                     ensure_ascii=False, indent=1))
    for row in report["rows"]:
        print("%s. %s -> %s %s evidence=%s changes=%s %sms" % (
            row["index"], row["question"], row["status"], row["error"],
            row["evidence"], row["changes"], row["ms"]))


if __name__ == "__main__":
    main()
