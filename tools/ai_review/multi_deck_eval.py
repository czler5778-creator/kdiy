# -*- coding: utf-8 -*-
"""Optional multi-deck live evaluation. Not part of CI."""
from __future__ import annotations

import argparse
import json
import multiprocessing
import time
from pathlib import Path

from desktop import ai_review

DECKS = Path("data/quality/owner-reference-decks-2026-10-02.json")
LEARNING = Path("platform/local/deck-learning.json")
CALIBRATION = Path("platform/local/deck-review-calibration-v2.json")
REPORT = Path("artifacts/ai-review/multi-deck-live-eval.json")
QUESTIONS = [
    "这套牌的主轴和最大短板是什么？",
    "这套牌的控制/快攻目标与结构一致吗？",
    "最优先的 1 个合法换卡是什么？",
]


def _collect_codes(value, out):
    if isinstance(value, dict):
        code = value.get("code")
        if isinstance(code, str) and code.startswith("%%"):
            out.append(code)
        for child in value.values():
            _collect_codes(child, out)
    elif isinstance(value, list):
        for child in value:
            _collect_codes(child, out)


def load_decks(limit=12):
    data = json.loads(DECKS.read_text(encoding="utf-8"))
    decks = list(data.get("decks") or [])
    codes = set()
    for deck in decks:
        codes.add(deck.get("code"))
    if LEARNING.exists() and len(decks) < limit:
        extra = []
        _collect_codes(json.loads(LEARNING.read_text(encoding="utf-8")), extra)
        for index, code in enumerate(dict.fromkeys(extra), 1):
            if code in codes:
                continue
            decks.append({"id": "learning-%d" % index, "name": "参考变体 %d" % index,
                          "code": code})
            codes.add(code)
            if len(decks) >= limit:
                break
    if len(decks) < limit and CALIBRATION.exists():
        extra = []
        _collect_codes(json.loads(CALIBRATION.read_text(encoding="utf-8")), extra)
        for index, code in enumerate(dict.fromkeys(extra), 1):
            if code in codes:
                continue
            decks.append({"id": "calibration-%d" % index, "name": "校准变体 %d" % index,
                          "code": code})
            codes.add(code)
            if len(decks) >= limit:
                break
    return decks[:limit]


def _worker(deck, question, queue):
    started = time.perf_counter()
    try:
        result = ai_review.review({"code": deck.get("code"), "goal": "控制慢速",
                                   "question": question}, use_cache=False)
        review = result.get("review") or {}
        row = {"index": 0, "id": deck.get("id"), "name": deck.get("name"),
               "status": result.get("status"),
               "error": (result.get("error") or {}).get("code"),
               "verdict": review.get("verdict"),
               "confidence": review.get("confidence"),
               "evidence": len(review.get("evidence") or []),
               "changes": len(review.get("proposed_changes") or []),
               "ms": round((time.perf_counter() - started) * 1000, 1)}
    except Exception as exc:  # noqa: BLE001 - worker boundary
        row = {"index": 0, "id": deck.get("id"), "name": deck.get("name"),
               "status": "error", "error": "WORKER_" + type(exc).__name__,
               "verdict": None, "confidence": None, "evidence": 0, "changes": 0,
               "ms": round((time.perf_counter() - started) * 1000, 1)}
    queue.put(row)


def run(limit=12, timeout=120, start=0):
    rows = []
    ctx = multiprocessing.get_context("spawn")
    for index, deck in enumerate(load_decks(30)[start:start + limit], start + 1):
        question = QUESTIONS[(index - 1) % len(QUESTIONS)]
        queue = ctx.Queue()
        process = ctx.Process(target=_worker, args=(deck, question, queue))
        process.start()
        process.join(timeout)
        if process.is_alive():
            process.terminate()
            process.join(5)
            if process.is_alive():
                process.kill()
            row = {"index": index, "id": deck.get("id"), "name": deck.get("name"),
                   "status": "error", "error": "TIMEOUT", "verdict": None,
                   "confidence": None, "evidence": 0, "changes": 0,
                   "ms": timeout * 1000}
        else:
            try:
                row = queue.get_nowait()
                row["index"] = index
            except Exception:  # noqa: BLE001
                row = {"index": index, "id": deck.get("id"), "name": deck.get("name"),
                       "status": "error", "error": "NO_RESULT", "verdict": None,
                       "confidence": None, "evidence": 0, "changes": 0, "ms": 0}
        rows.append(row)
        print("DONE %s/%s %s %s %sms" % (index, start + limit, row["name"],
                                         row["status"], row["ms"]), flush=True)
    passed = sum(1 for row in rows if row["status"] == "ok")
    return {"schema": "kdiy.ai-multi-deck-live-eval/1", "total": len(rows),
            "passed": passed, "rows": rows, "scope": "多副真实卡组；非胜率"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = run(max(1, min(30, args.limit)), max(30, args.timeout), max(0, args.start))
    if args.write:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        out = REPORT if args.start == 0 else REPORT.with_name(
            "multi-deck-live-eval-%d.json" % args.start)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("total", "passed", "scope")},
                     ensure_ascii=False, indent=1))
    for row in report["rows"]:
        print("%s %s -> %s %s evidence=%s changes=%s %sms" % (
            row["index"], row["name"], row["status"], row["error"],
            row["evidence"], row["changes"], row["ms"]))


if __name__ == "__main__":
    main()
