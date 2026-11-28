# -*- coding: utf-8 -*-
"""W-48：自动反馈回流——AI 拒答/无引用/异常写入日志，汇总成假设与评测补充。"""
import json
import os
import pathlib
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
LOG = pathlib.Path(os.environ.get("CKB_FEEDBACK_LOG",
                                  ROOT / "artifacts" / "kb" / "feedback-log.jsonl"))
OUT = ROOT / "artifacts" / "kb" / "feedback-hypotheses.json"


def _default_source():
    """来源判定：显式 env 优先；测试模式记 test；否则 live。历史行无该字段（见 sidecar）。"""
    source = os.environ.get("CKB_FEEDBACK_SOURCE")
    if source:
        return source
    if os.environ.get("KARDS_TEST_MODE") or os.environ.get("CKB_TEST_MODE"):
        return "test"
    return "live"


def record(kind, payload, outcome, reason, source=None):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "kind": kind,
               "payload": payload, "outcome": outcome, "reason": reason,
               "source": source or _default_source()}
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass  # 反馈日志失败不得影响主回答


def summarize():
    rows = []
    if LOG.exists():
        rows = [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines()
                if line.strip()]
    buckets = {}
    for row in rows:
        key = row.get("kind") or "unknown"
        buckets.setdefault(key, []).append(row)
    hypotheses = []
    for kind, items in buckets.items():
        samples = [str(i.get("payload"))[:200] for i in items[:5]]
        hypotheses.append({"id": "feedback:%s" % kind, "kind": "feedback_gap",
                           "source": "feedback-log", "count": len(items),
                           "samples": samples,
                           "reason": "AI 使用中出现的拒答/无引用/异常，需补 CKB/评测",
                           "capability_level": "L2_target", "evidence_grade": "C",
                           "status": "open", "priority": 1})
    payload = {"schema": 1, "task": "feedback-hypotheses", "total": len(rows),
               "buckets": {k: len(v) for k, v in buckets.items()},
               "hypotheses": sorted(hypotheses, key=lambda x: x["id"])}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(summarize(), ensure_ascii=False, indent=1))
