# -*- coding: utf-8 -*-
"""W-25c：CKB 查询 API/CLI（card_capability / combos_with / combo_steps / counters / search_cards）。

每个结果都带：capability_level（L0–L4）、evidence_grade（A–D）、version、证据路径/sha。
无证据返回 status=no_evidence，禁止猜测。
"""
import argparse
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import layout as _layout  # noqa: E402

DB = _layout.ckb_path()
COVERAGE = _layout.ckb_coverage_path()
CKB_REL = DB.relative_to(_layout.ROOT).as_posix()


def _connect():
    return sqlite3.connect("file:%s?mode=ro" % DB.as_posix(), uri=True)


def _coverage():
    return json.loads(COVERAGE.read_text(encoding="utf-8"))


def _evidence(paths, grade):
    out = []
    for rel, sha in paths:
        out.append({"path": rel, "sha256": sha, "grade": grade})
    return out


def _no(reason, op, **extra):
    return dict({"status": "no_evidence", "op": op, "reason": reason,
                 "capability_level": None, "evidence_grade": None}, **extra)


def _spec_for(combo_id, source_json):
    path = ROOT / source_json
    if not path.exists():
        return {}
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return spec if spec.get("combo_id") == combo_id else {}


def search_cards(query, limit=20):
    db = _connect()
    rows = db.execute(
        "SELECT card_id, name_en, name_zh FROM fts_cards WHERE fts_cards MATCH ? LIMIT ?",
        ('"%s"' % query.replace('"', ''), limit)).fetchall()
    db.close()
    cards = [{"card_id": r[0], "name_en": r[1], "name_zh": r[2]} for r in rows]
    if not cards:
        return _no("FTS 无命中", "search_cards", query=query)
    cov = _coverage()
    return {"status": "ok", "op": "search_cards", "query": query, "cards": cards,
            "capability_level": "L1", "evidence_grade": "A",
            "version": cov["version"],
            "evidence": _evidence([(CKB_REL, cov["db_sha256"])], "A")}


def card_capability(card_id):
    db = _connect()
    row = db.execute("SELECT * FROM cards WHERE card_id=?", (card_id,)).fetchone()
    if not row:
        db.close()
        return _no("CKB 无此卡", "card_capability", card_id=card_id)
    cols = [d[0] for d in db.execute("SELECT * FROM cards LIMIT 0").description]
    card = dict(zip(cols, row))
    clauses = [{"lang": r[0], "idx": r[1], "text": r[2], "label": r[3]}
               for r in db.execute(
                   "SELECT lang, idx, text, label FROM clauses WHERE card_id=? ORDER BY lang, idx",
                   (card_id,))]
    atoms = [{"lang": r[0], "idx": r[1], "trigger": r[2], "target": r[3],
              "role": r[4], "amount": r[5], "duration": r[6], "condition": r[7],
              "choice_random": r[8]}
             for r in db.execute(
                 "SELECT lang, idx, trigger, target, role, amount, duration, condition, "
                 "choice_random FROM features WHERE card_id=? ORDER BY lang, idx", (card_id,))]
    roles = [r[0] for r in db.execute(
        "SELECT role FROM card_roles WHERE card_id=? ORDER BY hits DESC", (card_id,))]
    rulings = [r[0] for r in db.execute(
        "SELECT ruling_id FROM card_ruling WHERE card_id=?", (card_id,))]
    combos = [r[0] for r in db.execute(
        "SELECT combo_id FROM combo_cards WHERE card_id=?", (card_id,))]
    template = (db.execute("SELECT template FROM implementations WHERE card_id=?",
                           (card_id,)).fetchone() or [None])[0]
    db.close()
    level = "L1" if (clauses or atoms or roles) else "L0"
    cov = _coverage()
    return {"status": "ok", "op": "card_capability", "card": card,
            "clauses": clauses, "atoms": atoms, "roles": roles,
            "rulings": rulings, "combos": combos, "template": template,
            "capability_level": level, "evidence_grade": "A",
            "version": cov["version"],
            "evidence": _evidence([(CKB_REL, cov["db_sha256"])], "A")}


def combos_with(card_id):
    db = _connect()
    exists = db.execute("SELECT 1 FROM cards WHERE card_id=?", (card_id,)).fetchone()
    rows = db.execute(
        "SELECT c.combo_id, c.name, c.capability_level, c.evidence_grade, c.verified, c.source_json "
        "FROM combos c JOIN combo_cards cc ON cc.combo_id=c.combo_id WHERE cc.card_id=?",
        (card_id,)).fetchall()
    db.close()
    if not exists:
        return _no("CKB 无此卡", "combos_with", card_id=card_id)
    if not rows:
        return _no("该卡暂无已验证组合", "combos_with", card_id=card_id)
    cov = _coverage()
    combos = []
    evidence = []
    for combo_id, name, level, grade, verified, source_json in rows:
        spec = _spec_for(combo_id, source_json)
        combos.append({"combo_id": combo_id, "name": name,
                       "capability_level": level, "evidence_grade": grade,
                       "verified": bool(verified),
                       "cards": spec.get("cards") or [],
                       "sequence": spec.get("sequence") or []})
        evidence.extend(_evidence([(source_json, None)], grade))
    return {"status": "ok", "op": "combos_with", "card_id": card_id, "combos": combos,
            "capability_level": "L3", "evidence_grade": "B",
            "version": cov["version"], "evidence": evidence}


def combo_steps(combo_id):
    db = _connect()
    row = db.execute(
        "SELECT combo_id, name, version, capability_level, evidence_grade, verified, source_json "
        "FROM combos WHERE combo_id=?", (combo_id,)).fetchone()
    if not row:
        db.close()
        return _no("CKB 无此组合", "combo_steps", combo_id=combo_id)
    failures = [r[0] for r in db.execute(
        "SELECT mode FROM failure_modes WHERE combo_id=?", (combo_id,))]
    evid = db.execute(
        "SELECT path, sha256, verified FROM combo_evidence WHERE combo_id=?", (combo_id,)).fetchone()
    db.close()
    spec = _spec_for(combo_id, row[6])
    cov = _coverage()
    return {"status": "ok", "op": "combo_steps", "combo_id": combo_id,
            "name": row[1], "version": row[2],
            "capability_level": row[3], "evidence_grade": row[4],
            "verified": bool(row[5]),
            "cards": spec.get("cards") or [],
            "setup": spec.get("setup") or {},
            "sequence": spec.get("sequence") or [],
            "expected": spec.get("expected") or {},
            "failure_modes": failures,
            "evidence": (_evidence([(evid[0], evid[1])], row[4]) if evid else [])
                        + _evidence([(CKB_REL, cov["db_sha256"])], "A")}


def counters(combo_id):
    db = _connect()
    exists = db.execute("SELECT 1 FROM combos WHERE combo_id=?", (combo_id,)).fetchone()
    rows = db.execute("SELECT counter, basis FROM counter_edges WHERE combo_id=?",
                      (combo_id,)).fetchall()
    db.close()
    if not exists:
        return _no("CKB 无此组合", "counters", combo_id=combo_id)
    return {"status": "ok", "op": "counters", "combo_id": combo_id,
            "counters": [{"counter": r[0], "basis": r[1]} for r in rows],
            "capability_level": "L3", "evidence_grade": "C",
            "version": _coverage()["version"],
            "evidence": [{"path": CKB_REL, "grade": "A"}]}


def owner_reports(query, limit=20):
    """按关键词检索所有者答复（CKB owner_reports）。"""
    db = _connect()
    like = "%" + (query or "") + "%"
    rows = db.execute(
        "SELECT report_id, date, condition, statement, original_answer, status, scope_note "
        "FROM owner_reports WHERE statement LIKE ? OR condition LIKE ? OR original_answer LIKE ? "
        "OR scope_note LIKE ? "
        "ORDER BY report_id LIMIT ?", (like, like, like, like, limit)).fetchall()
    total = db.execute("SELECT count(*) FROM owner_reports").fetchone()[0]
    db.close()
    if not rows:
        return _no("CKB 无匹配的所有者答复", "owner_reports", query=query, total=total)
    return {"status": "ok", "op": "owner_reports", "query": query, "total": total,
            "reports": [{"id": r[0], "date": r[1], "condition": r[2], "statement": r[3],
                         "original_answer": r[4], "status": r[5], "scope_note": r[6]} for r in rows]}


def owner_report(query):
    """按编号取单条所有者答复（如 PLAYER-073），也支持关键词取最近一条。"""
    db = _connect()
    row = db.execute(
        "SELECT report_id, date, condition, statement, original_answer, status, scope_note "
        "FROM owner_reports WHERE report_id=?", (query,)).fetchone()
    db.close()
    if not row:
        return _no("CKB 无此编号", "owner_report", query=query)
    return {"status": "ok", "op": "owner_report",
            "report": {"id": row[0], "date": row[1], "condition": row[2], "statement": row[3],
                       "original_answer": row[4], "status": row[5], "scope_note": row[6]}}


OPS = {"search_cards": search_cards, "card_capability": card_capability,
       "combos_with": combos_with, "combo_steps": combo_steps, "counters": counters,
       "owner_reports": owner_reports, "owner_report": owner_report}


def query(op, **kwargs):
    if op not in OPS:
        return _no("未知查询 op", op)
    return OPS[op](**kwargs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("op", choices=sorted(OPS))
    parser.add_argument("--card-id")
    parser.add_argument("--combo-id")
    parser.add_argument("--query")
    args = parser.parse_args()
    kwargs = {}
    if args.card_id:
        kwargs["card_id"] = args.card_id
    if args.combo_id:
        kwargs["combo_id"] = args.combo_id
    if args.query:
        kwargs["query"] = args.query
    print(json.dumps(query(args.op, **kwargs), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
