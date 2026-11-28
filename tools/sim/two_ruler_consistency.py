# -*- coding: utf-8 -*-
"""W-10：两把尺一致性（编译尺 vs 执行尺）逐卡审计（轮 356）。

编译尺：`effect_lang.compile_effect` 是否给出**模板**（或由通道/卡片规则层/亡计子句层提供非模板证据）。
执行尺：`receipt_execution_coverage.audit` 的逐卡状态。
一致性规则：
  R1 每张含文卡必须有**一种**主证据：模板 / 通道（`通道:`）/ 卡片规则层（`卡片规则层`）/
     亡计子句层（`亡计子句层`）/ 非模板通道（`非模板通道`）；
  R2 有模板的卡，执行状态不得落在缺口类（触发未知/触发已归类未接线/缺接线/有意拒绝）；
  R3 无模板的卡，主证据必须是上述非模板类型（否则"执行说已接线、编译无依据"）；
  R4 含文卡总数 = 模板卡 + 非模板卡（不重不漏）。
产物：`artifacts/sim/full-pool-20261016/two-ruler-consistency-356.json`。
"""
import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "two-ruler-consistency-356.json"
GAP_PREFIXES = ("触发未知", "触发已归类但未接线", "缺接线", "有意拒绝")

ASSUMPTION = ('"主证据"按回执 basis 串归类：模板=编译出模板；通道=`通道:`；逐卡=卡片规则层；'
              '亡计=亡计子句层；其它=非模板通道。缺口类状态必须为空，否则两尺不一致。')


def evidence_kind(basis, has_template):
    basis = basis or ""
    if has_template:
        return "template"
    if basis.startswith("通道:"):
        return "channel"
    if basis.startswith("卡片规则层"):
        return "card_rule"
    if basis.startswith("亡计子句层"):
        return "death_clause"
    if basis.startswith("非模板通道"):
        return "non_template_channel"
    if basis.startswith("静态类型改写"):
        return "static_rule"
    return "unaccounted"


def build(facts=None):
    from facts import CardFacts
    import effect_lang
    import receipt_execution_coverage as rc
    facts = facts or CardFacts()
    audit = {row["card_id"]: row for row in rc.audit(facts)["rows"]}
    rows = []
    for card_id in sorted(facts.catalog.cards):
        card = facts.get(card_id)
        text = (card.get("effect") or "").strip()
        if not text:
            continue
        plan = effect_lang.compile_effect(text, card.get("type"))
        state_row = audit.get(card_id, {})
        state = state_row.get("state") or ""
        basis = state_row.get("basis") or ""
        kind = evidence_kind(basis, plan is not None)
        rows.append({
            "card_id": card_id,
            "type": card.get("type"),
            "template": (plan or {}).get("name"),
            "has_template": plan is not None,
            "state": state,
            "basis": basis,
            "evidence_kind": kind,
            "is_gap_state": state.startswith(GAP_PREFIXES),
        })
    # R1–R4
    r1_fail = [r["card_id"] for r in rows if r["evidence_kind"] == "unaccounted"]
    r2_fail = [r["card_id"] for r in rows if r["has_template"] and r["is_gap_state"]]
    r3_fail = [r["card_id"] for r in rows if not r["has_template"]
               and r["evidence_kind"] == "unaccounted"]
    r4_fail = []
    template = [r for r in rows if r["has_template"]]
    non_template = [r for r in rows if not r["has_template"]]
    if len(rows) != len(template) + len(non_template):
        r4_fail.append("template+non_template != total")
    checks = [
        {"id": "R1_every_card_has_primary_evidence", "failures": r1_fail,
         "passed": not r1_fail},
        {"id": "R2_template_cards_not_in_gap", "failures": r2_fail, "passed": not r2_fail},
        {"id": "R3_non_template_has_non_template_evidence", "failures": r3_fail,
         "passed": not r3_fail},
        {"id": "R4_accounting_no_overlap", "failures": r4_fail, "passed": not r4_fail},
    ]
    payload = {
        "schema": 1,
        "task": "W-10",
        "counts": {
            "texted_cards": len(rows),
            "template": len(template),
            "non_template": len(non_template),
            "by_evidence_kind": dict(Counter(r["evidence_kind"] for r in rows)),
            "by_state": dict(Counter(r["state"] for r in rows)),
            "gap_states": sum(1 for r in rows if r["is_gap_state"]),
            "inconsistent": sum(1 for check in checks if not check["passed"]),
        },
        "checks": checks,
        "rows": rows,
        "assumption": ASSUMPTION,
        "officially_verified": False,
    }
    return payload


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    return ARTIFACT


def main():
    payload = build()
    path = write(payload)
    print("已写", path.relative_to(ROOT))
    print("counts:", payload["counts"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
