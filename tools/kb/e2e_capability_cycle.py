# -*- coding: utf-8 -*-
"""P5 / W-43：能力获取循环端到端验收（一条命令）。

链：spec → 模拟验证（正例+反例+回放哈希）→ CKB 入库 → AI 查询（带 L 级/证据级/引用）
→ 模拟版本失效（stale）→ 重验恢复 → 报告。

跑：python -X utf8 tools/kb/e2e_capability_cycle.py
产物：artifacts/kb/e2e-capability-cycle.json
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
KB = ROOT / "tools" / "kb"
for path in (SIM, KB):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import layout as _layout  # noqa: E402
import build_ckb  # noqa: E402
import capability_spec  # noqa: E402
import ckb_query  # noqa: E402
import combo_verify  # noqa: E402
import coverage_metrics  # noqa: E402
import gates_ckb  # noqa: E402
import stale_pipeline  # noqa: E402
import ai_protocol  # noqa: E402

ART = ROOT / "artifacts" / "kb" / "e2e-capability-cycle.json"
SPECS = sorted((ROOT / "artifacts" / "sim" / "full-pool-20261016").glob("combo-*-spec.json"))
TMP = ROOT / "artifacts" / "kb" / "_tmp-e2e-stale.sqlite3"


def run():
    version = _layout.game_version()
    sys.path.insert(0, str(SIM))  # sim 优先于 mechanics 同名模块
    steps = []

    verified = {}
    for path in SPECS:
        spec = capability_spec.load_spec(path)
        result = combo_verify.verify_spec(spec)
        verified[spec["combo_id"]] = {
            "verified": result["verified"],
            "capability_level": result["capability_level"],
            "evidence_grade": result["evidence_grade"],
            "replay_hash": result["verification"]["replay_hash"],
            "negatives": result["verification"]["negatives_count"],
        }
    steps.append({"step": "spec_to_simulation", "ok": all(v["verified"] for v in verified.values()),
                  "detail": verified})

    coverage = build_ckb.build()
    steps.append({"step": "ckb_build", "ok": coverage["counts"]["combos"] >= 2,
                  "detail": {"combos": coverage["counts"]["combos"],
                             "cards": coverage["counts"]["cards"],
                             "features": coverage["counts"]["features"]}})

    queries, answers = {}, {}
    for combo_id in verified:
        q = ckb_query.combo_steps(combo_id)
        queries[combo_id] = {"status": q.get("status"),
                             "level": q.get("capability_level"),
                             "grade": q.get("evidence_grade")}
        answers[combo_id] = ai_protocol.answer_request(
            {"op": "combo_steps", "args": {"combo_id": combo_id}})
    query_ok = all(q["status"] == "ok" for q in queries.values())
    answer_ok = all(not a["refused"] and a["citations"]
                    and a["capability_level"] == "L3" and a["evidence_grade"] == "B"
                    for a in answers.values())
    steps.append({"step": "ai_query", "ok": query_ok and answer_ok,
                  "detail": {"queries": queries,
                             "answers": {k: {"refused": v["refused"],
                                             "citations": len(v["citations"]),
                                             "level": v["capability_level"],
                                             "grade": v["evidence_grade"]}
                                         for k, v in answers.items()}}})

    stale_pipeline.copy_db(ROOT / "artifacts" / "kb" / "ckb-v1.sqlite3", TMP)
    changed = sorted({c["card_id"] for path in SPECS
                      for c in capability_spec.load_spec(path)["cards"]})
    marked = stale_pipeline.mark_stale(TMP, changed, version)
    stale_report = stale_pipeline.report(TMP, version)
    reverified = {combo_id: stale_pipeline.reverify(TMP, combo_id, version)
                  for combo_id in verified}
    fresh_report = stale_pipeline.report(TMP, version)
    TMP.unlink(missing_ok=True)
    steps.append({"step": "version_invalidation", "ok": (
        not stale_report["gate_ok"] and fresh_report["gate_ok"]
        and all(r["verified"] for r in reverified.values())),
        "detail": {"changed_cards": changed, "stale_combos": marked["stale_combos"],
                   "reverified": reverified,
                   "stale_gate_before": stale_report["gate_ok"],
                   "gate_after": fresh_report["gate_ok"]}})

    metrics = coverage_metrics.build()
    checks = gates_ckb.run()
    steps.append({"step": "metrics_and_gates", "ok": metrics["gate_ok"] and checks["result"] == "PASS",
                  "detail": {"metrics_gate": metrics["gate_ok"],
                             "ckb_gates": checks["result"]}})

    report = {"schema": 1, "task": "e2e-capability-cycle",
              "version": version, "combos": sorted(verified),
              "steps": steps, "ok": all(step["ok"] for step in steps),
              "officially_verified": False}
    ART.parent.mkdir(parents=True, exist_ok=True)
    ART.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    report = run()
    print(json.dumps({"ok": report["ok"], "combos": report["combos"],
                      "steps": [{"step": s["step"], "ok": s["ok"]} for s in report["steps"]]},
                     ensure_ascii=False))
    sys.exit(0 if report["ok"] else 1)
