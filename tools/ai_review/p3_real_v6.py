# -*- coding: utf-8 -*-
"""Run the four P3 questions against the real DSH with the current prompt.

The owner authorized at most four real model calls for this round. This script
therefore counts *model invocations* (not just review requests) and refuses to
start without ``--authorized``. It never writes occupancy, never applies a swap,
and keeps the prior-audit queue beside the output file instead of the product
queue.

Usage::

    python -B -X utf8 -m tools.ai_review.p3_real_v6 --authorized
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from desktop import ai_review

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "artifacts/ai-review/p3-real-v6.json"
CODE = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
QUESTIONS = (
    "这套牌最大短板是什么？",
    "为什么带第 158 补给营？",
    "为什么把暂避锋芒换成虎式坦克 H 型？",
    "给我一个可执行换卡。",
)
HARD_CAP = 4


class BudgetExceeded(Exception):
    pass


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--authorized", action="store_true",
                        help="确认所有者已授权本轮真实模型调用")
    parser.add_argument("--max-calls", type=int, default=HARD_CAP)
    parser.add_argument("--out", default=str(OUTPUT))
    parser.add_argument("--only", default="",
                        help="1-based question indices, comma-separated (e.g. 3)")
    parser.add_argument("--question", default="",
                        help="自定义单个问题；与 --only 不能同时使用")
    args = parser.parse_args(argv)
    if not args.authorized:
        print("P3_V6_NOT_RUN: 需要所有者授权；加 --authorized 才会发起真实调用")
        print(json.dumps({"questions": list(QUESTIONS), "max_calls": HARD_CAP},
                         ensure_ascii=False, indent=1))
        return 0
    if not 1 <= args.max_calls <= HARD_CAP:
        raise SystemExit("max-calls 必须在 1..%d" % HARD_CAP)
    selected = list(QUESTIONS)
    if args.question.strip():
        if args.only.strip():
            raise SystemExit("--question 与 --only 不能同时使用")
        selected = [args.question.strip()]
    elif args.only.strip():
        try:
            indices = [int(item) for item in args.only.split(",") if item.strip()]
        except ValueError:
            raise SystemExit("--only 必须是逗号分隔的 1-based 序号")
        if not indices or any(index < 1 or index > len(QUESTIONS) for index in indices):
            raise SystemExit("--only 序号超出 1..%d" % len(QUESTIONS))
        selected = [QUESTIONS[index - 1] for index in indices]
    if len(selected) > args.max_calls:
        raise SystemExit("选中的问题数超过 max-calls；请提高上限或减少问题")
    status = ai_review.status()
    if not status.get("ok"):
        raise SystemExit("AI_NOT_READY: %s" % json.dumps(status, ensure_ascii=False))

    counters = {"model": 0, "review": 0}

    def chat(messages):
        if counters["model"] >= args.max_calls:
            raise BudgetExceeded("模型调用预算已用尽（%d 次）" % args.max_calls)
        counters["model"] += 1
        return ai_review._model_chat(messages)

    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    queue_path = output.with_suffix(".queue.json")
    rows = []
    started = time.time()
    for question in selected:
        if counters["review"] >= args.max_calls:
            break
        counters["review"] += 1
        t0 = time.time()
        try:
            result = ai_review.review(
                {"code": CODE, "mode": "standard", "goal": "控制慢速",
                 "question": question},
                chat=chat, use_cache=False, queue_path=queue_path,
                schema_retry=False,
            )
        except BudgetExceeded as exc:
            rows.append({"question": question, "status": "error",
                         "error": {"code": "MODEL_BUDGET_EXCEEDED",
                                   "message": str(exc)},
                         "elapsed_ms": int((time.time() - t0) * 1000),
                         "tool_calls": []})
            break
        except Exception as exc:  # noqa: BLE001 - one bad call must not lose the rest
            rows.append({"question": question, "status": "error",
                         "error": {"code": type(exc).__name__,
                                   "message": str(exc)[:300]},
                         "elapsed_ms": int((time.time() - t0) * 1000),
                         "tool_calls": []})
            continue
        elapsed_ms = int((time.time() - t0) * 1000)
        if result.get("status") != "ok":
            rows.append({"question": question, "status": "error",
                         "error": result.get("error"),
                         "elapsed_ms": elapsed_ms,
                         "tool_calls": result.get("tool_calls") or []})
            continue
        review = result["review"]
        rows.append({
            "question": question, "status": "ok", "elapsed_ms": elapsed_ms,
            "verdict": review.get("verdict"),
            "summary": review.get("summary"),
            "confidence": review.get("confidence"),
            "evidence": review.get("evidence"),
            "proposed_changes": review.get("proposed_changes"),
            "alternatives": review.get("alternatives"),
            "unverified": review.get("unverified"),
            "validation_note": review.get("validation_note"),
            "resource_claim_conflict": review.get("resource_claim_conflict"),
            "tool_calls": result.get("tool_calls") or [],
        })

    payload = {
        "schema": "kdiy.ai-review-p3-run/1",
        "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "prompt_version": ai_review.PROMPT_VERSION,
        "model_status": status,
        "code": CODE,
        "code_sha256": hashlib.sha256(CODE.encode("utf-8")).hexdigest(),
        "authorized_max_calls": args.max_calls,
        "selected_questions": [QUESTIONS.index(question) + 1
                               if question in QUESTIONS else "custom"
                               for question in selected],
        "custom_question": args.question.strip() or None,
        "model_calls": counters["model"],
        "review_requests": counters["review"],
        "wall_seconds": round(time.time() - started, 3),
        "results": rows,
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    ok = len(rows) == len(selected) and all(row.get("status") == "ok" for row in rows)
    print("P3_V6_%s model_calls=%d review_requests=%d results=%d wall=%.1fs"
          % ("OK" if ok else "PARTIAL", counters["model"], counters["review"],
             len(rows), payload["wall_seconds"]))
    print("OUT %s" % output)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
