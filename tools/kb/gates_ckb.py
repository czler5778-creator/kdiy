# -*- coding: utf-8 -*-
"""W-32：CKB 数据库 G1–G6 一致性门禁。"""
import hashlib
import json
import pathlib
import sqlite3
import sys
sys.path.append(str(pathlib.Path(__file__).resolve().parents[2] / 'tools' / 'mechanics'))  # 末端：避免 sources 等模块被 mechanics 同名覆盖
import domain  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import layout as _layout  # noqa: E402

DB = _layout.ckb_path()
COVERAGE = _layout.ckb_coverage_path()
OUT = ROOT / "artifacts" / "kb" / "ckb-gates.json"


def _sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def run():
    db = sqlite3.connect(DB)
    cov = json.loads(COVERAGE.read_text(encoding="utf-8"))
    gates = {}
    cards = db.execute("SELECT count(*) FROM cards").fetchone()[0]
    library = db.execute("SELECT count(*) FROM cards WHERE source_kind='library'").fetchone()[0]
    weather = db.execute("SELECT count(*) FROM cards WHERE source_kind='weather_variant'").fetchone()[0]
    gates["G1_official_pool"] = (cards == domain.PINS['cards'] + weather and weather == 27)
    clauses = db.execute("SELECT count(*) FROM clauses").fetchone()[0]
    features = db.execute("SELECT count(*) FROM features").fetchone()[0]
    semantic = db.execute("SELECT count(*) FROM features WHERE has_semantic=1").fetchone()[0]
    gates["G2_clause_coverage"] = (features == clauses and clauses >= domain.PINS['clauses']
                                   and semantic / features >= 0.95)
    missing_sources = db.execute(
        "SELECT count(*) FROM features WHERE source_sha IS NULL OR source_sha=''").fetchone()[0]
    combo_evidence_ok = True
    for path, sha, verified in db.execute(
            "SELECT path, sha256, verified FROM combo_evidence").fetchall():
        target = ROOT / path
        combo_evidence_ok = combo_evidence_ok and target.exists() and _sha(target) == sha
    gates["G3_interpretation_cited"] = missing_sources == 0 and combo_evidence_ok
    with_template = db.execute(
        "SELECT count(*) FROM implementations WHERE template IS NOT NULL").fetchone()[0]
    texted = db.execute("SELECT count(*) FROM cards WHERE has_effect=1").fetchone()[0]
    gates["G4_implementation_mapping"] = with_template / cards >= 0.90 and with_template >= 1500
    rulings = db.execute("SELECT count(*) FROM owner_rulings").fetchone()[0]
    cards_ruled = db.execute("SELECT count(DISTINCT card_id) FROM card_ruling").fetchone()[0]
    gates["G5_ruling_landing"] = rulings >= 60 and cards_ruled > 0
    evidence_ok = True
    for kind, path, sha, grade in db.execute(
            "SELECT kind, path, sha256, grade FROM evidence").fetchall():
        if path.startswith("data/mechanics/card-semantics"):
            continue
        target = ROOT / path
        evidence_ok = evidence_ok and target.exists()
        if sha and target.exists() and len(sha) == 64:
            evidence_ok = evidence_ok and _sha(target) == sha
    gates["G6_source_traceable"] = (evidence_ok
                                    and cov["db_sha256"] == _sha(DB))
    db.close()
    payload = {"schema": 1, "task": "ckb-gates", "result": "PASS" if all(gates.values()) else "FAIL",
               "gates": gates, "counts": {"cards": cards, "clauses": clauses,
                                          "features": features, "semantic": semantic,
                                          "templates": with_template, "texted": texted,
                                          "rulings": rulings, "cards_ruled": cards_ruled}}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    p = run()
    print("CKB gates:", p["result"], json.dumps(p["gates"], ensure_ascii=False))
    sys.exit(0 if p["result"] == "PASS" else 1)
