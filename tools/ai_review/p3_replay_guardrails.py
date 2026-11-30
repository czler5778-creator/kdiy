# -*- coding: utf-8 -*-
"""Replay the saved P3 v6 model texts through the corrected guardrails.

The real run already happened (4 model calls, no retry). Two guardrail false
positives were found afterwards: a negated "资源不足/普遍更优" was treated as a
claim. This script re-applies only the deterministic post-processing to the
saved texts; it does not call the model and does not change verdicts, summaries
or proposed changes.
"""
from __future__ import annotations

import json
from pathlib import Path

from desktop import ai_review

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "artifacts/ai-review/p3-real-v6.json"
BACKUP = ROOT / "artifacts/ai-review/p3-real-v6-before-guardrail-replay.json"
CODE = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
GUARD_ADDED = {
    "AI 把换卡写成绝对结论；未证明适用于所有对局",
    "AI 称资源不足，但证据包显示存在抽牌/跳费槽/临时指挥点/预报/回手回收资源；该结论未核实",
}


def main():
    data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    BACKUP.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    packet = ai_review._evidence_packet({"code": CODE, "mode": "standard",
                                         "goal": "控制慢速"})
    resource = packet["resource_context"]
    replayed = 0
    for row in data.get("results") or []:
        if row.get("status") != "ok":
            continue
        model_unverified = [item for item in row.get("unverified") or []
                            if item not in GUARD_ADDED]
        review = {
            "schema": "kdiy.ai-review/1", "status": "ok",
            "verdict": row.get("verdict") or "",
            "summary": row.get("summary") or "",
            "dimensions": {}, "evidence": row.get("evidence") or [],
            "disagreements": [], "confidence": row.get("confidence") or "low",
            "proposed_changes": row.get("proposed_changes") or [],
            "prior_audit": [], "unverified": list(model_unverified),
            "tool_calls": [],
        }
        result = ai_review._guardrails(review, CODE, "standard", "控制慢速",
                                       resource=resource)
        row["proposed_changes"] = result["proposed_changes"]
        row["unverified"] = result["unverified"]
        row["validation_note"] = result.get("validation_note")
        row["resource_claim_conflict"] = result.get("resource_claim_conflict")
        row["confidence"] = result["confidence"]
        row["guardrail_replay"] = {
            "removed_model_unverified": [item for item in model_unverified
                                         if item not in result["unverified"]],
            "added": [item for item in result["unverified"]
                      if item not in model_unverified],
        }
        replayed += 1
    data["guardrail_replay"] = {
        "note": "本地重放修正后的守卫；未新增模型调用；verdict/summary/换卡原文未改",
        "model_calls": 0,
        "replayed_rows": replayed,
        "backup": str(BACKUP.relative_to(ROOT)),
        "false_positive_reason": "否定句中的“资源不足/普遍更优”被旧守卫当成肯定主张",
    }
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    print("P3_GUARDRAIL_REPLAY_OK rows=%d backup=%s" % (replayed, BACKUP.name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
