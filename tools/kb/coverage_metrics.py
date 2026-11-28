# -*- coding: utf-8 -*-
"""W-40：能力循环覆盖度量与门禁（L 级分布/新鲜度/AI 引用率/复现）。"""
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
KB = ROOT / "tools" / "kb"
SIM = ROOT / "tools" / "sim"
for path in (KB, SIM):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout  # noqa: E402
import ai_protocol  # noqa: E402
import ckb_query  # noqa: E402

DB = _layout.ckb_path()
OUT = ROOT / "artifacts" / "kb" / "coverage-metrics.json"
EVAL = ROOT / "data" / "kb" / "ai-eval-cases.json"
VERSION = _layout.game_version()


def build():
    db = sqlite3.connect(DB)
    cards = db.execute("SELECT count(*) FROM cards").fetchone()[0]
    with_roles = db.execute("SELECT count(DISTINCT card_id) FROM card_roles").fetchone()[0]
    combos = db.execute("SELECT combo_id, version, verified, capability_level, evidence_grade "
                        "FROM combos").fetchall()
    stale = db.execute("SELECT item_type, item_id FROM stale").fetchall()
    grade_d = db.execute("SELECT count(*) FROM evidence WHERE grade='D'").fetchone()[0]
    db.close()
    stale_high = [c[0] for c in combos if c[0] in {s[1] for s in stale if s[0] == "combo"}
                  and c[4] in ("A", "B")]
    expired = [c[0] for c in combos if c[1] != VERSION]
    cases = json.loads(EVAL.read_text(encoding="utf-8"))["cases"]
    cited = total_answer = refused = 0
    bad = []
    for case in cases:
        out = (ai_protocol.answer_request(case["request"]) if "request" in case
               else ai_protocol.answer_question(case["question"]))
        if out["refused"]:
            refused += 1
        else:
            total_answer += 1
            if out["citations"]:
                cited += 1
            else:
                bad.append(case["id"])
    citation_rate = (cited / total_answer) if total_answer else 0.0
    metrics = {
        "schema": 1, "task": "coverage-metrics", "version": VERSION,
        "cards": {"total": cards, "with_roles": with_roles,
                  "role_coverage": with_roles / cards if cards else 0},
        "combos": {
            "total": len(combos),
            "verified": sum(1 for c in combos if c[2]),
            "by_level": {level: sum(1 for c in combos if c[3] == level)
                         for level in ("L0", "L1", "L2", "L3", "L4")},
            "by_grade": {g: sum(1 for c in combos if c[4] == g)
                         for g in ("A", "B", "C", "D")},
        },
        "freshness": {"stale_items": len(stale), "stale_high_grade": stale_high,
                      "expired_versions": expired},
        "ai": {"cases": len(cases), "answered": total_answer, "refused": refused,
               "citation_rate": citation_rate, "missing_citations": bad},
        "gates": {
            "d_grade_evidence_zero": grade_d == 0,
            "stale_high_grade_zero": not stale_high,
            "expired_versions_zero": not expired,
            "citation_rate_100": citation_rate == 1.0,
            "verified_combo_present": any(c[2] for c in combos),
        },
    }
    metrics["gate_ok"] = all(metrics["gates"].values())
    OUT.write_text(json.dumps(metrics, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return metrics


if __name__ == "__main__":
    m = build()
    print(json.dumps(m["gates"], ensure_ascii=False))
    print("gate_ok:", m["gate_ok"], "| metrics:", OUT.relative_to(ROOT))
    sys.exit(0 if m["gate_ok"] else 1)
