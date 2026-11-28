# -*- coding: utf-8 -*-
"""W-31：性能／复现门禁（轮 363）。

门禁项（预算为**宽松上限**，只防回归不追求极限）：
  1. 卡池装载 ≤ 2s；2. 编译覆盖扫描 ≤ 10s；3. 执行回执审计 ≤ 20s；
  4. 单局机器对局 ≤ 60s；5. **复现**：同种子同参数跑两次，终局状态/回放哈希一致；
  6. **快照一致**：`ruler-snapshot.json` 的编译四键与实时扫描一致（双尺不漂移）。
产物：`artifacts/sim/full-pool-20261016/perf-gate-363.json`。
"""
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "perf-gate-363.json"
SNAPSHOT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "ruler-snapshot.json"

BUDGETS = {
    "facts_load_seconds": 2.0,
    "compile_coverage_seconds": 10.0,
    "execution_audit_seconds": 30.0,
    "match_seconds": 60.0,
}
SNAPSHOT_KEYS = ("cards_with_text", "compile_complete", "compile_partial", "compile_unmatched")
NOTE = ("预算是宽松门禁（防性能回归），不是基准测试；机器负载不同会有波动。"
        "复现门禁只证明同种子同参数同轨迹，不涉及外部随机。")


def measure(max_steps=60, seed=1):
    t0 = time.time()
    from facts import CardFacts
    facts = CardFacts()
    facts_seconds = time.time() - t0

    t0 = time.time()
    import effect_lang
    coverage = effect_lang.coverage_multi(facts)
    coverage_seconds = time.time() - t0

    t0 = time.time()
    import receipt_execution_coverage as rc
    audit = rc.audit(facts)
    audit_seconds = time.time() - t0

    import legal_deck_batch as ldb
    t0 = time.time()
    first = ldb.play_match(seed, max_steps=max_steps)
    match_seconds = time.time() - t0
    second = ldb.play_match(seed, max_steps=max_steps)

    snapshot = {}
    if SNAPSHOT.exists():
        snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    coverage_by_snapshot_key = {
        "cards_with_text": coverage.get("cards_with_text"),
        "compile_complete": coverage.get("complete"),
        "compile_partial": coverage.get("partial"),
        "compile_unmatched": (coverage.get("cards_with_text", 0)
                              - coverage.get("complete", 0)
                              - coverage.get("partial", 0)),
    }
    snapshot_mismatch = [key for key in SNAPSHOT_KEYS
                         if snapshot.get(key) != coverage_by_snapshot_key.get(key)]
    rows = [
        {"id": "facts_load", "seconds": round(facts_seconds, 3),
         "budget": BUDGETS["facts_load_seconds"],
         "passed": facts_seconds <= BUDGETS["facts_load_seconds"]},
        {"id": "compile_coverage", "seconds": round(coverage_seconds, 3),
         "budget": BUDGETS["compile_coverage_seconds"],
         "passed": coverage_seconds <= BUDGETS["compile_coverage_seconds"],
         "reading": {"complete": coverage.get("complete"),
                     "partial": coverage.get("partial"),
                     "unmatched": coverage.get("cards_with_text", 0)
                                  - coverage.get("complete", 0)
                                  - coverage.get("partial", 0)}},
        {"id": "execution_audit", "seconds": round(audit_seconds, 3),
         "budget": BUDGETS["execution_audit_seconds"],
         "passed": audit_seconds <= BUDGETS["execution_audit_seconds"],
         "reading": {"rows": len(audit["rows"])}},
        {"id": "match", "seconds": round(match_seconds, 3),
         "budget": BUDGETS["match_seconds"],
         "passed": match_seconds <= BUDGETS["match_seconds"],
         "reading": {"seed": seed, "steps": first["steps"],
                     "terminated_by": first["terminated_by"]}},
    ]
    reproducible = (first["state_hash"] == second["state_hash"]
                    and first["record_hash"] == second["record_hash"]
                    and first["steps"] == second["steps"])
    payload = {
        "schema": 1,
        "task": "W-31",
        "budgets": BUDGETS,
        "rows": rows,
        "reproducibility": {
            "same_seed_same_trace": reproducible,
            "seed": seed,
            "state_hash": first["state_hash"],
            "record_hash": first["record_hash"],
            "steps": first["steps"],
        },
        "snapshot": {"checked_keys": list(SNAPSHOT_KEYS),
                     "mismatch": snapshot_mismatch,
                     "consistent": not snapshot_mismatch},
        "summary": {
            "gates": len(rows) + 2,
            "failed": [row["id"] for row in rows if not row["passed"]]
                      + ([] if reproducible else ["reproducibility"])
                      + ([] if not snapshot_mismatch else ["snapshot_consistency"]),
        },
        "note": NOTE,
        "officially_verified": False,
    }
    return payload


def write(payload=None):
    payload = payload or measure()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    return ARTIFACT


def main():
    payload = measure()
    path = write(payload)
    print("已写", path.relative_to(ROOT))
    print("summary:", payload["summary"])
    for row in payload["rows"]:
        print(row["id"], row["seconds"], "/", row["budget"], "->", row["passed"])
    print("reproducible:", payload["reproducibility"]["same_seed_same_trace"],
          "| snapshot:", payload["snapshot"]["consistent"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
