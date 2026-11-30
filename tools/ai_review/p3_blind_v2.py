# -*- coding: utf-8 -*-
"""G5 blind review runner: four unseen decks, one question each.

Requires explicit --authorized. One model request per task, hard cap 4.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from desktop import ai_review

ROOT = Path(__file__).resolve().parents[2]
TASKS = [
    {"id": "su-fr-control", "name": "苏法控制", "tier": "t1.5",
     "code": "%%46|8C9bDZfrh3jWpkppqLqTrjt3tmvewqyXz5;2h2l2n8UE0wowwxj;2ixm;",
     "question": "这套牌最大短板是什么？"},
    {"id": "uk-pl-mill", "name": "英波断水", "tier": "t2",
     "code": "%%28|0d0m19DRgvhDoosQsRw2yEyJ;0leFjophqYs0tyw8;1V;u5yH",
     "question": "为什么带第 2 西非旅（2nd_west_africa）？"},
    {"id": "de-it-burn", "name": "德意直伤", "tier": "t3",
     "code": "%%17|2Q34eWgUialKlUu0vgwJ;2Z3XjMuD;fUq8tq;3f5is5",
     "question": "如果建议把 He 162 蝾螈换成虎式坦克 H 型，为什么不应采纳？"},
    {"id": "jp-fr-resist", "name": "日法抵抗", "tier": "t2",
     "code": "%%36|5C5F636BhHjjqDrkvcwXx3znzv;2h2lE7zm;7etK;2p7ag3",
     "question": "给我 1 个主换卡方案和 1-2 个备选，并写优点、缺点、适用场景。"},
]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--out", default="artifacts/ai-review/p3-blind-v2.json")
    args = parser.parse_args(argv)
    if not args.authorized:
        raise SystemExit("G5 盲评需要真实模型调用；请显式加 --authorized")
    rows = []
    started = time.time()
    for task in TASKS:
        t0 = time.time()
        result = ai_review.review(
            {"code": task["code"], "mode": "standard", "goal": "控制慢速",
             "question": task["question"]},
            use_cache=False, schema_retry=False,
        )
        elapsed = int((time.time() - t0) * 1000)
        row = {"id": task["id"], "name": task["name"], "tier": task["tier"],
               "question": task["question"], "elapsed_ms": elapsed}
        if result.get("status") != "ok":
            row.update({"status": "error", "error": result.get("error")})
        else:
            review = result["review"]
            row.update({"status": "ok", "verdict": review.get("verdict"),
                        "summary": review.get("summary"),
                        "confidence": review.get("confidence"),
                        "evidence": review.get("evidence"),
                        "proposed_changes": review.get("proposed_changes"),
                        "alternatives": review.get("alternatives"),
                        "unverified": review.get("unverified")})
        rows.append(row)
    payload = {"schema": "kdiy.ai-review-p3-blind/1",
               "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
               "prompt_version": ai_review.PROMPT_VERSION,
               "model_calls": len(rows),
               "wall_seconds": round(time.time() - started, 3),
               "rows": rows}
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print("P3_BLIND_OK tasks=%d calls=%d wall=%.1fs out=%s"
          % (len(rows), len(rows), payload["wall_seconds"], out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
