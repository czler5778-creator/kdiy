#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""API-01b 卡牌筛选接口（--data-root 显式传参）。

约定：
- 数据根目录由 --data-root <绝对路径> 显式给出；缺省取 <repo-root>/data，
  repo-root 由本文件位置推导（tools/mvp/api_cards.py -> parents[2]），不依赖 cwd。
- gen=v219：读 <data>/cards 下唯一的 sqlite3（含 cards 表者），使用其 cards 表。
- gen=v218：读 <data>/mechanics/library-v218.sqlite3；结构不符返回 status=not_available
  并列实际表名，绝不静默回退到 v219。
- count 与 list 长度不一致 -> 抛错并非 0 退出（EXIT_COUNT_MISMATCH=3）。
- --write 写 artifacts/api/cards-counts.json（缺省 <repo-root>/artifacts/api/cards-counts.json），
  内容含 total 与各维度取值计数。

退出码：0 成功 / 2 not_available / 3 count 与 list 不一致 / 4 用法或 IO 错误。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

VERSION = "1.0.0"

EXIT_OK = 0
EXIT_NOT_AVAILABLE = 2
EXIT_COUNT_MISMATCH = 3
EXIT_USAGE = 4

DIMENSIONS = ("set", "type", "nation", "deployment_cost")

COLUMN_CANDIDATES = {
    "id": ("id", "card_id", "cardid"),
    "name": ("name", "title", "card_name"),
    "set": ("set", "card_set", "set_id", "set_name", "expansion"),
    "type": ("type", "card_type", "kind"),
    "nation": ("nation", "country", "faction"),
    "deployment_cost": ("deployment_cost", "deploy_cost", "cost", "kredits"),
}


class StructureError(Exception):
    """库结构不符（表/列缺失）-> status=not_available。"""

    def __init__(self, message: str, tables=None, columns=None, db=None):
        super().__init__(message)
        self.tables = list(tables or [])
        self.columns = list(columns or [])
        self.db = str(db) if db is not None else None


class CountMismatch(Exception):
    """SELECT COUNT(*) 与 list 实际长度不一致。"""


class UsageError(Exception):
    """参数/IO 用法错误。"""


# --------------------------------------------------------------------------- 路径
def repo_root() -> Path:
    """由脚本位置推导仓根，不依赖 cwd。"""
    return Path(__file__).resolve().parents[2]


def default_data_root() -> Path:
    return repo_root() / "data"


def default_artifact_path() -> Path:
    return repo_root() / "artifacts" / "api" / "cards-counts.json"


def resolve_data_root(raw):
    """--data-root 必须是绝对路径；缺省为 <repo-root>/data。"""
    if raw is None or str(raw).strip() == "":
        return default_data_root()
    p = Path(str(raw)).expanduser()
    if not p.is_absolute():
        raise UsageError(f"--data-root 需要绝对路径，实际收到: {raw}")
    return p


# --------------------------------------------------------------------------- sqlite 管线
def connect_ro(db_path: Path) -> sqlite3.Connection:
    if not db_path.is_file():
        raise StructureError(f"数据库文件不存在: {db_path}", db=db_path)
    try:
        con = sqlite3.connect(str(db_path))
        con.row_factory = sqlite3.Row
        return con
    except sqlite3.Error as exc:  # pragma: no cover - 防御
        raise StructureError(f"无法打开数据库 {db_path}: {exc}", db=db_path) from exc


def table_names(con: sqlite3.Connection):
    try:
        rows = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    except sqlite3.Error as exc:
        raise StructureError(f"读取表清单失败: {exc}") from exc
    return [r[0] for r in rows]


def table_columns(con: sqlite3.Connection, table: str):
    try:
        rows = con.execute(f'PRAGMA table_info("{table}")').fetchall()
    except sqlite3.Error as exc:
        raise StructureError(f"读取 {table} 列信息失败: {exc}") from exc
    return [r[1] for r in rows]


def resolve_columns(columns, needed):
    """返回 {逻辑名: 实际列名}；缺失的列不出现在结果里。"""
    lower = {c.lower(): c for c in columns}
    out = {}
    for key in needed:
        for cand in COLUMN_CANDIDATES[key]:
            if cand in lower:
                out[key] = lower[cand]
                break
    return out


def resolve_v219_db(data_root: Path, explicit=None) -> Path:
    if explicit:
        p = Path(explicit).expanduser()
        if not p.is_absolute():
            raise UsageError(f"--db 需要绝对路径，实际收到: {explicit}")
        return p
    cards_dir = data_root / "cards"
    if not cards_dir.is_dir():
        raise StructureError(f"未找到卡片目录: {cards_dir}", db=cards_dir)
    cands = sorted(p for p in cards_dir.rglob("*.sqlite3") if p.is_file())
    if not cands:
        raise StructureError(f"{cards_dir} 下没有 .sqlite3 文件", db=cards_dir)
    if len(cands) == 1:
        return cands[0]
    # 多个候选：只接受"唯一含 cards 表"的那个；否则视为不唯一
    with_cards = []
    for path in cands:
        try:
            con = sqlite3.connect(str(path))
            try:
                if "cards" in table_names(con):
                    with_cards.append(path)
            finally:
                con.close()
        except sqlite3.Error:
            continue
    if len(with_cards) == 1:
        return with_cards[0]
    names = [p.name for p in cands]
    raise StructureError(
        f"{cards_dir} 下 sqlite3 不唯一（{len(cands)} 个: {names}），无法确定权威库",
        tables=[p.name for p in with_cards],
        db=cards_dir,
    )


def resolve_v218_db(data_root: Path, explicit=None) -> Path:
    if explicit:
        p = Path(explicit).expanduser()
        if not p.is_absolute():
            raise UsageError(f"--db 需要绝对路径，实际收到: {explicit}")
        return p
    return data_root / "mechanics" / "library-v218.sqlite3"


# --------------------------------------------------------------------------- 过滤
def _parse_value(key: str, raw_value: str):
    """返回 (kind, values)；kind in {'eq','in','between'}。"""
    text = str(raw_value).strip()
    if text == "":
        raise UsageError(f"--{key} 为空值")
    if "," in text:
        parts = [p.strip() for p in text.split(",") if p.strip() != ""]
        if not parts:
            raise UsageError(f"--{key} 列表为空")
        if key == "deployment_cost":
            return "in", [_to_int(key, p) for p in parts]
        return "in", parts
    if key == "deployment_cost":
        if "-" in text[1:]:
            idx = text.index("-", 1)
            low, high = text[:idx].strip(), text[idx + 1 :].strip()
            return "between", (_to_int(key, low), _to_int(key, high))
        return "eq", _to_int(key, text)
    return "eq", text


def _to_int(key: str, text: str) -> int:
    try:
        return int(text)
    except (TypeError, ValueError):
        raise UsageError(f"--{key} 需要整数，实际收到: {text}") from None


def build_where(filters, columns):
    """返回 (clause, params)。filters 为 {逻辑名: 原始字符串}。"""
    clauses, params = [], []
    for key in DIMENSIONS:
        raw = filters.get(key)
        if raw is None:
            continue
        col = columns.get(key)
        if col is None:
            continue
        kind, value = _parse_value(key, raw)
        quoted = f'"{col}"'
        if kind == "eq":
            clauses.append(f"{quoted} = ?")
            params.append(value)
        elif kind == "in":
            clauses.append(f"{quoted} IN ({', '.join('?' for _ in value)})")
            params.extend(value)
        else:
            clauses.append(f"{quoted} BETWEEN ? AND ?")
            params.extend(list(value))
    return (" AND ".join(clauses), params)


def assert_count_matches(count: int, rows) -> None:
    if count != len(rows):
        raise CountMismatch(
            f"COUNT(*)={count} 与 list 长度={len(rows)} 不一致，拒绝返回不确定结果"
        )


# --------------------------------------------------------------------------- 查询
def collect(gen: str, data_root: Path, db_path: Path, filters, limit=None, break_count=False):
    con = connect_ro(db_path)
    try:
        tables = table_names(con)
        if "cards" not in tables:
            raise StructureError(
                f"{db_path} 结构不符：缺少 cards 表，实际表名: {tables}", tables=tables, columns=[], db=db_path
            )
        columns = table_columns(con, "cards")
        resolved = resolve_columns(columns, ("id", "name", "set", "type", "nation", "deployment_cost"))
        missing = [d for d in DIMENSIONS if (filters.get(d) is not None and d not in resolved)]
        if missing:
            raise StructureError(
                f"{db_path} 结构不符：cards 表缺少过滤维度列 {missing}，实际列: {columns}",
                tables=tables,
                columns=columns,
                db=db_path,
            )
        where, params = build_where(filters, resolved)
        where_sql = f" WHERE {where}" if where else ""
        count = con.execute(f'SELECT COUNT(*) FROM "cards"{where_sql}', params).fetchone()[0]
        if break_count:
            count = int(count) + 1
        select_keys = [k for k in ("id", "name", "set", "type", "nation", "deployment_cost") if k in resolved]
        select_sql = ", ".join(f'"{resolved[k]}" AS "{k}"' for k in select_keys) or "rowid AS rowid"
        order_col = resolved.get("id") or (f'"{resolved[select_keys[0]]}"' if select_keys else "rowid")
        sql = f'SELECT {select_sql} FROM "cards"{where_sql} ORDER BY "{order_col}"' if select_keys else f'SELECT rowid AS rowid FROM "cards"{where_sql} ORDER BY rowid'
        if limit:
            sql += f" LIMIT {int(limit)}"
        rows = con.execute(sql, params).fetchall()
        assert_count_matches(int(count), rows)
        cards = [dict(r) for r in rows]
        return {"tables": tables, "columns": columns, "resolved": resolved, "count": int(count), "list": cards}
    finally:
        con.close()


def dimension_counts(db_path: Path, columns):
    """各维度取值计数；缺失的维度不出现在结果里。"""
    con = connect_ro(db_path)
    try:
        tables = table_names(con)
        if "cards" not in tables:
            raise StructureError(
                f"{db_path} 结构不符：缺少 cards 表，实际表名: {tables}", tables=tables, db=db_path
            )
        resolved = resolve_columns(table_columns(con, "cards"), DIMENSIONS)
        out = {}
        for key in DIMENSIONS:
            col = resolved.get(key)
            if col is None:
                out[key] = None
                continue
            rows = con.execute(
                f'SELECT "{col}" AS v, COUNT(*) AS c FROM "cards" GROUP BY 1 ORDER BY 2 DESC, 1'
            ).fetchall()
            out[key] = {(("(null)" if r["v"] is None else str(r["v"]))): int(r["c"]) for r in rows}
        return out
    finally:
        con.close()


# --------------------------------------------------------------------------- 写盘
def write_counts(path: Path, payload) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    target.write_text(text, encoding="utf-8")
    return target


# --------------------------------------------------------------------------- CLI
def build_parser():
    p = argparse.ArgumentParser(
        prog="api_cards.py",
        description="API-01b 卡牌筛选接口（--data-root 显式传参）",
    )
    p.add_argument("--data-root", dest="data_root", default=None,
                   help="数据根目录绝对路径；缺省 <repo-root>/data")
    p.add_argument("--gen", choices=("v219", "v218"), default="v219",
                   help="v219=<data>/cards 唯一活动库；v218=<data>/mechanics/library-v218.sqlite3（历史检索）")
    p.add_argument("--db", default=None, help="显式指定库文件绝对路径（覆盖 gen 推导）")
    p.add_argument("--set", dest="set_", default=None, help="按 set 过滤；支持逗号列表")
    p.add_argument("--type", dest="type_", default=None, help="按 type 过滤；支持逗号列表")
    p.add_argument("--nation", dest="nation", default=None, help="按 nation 过滤；支持逗号列表")
    p.add_argument("--deployment-cost", dest="deployment_cost", default=None,
                   help="按 deployment_cost 过滤；整数 / 逗号列表 / 区间 2-4")
    p.add_argument("--limit", type=int, default=None, help="限制 list 条数（会让 count 校验失败，仅调试用）")
    p.add_argument("--write", action="store_true", help="写 artifacts/api/cards-counts.json")
    p.add_argument("--write-path", dest="write_path", default=None, help="覆盖产出文件路径（绝对路径）")
    p.add_argument("--selftest", action="store_true", help="运行内置自测")
    p.add_argument("--version", action="store_true", help="打印版本")
    p.add_argument("--_test-break-count", dest="break_count", action="store_true",
                   help=argparse.SUPPRESS)
    return p


def _emit(payload) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _err(message: str) -> None:
    sys.stderr.write(f"[api_cards] ERROR: {message}\n")


def _run(args) -> int:
    data_root = resolve_data_root(args.data_root)
    if args.gen == "v219":
        db_path = resolve_v219_db(data_root, args.db)
    else:
        db_path = resolve_v218_db(data_root, args.db)
    if not db_path.is_file():
        raise StructureError(f"gen={args.gen} 数据库不存在: {db_path}", db=db_path)
    filters = {
        "set": args.set_,
        "type": args.type_,
        "nation": args.nation,
        "deployment_cost": args.deployment_cost,
    }
    if args.limit is not None and args.limit < 0:
        raise UsageError("--limit 不能为负")
    result = collect(args.gen, data_root, db_path, filters, limit=args.limit, break_count=args.break_count)
    payload = {
        "status": "ok",
        "gen": args.gen,
        "data_root": str(data_root),
        "db": str(db_path),
        "filters": {k: v for k, v in filters.items() if v is not None},
        "columns": result["columns"],
        "count": result["count"],
        "list": result["list"],
    }
    if args.write:
        if args.write_path:
            target = Path(args.write_path).expanduser()
            if not target.is_absolute():
                raise UsageError(f"--write-path 需要绝对路径，实际收到: {args.write_path}")
        else:
            target = default_artifact_path()
        dims = dimension_counts(db_path, result["columns"])
        artifact = {
            "status": "ok",
            "gen": args.gen,
            "data_root": str(data_root),
            "db": str(db_path),
            "total": result["count"],
            "dimensions": dims,
        }
        written = write_counts(target, artifact)
        payload["artifact"] = str(written)
    _emit(payload)
    return EXIT_OK


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        sys.stdout.write(f"api_cards {VERSION}\n")
        return EXIT_OK
    if args.selftest:
        return run_selftest()
    try:
        return _run(args)
    except CountMismatch as exc:
        _err(str(exc))
        _emit({"status": "error", "code": "count_mismatch", "reason": str(exc)})
        return EXIT_COUNT_MISMATCH
    except StructureError as exc:
        _err(str(exc))
        _emit({
            "status": "not_available",
            "code": "structure_mismatch",
            "reason": str(exc),
            "db": exc.db,
            "tables": exc.tables,
            "columns": exc.columns,
        })
        return EXIT_NOT_AVAILABLE
    except UsageError as exc:
        _err(str(exc))
        _emit({"status": "error", "code": "usage", "reason": str(exc)})
        return EXIT_USAGE


# --------------------------------------------------------------------------- selftest
def _make_v219_fixture(root: Path) -> Path:
    cards_dir = root / "data" / "cards"
    cards_dir.mkdir(parents=True, exist_ok=True)
    db = cards_dir / "cards-v219.sqlite3"
    con = sqlite3.connect(str(db))
    con.execute(
        'CREATE TABLE "cards" (id TEXT PRIMARY KEY, name TEXT, "set" TEXT, "type" TEXT, '
        "nation TEXT, deployment_cost INTEGER)"
    )
    con.executemany(
        'INSERT INTO "cards" (id, name, "set", "type", nation, deployment_cost) VALUES (?,?,?,?,?,?)',
        [
            ("u1", "Rifle", "core", "unit", "USA", 3),
            ("u2", "Sniper", "core", "unit", "USA", 5),
            ("o1", "Officer", "base", "order", "USSR", 2),
            ("o2", "Charge", "base", "order", "Japan", 2),
        ],
    )
    con.commit()
    con.close()
    return db


def _write_v218_bad(root: Path) -> Path:
    mech = root / "data" / "mechanics"
    mech.mkdir(parents=True, exist_ok=True)
    db = mech / "library-v218.sqlite3"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE library_cards (code TEXT, payload TEXT)")
    con.execute("INSERT INTO library_cards VALUES ('u1','{}')")
    con.commit()
    con.close()
    return db


def run_selftest() -> int:
    import io
    import tempfile
    from contextlib import redirect_stdout, redirect_stderr

    failures = []

    def check(name, fn):
        try:
            fn()
        except AssertionError as exc:
            failures.append(f"{name}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{name}: 未预期异常 {type(exc).__name__}: {exc}")

    def invoke(argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        text = out.getvalue().strip()
        payload = json.loads(text) if text.startswith("{") else None
        return code, payload

    def t_paths():
        root = repo_root()
        assert root.is_absolute(), f"repo_root 非绝对路径: {root}"
        assert default_data_root() == root / "data", f"默认数据根异常: {default_data_root()}"
        assert default_artifact_path() == root / "artifacts" / "api" / "cards-counts.json"
        assert __file__ and Path(__file__).resolve().name == "api_cards.py"

    def t_relative_data_root():
        code, payload = invoke(["--data-root", "data"])
        assert code == EXIT_USAGE, f"相对路径应拒绝，实际 code={code}"
        assert payload and payload.get("code") == "usage", payload

    with tempfile.TemporaryDirectory(prefix="api_cards_selftest_") as tmp:
        root = Path(tmp)
        db = _make_v219_fixture(root)
        data_root = str(root / "data")

        def t_v219_all():
            code, payload = invoke(["--data-root", data_root])
            assert code == EXIT_OK, f"code={code} payload={payload}"
            assert payload["status"] == "ok"
            assert payload["count"] == 4, payload["count"]
            assert len(payload["list"]) == payload["count"]
            assert payload["db"] == str(db), payload["db"]
            assert payload["list"][0]["set"] == "base", payload["list"][0]

        def t_filters():
            cases = [
                (["--set", "core"], 2),
                (["--type", "order"], 2),
                (["--nation", "USA"], 2),
                (["--deployment-cost", "2"], 2),
                (["--nation", "USA,Japan"], 3),
                (["--deployment-cost", "2-3"], 3),
                (["--set", "core", "--nation", "USA", "--deployment-cost", "3"], 1),
            ]
            for extra, expected in cases:
                code, payload = invoke(["--data-root", data_root] + extra)
                assert code == EXIT_OK, f"{extra} code={code} payload={payload}"
                assert payload["count"] == expected, f"{extra} 期望 {expected} 实际 {payload['count']}"
                assert len(payload["list"]) == expected, f"{extra} list 长度 {len(payload['list'])}"

        def t_cwd_independent():
            import os
            old = os.getcwd()
            try:
                os.chdir(str(root))
                code, payload = invoke(["--data-root", data_root, "--set", "core"])
            finally:
                os.chdir(old)
            assert code == EXIT_OK, f"code={code} payload={payload}"
            assert payload["count"] == 2, payload["count"]

        def t_write():
            target = root / "out" / "api" / "cards-counts.json"
            code, payload = invoke(["--data-root", data_root, "--write", "--write-path", str(target)])
            assert code == EXIT_OK, f"code={code} payload={payload}"
            assert target.is_file(), "产出文件未落盘"
            data = json.loads(target.read_text(encoding="utf-8"))
            assert data["total"] == 4, data["total"]
            assert data["dimensions"]["set"] == {"core": 2, "base": 2}, data["dimensions"]["set"]
            assert data["dimensions"]["type"] == {"unit": 2, "order": 2}, data["dimensions"]["type"]
            assert data["dimensions"]["nation"] == {"USA": 2, "USSR": 1, "Japan": 1}, data["dimensions"]["nation"]
            assert data["dimensions"]["deployment_cost"] == {"2": 2, "3": 1, "5": 1}, data["dimensions"]["deployment_cost"]
            assert payload["artifact"] == str(target), payload.get("artifact")

        def t_count_mismatch():
            code, payload = invoke(["--data-root", data_root, "--_test-break-count"])
            assert code == EXIT_COUNT_MISMATCH, f"期望 {EXIT_COUNT_MISMATCH} 实际 {code}"
            assert payload and payload.get("code") == "count_mismatch", payload
            try:
                assert_count_matches(3, [{"id": "a"}, {"id": "b"}])
            except CountMismatch:
                pass
            else:
                raise AssertionError("assert_count_matches 未抛 CountMismatch")

        def t_v218_structure():
            _write_v218_bad(root)
            code, payload = invoke(["--data-root", data_root, "--gen", "v218"])
            assert code == EXIT_NOT_AVAILABLE, f"期望 {EXIT_NOT_AVAILABLE} 实际 {code}"
            assert payload["status"] == "not_available", payload
            assert "library_cards" in payload["tables"], payload["tables"]
            assert "v218" in payload["reason"], payload["reason"]

        def t_v218_missing():
            path = root / "data" / "mechanics" / "library-v218.sqlite3"
            path.unlink()
            code, payload = invoke(["--data-root", data_root, "--gen", "v218"])
            assert code == EXIT_NOT_AVAILABLE, f"期望 {EXIT_NOT_AVAILABLE} 实际 {code}"
            assert payload["status"] == "not_available"
            assert "library-v218.sqlite3" in payload["reason"], payload["reason"]

        def t_v219_no_cards_table():
            other = root / "data" / "bad" / "cards"
            other.mkdir(parents=True, exist_ok=True)
            bad = other / "one.sqlite3"
            con = sqlite3.connect(str(bad))
            con.execute("CREATE TABLE not_cards (x INTEGER)")
            con.commit()
            con.close()
            code, payload = invoke(["--data-root", str(root / "data" / "bad")])
            assert code == EXIT_NOT_AVAILABLE, f"期望 {EXIT_NOT_AVAILABLE} 实际 {code}"
            assert "not_cards" in payload["tables"], payload["tables"]

        def t_v219_ambiguous():
            d = root / "data" / "multi" / "cards"
            d.mkdir(parents=True, exist_ok=True)
            for name in ("a.sqlite3", "b.sqlite3"):
                con = sqlite3.connect(str(d / name))
                con.execute('CREATE TABLE "cards" (id TEXT)')
                con.commit()
                con.close()
            code, payload = invoke(["--data-root", str(root / "data" / "multi")])
            assert code == EXIT_NOT_AVAILABLE, f"期望 {EXIT_NOT_AVAILABLE} 实际 {code}"
            assert "不唯一" in payload["reason"], payload["reason"]

        def t_missing_data_root():
            code, payload = invoke(["--data-root", str(root / "nope")])
            assert code == EXIT_NOT_AVAILABLE, f"期望 {EXIT_NOT_AVAILABLE} 实际 {code}"
            assert payload["status"] == "not_available"

        for name, fn in [
            ("paths", t_paths),
            ("relative_data_root", t_relative_data_root),
            ("v219_all", t_v219_all),
            ("filters", t_filters),
            ("cwd_independent", t_cwd_independent),
            ("write", t_write),
            ("count_mismatch", t_count_mismatch),
            ("v218_structure", t_v218_structure),
            ("v218_missing", t_v218_missing),
            ("v219_no_cards_table", t_v219_no_cards_table),
            ("v219_ambiguous", t_v219_ambiguous),
            ("missing_data_root", t_missing_data_root),
        ]:
            check(name, fn)

    if failures:
        for line in failures:
            sys.stderr.write(f"[selftest] FAIL {line}\n")
        sys.stdout.write(json.dumps({"status": "selftest_failed", "failures": failures}, ensure_ascii=False) + "\n")
        return 1
    sys.stdout.write(json.dumps({"status": "selftest_ok", "checks": 12}, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
