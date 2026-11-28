#!/usr/bin/env python3
"""API-03c 静态卡牌索引导出器。

把 sqlite 里的卡牌表导出成前端可直接加载的静态索引
``desktop/data/cards-index.json``，让桌面端卡牌库模式摆脱 /api/cards。

CLI（固定，不增删）::

    python tools/mvp/export_cards_index.py \
        --db "D:/项目/kards DIY/data/cards.db" \
        -o desktop/data/cards-index.json \
        --expect-total 1646 [--dry-run] [--selftest]

输出 JSON 顶层键恰为 total / gen / generated_at / items：
  total         卡牌条数（== len(items) == --expect-total）
  gen           索引代数（整数，供前端缓存失效用；卡表无"代"列）
  generated_at  UTC ISO8601 生成时间
  items[]       每条含 id / name / set / type / nation / cost

SQL 使用真实列：card_id / name_zh / set / type / nation / deployment_cost。
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sqlite3
import sys
import tempfile

DEFAULT_EXPECT_TOTAL = 1646
INDEX_GEN = 1
REQUIRED_COLUMNS = ("card_id", "name_zh", "set", "type", "nation", "deployment_cost")
ITEM_KEYS = ("id", "name", "set", "type", "nation", "cost")
TOP_KEYS = ("total", "gen", "generated_at", "items")
PREFERRED_TABLE = "cards"

SCRIPT_PATH = os.path.abspath(__file__)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(SCRIPT_PATH)))
DEFAULT_OUT = os.path.join("desktop", "data", "cards-index.json")


class ExportError(Exception):
    """可预期的导出失败（参数/库结构/数量不符），CLI 以非 0 退出。"""


# ---------------------------------------------------------------- sqlite 读取
def _columns(conn, table):
    quoted = table.replace('"', '""')
    return [row[1] for row in conn.execute('PRAGMA table_info("%s")' % quoted).fetchall()]


def find_cards_table(conn):
    """找同时具备 6 个真实列的表；优先名为 cards 的表。"""
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY name"
    ).fetchall()
    names = [row[0] for row in rows]
    ordered = ([PREFERRED_TABLE] if PREFERRED_TABLE in names else []) + [
        name for name in names if name != PREFERRED_TABLE
    ]
    for name in ordered:
        cols = set(_columns(conn, name))
        if all(column in cols for column in REQUIRED_COLUMNS):
            return name
    raise ExportError(
        "找不到含列 %s 的卡牌表；库内表：%s"
        % ("/".join(REQUIRED_COLUMNS), ", ".join(names) or "(空)")
    )


def _as_cost(value):
    """deployment_cost -> int / None / 原样字符串。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    text = str(value).strip()
    if text == "":
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        number = float(text)
    except ValueError:
        return text
    return int(number) if number.is_integer() else number


def load_cards(db_path):
    """读库并返回 [(id, name, set, type, nation, cost), ...]，按 card_id 排序。"""
    if not os.path.isabs(db_path):
        raise ExportError("--db 必须是 sqlite 绝对路径，收到：%s" % db_path)
    if not os.path.isfile(db_path):
        raise ExportError("sqlite 文件不存在：%s" % db_path)
    uri = "file:%s?mode=ro" % db_path.replace("\\", "/").replace("?", "%3F").replace("#", "%23")
    try:
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        raise ExportError("打不开 sqlite：%s (%s)" % (db_path, exc))
    try:
        table = find_cards_table(conn)
        sql = (
            'SELECT card_id, name_zh, "set", "type", nation, deployment_cost '
            'FROM "%s" ORDER BY card_id' % table.replace('"', '""')
        )
        rows = conn.execute(sql).fetchall()
    except sqlite3.Error as exc:
        raise ExportError("查询卡牌失败：%s" % exc)
    finally:
        conn.close()

    cards = []
    for row in rows:
        card_id = "" if row[0] is None else str(row[0]).strip()
        cards.append(
            (
                card_id,
                "" if row[1] is None else str(row[1]),
                "" if row[2] is None else str(row[2]),
                "" if row[3] is None else str(row[3]),
                "" if row[4] is None else str(row[4]),
                _as_cost(row[5]),
            )
        )
    return cards


def count_cards(db_path):
    return len(load_cards(db_path))


# ---------------------------------------------------------------- 组装/落盘
def build_index(cards, gen=INDEX_GEN, generated_at=None):
    items = [
        {
            "id": card_id,
            "name": name,
            "set": card_set,
            "type": card_type,
            "nation": nation,
            "cost": cost,
        }
        for (card_id, name, card_set, card_type, nation, cost) in cards
    ]
    return {
        "total": len(items),
        "gen": gen,
        "generated_at": generated_at or _now_iso(),
        "items": items,
    }


def _now_iso():
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    return now.isoformat().replace("+00:00", "Z")


def check_index(payload, expect_total):
    keys = tuple(payload.keys())
    if sorted(keys) != sorted(TOP_KEYS):
        raise ExportError("顶层键必须是 %s，实际 %s" % ("/".join(TOP_KEYS), "/".join(keys)))
    if payload["total"] != len(payload["items"]):
        raise ExportError("total(%s) != len(items)(%s)" % (payload["total"], len(payload["items"])))
    if expect_total is not None and payload["total"] != expect_total:
        raise ExportError(
            "total(%s) != --expect-total(%s)：库内容与预期不符，未写文件"
            % (payload["total"], expect_total)
        )
    for pos, item in enumerate(payload["items"]):
        if tuple(item.keys()) != ITEM_KEYS:
            raise ExportError(
                "items[%d] 键必须是 %s，实际 %s"
                % (pos, "/".join(ITEM_KEYS), "/".join(item.keys()))
            )
    return payload


def resolve_out(out_path):
    """输出路径：绝对路径原样；相对路径按仓库根解析（不受 cwd 影响）。"""
    if os.path.isabs(out_path):
        return os.path.abspath(out_path)
    return os.path.abspath(os.path.join(REPO_ROOT, out_path))


def write_index(payload, out_path):
    out_abs = resolve_out(out_path)
    parent = os.path.dirname(out_abs) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cards-index-", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp, out_abs)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return out_abs


def export(db_path, out_path=DEFAULT_OUT, expect_total=DEFAULT_EXPECT_TOTAL, dry_run=False, gen=INDEX_GEN):
    cards = load_cards(db_path)
    payload = check_index(build_index(cards, gen=gen), expect_total)
    if dry_run:
        return {"dry_run": True, "total": payload["total"], "out": resolve_out(out_path), "written": False}
    out_abs = write_index(payload, out_path)
    return {"dry_run": False, "total": payload["total"], "out": out_abs, "written": True}


# ---------------------------------------------------------------- CLI
def build_parser():
    parser = argparse.ArgumentParser(
        prog="export_cards_index.py",
        description="导出静态卡牌索引 desktop/data/cards-index.json",
    )
    parser.add_argument("--db", default=None, help="sqlite 绝对路径（非 --selftest 时必填）")
    parser.add_argument(
        "-o", "--out", default=DEFAULT_OUT, help="输出 JSON 路径（默认 %s；相对路径按仓库根解析）" % DEFAULT_OUT
    )
    parser.add_argument(
        "--expect-total",
        type=int,
        default=DEFAULT_EXPECT_TOTAL,
        help="期望卡牌条数，不符则失败不写文件（默认 %d）" % DEFAULT_EXPECT_TOTAL,
    )
    parser.add_argument("--dry-run", action="store_true", help="只统计与校验，不写文件")
    parser.add_argument("--selftest", action="store_true", help="用临时 sqlite 跑离线自测")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.db:
        sys.stderr.write("EXPORT FAILED: 缺少 --db <sqlite 绝对路径>\n")
        return 2
    try:
        result = export(
            args.db,
            out_path=args.out,
            expect_total=args.expect_total,
            dry_run=args.dry_run,
        )
    except ExportError as exc:
        sys.stderr.write("EXPORT FAILED: %s\n" % exc)
        return 2
    sys.stdout.write(
        "OK total=%d dry_run=%s out=%s\n" % (result["total"], result["dry_run"], result["out"])
    )
    return 0


# ---------------------------------------------------------------- selftest
FIXTURE_ROWS = [
    ("c-002", "虎式坦克", "base", "unit", "germany", 4),
    ("c-001", "T-34", "base", "unit", "ussr", 3),
    ("c-003", "补给车队", "base", "order", "usa", "2"),
    ("c-004", "空袭", "expansion", "order", "britain", None),
    ("c-005", "掷弹兵", "expansion", "unit", "germany", 1.0),
]


def _make_fixture_db(path):
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE cards (card_id TEXT PRIMARY KEY, name_zh TEXT, "
            '"set" TEXT, "type" TEXT, nation TEXT, deployment_cost INTEGER, note TEXT)'
        )
        conn.executemany(
            'INSERT INTO cards (card_id, name_zh, "set", "type", nation, deployment_cost, note) '
            "VALUES (?, ?, ?, ?, ?, ?, 'ignore-me')",
            FIXTURE_ROWS,
        )
        conn.execute("CREATE TABLE unrelated (x INTEGER)")
        conn.commit()
    finally:
        conn.close()


def _fixture_table(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return find_cards_table(conn)
    finally:
        conn.close()


def selftest():
    failures = []

    def check(label, condition, detail=""):
        if condition:
            sys.stdout.write("  ok   %s\n" % label)
        else:
            failures.append("%s %s" % (label, detail))
            sys.stdout.write("  FAIL %s %s\n" % (label, detail))

    parser = build_parser()
    opt_strings = set()
    for action in parser._actions:
        opt_strings.update(action.option_strings)
    check("CLI --db", "--db" in opt_strings)
    check("CLI -o/--out", "-o" in opt_strings and "--out" in opt_strings)
    check("CLI --expect-total", "--expect-total" in opt_strings)
    check("CLI --dry-run", "--dry-run" in opt_strings)
    check("CLI --selftest", "--selftest" in opt_strings)
    check(
        "CLI 无多余参数",
        opt_strings == {"-h", "--help", "--db", "-o", "--out", "--expect-total", "--dry-run", "--selftest"},
        sorted(opt_strings),
    )

    with tempfile.TemporaryDirectory(prefix="cards-index-selftest-", ignore_cleanup_errors=True) as tmp:
        db_path = os.path.join(tmp, "cards.db")
        out_path = os.path.join(tmp, "data", "cards-index.json")
        _make_fixture_db(db_path)

        check("find table cards", _fixture_table(db_path) == "cards")

        result = export(db_path, out_path=out_path, expect_total=len(FIXTURE_ROWS))
        check("export 写文件", result["written"] and os.path.isfile(out_path), result)

        with open(out_path, encoding="utf-8") as handle:
            payload = json.load(handle)
        check("顶层键恰为 total/gen/generated_at/items", tuple(payload.keys()) == TOP_KEYS, list(payload.keys()))
        check("total == len(items) == 5", payload["total"] == len(payload["items"]) == 5, payload["total"])
        check("gen 为整数", isinstance(payload["gen"], int) and payload["gen"] == INDEX_GEN)
        check("generated_at 为 ISO8601Z", str(payload["generated_at"]).endswith("Z"))
        check(
            "items 元素键恰为 id/name/set/type/nation/cost",
            all(tuple(item.keys()) == ITEM_KEYS for item in payload["items"]),
        )
        check("items 按 card_id 排序", [i["id"] for i in payload["items"]] == ["c-001", "c-002", "c-003", "c-004", "c-005"])
        first = payload["items"][0]
        check("列映射 card_id->id", first["id"] == "c-001")
        check("列映射 name_zh->name", first["name"] == "T-34")
        check("列映射 set/type/nation", (first["set"], first["type"], first["nation"]) == ("base", "unit", "ussr"))
        check("列映射 deployment_cost->cost(int)", first["cost"] == 3)
        check("cost 数字字符串转 int", payload["items"][2]["cost"] == 2)
        check("cost 空值 -> null", payload["items"][3]["cost"] is None)
        check("cost 整值 float 转 int", payload["items"][4]["cost"] == 1)

        dry_out = os.path.join(tmp, "dry", "cards-index.json")
        dry = export(db_path, out_path=dry_out, expect_total=5, dry_run=True)
        check("--dry-run 不写文件", dry["dry_run"] and not os.path.exists(dry_out))

        try:
            export(db_path, out_path=os.path.join(tmp, "bad.json"), expect_total=9)
            check("--expect-total 不符时报错", False, "未报错")
        except ExportError:
            check("--expect-total 不符时报错", True)
        check("expect 不符时不写文件", not os.path.exists(os.path.join(tmp, "bad.json")))

        for label, kwargs in (
            ("相对 --db 被拒", {"db_path": "cards.db"}),
            ("不存在 --db 被拒", {"db_path": os.path.join(tmp, "nope.db")}),
        ):
            try:
                export(**kwargs)
                check(label, False, "未报错")
            except ExportError:
                check(label, True)

        parsed = parser.parse_args(["--db", db_path, "-o", out_path, "--expect-total", "5", "--dry-run"])
        check("参数解析", (parsed.db == db_path and parsed.out == out_path and parsed.expect_total == 5 and parsed.dry_run))
        check(
            "相对 -o 按仓库根解析",
            resolve_out(DEFAULT_OUT) == os.path.join(REPO_ROOT, DEFAULT_OUT.replace("\\", os.sep)),
        )

    if failures:
        sys.stdout.write("SELFTEST FAILED (%d)\n" % len(failures))
        return 1
    sys.stdout.write("SELFTEST OK\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
