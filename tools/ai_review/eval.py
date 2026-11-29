# -*- coding: utf-8 -*-
"""Tool-layer evaluation for the AI review assistant.

This is deliberately not a model-quality benchmark. It checks that the tools the
model depends on are callable, bounded, and return explicit errors. Model output
quality is checked separately against the schema in ``desktop.ai_review``.
"""
from __future__ import annotations

import argparse
import json
import time

from . import registry

SAMPLE = "%%38|5ChHjQp2s0zjzq;5Z6wpetFzw;5Bp1p6pczpzs;zi"
CARDS = ["bpf", "114th_infantry_regiment", "shinyo_motorboats", "danuta",
         "desperate_measures", "ki46_dinah_iii", "one_roof", "special_attack"]


def cases():
    out = []
    for index in range(10):
        out.append({"id": "deck_%d" % index, "tool": "review_deck",
                    "args": {"code": SAMPLE, "goal": ["控制慢速", "快攻", "中速"][index % 3]},
                    "expect_ok": True})
    for card_id in CARDS:
        out.append({"id": "card_" + card_id, "tool": "review_card",
                    "args": {"card_id": card_id}, "expect_ok": True})
    out.extend([
        {"id": "deny_shell", "tool": "shell", "args": {"cmd": "dir"}, "expect_ok": False,
         "code": "TOOL_DENIED"},
        {"id": "unknown_card", "tool": "get_card", "args": {"card_id": "no_such_card"},
         "expect_ok": False, "code": "CARD_NOT_FOUND"},
        {"id": "bad_deck", "tool": "review_deck", "args": {"code": "%%bad"},
         "expect_ok": False},
        {"id": "bad_validate", "tool": "validate_deck", "args": {"code": "%%bad"},
         "expect_ok": False},
        {"id": "unknown_effect", "tool": "get_effect_ast", "args": {"card_id": "no_such_card"},
         "expect_ok": False, "code": "CARD_NOT_REVIEWED"},
        {"id": "unknown_arg", "tool": "get_card", "args": {"card_id": "bpf", "x": 1},
         "expect_ok": False, "code": "INVALID_ARGUMENT"},
        {"id": "bad_tool", "tool": "write_file", "args": {}, "expect_ok": False,
         "code": "TOOL_DENIED"},
        {"id": "search_empty", "tool": "search_cards", "args": {"query": "zzzzzz"},
         "expect_ok": True},
        {"id": "optimize_bad", "tool": "optimize_deck", "args": {"code": "%%bad"},
         "expect_ok": False},
        {"id": "effect_bpf", "tool": "get_effect_ast", "args": {"card_id": "bpf"},
         "expect_ok": True},
        {"id": "signals_sample", "tool": "get_deck_signals",
         "args": {"code": SAMPLE, "goal": "控制慢速"}, "expect_ok": True},
        {"id": "validate_sample", "tool": "validate_deck",
         "args": {"code": SAMPLE}, "expect_ok": True},
    ])
    return out[:30]


def run():
    started = time.perf_counter()
    rows = []
    for case in cases():
        t0 = time.perf_counter()
        result = registry.call(case["tool"], case.get("args") or {})
        elapsed = (time.perf_counter() - t0) * 1000
        ok = bool(result.get("ok")) == bool(case["expect_ok"])
        code = (result.get("error") or {}).get("code")
        if ok and case.get("code"):
            ok = code == case["code"]
        rows.append({"id": case["id"], "tool": case["tool"], "ok": ok,
                     "error": code, "ms": round(elapsed, 1)})
    passed = sum(1 for row in rows if row["ok"])
    return {"schema": "kdiy.ai-tool-eval/1", "total": len(rows), "passed": passed,
            "failed": [row for row in rows if not row["ok"]],
            "p95_ms": sorted(row["ms"] for row in rows)[max(0, int(len(rows) * 0.95) - 1)],
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
            "rows": rows,
            "scope": "工具层；不是模型质量或胜率"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
