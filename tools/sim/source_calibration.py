# -*- coding: utf-8 -*-
"""W-30：统一证据来源校准表 ＋ 冲突记录（轮 362）。

汇总四类来源并给出统一分级：
  · 所有者裁定台账（`data/rules/rulings-unified.json`，63 条：机器台账／DOC 裁定／逐字裁定）；
  · 官方库来源表（`library-v218.sqlite3` 的 `sources`，83 条：authority/availability/sha256）；
  · 官方客户端百科／玩家报告（同库表）；
  · 裁定台账的 `source_hashes`（逐文件 sha256，用于**校准来源未被篡改**）。
冲突记录：同别名指向多条裁定（R39／R44 编号冲突，已由 aliases 解决）、来源缺失、非官方权威。
产物：`artifacts/sim/full-pool-20261016/source-calibration-362.json`。
"""
import hashlib
import json
import pathlib
import sqlite3
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "source-calibration-362.json"
RULINGS = ROOT / "data" / "rules" / "rulings-unified.json"
LIBRARY = _layout.library_db_path()

RULING_LEVEL = {
    "machine-ledger-20261008": "owner_ruling_machine_ledger",
    "doc-rulings-20261018+": "owner_ruling_doc",
    "owner-answers-20261022": "owner_ruling_verbatim",
    "owner-answers": "owner_ruling_verbatim",
}
AUTHORITY_LEVEL = {
    "official_public_document_snapshot": "official_public_document",
    "official_client_encyclopedia": "official_client_encyclopedia",
    "official_help": "official_help",
    "player_report": "player_report",
    "third_party_report": "third_party_report",
    "user_supplied_rule_document": "owner_provided_rule_document",
    "user_supplied_client_encyclopedia": "owner_provided_client_encyclopedia",
    "archived_official_text_compilation": "archived_official_text",
    "official_online_api_pool": "official_api_snapshot",
}
ASSUMPTION = ('分级规则：所有者裁定（机器台账/DOC/逐字）> 官方公开文档快照 > 官方客户端百科 > '
              '玩家报告 > 第三方转载；所有者裁定按 R1「视为官方」。'
              'official_verified 仍为 false——没有任何官方客户端对局读数参与。')


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    rulings = json.loads(RULINGS.read_text(encoding="utf-8"))
    rows = rulings["rulings"]
    hashes = rulings.get("source_hashes") or {}
    conflicts = []

    # ① 裁定台账
    ruling_rows = []
    for row in rows:
        scheme = row.get("scheme")
        level = RULING_LEVEL.get(scheme, "unknown")
        source = row.get("source") or ""
        if level == "unknown":
            conflicts.append({"kind": "unknown_scheme", "id": row["id"], "scheme": scheme})
        hash_ok = None
        path = ROOT / source.replace("\\", "/") if source else None
        digest = hashes.get(source) or hashes.get(source.replace("/", "\\"))
        if path is not None and path.is_file() and digest:
            hash_ok = _sha256(path) == digest
            if not hash_ok:
                conflicts.append({"kind": "source_hash_mismatch", "id": row["id"],
                                  "source": source})
        elif digest and (path is None or not path.is_file()):
            conflicts.append({"kind": "source_missing", "id": row["id"], "source": source})
        ruling_rows.append({"id": row["id"], "aliases": row.get("aliases") or [],
                            "scheme": scheme, "status": row.get("status"),
                            "evidence_level": level, "source": source,
                            "source_hash_ok": hash_ok})
    # ② 别名冲突（同一别名多条裁定）
    alias_owner = {}
    for row in rows:
        for alias in row.get("aliases") or []:
            alias_owner.setdefault(alias, []).append(row["id"])
    for alias, ids in sorted(alias_owner.items()):
        if len(ids) > 1:
            conflicts.append({"kind": "alias_collision", "alias": alias, "ids": ids,
                              "resolution": "台账以 id 全名区分；别名解析按顺序取首条并记录"})
    # ③ 官方库来源表
    con = sqlite3.connect(str(LIBRARY))
    try:
        cur = con.cursor()
        cur.execute("select json from sources")
        library_rows = []
        for (blob,) in cur.fetchall():
            row = json.loads(blob)
            authority = row.get("authority") or ""
            level = AUTHORITY_LEVEL.get(authority, "unknown")
            if level == "unknown":
                conflicts.append({"kind": "unknown_authority", "authority": authority})
            if row.get("availability") != "captured":
                conflicts.append({"kind": "source_not_captured",
                                  "source_file": row.get("source_file"),
                                  "availability": row.get("availability")})
            library_rows.append({"authority": authority, "evidence_level": level,
                                 "availability": row.get("availability"),
                                 "source_file": row.get("source_file"),
                                 "sha256": row.get("sha256")})
        counts = {}
        for table in ("client_encyclopedia", "player_reports"):
            cur.execute("select count(*) from %s" % table)
            counts[table] = cur.fetchone()[0]
    finally:
        con.close()
    payload = {
        "schema": 1,
        "task": "W-30",
        "rulings": ruling_rows,
        "ruling_count": len(ruling_rows),
        "library_sources": library_rows,
        "library_source_count": len(library_rows),
        "library_table_counts": counts,
        "conflicts": conflicts,
        "summary": {
            "ruling_by_level": dict(Counter(r["evidence_level"] for r in ruling_rows)),
            "library_by_level": dict(Counter(r["evidence_level"] for r in library_rows)),
            "conflicts": len(conflicts),
            "source_hash_checked": sum(1 for r in ruling_rows if r["source_hash_ok"] is not None),
            "source_hash_mismatches": sum(1 for r in ruling_rows
                                          if r["source_hash_ok"] is False),
        },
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
    print("summary:", payload["summary"])
    for c in payload["conflicts"][:8]:
        print("conflict:", c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
