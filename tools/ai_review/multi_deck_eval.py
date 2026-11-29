# -*- coding: utf-8 -*-
"""Optional multi-deck live evaluation. Not part of CI."""
from __future__ import annotations

import argparse
import json
import multiprocessing
import time
from pathlib import Path

from desktop import ai_review
from tools.card_analysis import common

DECKS = Path("data/quality/owner-reference-decks-2026-10-02.json")
CASES = Path("data/quality/knowledge-cases")
DECK11 = Path("data/quality/owner-reference-deck-11-2026-10-02.json")
USER_DECKS = Path("data/quality/owner-reference-decks-2026-11-29.json")
REPORT = Path("artifacts/ai-review/multi-deck-live-eval.json")
QUESTIONS = [
    "这套牌的主轴和最大短板是什么？",
    "这套牌的控制/快攻目标与结构一致吗？",
    "最优先的 1 个合法换卡是什么？",
]


def load_decks(limit=12):
    decks = []
    codes = set()
    if USER_DECKS.exists():
        data = json.loads(USER_DECKS.read_text(encoding="utf-8"))
        catalog = common.load_catalog()
        for deck in data.get("decks") or []:
            code = deck.get("code")
            if not isinstance(code, str) or code in codes:
                continue
            try:
                catalog.parse(code)
            except Exception:  # noqa: BLE001 - skip malformed owner copy
                continue
            decks.append({"id": deck.get("id"), "name": deck.get("name"),
                          "tier": deck.get("tier"), "code": code})
            codes.add(code)
    if CASES.exists():
        for path in sorted(CASES.glob("*.json")):
            if path.name == "package.json":
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            code = data.get("code")
            if not isinstance(code, str) or not code.startswith("%%") or code in codes:
                continue
            decks.append({"id": path.stem, "name": data.get("name") or path.stem,
                          "code": code})
            codes.add(code)
    if DECKS.exists():
        data = json.loads(DECKS.read_text(encoding="utf-8"))
        for deck in data.get("decks") or []:
            code = deck.get("code")
            if not isinstance(code, str) or code in codes:
                continue
            decks.append({"id": deck.get("id"), "name": deck.get("name"), "code": code})
            codes.add(code)
    if DECK11.exists():
        data = json.loads(DECK11.read_text(encoding="utf-8"))
        for deck in data.get("decks") or []:
            code = deck.get("code")
            if not isinstance(code, str) or code in codes:
                continue
            decks.append({"id": deck.get("id"), "name": deck.get("name"), "code": code})
            codes.add(code)
    return decks[:limit]


def goal_for(name):
    name = str(name or "")
    if any(word in name for word in ("快攻", "进攻", "炸槽", "拼死", "直伤")):
        return "快攻"
    if any(word in name for word in ("控制", "控铺", "大跳", "跳费", "断水", "抵抗")):
        return "控制慢速"
    if any(word in name for word in ("中速", "走路", "奇迹", "没牌", "移除", "铺场")):
        return "中速"
    return "中速"


def _worker(deck, question, queue):
    started = time.perf_counter()
    try:
        result = ai_review.review({"code": deck.get("code"), "goal": goal_for(deck.get("name")),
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
