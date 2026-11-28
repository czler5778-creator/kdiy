# -*- coding: utf-8 -*-
"""W-47：自动候选发现——从知识案例/CKB 缺口/关系边生成组合假设队列（C 级，未验证）。"""
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import layout as _layout  # noqa: E402

OUT = ROOT / "artifacts" / "kb" / "hypothesis-queue.json"
CASES = ROOT / "data" / "quality" / "knowledge-cases" / "package.json"
DB = ROOT / "artifacts" / "kb" / "ckb-v1.sqlite3"


def _case_cards(code, mode="standard"):
    import deck_sim
    payload = deck_sim._parse(code, mode or "standard")
    return [c["card_id"] for c in payload["deck"]["cards"]]


def build():
    db = sqlite3.connect(DB)
    existing = {r[0] for r in db.execute("SELECT combo_id FROM combos")}
    combo_cards = {r[0] for r in db.execute("SELECT DISTINCT card_id FROM combo_cards")}
    no_roles = [r[0] for r in db.execute(
        "SELECT card_id FROM cards WHERE card_id NOT IN (SELECT card_id FROM card_roles)")]
    role_only = [r[0] for r in db.execute(
        "SELECT card_id FROM card_roles WHERE card_id NOT IN "
        "(SELECT card_id FROM combo_cards) GROUP BY card_id")]
    edges = [(r[0], r[1], r[2]) for r in db.execute(
        "SELECT card_id, other_id, relation FROM synergy_edges")]
    db.close()
    cases = json.loads(CASES.read_text(encoding="utf-8"))["data"]["cases"]
    queue, seen = [], set()

    def add(item):
        key = (item["kind"], tuple(item["cards"]))
        if key in seen:
            return
        seen.add(key)
        queue.append(item)

    for case in cases:
        rev = case["revisions"][-1]
        draft = rev["draft"]
        name = draft.get("name") or ""
        if not any(k in name for k in ("OTK", "组合", "自炸", "跳", "剃头", "高油")):
            continue
        try:
            cards = _case_cards(draft.get("code") or "", draft.get("mode"))
        except Exception:
            continue
        if any(c in combo_cards for c in cards):
            continue  # 已有组合涉及该案例卡，先去重
        add({"id": "case:%s" % case["id"][:8], "kind": "case_seed",
             "cards": cards, "source": "knowledge-case:%s" % name,
             "reason": "思路案例含 OTK/组合技描述但 CKB 无已验证组合",
             "capability_level": "L2_target", "evidence_grade": "C",
             "status": "open", "priority": 1})
    for cid in role_only[:20]:
        add({"id": "role:%s" % cid, "kind": "card_role_gap", "cards": [cid],
             "source": "ckb:card_roles", "reason": "有角色标签但无已验证组合",
             "capability_level": "L1_target", "evidence_grade": "C",
             "status": "open", "priority": 3})
    for a, b, rel in edges:
        add({"id": "edge:%s:%s" % (a, b), "kind": "synergy_edge", "cards": [a, b],
             "source": "ckb:synergy_edges:%s" % rel,
             "reason": "CKB 协同边但无对应已验证组合",
             "capability_level": "L2_target", "evidence_grade": "C",
             "status": "open", "priority": 2})
    for cid in no_roles[:20]:
        add({"id": "norole:%s" % cid, "kind": "role_missing", "cards": [cid],
             "source": "ckb:cards", "reason": "卡无角色/原子特征，需补特征或确认无效果",
             "capability_level": "L1_target", "evidence_grade": "C",
             "status": "open", "priority": 4})
    queue.sort(key=lambda x: (x["priority"], x["kind"], x["id"]))
    payload = {"schema": 1, "task": "hypothesis-queue", "version": _layout.game_version(),
               "source": "discover_candidates", "count": len(queue),
               "existing_combos": sorted(existing), "items": queue}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    p = build()
    print("hypotheses:", p["count"], "| existing combos:", p["existing_combos"])
    for item in p["items"][:8]:
        print(" ", item["kind"], item["cards"][:4], "|", item["source"])
