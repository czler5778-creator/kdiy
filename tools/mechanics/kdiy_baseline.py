#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIY-01 数据盘点 / 退役前基线 / 退役清单草案（CARD-0025）。

写死的契约（改动即违约）：
1) 数据根不从相对路径 data/ 猜：默认读工作区 .czlh-read-scope.json 中 path 前缀
   data/ 的条目，从该条目 abs 直接切片得出 data_root（截掉 data/ 之后的尾巴），
   project_root 取其上一级；--data-root 必须是绝对路径。
2) 归类只按 sha256：与 CATALOG entries[id=official-db].authority=='main' 所指
   文件的实际 sha256 相同 -> current_authority，其余 -> scattered_copies。
   禁止按文件名 / mtime / size 猜（文件名里的 hash 片段不参与判定）。
3) rel 口径唯一：一律 project_root 相对路径且以 CARDS_DIR_KEY='data/cards/' 开头。
   scan_cards 与 classify 共用 cards_rel()/CARDS_DIR_KEY 同源归一，
   不会出现产出 'cards/x.sqlite3' 而按 'data/cards/' 判定的错位。
4) retire-plan.json 键名无别名：targets[]/keep[] 每项恰好 7 键
   rel/abs/bytes/sha256/group/role/action；keep[] 恰 1 项 role='current_authority'。

用法:
  python -X utf8 tools/mechanics/kdiy_baseline.py --write
  python -X utf8 tools/mechanics/kdiy_baseline.py --check
  python -X utf8 tools/mechanics/kdiy_baseline.py --write --data-root "D:\\项目\\kards DIY\\data"
  python -X utf8 tools/mechanics/kdiy_baseline.py --check --scope .czlh-read-scope.json
  python -X utf8 tools/mechanics/kdiy_baseline.py --check --plan-dir "D:\\项目\\kards DIY\\artifacts\\kdiy-data-retire"

5) 归档后档（artifacts/archive/*-kdiy-data-retire/manifest.jsonl 存在）判据以 manifest 为基准：
   逐项校验归档文件 sha256/bytes 与 manifest 一致，现役 sqlite3 sha256 与基线权威
   （CATALOG[id=official-db] 所指文件的实际 sha256）一致；inventory-before.json 与
   sha256-baseline.json 不再必填，缺失不报错（仅在存在时作只读交叉核对）。
6) --plan-dir 指定产物目录（绝对路径，只读消费用）；缺省 <workspace>/artifacts/kdiy-data-retire。

退出码: 0=全绿 / 1=断言失败 / 2=前置条件不满足（缺文件、cards sqlite<4、CATALOG 缺失）
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

SCHEMA = 1
CARD_ID = "CARD-0025"
TASK_ID = "KDIY-01"
TOOL_REL = "tools/mechanics/kdiy_baseline.py"
SCOPE_NAME = ".czlh-read-scope.json"
DATA_PREFIX = "data/"
CARDS_DIR_KEY = "data/cards"          # rel 前缀唯一口径
SQLITE_SUFFIX = ".sqlite3"
CATALOG_REL = "data/CATALOG.json"
CATALOG_ENTRY_ID = "official-db"
AUTHORITY_REQUIRED = "main"
ARTIFACT_DIR_REL = "artifacts/kdiy-data-retire"
INVENTORY_NAME = "inventory-before.json"
BASELINE_NAME = "sha256-baseline.json"
PLAN_NAME = "retire-plan.json"
ARTIFACT_NAMES = (INVENTORY_NAME, BASELINE_NAME, PLAN_NAME)
MIN_CARDS_SQLITE = 4
EXPECTED_SCATTERED = 3
EXPECTED_CURRENT = 1
# 归档后档：artifacts/archive/<date>-kdiy-data-retire/manifest.jsonl 存在即视为已归档，
# data/cards 只剩 1 份权威、散落副本 0 份；退役清单 targets 里 data/cards 也应为 0。
ARCHIVE_DIR_REL = "artifacts/archive"
ARCHIVE_MANIFEST_NAME = "manifest.jsonl"
EXPECTED_SCATTERED_POST = 0
AUTHORITY_REL_MARKER = "official-679fc82de4"
BASIS = "sha256-only"
FLAT_KEYS = ("rel", "abs", "bytes", "sha256", "group", "role", "action")
CHUNK = 1024 * 1024

assert CARDS_DIR_KEY == "data/cards", "CARDS_DIR_KEY 不得改动"


# --------------------------------------------------------------------------- 基础
def die(msg: str, code: int = 2) -> "None":
    print("FAIL %s" % msg)
    raise SystemExit(code)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_rel(rel: str) -> str:
    rel = str(rel).replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    return rel.strip("/")


def cards_rel(name: str) -> str:
    """cards 相对路径的唯一口径：data/cards/<name>（扫描与判定共用）。"""
    flat = norm_rel(name).split("/")[-1]
    return CARDS_DIR_KEY + "/" + flat


def package_root() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(os.path.dirname(here))


def artifacts_dir(root: str) -> str:
    return os.path.join(root, *ARTIFACT_DIR_REL.split("/"))


def resolve_artifacts_root(args=None) -> str:
    """产物目录：--plan-dir 优先（绝对路径），缺省 <workspace>/artifacts/kdiy-data-retire。"""
    raw = getattr(args, "plan_dir", None) if args is not None else None
    if raw:
        if not os.path.isabs(str(raw)):
            die("--plan-dir 必须是绝对路径: %r" % raw)
        return os.path.normpath(str(raw))
    return artifacts_dir(package_root())


def canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)


# --------------------------------------------------------------------------- 数据根
def find_scope(scope_arg):
    cands = []
    if scope_arg:
        cands.append(os.path.abspath(scope_arg))
    cands.append(os.path.abspath(SCOPE_NAME))
    here = os.path.dirname(os.path.abspath(__file__))
    root = package_root()
    for d in (here, os.path.dirname(here), root):
        cands.append(os.path.join(d, SCOPE_NAME))
    for c in cands:
        if os.path.isfile(c):
            return c
    die("找不到 %s（可用 --scope 指定）" % SCOPE_NAME)


def roots_from_scope(scope_path):
    with open(scope_path, "r", encoding="utf-8") as fh:
        scope = json.load(fh)
    votes = {}
    for entry in scope.get("entries") or []:
        rel = norm_rel(entry.get("path", ""))
        abs_ = os.path.normpath(str(entry.get("abs", "")))
        if not rel.startswith(DATA_PREFIX) or not abs_:
            continue
        if not abs_.replace("\\", "/").endswith(rel):
            die("read-scope 条目 abs 与 path 不一致: %s" % rel)
        # 数据根直接由该条目 abs 切片得出：截掉 path 中 data/ 之后的那段尾巴，
        # 保留到 '.../data' 为止；不再把 "data" 追加到项目根后面。
        tail = rel[len(DATA_PREFIX):]
        data_root = abs_[: len(abs_) - len(tail)].rstrip("\\/")
        if data_root:
            votes[data_root] = votes.get(data_root, 0) + 1
    if not votes:
        die("read-scope 里没有 path 前缀 data/ 的条目")
    data_root = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    project_root = os.path.dirname(data_root) or data_root
    return project_root, data_root


def cards_dir(data_root: str) -> str:
    return os.path.join(data_root, "cards")


# --------------------------------------------------------------------------- 扫描
def scan_cards(project_root: str, data_root: str):
    d = cards_dir(data_root)
    if not os.path.isdir(d):
        die("cards 目录不存在: %s" % d)
    names = sorted(n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n)))
    out = []
    for name in names:
        path = os.path.join(d, name)
        rel = cards_rel(name)  # 与 classify 同源
        if not rel.startswith(CARDS_DIR_KEY + "/"):
            die("rel 口径错位: %s" % rel)
        out.append(
            {
                "rel": rel,
                "abs": path,
                "bytes": os.path.getsize(path),
                "sha256": sha256_file(path),
            }
        )
    return out


def read_authority(project_root: str):
    cat = os.path.join(project_root, *CATALOG_REL.split("/"))
    if not os.path.isfile(cat):
        die("CATALOG 缺失: %s" % cat)
    with open(cat, "r", encoding="utf-8") as fh:
        doc = json.load(fh)
    for entry in doc.get("entries") or []:
        if entry.get("id") != CATALOG_ENTRY_ID:
            continue
        authority = entry.get("authority")
        if authority != AUTHORITY_REQUIRED:
            die(
                "CATALOG[%s].authority=%r，期望 %r"
                % (CATALOG_ENTRY_ID, authority, AUTHORITY_REQUIRED)
            )
        paths = [norm_rel(p) for p in (entry.get("paths") or [])]
        sql = [p for p in paths if p.endswith(SQLITE_SUFFIX)]
        if len(sql) != 1:
            die(
                "CATALOG[%s].paths 中 sqlite 不是恰 1 个: %r"
                % (CATALOG_ENTRY_ID, sql)
            )
        rel = sql[0]
        if not rel.startswith(CARDS_DIR_KEY + "/"):
            die("权威库不在 %s/ 下: %s" % (CARDS_DIR_KEY, rel))
        return {
            "source": CATALOG_REL,
            "entry_id": CATALOG_ENTRY_ID,
            "authority": authority,
            "rel": rel,
        }
    die("CATALOG 无 id=%s 条目" % CATALOG_ENTRY_ID)


def resolve_authority(project_root, records):
    auth = read_authority(project_root)
    hit = [r for r in records if r["rel"] == auth["rel"]]
    if not hit:
        die("权威库文件缺失: %s" % auth["rel"])
    auth["abs"] = hit[0]["abs"]
    auth["bytes"] = hit[0]["bytes"]
    auth["sha256"] = hit[0]["sha256"]  # 由磁盘实际哈希得来，不信文件名
    return auth


# --------------------------------------------------------------------------- 归类
def classify(rel: str, sha256: str, authority_sha256: str, size=None):
    """只按 sha256 归类；size/mtime/文件名一律不参与判定。"""
    rel = norm_rel(rel)
    if rel.startswith(CARDS_DIR_KEY + "/"):
        # 显式分支：cards-official-db（不得沿用 data_inventory.py:118 的
        # “凡 .sqlite3 全归 database” 旧行为）
        if not rel.endswith(SQLITE_SUFFIX):
            return {"group": "cards-sidecar", "role": "sidecar", "action": "keep"}
        if authority_sha256 and sha256 == authority_sha256:
            return {
                "group": "cards-official-db",
                "role": "current_authority",
                "action": "keep",
            }
        return {
            "group": "cards-official-db",
            "role": "scattered_copies",
            "action": "retire",
        }
    if rel.endswith(SQLITE_SUFFIX):
        # 非 cards 路径的数据库证据：保留，不参与本卡退役
        return {"group": "database", "role": "input_evidence", "action": "keep"}
    return {"group": "other", "role": "sidecar", "action": "keep"}


def classified(records, authority_sha256):
    out = []
    for rec in records:
        cls = classify(rec["rel"], rec["sha256"], authority_sha256, rec["bytes"])
        out.append(
            {
                "rel": rec["rel"],
                "abs": rec["abs"],
                "bytes": rec["bytes"],
                "sha256": rec["sha256"],
                "group": cls["group"],
                "role": cls["role"],
                "action": cls["action"],
            }
        )
    return sorted(out, key=lambda d: d["rel"])


# --------------------------------------------------------------------------- 采集快照
def load_archived(manifest_path):
    """归档后基线：把 manifest 里 data/cards 的已移动项作为基线文件（3 份）。"""
    rows = []
    try:
        with open(manifest_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                rel = str(row.get("path") or "")
                if not rel.startswith(CARDS_DIR_KEY + "/"):
                    continue
                rows.append({
                    "rel": rel,
                    "abs": str(row.get("archive_path") or ""),
                    "bytes": int(row.get("bytes") or 0),
                    "sha256": str(row.get("sha256") or ""),
                })
    except (OSError, ValueError):
        return []
    return sorted(rows, key=lambda item: item["rel"])


def detect_archive_manifest(project_root):
    """归档后档判定：取最新一份 artifacts/archive/*-kdiy-data-retire/manifest.jsonl。"""
    root = os.path.join(project_root, ARCHIVE_DIR_REL)
    if not os.path.isdir(root):
        return None
    for name in sorted(os.listdir(root), reverse=True):
        manifest = os.path.join(root, name, ARCHIVE_MANIFEST_NAME)
        if os.path.isfile(manifest):
            return manifest
    return None


def collect(args):
    if getattr(args, "data_root", None):
        raw = args.data_root
        if not os.path.isabs(raw):
            die("--data-root 必须是绝对路径（禁止相对 data/ 扫稀疏副本）: %r" % raw)
        data_root = os.path.normpath(raw)
        project_root = os.path.dirname(data_root.rstrip("\\/"))
        scope_path = None
    else:
        scope_path = find_scope(getattr(args, "scope", None))
        project_root, data_root = roots_from_scope(scope_path)

    records = scan_cards(project_root, data_root)
    authority = resolve_authority(project_root, records)
    recs = classified(records, authority["sha256"])

    sqlite = [r for r in recs if r["rel"].endswith(SQLITE_SUFFIX)]
    archive_manifest = detect_archive_manifest(project_root)
    post_archive = bool(archive_manifest)
    if post_archive:
        if len(sqlite) != 1:
            die(
                "归档后 data/cards 应恰 1 份权威，实际 %d: %s（manifest=%s）"
                % (len(sqlite), cards_dir(data_root), archive_manifest)
            )
        expected_scattered = EXPECTED_SCATTERED_POST
    else:
        if len(sqlite) < MIN_CARDS_SQLITE:
            die(
                "cards sqlite 数量 %d < %d（数据根指向稀疏副本或文件缺失）: %s"
                % (len(sqlite), MIN_CARDS_SQLITE, cards_dir(data_root))
            )
        expected_scattered = EXPECTED_SCATTERED
    current = [r for r in sqlite if r["role"] == "current_authority"]
    scattered = [r for r in sqlite if r["role"] == "scattered_copies"]
    if len(current) != EXPECTED_CURRENT:
        die("current_authority 不是恰 %d 个: %d" % (EXPECTED_CURRENT, len(current)))
    if len(scattered) != expected_scattered:
        die("scattered_copies 不是恰 %d 个: %d" % (expected_scattered, len(scattered)))
    return {
        "project_root": project_root,
        "data_root": data_root,
        "scope_path": scope_path,
        "post_archive": post_archive,
        "archive_manifest": archive_manifest,
        "archived": load_archived(archive_manifest) if post_archive else [],
        "records": recs,
        "authority": authority,
        "sqlite": sqlite,
        "targets": scattered,
        "keep": current,
    }


# --------------------------------------------------------------------------- 三份产物
def build_inventory(snap):
    role_counts = {}
    for rec in snap["records"]:
        role_counts[rec["role"]] = role_counts.get(rec["role"], 0) + 1
    role_counts = {k: role_counts[k] for k in sorted(role_counts)}
    return {
        "schema": SCHEMA,
        "card": CARD_ID,
        "task": TASK_ID,
        "phase": "before",
        "basis": BASIS,
        "project_root": snap["project_root"],
        "data_root": snap["data_root"],
        "cards_dir_key": CARDS_DIR_KEY,
        "cards_sqlite_total": len(snap["sqlite"]),
        "files": [dict(r) for r in snap["records"]],
        "role_counts": role_counts,
        "target_counts": {CARDS_DIR_KEY: len(snap["targets"])},
        "note": "仅盘点 data/cards；归类只按 sha256（不看文件名/mtime/size）；本卡未删除或移动任何文件。",
    }


def build_baseline(snap):
    source = snap.get("archived") if snap.get("post_archive") else snap["targets"]
    files = [
        {k: r[k] for k in ("rel", "abs", "bytes", "sha256")} for r in source
    ]
    auth = snap["authority"]
    return {
        "schema": SCHEMA,
        "card": CARD_ID,
        "task": TASK_ID,
        "phase": "before",
        "basis": BASIS,
        "cards_dir_key": CARDS_DIR_KEY,
        "file_count": len(files),
        "files": files,
        "authority": {
            "rel": auth["rel"],
            "abs": auth["abs"],
            "bytes": auth["bytes"],
            "sha256": auth["sha256"],
            "role": "current_authority",
        },
        "note": "退役前基线：3 份散落副本的 sha256/bytes；退役后复跑 --check 复核未写盘与漂移。",
    }


def build_plan(snap):
    auth = snap["authority"]
    return {
        "schema": SCHEMA,
        "card": CARD_ID,
        "task": TASK_ID,
        "phase": "draft",
        "status": "draft-not-executed",
        "basis": BASIS,
        "project_root": snap["project_root"],
        "data_root": snap["data_root"],
        "cards_dir_key": CARDS_DIR_KEY,
        "authority": {
            "source": CATALOG_REL,
            "entry_id": CATALOG_ENTRY_ID,
            "authority": AUTHORITY_REQUIRED,
            "rel": auth["rel"],
            "sha256": auth["sha256"],
            "bytes": auth["bytes"],
        },
        "targets": [dict(r) for r in snap["targets"]],
        "keep": [dict(r) for r in snap["keep"]],
        "target_counts": {CARDS_DIR_KEY: len(snap["targets"])},
        "note": "草案：不执行删除/移动；实际退役需另一张卡授权并人工验收。",
    }


def build_all(snap):
    return {
        INVENTORY_NAME: build_inventory(snap),
        BASELINE_NAME: build_baseline(snap),
        PLAN_NAME: build_plan(snap),
    }


# --------------------------------------------------------------------------- 读写
def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def load_artifacts(art_dir):
    out = {}
    for name in ARTIFACT_NAMES:
        path = os.path.join(art_dir, name)
        if not os.path.isfile(path):
            out[name] = None
            continue
        with open(path, "r", encoding="utf-8") as fh:
            out[name] = json.load(fh)
    return out


def artifact_state(art_dir):
    st = {}
    for name in ARTIFACT_NAMES:
        path = os.path.join(art_dir, name)
        if os.path.isfile(path):
            st[name] = [os.stat(path).st_mtime_ns, os.path.getsize(path), sha256_file(path)]
        else:
            st[name] = None
    return st


# --------------------------------------------------------------------------- 断言
def _key_contract(items, label, problems):
    ok = True
    for idx, item in enumerate(items):
        if not isinstance(item, dict) or sorted(item.keys()) != sorted(FLAT_KEYS):
            ok = False
            keys = sorted(item.keys()) if isinstance(item, dict) else type(item).__name__
            problems.append("%s[%d] 键名不符契约: %r" % (label, idx, keys))
            continue
        if not str(item.get("rel", "")).startswith(CARDS_DIR_KEY + "/"):
            ok = False
            problems.append(
                "%s[%d].rel 不以 %s/ 开头: %r"
                % (label, idx, CARDS_DIR_KEY, item.get("rel"))
            )
    return ok


def evaluate_post_archive(snap, got, art_dir, expect_write_unchanged=True, pre_state=None):
    """归档后档判据：以 manifest.jsonl 为对账基准。返回 (checks, problems)。"""
    problems = []
    checks = []
    auth = snap["authority"]
    archived = snap.get("archived") or []

    # P1 归档清单逐项：文件存在且 sha256/bytes 与 manifest 一致
    p1 = True
    if len(archived) != EXPECTED_SCATTERED:
        p1 = False
        problems.append(
            "manifest 中 %s/* 项 = %d != %d（%s）"
            % (CARDS_DIR_KEY, len(archived), EXPECTED_SCATTERED, snap.get("archive_manifest"))
        )
    for row in archived:
        rel = str(row.get("rel") or "")
        path = str(row.get("abs") or "")
        if not path or not os.path.isfile(path):
            p1 = False
            problems.append("归档文件缺失: %s（%s）" % (rel, path))
            continue
        if row.get("bytes") and os.path.getsize(path) != row["bytes"]:
            p1 = False
            problems.append("归档文件 bytes 与 manifest 不一致: %s" % rel)
        if sha256_file(path) != str(row.get("sha256") or ""):
            p1 = False
            problems.append("归档文件 sha256 与 manifest 不一致: %s" % rel)
    checks.append(("P1", p1, "manifest 归档项=%d 逐项 sha256 一致" % len(archived)))

    # P2 现役 sqlite3：恰 1 份且 sha256 与基线权威一致
    p2 = True
    sqlite = snap["sqlite"]
    if len(sqlite) != EXPECTED_CURRENT:
        p2 = False
        problems.append("现役 cards sqlite3 = %d != %d" % (len(sqlite), EXPECTED_CURRENT))
    live = [r for r in sqlite if r["rel"] == auth["rel"]]
    if not live:
        p2 = False
        problems.append("现役权威库缺失: %s" % auth["rel"])
    elif live[0]["sha256"] != auth["sha256"]:
        p2 = False
        problems.append("现役 sqlite3 sha256 与基线权威不一致: %s" % auth["rel"])
    checks.append(
        ("P2", p2, "现役 sqlite3=%d sha256==%s" % (len(sqlite), auth["sha256"][:12]))
    )

    # P3 归档后不再要求 inventory-before.json / sha256-baseline.json；仅在存在时只读交叉核对
    p3 = True
    base = got.get(BASELINE_NAME) or {}
    base_auth = base.get("authority") if isinstance(base, dict) else None
    if isinstance(base_auth, dict):
        if base_auth.get("sha256") and base_auth["sha256"] != auth["sha256"]:
            p3 = False
            problems.append("sha256-baseline.authority.sha256 与现役权威不一致")
        if base_auth.get("rel") and base_auth["rel"] != auth["rel"]:
            p3 = False
            problems.append(
                "sha256-baseline.authority.rel 与现役权威不一致: %r" % base_auth.get("rel")
            )
    optional_missing = [n for n in (INVENTORY_NAME, BASELINE_NAME) if got.get(n) is None]
    checks.append(
        ("P3", p3, "inventory/baseline 可选（缺: %s）" % (", ".join(optional_missing) or "无"))
    )

    # P4 --check 只读：产物目录状态不变
    p4 = True
    if expect_write_unchanged and pre_state is not None:
        if artifact_state(art_dir) != pre_state:
            p4 = False
            problems.append("--check 期间产物被写动（应只读）")
    checks.append(("P4", p4, "产物目录未写动"))
    return checks, problems


def evaluate(snap, got, art_dir, expect_write_unchanged=True, pre_state=None):
    """四断言 + 键名契约（归档后档走 manifest 基准判据）。返回 (checks, problems)。"""
    if snap.get("post_archive"):
        return evaluate_post_archive(snap, got, art_dir, expect_write_unchanged, pre_state)
    problems = []
    checks = []

    plan = got.get(PLAN_NAME) or {}
    base = got.get(BASELINE_NAME) or {}
    inv = got.get(INVENTORY_NAME) or {}
    targets = plan.get("targets") or []
    keep = plan.get("keep") or []
    expected_cards = EXPECTED_SCATTERED_POST if snap.get("post_archive") else EXPECTED_SCATTERED

    # A1 targets 中 data/cards == 3（归档后档为 0）
    a1 = True
    a1 = _key_contract(targets, "targets", problems) and a1
    if len(targets) != expected_cards:
        a1 = False
        problems.append("targets 数量 %d != %d" % (len(targets), expected_cards))
    n_cards = len(
        [t for t in targets if str(t.get("rel", "")).startswith(CARDS_DIR_KEY + "/")]
    )
    if n_cards != expected_cards:
        a1 = False
        problems.append("targets 中 %s/* = %d != %d" % (CARDS_DIR_KEY, n_cards, expected_cards))
    if (plan.get("target_counts") or {}).get(CARDS_DIR_KEY) != expected_cards:
        a1 = False
        problems.append(
            "target_counts[%s]=%r != %d"
            % (CARDS_DIR_KEY, (plan.get("target_counts") or {}).get(CARDS_DIR_KEY), expected_cards)
        )
    for t in targets:
        if not (
            t.get("group") == "cards-official-db"
            and t.get("role") == "scattered_copies"
            and t.get("action") == "retire"
        ):
            a1 = False
            problems.append("target %s 的 group/role/action 不符" % t.get("rel"))
    checks.append(("A1", a1, "targets[data/cards]=%d" % n_cards))

    # A2 keep 中 current_authority == 1 且为 official-679fc82de4…
    a2 = True
    a2 = _key_contract(keep, "keep", problems) and a2
    if len(keep) != EXPECTED_CURRENT:
        a2 = False
        problems.append("keep 项数 %d != %d" % (len(keep), EXPECTED_CURRENT))
    cur = [k for k in keep if k.get("role") == "current_authority"]
    if len(cur) != EXPECTED_CURRENT:
        a2 = False
        problems.append("keep 中 current_authority = %d != 1" % len(cur))
    elif AUTHORITY_REL_MARKER not in str(cur[0].get("rel", "")):
        a2 = False
        problems.append("keep 中权威不是 %s…: %s" % (AUTHORITY_REL_MARKER, cur[0].get("rel")))
    for k in keep:
        if k.get("role") == "current_authority" and k.get("action") != "keep":
            a2 = False
            problems.append("权威项 action 不是 keep: %s" % k.get("rel"))
    checks.append(
        (
            "A2",
            a2,
            "keep[current_authority]=%d %s"
            % (len(cur), (cur[0].get("rel", "").split("/")[-1] if cur else "-")),
        )
    )

    # A3 sha256-baseline files == 3
    a3 = True
    files = base.get("files") or []
    if len(files) != EXPECTED_SCATTERED:
        a3 = False
        problems.append("sha256-baseline files = %d != %d" % (len(files), EXPECTED_SCATTERED))
    if base.get("file_count") != len(files):
        a3 = False
        problems.append("sha256-baseline file_count=%r 与 files 长度不一致" % base.get("file_count"))
    for f in files:
        if sorted(f.keys()) != sorted(("rel", "abs", "bytes", "sha256")):
            a3 = False
            problems.append("baseline 文件项键名不符: %r" % sorted(f.keys()))
        if not str(f.get("rel", "")).startswith(CARDS_DIR_KEY + "/"):
            a3 = False
            problems.append("baseline rel 口径错位: %r" % f.get("rel"))
    checks.append(("A3", a3, "sha256-baseline files=%d" % len(files)))

    # A4 产物与磁盘一致（重算同值）且未写盘
    a4 = True
    expected = build_all(snap)
    for name in ARTIFACT_NAMES:
        if got.get(name) is None:
            a4 = False
            problems.append("产物缺失: %s" % name)
            continue
        if canon(got[name]) != canon(expected[name]):
            a4 = False
            problems.append("产物与磁盘重算不一致: %s" % name)
    if expect_write_unchanged and pre_state is not None:
        post = artifact_state(art_dir)
        if post != pre_state:
            a4 = False
            problems.append("--check 期间产物被写动（应只读）")
    checks.append(("A4", a4, "产物==磁盘重算 且未写盘"))
    return checks, problems


def report(checks, problems):
    for cid, ok, detail in checks:
        print("%s %s %s" % (cid, "PASS" if ok else "FAIL", detail))
    for p in problems:
        print("  - %s" % p)
    passed = sum(1 for _c, ok, _d in checks if ok) and not problems
    if passed:
        print("RESULT PASS %d/%d" % (sum(1 for _c, ok, _d in checks if ok), len(checks)))
        return 0
    print("RESULT FAIL %d/%d" % (sum(1 for _c, ok, _d in checks if ok), len(checks)))
    return 1


# --------------------------------------------------------------------------- 模式
def cmd_write(args):
    art_dir = resolve_artifacts_root(args)
    snap = collect(args)
    docs = build_all(snap)
    target_dir = art_dir
    print(
        "MODE %s%s"
        % ("post-archive" if snap["post_archive"] else "pre-archive",
           ("  manifest=%s" % snap["archive_manifest"]) if snap["post_archive"] else "")
    )
    print("PREVIEW 产物目录: %s" % target_dir)
    print(
        "PREVIEW cards=%d sqlite=%d current=%d scattered=%d"
        % (
            len(snap["records"]),
            len(snap["sqlite"]),
            len(snap["keep"]),
            len(snap["targets"]),
        )
    )
    print("PREVIEW authority: %s" % snap["authority"]["rel"])
    for t in snap["targets"]:
        print("PREVIEW target: %s (%d bytes)" % (t["rel"], t["bytes"]))
    for name in ARTIFACT_NAMES:
        write_json(os.path.join(target_dir, name), docs[name])
        print("WROTE %s" % name)

    pre_state = artifact_state(art_dir)
    got = load_artifacts(art_dir)
    checks, problems = evaluate(snap, got, art_dir, True, pre_state)
    return report(checks, problems)


def cmd_check(args):
    art_dir = resolve_artifacts_root(args)
    pre_state = artifact_state(art_dir)
    snap = collect(args)
    print(
        "MODE %s%s"
        % ("post-archive" if snap["post_archive"] else "pre-archive",
           ("  manifest=%s" % snap["archive_manifest"]) if snap["post_archive"] else "")
    )
    print("PREVIEW 产物目录: %s" % art_dir)
    got = load_artifacts(art_dir)
    if not snap["post_archive"]:
        for name in ARTIFACT_NAMES:
            if got.get(name) is None:
                die("产物缺失: %s（先跑 --write）" % name)
    checks, problems = evaluate(snap, got, art_dir, True, pre_state)
    return report(checks, problems)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="KDIY-01 数据盘点 / 退役前基线 / 退役清单草案（只读校验友好）"
    )
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="生成三份产物")
    mode.add_argument("--check", action="store_true", help="只校验不写盘")
    ap.add_argument("--data-root", default=None, help="绝对路径的 data 目录（覆盖 read-scope 推导）")
    ap.add_argument("--scope", default=None, help=".czlh-read-scope.json 路径")
    ap.add_argument(
        "--plan-dir",
        default=None,
        help="产物目录（绝对路径；缺省 <workspace>/artifacts/kdiy-data-retire；只读消费用）",
    )
    args = ap.parse_args(argv)
    return cmd_write(args) if args.write else cmd_check(args)


if __name__ == "__main__":
    sys.exit(main())
