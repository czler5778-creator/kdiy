# -*- coding: utf-8 -*-
"""W-38：版本失效/重验流水线。

升级差异（upgrade_diff / changed_cards）→ 标记受影响卡/组合 stale → 重验（combo_verify）→
更新 CKB 的 version/verified 并清除 stale；报告可查询“过期 A/B 条目=0”。
"""
import json
import pathlib
import shutil
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
KB = ROOT / "tools" / "kb"
for path in (SIM, KB):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import capability_spec  # noqa: E402
import combo_verify  # noqa: E402


def mark_stale(db_path, changed_cards, detected_version, reason="upgrade_diff"):
    changed = set(changed_cards)
    db = sqlite3.connect(db_path)
    db.execute("DELETE FROM stale")
    db.execute("CREATE TABLE IF NOT EXISTS stale(item_type TEXT, item_id TEXT, reason TEXT, "
               "detected_version INTEGER)")
    touched = []
    for card_id in sorted(changed):
        exists = db.execute("SELECT 1 FROM cards WHERE card_id=?", (card_id,)).fetchone()
        if exists:
            db.execute("INSERT INTO stale VALUES ('card',?,?,?)",
                       (card_id, reason, detected_version))
    for combo_id, version in db.execute("SELECT combo_id, version FROM combos").fetchall():
        cards = [r[0] for r in db.execute(
            "SELECT card_id FROM combo_cards WHERE combo_id=?", (combo_id,))]
        if changed & set(cards):
            db.execute("INSERT INTO stale VALUES ('combo',?,?,?)",
                       (combo_id, reason, detected_version))
            touched.append(combo_id)
    db.commit()
    db.close()
    return {"changed": sorted(changed), "stale_combos": touched}


def stale_items(db_path):
    db = sqlite3.connect(db_path)
    rows = db.execute("SELECT item_type, item_id, reason, detected_version FROM stale").fetchall()
    db.close()
    return [{"item_type": r[0], "item_id": r[1], "reason": r[2],
             "detected_version": r[3]} for r in rows]


def _spec_for(db, combo_id):
    source = db.execute("SELECT source_json FROM combos WHERE combo_id=?",
                        (combo_id,)).fetchone()
    if not source:
        raise KeyError("CKB 无此组合：%s" % combo_id)
    spec_path = ROOT / source[0]
    return capability_spec.load_spec(spec_path)


def reverify(db_path, combo_id, current_version=None):
    db = sqlite3.connect(db_path)
    spec = _spec_for(db, combo_id)
    db.close()
    if current_version is not None:
        spec["version"] = current_version
    result = combo_verify.verify_spec(spec, write=False)
    db = sqlite3.connect(db_path)
    db.execute("UPDATE combos SET version=?, verified=? WHERE combo_id=?",
               (spec["version"], 1 if result["verified"] else 0, combo_id))
    db.execute("DELETE FROM stale WHERE item_type='combo' AND item_id=?", (combo_id,))
    db.commit()
    db.close()
    return {"combo_id": combo_id, "verified": result["verified"],
            "version": spec["version"],
            "replay_hash": result["verification"]["replay_hash"]}


def report(db_path, current_version):
    db = sqlite3.connect(db_path)
    stale = stale_items(db_path)
    stale_combo_ids = {row["item_id"] for row in stale if row["item_type"] == "combo"}
    combos = db.execute("SELECT combo_id, version, verified, capability_level, "
                        "evidence_grade FROM combos").fetchall()
    db.close()
    stale_high = [c[0] for c in combos
                  if c[0] in stale_combo_ids and c[4] in ("A", "B")]
    expired = [c[0] for c in combos if c[1] != current_version]
    return {"current_version": current_version,
            "combos": [{"combo_id": c[0], "version": c[1], "verified": bool(c[2]),
                        "capability_level": c[3], "evidence_grade": c[4],
                        "stale": c[0] in stale_combo_ids} for c in combos],
            "stale_items": stale,
            "stale_high_grade": stale_high,
            "expired_versions": expired,
            "gate_ok": not stale_high and not expired}


def copy_db(src, dst):
    dst = pathlib.Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    return dst


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(ROOT / "artifacts/kb/ckb-v1.sqlite3"))
    parser.add_argument("--invalidate", default="")
    parser.add_argument("--reverify", default="")
    parser.add_argument("--version", type=int, default=219)
    args = parser.parse_args()
    if args.invalidate:
        changed = [x.strip() for x in args.invalidate.split(",") if x.strip()]
        print(json.dumps(mark_stale(args.db, changed, args.version), ensure_ascii=False))
    if args.reverify:
        print(json.dumps(reverify(args.db, args.reverify, args.version), ensure_ascii=False))
    print(json.dumps(report(args.db, args.version), ensure_ascii=False, indent=1))
