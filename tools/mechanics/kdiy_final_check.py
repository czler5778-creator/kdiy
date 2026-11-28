#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CARD-0055 KDIY-08v4 抽卡比对与不可再生数据复验。

用法：
  python -X utf8 tools/mechanics/kdiy_final_check.py --write --data-root <path>
  python -X utf8 tools/mechanics/kdiy_final_check.py --check --data-root <path>

--data-root 缺省时从 .czlh-read-scope.json 推导（显式传参优先）。
只读数据区与 sqlite；只写 artifacts/kdiy-data-retire/card-sample-compare.json。
本工具不证明不可再生数据的历史未变性，只声明「自本次记录起未变」。
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import sqlite3
import sys

CARD_ID = "CARD-0055"
ARTIFACT_SCHEMA = 1
ARTIFACT_REL = "artifacts/kdiy-data-retire/card-sample-compare.json"
READ_SCOPE_NAME = ".czlh-read-scope.json"
ACTIVE_DB_SHA256_PREFIX = "4bf76dee"
CLAIM_ZH = "自本次记录起未变"

IDS_SQL = "SELECT card_id FROM cards ORDER BY card_id LIMIT 10"
IDS_LIMIT = 10

REQUIRED_FIELDS = [
    "card_id",
    "name_zh",
    "nation",
    "rarity",
    "deployment_cost",
    "operation_cost",
    "attack",
    "defense",
]

# 字段别名只做「同义列」识别；实际使用的列名全部写入 query.column_map，不做隐藏映射。
FIELD_ALIASES = {
    "card_id": ["card_id"],
    "name_zh": ["name_zh"],
    "nation": ["nation"],
    "rarity": ["rarity"],
    "deployment_cost": ["deployment_cost", "cost", "kredits"],
    "operation_cost": ["operation_cost"],
    "attack": ["attack"],
    "defense": ["defense"],
}

# 3 个不可再生数据（相对 data root）
NON_RENEWABLE_REL = [
    "mechanics/owner-answers-2026-10-26.json",
    "mechanics/player-reports.json",
    "rules/rulings-unified.json",
]

SQLITE_EXTS = (".sqlite3", ".sqlite", ".db")

EXIT_OK = 0
EXIT_DIFF = 1
EXIT_ARGS = 2
EXIT_SCOPE = 3
EXIT_ARTIFACT = 4


class ScopeError(RuntimeError):
    """数据区/输入不满足契约。"""


def _setup_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def now_utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def norm(path: str) -> str:
    return os.path.normpath(os.path.abspath(path))


# ---------------------------------------------------------------- data root


def _walk_up_for(name: str, start: pathlib.Path):
    cur = start
    for _ in range(12):
        cand = cur / name
        if cand.is_file():
            return cand
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def locate_read_scope(script_dir: pathlib.Path):
    env = os.environ.get("CZLH_READ_SCOPE")
    if env and os.path.isfile(env):
        return pathlib.Path(norm(env))
    for start in (script_dir, pathlib.Path.cwd()):
        found = _walk_up_for(READ_SCOPE_NAME, start)
        if found is not None:
            return found
    return None


def _strip_data_suffix(abs_path: str, rel_in_data: str):
    a = abs_path.replace("\\", "/").rstrip("/")
    rel = rel_in_data.replace("\\", "/").strip("/")
    if a.lower().endswith("/" + rel.lower()):
        # abs 去掉 “/<data 内相对路径>” 后即为 data root（形如 …/data）
        root = a[: -(len(rel) + 1)].rstrip("/")
        if root.lower().endswith("/data"):
            return root
        if root and os.path.basename(root).lower() != "data" and os.path.isdir(os.path.join(root, "data")):
            return os.path.join(root, "data")
        if root:
            return root
    return None


def derive_data_root(scope_path: pathlib.Path) -> tuple:
    try:
        doc = json.loads(scope_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ScopeError("%s 无法解析: %s" % (scope_path, exc))

    entries = doc.get("entries") or []
    ordered = [e for e in entries if isinstance(e, dict) and str(e.get("path", "")).startswith("data/")]
    # 先试 cards/README.md，再按清单顺序逐项推导
    preferred = [e for e in ordered if str(e.get("path")) == "data/cards/README.md"]
    tried = []
    for entry in preferred + ordered:
        rel_in_data = str(entry.get("path"))[5:]
        abs_p = entry.get("abs") or ""
        tried.append(abs_p)
        if not abs_p:
            continue
        root = _strip_data_suffix(abs_p, rel_in_data)
        if root and os.path.isdir(os.path.join(root, "cards")):
            note = "由 .czlh-read-scope.json 条目 %s 的 abs 反推 data root" % entry.get("path")
            return root, note
    project = doc.get("project")
    if project:
        cand = os.path.join(project, "data")
        if os.path.isdir(os.path.join(cand, "cards")):
            return cand, "由 .czlh-read-scope.json 的 project 字段 + /data 推导"
    raise ScopeError(
        "%s 中无法推导 data root（已试 %d 条 abs）；请显式传 --data-root" % (scope_path, len(tried))
    )


def resolve_data_root(cli_value, script_dir: pathlib.Path) -> tuple:
    if cli_value:
        root = norm(cli_value)
        if not os.path.isdir(root):
            raise ScopeError("--data-root 不存在或不是目录: %s" % root)
        return root, "explicit --data-root（显式传参优先）", None
    scope = locate_read_scope(script_dir)
    if scope is None:
        raise ScopeError("找不到 %s；请显式传 --data-root" % READ_SCOPE_NAME)
    root, note = derive_data_root(scope)
    return norm(root), note, str(scope)


# ---------------------------------------------------------------- sqlite


def resolve_sqlite(data_root: str) -> dict:
    cards_dir = os.path.join(data_root, "cards")
    if not os.path.isdir(cards_dir):
        raise ScopeError("缺少目录: %s" % cards_dir)
    names = sorted(
        n
        for n in os.listdir(cards_dir)
        if n.lower().endswith(SQLITE_EXTS) and os.path.isfile(os.path.join(cards_dir, n))
    )
    if not names:
        raise ScopeError("%s 下没有 sqlite 数据库" % cards_dir)

    selection = "unique"
    others = []
    pick = names[0]
    if len(names) > 1:
        active = [
            n
            for n in names
            if sha256_file(os.path.join(cards_dir, n)).startswith(ACTIVE_DB_SHA256_PREFIX)
        ]
        if len(active) == 1:
            pick = active[0]
            others = [n for n in names if n != pick]
            selection = "narrowed-by-active-sha256"
        else:
            raise ScopeError(
                "%s 下 sqlite 不唯一且无法按现役 sha256 前缀 %s 唯一确定: %s"
                % (cards_dir, ACTIVE_DB_SHA256_PREFIX, ", ".join(names))
            )
    return {
        "file": pick,
        "path": os.path.join(cards_dir, pick),
        "rel_path": "cards/" + pick,
        "selection": selection,
        "other_sqlite_files": others,
    }


def query_cards(db_path: str) -> dict:
    uri = pathlib.Path(db_path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        columns = [str(r[1]) for r in con.execute("PRAGMA table_info(cards)")]
        if not columns:
            raise ScopeError("数据库中没有 cards 表: %s" % db_path)

        ids = [r[0] for r in con.execute(IDS_SQL)]

        column_map = {}
        missing = []
        for field in REQUIRED_FIELDS:
            actual = None
            for alias in FIELD_ALIASES[field]:
                if alias in columns:
                    actual = alias
                    break
            if actual is None:
                missing.append(field)
            else:
                column_map[field] = actual
        if "card_id" in missing:
            raise ScopeError("cards 表缺少 card_id 列，无法抽卡比对")

        select_cols = [column_map[f] for f in REQUIRED_FIELDS if f in column_map]
        id_literals = ", ".join("'" + str(i).replace("'", "''") + "'" for i in ids)
        rows_sql = (
            "SELECT " + ", ".join(select_cols) + " FROM cards WHERE card_id IN (" + id_literals + ")"
            if select_cols
            else ""
        )
        if rows_sql:
            rows_sql += " ORDER BY card_id"

        by_id = {}
        if rows_sql:
            for row in con.execute(rows_sql):
                rec = dict(zip(select_cols, row))
                by_id[rec[column_map["card_id"]]] = rec

        cards = []
        for cid in ids:
            rec = by_id.get(cid, {})
            cards.append(
                {f: (rec.get(column_map[f]) if f in column_map else None) for f in REQUIRED_FIELDS}
            )

        return {
            "ids_sql": IDS_SQL,
            "rows_sql": rows_sql,
            "id_limit": IDS_LIMIT,
            "card_count": len(cards),
            "columns_in_table": columns,
            "column_map": column_map,
            "missing_columns": missing,
        }, cards
    finally:
        con.close()


# ---------------------------------------------------------------- compute


def non_renewable_block(data_root: str) -> dict:
    files = []
    for rel in NON_RENEWABLE_REL:
        abs_p = os.path.join(data_root, rel.replace("/", os.sep))
        if not os.path.isfile(abs_p):
            raise ScopeError("不可再生数据缺失，拒绝出结论: %s" % abs_p)
        files.append(
            {
                "path": "data/" + rel,
                "sha256": sha256_file(abs_p),
                "bytes": os.path.getsize(abs_p),
            }
        )
    joined = "\n".join("%s|%s|%d" % (f["path"], f["sha256"], f["bytes"]) for f in files)
    return {
        "claim": CLAIM_ZH,
        "scope": "只声明自本记录时刻起未变；不证明更早的历史未变性",
        "files": files,
        "combined_sha256": hashlib.sha256(joined.encode("utf-8")).hexdigest(),
    }


def compute(data_root: str) -> dict:
    db = resolve_sqlite(data_root)
    db_sha = sha256_file(db["path"])
    db_bytes = os.path.getsize(db["path"])
    query_meta, cards = query_cards(db["path"])
    return {
        "data_root": norm(data_root),
        "sqlite": {
            "file": db["file"],
            "rel_path": db["rel_path"],
            "sha256": db_sha,
            "bytes": db_bytes,
            "selection": db["selection"],
            "other_sqlite_files": db["other_sqlite_files"],
            "sha256_prefix_required": ACTIVE_DB_SHA256_PREFIX,
            "sha256_prefix_ok": db_sha.startswith(ACTIVE_DB_SHA256_PREFIX),
        },
        "query": query_meta,
        "cards": cards,
        "non_renewable": non_renewable_block(data_root),
    }


# ---------------------------------------------------------------- artifact


def artifact_path(script_dir: pathlib.Path, override) -> pathlib.Path:
    workspace = script_dir.parent.parent
    target = pathlib.Path(override) if override else (workspace / ARTIFACT_REL)
    target = pathlib.Path(norm(str(target)))
    try:
        common = os.path.commonpath([str(target), str(workspace)])
    except ValueError:
        raise ScopeError("产物路径不在工作区内: %s" % target)
    if norm(common) != norm(str(workspace)):
        raise ScopeError("产物路径越界，只允许写工作区内 %s: %s" % (ARTIFACT_REL, target))
    return target


def build_artifact(fresh: dict, data_root_source: str, scope_path, target: pathlib.Path,
                   script_rel: str) -> dict:
    nr = dict(fresh["non_renewable"])
    nr["recorded_at_utc"] = now_utc()
    return {
        "schema": ARTIFACT_SCHEMA,
        "card": CARD_ID,
        "kind": "kdiy-card-sample-compare",
        "generated_at_utc": nr["recorded_at_utc"],
        "generator": script_rel,
        "data_root": fresh["data_root"],
        "data_root_source": data_root_source,
        "read_scope_file": scope_path,
        "sqlite": fresh["sqlite"],
        "query": fresh["query"],
        "cards": fresh["cards"],
        "non_renewable": {
            "claim": nr["claim"],
            "scope": nr["scope"],
            "recorded_at_utc": nr["recorded_at_utc"],
            "files": nr["files"],
            "combined_sha256": nr["combined_sha256"],
        },
        "verification": {
            "write_cmd": "python -X utf8 %s --write --data-root <path>" % script_rel,
            "check_cmd": "python -X utf8 %s --check --data-root <path>" % script_rel,
            "exit_codes": {"consistent": EXIT_OK, "diff": EXIT_DIFF, "scope": EXIT_SCOPE},
            "human_acceptance": "未包含：本文件是机器复验证据，人工验收另行进行",
        },
    }


def write_artifact(doc: dict, target: pathlib.Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=False) + "\n"
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


# ---------------------------------------------------------------- diff


def diff_records(recorded: dict, fresh: dict) -> list:
    out = []

    rec_db = recorded.get("sqlite") or {}
    fr_db = fresh["sqlite"]
    for key in ("file", "rel_path", "sha256", "bytes", "selection"):
        if rec_db.get(key) != fr_db.get(key):
            out.append(
                "sqlite.%s 记录=%r 复算=%r" % (key, rec_db.get(key), fr_db.get(key))
            )
    if not fr_db["sha256_prefix_ok"]:
        out.append(
            "sqlite.sha256 现役前缀不符：要求 %s…，实际 %s" % (ACTIVE_DB_SHA256_PREFIX, fr_db["sha256"])
        )
    if rec_db.get("sha256_prefix_required") not in (None, ACTIVE_DB_SHA256_PREFIX):
        out.append(
            "sqlite.sha256_prefix_required 记录=%r 期望=%r"
            % (rec_db.get("sha256_prefix_required"), ACTIVE_DB_SHA256_PREFIX)
        )

    rec_q = recorded.get("query") or {}
    fr_q = fresh["query"]
    for key in ("ids_sql", "rows_sql", "column_map", "missing_columns", "card_count"):
        if rec_q.get(key) != fr_q.get(key):
            out.append("query.%s 记录=%r 复算=%r" % (key, rec_q.get(key), fr_q.get(key)))

    rec_cards = recorded.get("cards") or []
    fr_cards = fresh["cards"]
    if len(rec_cards) != len(fr_cards):
        out.append("cards 条数 记录=%d 复算=%d" % (len(rec_cards), len(fr_cards)))
    for idx in range(min(len(rec_cards), len(fr_cards))):
        rec_row, fr_row = rec_cards[idx] or {}, fr_cards[idx]
        for field in REQUIRED_FIELDS:
            if rec_row.get(field) != fr_row.get(field):
                out.append(
                    "cards[%d].%s (card_id=%r) 记录=%r 复算=%r"
                    % (idx, field, fr_row.get("card_id"), rec_row.get(field), fr_row.get(field))
                )

    rec_nr = recorded.get("non_renewable") or {}
    fr_nr = fresh["non_renewable"]
    if rec_nr.get("claim") != fr_nr["claim"]:
        out.append("non_renewable.claim 记录=%r 期望=%r" % (rec_nr.get("claim"), fr_nr["claim"]))
    if rec_nr.get("combined_sha256") != fr_nr["combined_sha256"]:
        out.append(
            "non_renewable.combined_sha256 记录=%r 复算=%r"
            % (rec_nr.get("combined_sha256"), fr_nr["combined_sha256"])
        )
    rec_files = {(f or {}).get("path"): f for f in (rec_nr.get("files") or [])}
    for fr_file in fr_nr["files"]:
        rec_file = rec_files.get(fr_file["path"])
        if rec_file is None:
            out.append("non_renewable.files 缺少记录项: %s" % fr_file["path"])
            continue
        if rec_file.get("sha256") != fr_file["sha256"]:
            out.append(
                "%s sha256 记录=%r 复算=%r"
                % (fr_file["path"], rec_file.get("sha256"), fr_file["sha256"])
            )
        if rec_file.get("bytes") != fr_file["bytes"]:
            out.append(
                "%s bytes 记录=%r 复算=%r"
                % (fr_file["path"], rec_file.get("bytes"), fr_file["bytes"])
            )
    extra = set(rec_files) - {f["path"] for f in fr_nr["files"]}
    for path in sorted(extra):
        out.append("non_renewable.files 记录中有本次未复验的项: %s" % path)

    return out


# ---------------------------------------------------------------- main


def main(argv=None) -> int:
    _setup_stdout()
    script_path = pathlib.Path(norm(__file__))
    script_dir = script_path.parent
    script_rel = None
    try:
        script_rel = script_path.relative_to(script_dir.parent.parent).as_posix()
    except ValueError:
        script_rel = "tools/mechanics/kdiy_final_check.py"

    ap = argparse.ArgumentParser(
        description="CARD-0055 KDIY-08v4 抽卡比对与不可再生数据复验（--data-root 可显式传参）"
    )
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="写 card-sample-compare.json 并记录自基准")
    mode.add_argument("--check", action="store_true", help="复算并与产物逐项比对")
    ap.add_argument("--data-root", default=None, help="数据区根（含 cards/）；缺省从 .czlh-read-scope.json 推导")
    ap.add_argument("--out", default=None, help="产物路径（必须在当前工作区内，默认 %s）" % ARTIFACT_REL)
    args = ap.parse_args(argv)

    try:
        data_root, root_source, scope_path = resolve_data_root(args.data_root, script_dir)
        target = artifact_path(script_dir, args.out)
        fresh = compute(data_root)

        if args.write:
            doc = build_artifact(fresh, root_source, scope_path, target, script_rel)
            write_artifact(doc, target)
            db = fresh["sqlite"]
            print(
                "OK WRITE data_root=%s sqlite=%s sha256=%s cards=%d non_renewable=%d"
                % (fresh["data_root"], db["rel_path"], db["sha256"][:12] + "…", len(fresh["cards"]),
                   len(fresh["non_renewable"]["files"]))
            )
            print("     artifact=%s（claim：%s）" % (target.as_posix(), CLAIM_ZH))
            if fresh["query"]["missing_columns"]:
                print("     WARN cards 表缺少列: %s" % ",".join(fresh["query"]["missing_columns"]))
            if not db["sha256_prefix_ok"]:
                print("     WARN 现役库 sha256 前缀不是 %s…" % ACTIVE_DB_SHA256_PREFIX)
            return EXIT_OK

        if not target.is_file():
            print("FAIL 产物不存在，先跑 --write: %s" % target.as_posix())
            return EXIT_ARTIFACT
        try:
            recorded = json.loads(target.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print("FAIL 产物无法解析: %s" % exc)
            return EXIT_ARTIFACT

        diffs = diff_records(recorded, fresh)
        if diffs:
            for line in diffs[:60]:
                print("DIFF " + line)
            if len(diffs) > 60:
                print("DIFF ... 另 %d 项未打印" % (len(diffs) - 60))
            print("FAIL CHECK %d 项差异" % len(diffs))
            return EXIT_DIFF

        db = fresh["sqlite"]
        print(
            "OK CHECK 一致 sqlite_sha256=%s… cards=%d non_renewable=%d"
            % (db["sha256"][:12], len(fresh["cards"]), len(fresh["non_renewable"]["files"]))
        )
        print("     claim：%s（记录时刻 %s）" % (CLAIM_ZH, (recorded.get("non_renewable") or {}).get("recorded_at_utc")))
        return EXIT_OK
    except ScopeError as exc:
        print("FAIL SCOPE %s" % exc)
        return EXIT_SCOPE


if __name__ == "__main__":
    sys.exit(main())
