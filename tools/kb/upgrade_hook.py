# -*- coding: utf-8 -*-
"""W-49：升级即失效 hook——按 changed_cards 标记 CKB stale；无法确定变更卡时全量组合失效。"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
KB = ROOT / "tools" / "kb"
if str(KB) not in sys.path:
    sys.path.insert(0, str(KB))
import stale_pipeline  # noqa: E402

DB = ROOT / "artifacts" / "kb" / "ckb-v1.sqlite3"
OUT = ROOT / "artifacts" / "kb" / "upgrade-hook.json"


def run(changed, version, db=None):
    db = pathlib.Path(db) if db else DB
    if not db.exists():
        return {"ok": False, "reason": "CKB 不存在", "db": str(db)}
    if changed:
        changed = [c for c in changed if c]
    else:
        # 无法确定变更卡：保守地把所有组合涉及的卡视为变更，全部 stale
        import sqlite3
        conn = sqlite3.connect(db)
        changed = [r[0] for r in conn.execute("SELECT DISTINCT card_id FROM combo_cards")]
        conn.close()
    marked = stale_pipeline.mark_stale(db, changed, version, reason="upgrade")
    report = stale_pipeline.report(db, version)
    payload = {"schema": 1, "task": "upgrade-hook", "version": version,
               "changed": changed, "stale_combos": marked["stale_combos"],
               "report": report, "ok": True}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--changed", default="")
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--db", default="")
    args = parser.parse_args()
    changed = [x.strip() for x in args.changed.split(",") if x.strip()]
    print(json.dumps(run(changed, args.version, args.db or None), ensure_ascii=False))
