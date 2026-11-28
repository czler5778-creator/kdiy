#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIY-02 / CARD-0026：data/ 归档工具（dry-run / apply / apply-chain / verify）。

CLI 契约
  --dry-run（默认）    只读盘：列出待归档目标 + 零散副本清单；不改动 data/
  --apply              只做归档移动（不写清单、不调用子工具）
  --apply-chain        归档 -> 写清单 -> kdiy_baseline --write
                       -> data_unity.py --write -> data_audit.py -> verify
  --verify             对账：data/cards 只剩当前权威；archive 内文件存在且 sha256
                       与清单一致；清单行数 == 实际移动数
  --json <路径>        报告落盘（dry-run / verify 用）；本卡声明的报告产物固定为
                       artifacts/kdiy-data-retire/retire-dryrun.json
  --data-root <路径>   覆盖数据根；默认从 --scope 的绝对路径派生，其次 <repo>/data
  --scope <abs>        显式指纹基线文件；不给则跳过指纹校验
                       （fingerprint.skipped=scope_not_specified，退出码 0）
  --card <id>          报告里的 card 字段；缺省为空串（不从文件/登记册推断）
  --date <YYYY-MM-DD>  归档目录日期：只用该值或今天，不继承旧 archive 快照
  --selftest           跑内置自检（临时目录），不读真仓库

归档目录：artifacts/archive/<日期>-kdiy-data-retire/<仓库内相对路径>
  —— 每个目标单独派生，不依赖 read_scope。

当前权威识别（三段优先）：data/CATALOG.json（kind=database 且 authority=main 的
  paths[0]，相对路径以 Path(data_dir).resolve().parent 为 base 解析并 resolve）
  -> data/cards/README.md 主数据库标记 -> data/cards/*.sqlite3 最新 mtime。
  回退原因写入 authority_fallbacks（如 catalog_missing / catalog_path_not_found /
  readme_missing / readme_marker_missing），来源分歧写入 authority_conflicts。
  repo 只用于默认数据根与归档目录，不参与权威候选拼接。

期望目标数状态感知（expected_targets(plan)）：该归档目录 manifest.jsonl 存在且
  data/cards 只剩 1 份 sqlite3 -> 期望 0（targets_expected_source=archived）；
  否则期望 = data/cards 中非权威 sqlite3 数量（现算，targets_expected_source=pending）。
  两种状态下 targets_ok 成立时退出码 0；不符时打印差值并退出 1。

指纹基线（DM-01）：只认显式 --scope。scope 文件 entries[{path,abs,sha256}] 逐条比对。
  未给 --scope：fingerprint.skipped=scope_not_specified，不扫 .czlh/workspaces 下的
  .czlh-read-scope.json，也不读 CZLH_READ_SCOPE 环境变量，退出码 0。
  分类规则（不算漂移）：
    missing 且该路径出现在 artifacts/archive/*/manifest.jsonl  -> archived
    sha 变化且命中可再生白名单 REGENERABLE_PATTERNS（current-rules-v218.json 等）
                                                                -> regenerated
  其余缺失/sha 变化才记 mismatches，dry-run 打印 DRIFT 并退出码 1。

边界：不删除文件；不覆盖已存在的归档文件；除归档移动外不改动 data/ 内任何文件。
退出码：0 成功；1 校验不通过；2 前置条件缺失（输入/工具不存在）。
"""

import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCHEMA = 1
ARCHIVE_TAG = "kdiy-data-retire"
MAIN_DB_RE = re.compile(r"主数据库[：:]\s*[`\"']?(official-[0-9a-f]{64}\.sqlite3)")
# 可再生文件白名单：sha 变化属"重新生成"，不算漂移。
REGENERABLE_PATTERNS = (
    "current-rules*.json",
    "current-rules-*.json",
    "*-regenerable.json",
    "*.regenerated.json",
)

CHAIN_STEPS = (
    {
        "name": "kdiy_baseline",
        "candidates": (
            "tools/mechanics/kdiy_baseline.py",
            "tools/kdiy_baseline.py",
            "tools/mechanics/baseline/kdiy_baseline.py",
        ),
        "args": ["--write"],
        # 仓库根没有 .czlh-read-scope.json，必须显式给数据根。
        "data_root": True,
    },
    {
        "name": "data_unity",
        "candidates": (
            "tools/mechanics/data_unity.py",
            "tools/data_unity.py",
        ),
        "args": ["--write"],
    },
    {
        "name": "data_audit",
        "candidates": (
            "tools/mechanics/data_audit.py",
            "tools/data_audit.py",
        ),
        # data_audit 用 --scope/默认数据根，没有 --data-root 参数。
        "args": [],
    },
)


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def out(msg=""):
    try:
        print(msg)
    except UnicodeEncodeError:  # 某些 Windows 控制台代码页
        print(str(msg).encode("utf-8", "replace").decode("utf-8", "replace"))


def die(msg, code=2):
    out("ERROR: " + msg)
    raise SystemExit(code)


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def default_repo_root():
    # tools/mechanics/data_retire.py -> repo root
    return Path(__file__).resolve().parents[2]


def rel_to_repo(path, repo):
    try:
        return Path(path).resolve().relative_to(repo).as_posix()
    except Exception:
        return Path(path).as_posix()


def rel_for_archive(path, repo, data_dir):
    """仓库内相对路径；数据根不在仓库内时退化为 <data 目录名>/<相对路径>。"""
    path = Path(path)
    try:
        return path.resolve().relative_to(repo).as_posix()
    except Exception:
        try:
            return "{}/{}".format(Path(data_dir).name, path.relative_to(Path(data_dir)).as_posix())
        except Exception:
            return path.name


def now_iso():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


# --------------------------------------------------------------------------- #
# scope 定位（只认显式 --scope；verify 不依赖它）
# --------------------------------------------------------------------------- #
def _read_json(path):
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def resolve_scope_path(raw):
    """--scope 只认显式路径：不扫工作区、不读环境变量、不猜。"""
    if not raw:
        return None
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    p = p.resolve()
    if not p.is_file():
        die("--scope 指定的指纹基线文件不存在：{}".format(p))
    return p


def data_root_from_scope(scope):
    entries = scope.get("entries") or []
    votes = {}
    for entry in entries:
        raw = entry.get("abs") or entry.get("path")
        if not raw:
            continue
        parts = Path(raw).parts
        idxs = [i for i, seg in enumerate(parts) if seg.lower() == "data"]
        if not idxs:
            continue
        root = Path(*parts[: idxs[-1] + 1])
        votes[str(root)] = votes.get(str(root), 0) + 1
    if not votes:
        return None
    return Path(max(votes.items(), key=lambda kv: (kv[1], len(kv[0])))[0])


def _norm_rel(raw, repo=None):
    """把 scope/manifest 里的路径归一成 repo 相对的 posix 小写串。"""
    if not raw:
        return None
    s = str(raw).replace("\\", "/")
    marker = "/artifacts/archive/"
    idx = s.lower().find(marker)
    if idx >= 0:
        parts = [p for p in s[idx + len(marker):].split("/") if p not in ("", ".")]
        return "/".join(parts[1:]).lower() if len(parts) > 1 else None
    p = Path(raw)
    if p.is_absolute():
        try:
            return p.resolve().relative_to(Path(repo).resolve()).as_posix().lower()
        except Exception:
            return None
    while s.startswith("./"):
        s = s[2:]
    return s.lower() or None


def load_archive_index(repo):
    """汇总 artifacts/archive/*/manifest.jsonl 的已归档路径。"""
    base = Path(repo) / "artifacts" / "archive"
    index = {"manifests": [], "paths": {}, "names": {}}
    if not base.is_dir():
        return index
    for manifest in sorted(base.glob("*/manifest.jsonl")):
        index["manifests"].append(str(manifest))
        try:
            fh = manifest.open("r", encoding="utf-8")
        except OSError:
            continue
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                for key in ("path", "archive_path"):
                    rel = _norm_rel(row.get(key), repo)
                    if not rel:
                        continue
                    index["paths"].setdefault(rel, str(manifest))
                    index["names"].setdefault(rel.rsplit("/", 1)[-1], set()).add(rel)
    return index


def find_archived(index, rel, target, repo):
    """missing 路径是否在归档清单里（先比 repo 相对路径，再退化为唯一同名）。"""
    for raw in (rel, str(target)):
        norm = _norm_rel(raw, repo)
        if norm and norm in index["paths"]:
            return {"rel": norm, "manifest": index["paths"][norm], "match": "path"}
    name = Path(str(target or rel)).name.lower()
    owners = index["names"].get(name) if name else None
    if owners and len(owners) == 1:
        only = next(iter(owners))
        return {"rel": only, "manifest": index["paths"].get(only), "match": "basename"}
    return None


def is_regenerable(*candidates):
    """命中可再生白名单（按文件名匹配，如 current-rules-v218.json）。"""
    for raw in candidates:
        if not raw:
            continue
        name = Path(str(raw).replace("\\", "/")).name.lower()
        for pattern in REGENERABLE_PATTERNS:
            if fnmatch.fnmatchcase(name, pattern.lower()):
                return True
    return False


def fingerprint(scope, scope_path, repo):
    """指纹校验：只要显式 scope；归档 missing 与可再生 sha 变化都不算漂移。"""
    if not scope:
        return {
            "scope": str(scope_path) if scope_path else None,
            "checked": 0,
            "ok": True,
            "skipped": "scope_not_specified",
            "archived": [],
            "regenerated": [],
            "mismatches": [],
        }
    entries = scope.get("entries") or []
    index = load_archive_index(repo)
    observed, mismatches, archived, regenerated = [], [], [], []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        rel = entry.get("path") or entry.get("abs")
        raw = entry.get("abs") or rel
        if not raw:
            continue
        target = Path(raw)
        baseline = entry.get("sha256")
        if not target.is_file():
            hit = find_archived(index, rel, target, repo)
            if hit:
                archived.append({
                    "path": rel, "reason": "missing", "classified": "archived",
                    "archive_rel": hit["rel"], "manifest": hit.get("manifest"),
                    "match": hit.get("match"),
                })
            else:
                mismatches.append({"path": rel, "reason": "missing"})
            continue
        digest = sha256_file(target)
        ok = (digest == baseline)
        observed.append({"path": rel, "sha256": digest, "baseline": baseline, "ok": ok})
        if ok:
            continue
        if is_regenerable(rel, target):
            regenerated.append({
                "path": rel, "reason": "sha256_mismatch",
                "classified": "regenerated",
                "baseline": baseline, "observed": digest,
            })
        else:
            mismatches.append(
                {"path": rel, "reason": "sha256_mismatch",
                 "observed": digest, "baseline": baseline}
            )
    return {
        "scope": str(scope_path) if scope_path else None,
        "checked": len(observed),
        "ok": not mismatches,
        "skipped": None,
        "archived": archived,
        "regenerated": regenerated,
        "mismatches": mismatches,
        "archive_manifests": index["manifests"],
    }


# --------------------------------------------------------------------------- #
# retire plan：待归档目标（期望数状态感知）+ 零散副本
# --------------------------------------------------------------------------- #
def readme_main_path(cards_dir):
    """第二优先：data/cards/README.md 里「主数据库：`official-<sha256>.sqlite3`」。"""
    readme = Path(cards_dir) / "README.md"
    if not readme.is_file():
        return None, "readme_missing"
    text = readme.read_text(encoding="utf-8", errors="replace")
    found = MAIN_DB_RE.findall(text)
    if found:
        return found[-1], "readme_main_db"
    return None, "readme_marker_missing"


def catalog_main_path(data_dir):
    """第一优先：data/CATALOG.json 里 kind=database 且 authority=main 的 paths[0]。

    paths 里的相对路径以数据根父目录为 base 解析：
        base = Path(data_dir).resolve().parent
    再用 (base / Path(rel)).resolve() 判存在。repo 只用于默认路径与归档目录，
    不参与候选拼接（避免把工作区根当作数据根父目录）。
    """
    catalog = Path(data_dir) / "CATALOG.json"
    if not catalog.is_file():
        return None, "catalog_missing"
    try:
        data = _read_json(catalog)
    except Exception:
        return None, "catalog_unreadable"
    base = Path(data_dir).resolve().parent
    entries = data.get("entries") if isinstance(data, dict) else None
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("kind") != "database" or entry.get("authority") != "main":
            continue
        for raw in entry.get("paths") or []:
            if not raw:
                continue
            try:
                resolved_path = (base / Path(raw)).resolve()
            except Exception:
                continue
            if resolved_path.is_file():
                return resolved_path.name, "catalog_main_db"
        return None, "catalog_path_not_found"
    return None, "catalog_entry_missing"


def detect_authority(cards_dir, data_dir):
    """当前权威三段优先：CATALOG -> README -> mtime；并记录回退原因与冲突。"""
    cards_dir = Path(cards_dir)
    data_dir = Path(data_dir)
    fallbacks, sources = [], {}

    catalog_name, catalog_token = catalog_main_path(data_dir)
    if catalog_name:
        sources["catalog"] = catalog_name
    else:
        fallbacks.append(catalog_token)

    readme_name, readme_token = readme_main_path(cards_dir)
    if readme_name:
        sources["readme"] = readme_name
    else:
        fallbacks.append(readme_token)

    sqlites = sorted(
        [p for p in cards_dir.glob("*.sqlite3") if p.is_file()], key=lambda p: p.name
    )
    mtime_name = None
    if sqlites:
        mtime_name = max(sqlites, key=lambda p: p.stat().st_mtime).name
        sources["mtime"] = mtime_name

    if catalog_name:
        chosen, chosen_src = catalog_name, "catalog_main_db"
    elif readme_name:
        chosen, chosen_src = readme_name, "readme_main_db"
        fallbacks.append("readme_main_db")
    elif mtime_name:
        chosen, chosen_src = mtime_name, "mtime_fallback"
        fallbacks.append("mtime_fallback")
    else:
        chosen, chosen_src = None, None

    by_authority = {}
    for label, name in sources.items():
        by_authority.setdefault(name, []).append(label)
    by_authority = {k: sorted(v) for k, v in by_authority.items()}

    conflicts = []
    if len(by_authority) > 1:
        conflicts.append({
            "reason": "authority_sources_disagree",
            "chosen": chosen,
            "chosen_source": chosen_src,
            "by_authority": by_authority,
            "sources": dict(sources),
            "note": "三段优先 CATALOG -> README -> mtime 决定 current_authority；其余来源仅记录，不改取值。",
        })
    if chosen and not (cards_dir / chosen).is_file():
        conflicts.append({
            "reason": "authority_not_in_data_cards",
            "authority": chosen,
            "source": chosen_src,
        })

    return {
        "authority": chosen,
        "source": chosen_src,
        "fallbacks": fallbacks,
        "conflicts": conflicts,
        "sources": dict(sources),
    }


def build_targets(data_dir, repo):
    cards_dir = Path(data_dir) / "cards"
    if not cards_dir.is_dir():
        die("找不到 data/cards：{}".format(cards_dir))
    sqlites = sorted([p for p in cards_dir.glob("*.sqlite3") if p.is_file()],
                     key=lambda p: p.name)
    auth = detect_authority(cards_dir, data_dir)
    main_name, main_src = auth["authority"], auth["source"]
    keep = (
        rel_for_archive(cards_dir / main_name, repo, Path(data_dir)) if main_name else None
    )
    targets = []
    for path in sqlites:
        if main_name and path.name == main_name:
            continue
        rel = rel_for_archive(path, repo, data_dir)
        if main_name:
            reason = "非当前权威：当前权威为 data/cards/{}（依据 {}）".format(main_name, main_src)
        else:
            reason = "未识别当前权威，按非权威候选归档"
        targets.append({
            "path": rel,
            "abs": str(path),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "reason": reason,
        })
    return {
        "data_root": str(data_dir),
        "current_authority": keep,
        "current_authority_source": main_src,
        "authority_fallbacks": auth["fallbacks"],
        "authority_conflicts": auth["conflicts"],
        "authority_sources": auth["sources"],
        "targets": targets,
    }


def find_scattered_copies(data_dir, repo, exclude_paths):
    """零散副本 = data/ 内与另一个文件字节完全相同的文件（保留最浅路径为权威副本）。"""
    data_dir = Path(data_dir)
    exclude = set(exclude_paths)
    files = []
    for path in data_dir.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        rel = rel_for_archive(path, repo, data_dir)
        if rel in exclude:
            continue
        files.append((rel, path))
    by_size = {}
    for rel, path in files:
        try:
            by_size.setdefault(path.stat().st_size, []).append((rel, path))
        except OSError:
            continue
    copies = []
    for size, group in by_size.items():
        if len(group) < 2:
            continue
        by_hash = {}
        for rel, path in group:
            try:
                by_hash.setdefault(sha256_file(path), []).append(rel)
            except OSError:
                continue
        for digest, rels in by_hash.items():
            if len(rels) < 2:
                continue
            rels = sorted(rels, key=lambda r: (r.count("/"), r))
            canonical = rels[0]
            for rel in rels[1:]:
                copies.append({
                    "path": rel,
                    "canonical": canonical,
                    "sha256": digest,
                    "bytes": size,
                    "reason": "与 {} 字节完全相同（sha256 一致），属冗余副本".format(canonical),
                })
    copies.sort(key=lambda c: c["path"])
    return copies


def card_id(args):
    """--card 缺省为空串：不从文件或登记册推断卡号。"""
    return (getattr(args, "card", None) or "").strip()


def build_plan(data_dir, repo, date, card=""):
    info = build_targets(data_dir, repo)
    copies = find_scattered_copies(
        data_dir, repo, exclude_paths={t["path"] for t in info["targets"]}
    )
    for item in info["targets"]:
        item["archive_path"] = str(archive_path_for(repo, date, item["path"]))
    return {
        "schema": SCHEMA,
        "card": card,
        "data_root": info["data_root"],
        "current_authority": info["current_authority"],
        "current_authority_source": info["current_authority_source"],
        "authority_fallbacks": info["authority_fallbacks"],
        "authority_conflicts": info["authority_conflicts"],
        "authority_sources": info["authority_sources"],
        "targets": info["targets"],
        "manifest": str(archive_dir_for(repo, date) / "manifest.jsonl"),
        "scattered_copies": copies,
    }


def archive_dir_for(repo, date):
    return Path(repo) / "artifacts" / "archive" / "{}-{}".format(date, ARCHIVE_TAG)


def archive_path_for(repo, date, rel):
    return archive_dir_for(repo, date) / Path(rel)


def target_state(plan):
    """期望目标数的状态感知来源：返回 (期望数, "archived" / "pending")。

    已归档：该归档目录 artifact 清单 manifest.jsonl 存在，且 data/cards 只剩 1 份
    sqlite3 -> 期望 0。
    未归档：期望 = data/cards 中非当前权威 sqlite3 的数量（每次现算，不用常量）。
    """
    data_root = plan.get("data_root")
    cards_dir = Path(data_root) / "cards" if data_root else None
    sqlites = (
        sorted([p for p in cards_dir.glob("*.sqlite3") if p.is_file()],
               key=lambda p: p.name)
        if cards_dir is not None and cards_dir.is_dir() else []
    )
    manifest = plan.get("manifest")
    if manifest and Path(manifest).is_file() and len(sqlites) == 1:
        return 0, "archived"
    authority = plan.get("current_authority")
    authority_name = Path(authority).name if authority else None
    pending = [
        p for p in sqlites if not authority_name or p.name != authority_name
    ]
    return len(pending), "pending"


def expected_targets(plan):
    """当前状态下应归档的目标数（archived -> 0；pending -> 非权威 sqlite3 数量）。"""
    return target_state(plan)[0]


def expected_targets_source(plan):
    """期望值来源标记：archived / pending。"""
    return target_state(plan)[1]


# --------------------------------------------------------------------------- #
# 模式实现
# --------------------------------------------------------------------------- #
def resolve_data_root(args, repo):
    scope_path = resolve_scope_path(args.scope)
    scope = None
    if scope_path:
        try:
            scope = _read_json(scope_path)
        except Exception as exc:
            die("--scope 文件无法解析：{} ({})".format(scope_path, exc))
    if args.data_root:
        data_dir, data_src = Path(args.data_root), "cli"
    else:
        data_dir = data_root_from_scope(scope) if scope else None
        data_src = "scope" if data_dir else None
        if data_dir is None:
            data_dir = Path(repo) / "data"
            data_src = "repo_default"
    return data_dir, data_src, scope, scope_path


def print_plan(plan):
    out("targets: {}".format(len(plan["targets"])))
    for item in plan["targets"]:
        out("TARGET {} -> {}".format(item["path"], item["archive_path"]))
    out("scattered_copies: {}".format(len(plan["scattered_copies"])))
    for item in plan["scattered_copies"]:
        out("COPY {} (== {})".format(item["path"], item["canonical"]))


def write_json_report(path, payload):
    target = Path(path)
    if target.parent and not target.parent.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return str(target)


def cmd_dry_run(args, repo, date):
    data_dir, data_src, scope, scope_path = resolve_data_root(args, repo)
    plan = build_plan(data_dir, repo, date, card_id(args))
    fp = fingerprint(scope, scope_path, repo)
    targets_count = len(plan["targets"])
    targets_expected = expected_targets(plan)
    targets_expected_source = expected_targets_source(plan)
    report = {
        "schema": SCHEMA,
        "card": card_id(args),
        "mode": "dry-run",
        "generated_at": now_iso(),
        "repo_root": str(repo),
        "data_root": plan["data_root"],
        "data_root_source": data_src,
        "archive_dir": str(archive_dir_for(repo, date)),
        "current_authority": plan["current_authority"],
        "current_authority_source": plan["current_authority_source"],
        "authority_fallbacks": plan["authority_fallbacks"],
        "authority_conflicts": plan["authority_conflicts"],
        "authority_sources": plan["authority_sources"],
        "targets": plan["targets"],
        "targets_count": targets_count,
        "targets_expected": targets_expected,
        "targets_expected_source": targets_expected_source,
        "targets_ok": targets_count == targets_expected,
        "scattered_copies": plan["scattered_copies"],
        "scattered_copies_count": len(plan["scattered_copies"]),
        "fingerprint": fp,
        "writes": [],
        "note": "dry-run 未改动 data/；仅在本报告路径落盘。",
    }
    if args.json:
        written = write_json_report(args.json, report)
        report["report_path"] = written
        out("report: {}".format(written))
    print_plan(plan)
    out("fingerprint: checked={} ok={} mismatches={} archived={} regenerated={} skipped={}".format(
        fp["checked"], fp["ok"], len(fp["mismatches"]),
        len(fp["archived"]), len(fp["regenerated"]), fp.get("skipped")))
    for item in fp["archived"]:
        out("ARCHIVED {}（在归档清单 manifest 里，不算漂移）".format(item["path"]))
    for item in fp["regenerated"]:
        out("REGENERATED {}（可再生白名单，不算漂移）".format(item["path"]))
    for item in fp["mismatches"]:
        out("DRIFT {} ({})".format(item["path"], item["reason"]))
    out("dry-run done; no file in data/ was modified.")
    if not fp["ok"] and not fp.get("skipped"):
        return 1
    if not report["targets_ok"]:
        out("WARN: 待归档目标数 {} != 期望 {}（差值 {}，期望来源 {}）".format(
            report["targets_count"], report["targets_expected"],
            report["targets_count"] - report["targets_expected"],
            report["targets_expected_source"]))
        return 1
    return 0


def do_apply(repo, date, plan):
    """只做归档移动。返回 (moves, errors)。"""
    moves, errors = [], []
    for item in plan["targets"]:
        src = Path(repo) / item["path"]
        dst = archive_path_for(repo, date, item["path"])
        if not src.is_file():
            errors.append({"path": item["path"], "reason": "source_missing"})
            continue
        if dst.exists():
            errors.append({"path": item["path"], "reason": "archive_exists: {}".format(dst)})
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        digest = sha256_file(src)
        shutil.move(str(src), str(dst))
        moved_digest = sha256_file(dst)
        moves.append({
            "path": item["path"],
            "archive_path": str(dst),
            "sha256": moved_digest,
            "sha256_before_move": digest,
            "bytes": dst.stat().st_size,
            "moved_at": now_iso(),
        })
        if moved_digest != digest:
            errors.append({"path": item["path"], "reason": "sha256_changed_on_move"})
    return moves, errors


def write_manifest(repo, date, moves):
    manifest = archive_dir_for(repo, date) / "manifest.jsonl"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with manifest.open("w", encoding="utf-8", newline="\n") as fh:
        for move in moves:
            fh.write(json.dumps(move, ensure_ascii=False, sort_keys=True) + "\n")
    return manifest


def cmd_apply(args, repo, date):
    data_dir, data_src, _scope, _sp = resolve_data_root(args, repo)
    plan = build_plan(data_dir, repo, date, card_id(args))
    print_plan(plan)
    out("data_root: {} ({})".format(plan["data_root"], data_src))
    if args.json:
        out("report: {}".format(write_json_report(args.json, {
            "schema": SCHEMA, "card": card_id(args), "mode": "apply", "generated_at": now_iso(),
            "archive_dir": str(archive_dir_for(repo, date)), "planned": plan,
        })))
    if args.dry_run_only_check:
        out("--apply 未执行（仅打印计划）。")
        return 0
    moves, errors = do_apply(repo, date, plan)
    for move in moves:
        out("MOVED {} -> {}".format(move["path"], move["archive_path"]))
    for err in errors:
        out("FAIL {} ({})".format(err["path"], err["reason"]))
    out("apply: moved={} errors={}（未写清单、未调用子工具）".format(len(moves), len(errors)))
    return 0 if not errors else 1


def resolve_tool(repo, step):
    for rel in step["candidates"]:
        path = Path(repo) / rel
        if path.is_file():
            return path
    return None


def run_tool(repo, path, extra_args, data_dir=None):
    args = list(extra_args)
    if data_dir:
        args += ["--data-root", str(data_dir)]
    cmd = [sys.executable, str(path)] + args
    out("RUN {}".format(" ".join([rel_to_repo(path, repo)] + args)))
    proc = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True)
    tail = []
    for stream in (proc.stdout, proc.stderr):
        if stream:
            tail.extend(stream.strip().splitlines()[-5:])
    return proc.returncode, tail


def cmd_apply_chain(args, repo, date):
    data_dir, data_src, _scope, _sp = resolve_data_root(args, repo)
    plan = build_plan(data_dir, repo, date, card_id(args))
    print_plan(plan)
    out("data_root: {} ({})".format(plan["data_root"], data_src))

    steps = []
    missing = [s["name"] for s in CHAIN_STEPS if resolve_tool(repo, s) is None]
    if missing:
        die("链路工具缺失：{}（先在仓库准备这些脚本，本卡不代造卡外文件）".format(", ".join(missing)))

    archive_dir = archive_dir_for(repo, date)
    manifest_path = archive_dir / "manifest.jsonl"
    _, rows = read_manifest(archive_dir)
    if not plan["targets"] and manifest_path.is_file():
        # 已归档：不再移动，只按现有清单记录并跑后续步骤（幂等重跑）。
        out("already archived: {} lines={}（跳过移动，只校验并跑后续步骤）".format(manifest_path, len(rows)))
        steps.append({"step": "archive", "skipped": "already-archived", "moved": len(rows), "errors": []})
        out("manifest: {} lines={} (kept)".format(manifest_path, len(rows)))
        steps.append({"step": "manifest", "path": str(manifest_path), "lines": len(rows), "kept": True})
        for step in CHAIN_STEPS:
            path = resolve_tool(repo, step)
            code, tail = run_tool(repo, path, step["args"],
                                  data_dir=plan["data_root"] if step.get("data_root") else None)
            steps.append({"step": step["name"], "exit": code, "tail": tail})
            if code != 0:
                out("FAIL {} exit={}".format(step["name"], code))
                for line in tail:
                    out("  " + line)
                return 1
        return cmd_verify(args, repo, date)

    moves, errors = do_apply(repo, date, plan)
    steps.append({"step": "archive", "moved": len(moves), "errors": errors})
    for move in moves:
        out("MOVED {} -> {}".format(move["path"], move["archive_path"]))
    if errors:
        for err in errors:
            out("FAIL {} ({})".format(err["path"], err["reason"]))
        out("apply-chain aborted: archive 阶段有错误")
        return 1

    manifest = write_manifest(repo, date, moves)
    out("manifest: {} lines={}".format(manifest, len(moves)))
    steps.append({"step": "manifest", "path": str(manifest), "lines": len(moves)})

    for step in CHAIN_STEPS:
        path = resolve_tool(repo, step)
        code, tail = run_tool(repo, path, step["args"],
                              data_dir=plan["data_root"] if step.get("data_root") else None)
        steps.append({"step": step["name"], "exit": code, "tail": tail})
        if code != 0:
            out("FAIL {} exit={}".format(step["name"], code))
            for line in tail:
                out("  " + line)
            return 1

    if args.json:
        out("report: {}".format(write_json_report(args.json, {
            "schema": SCHEMA, "card": card_id(args), "mode": "apply-chain",
            "generated_at": now_iso(), "archive_dir": str(archive_dir_for(repo, date)),
            "steps": steps,
        })))
    return cmd_verify(args, repo, date)


def read_manifest(archive_dir):
    manifest = Path(archive_dir) / "manifest.jsonl"
    if not manifest.is_file():
        return None, []
    rows = []
    with manifest.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return manifest, rows


def cmd_verify(args, repo, date):
    if not date:
        die("verify 需要 --date（不再自动继承旧 archive 快照）")
    archive_dir = archive_dir_for(repo, date)
    if not archive_dir.is_dir():
        die("归档目录不存在：{}".format(archive_dir))

    manifest, rows = read_manifest(archive_dir)
    archived = sorted(
        str(p.relative_to(archive_dir)).replace("\\", "/")
        for p in archive_dir.rglob("*")
        if p.is_file() and p.name != "manifest.jsonl"
    )

    failures = []
    if manifest is None:
        failures.append("清单缺失：{}".format(Path(archive_dir) / "manifest.jsonl"))

    row_archive_rels = set()
    for row in rows:
        rel = row.get("archive_path")
        digest = row.get("sha256")
        if not rel:
            failures.append("清单行缺少 archive_path")
            continue
        path = Path(rel)
        if not path.is_absolute():
            path = Path(repo) / rel
        try:
            row_archive_rels.add(path.resolve().relative_to(archive_dir.resolve()).as_posix())
        except Exception:
            pass
        if not path.is_file():
            failures.append("清单指向的归档文件缺失：{}".format(rel))
            continue
        actual = sha256_file(path)
        if digest and actual != digest:
            failures.append("sha256 不一致：{} 清单={} 实际={}".format(rel, digest, actual))

    if manifest is not None and len(rows) != len(archived):
        failures.append("清单行数 {} != archive 实际文件数 {}".format(len(rows), len(archived)))
    for rel in archived:
        if row_archive_rels and rel not in row_archive_rels:
            failures.append("archive 内文件未在清单中：{}".format(rel))

    data_dir, data_src, _scope, _sp = resolve_data_root(args, repo)
    cards_dir = Path(data_dir) / "cards"
    auth = detect_authority(cards_dir, data_dir)
    main_name, main_src = auth["authority"], auth["source"]
    remaining = sorted(p.name for p in cards_dir.glob("*.sqlite3")) if cards_dir.is_dir() else []
    if main_name is None:
        failures.append("无法从 data/cards/README.md 识别当前权威数据库")
    elif remaining != [main_name]:
        failures.append("data/cards 仍有非权威数据库：{}（应只剩 {}）".format(
            [n for n in remaining if n != main_name], main_name))

    report = {
        "schema": SCHEMA,
        "card": card_id(args),
        "mode": "verify",
        "generated_at": now_iso(),
        "archive_dir": str(archive_dir),
        "archive_date": date,
        "manifest": str(manifest) if manifest else None,
        "manifest_lines": len(rows),
        "archived_files": archived,
        "archived_count": len(archived),
        "data_root": str(data_dir),
        "data_root_source": data_src,
        "data_cards_sqlite3": remaining,
        "current_authority": main_name,
        "current_authority_source": main_src,
        "ok": not failures,
        "failures": failures,
    }
    if args.json:
        out("report: {}".format(write_json_report(args.json, report)))

    out("verify: archive={} manifest_lines={} archived={}".format(archive_dir, len(rows), len(archived)))
    out("data/cards sqlite3: {}".format(remaining))
    if failures:
        for failure in failures:
            out("FAIL " + failure)
        return 1
    out("verify OK: 归档 {} 个文件，清单与 sha256 一致，data/cards 只剩当前权威".format(len(archived)))
    return 0


# --------------------------------------------------------------------------- #
# 自检（--selftest）：只在系统临时目录建最小样本，跑完即删，不碰真仓库
# --------------------------------------------------------------------------- #
def selftest():
    import tempfile

    failures = []
    tmp = Path(tempfile.mkdtemp(prefix="data-retire-selftest-"))
    try:
        repo = tmp / "repo"
        archive = repo / "artifacts" / "archive" / ("2026-01-01-" + ARCHIVE_TAG)
        archive.mkdir(parents=True, exist_ok=True)
        archived_rel = "data/cards/old.sqlite3"
        row = {"path": archived_rel, "archive_path": str(archive / archived_rel),
               "sha256": "0" * 64}
        (archive / "manifest.jsonl").write_text(
            json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")

        data = tmp / "data"
        data.mkdir(parents=True, exist_ok=True)
        same = data / "same.json"
        same.write_text('{"k":1}', encoding="utf-8")
        rules = data / "current-rules-v218.json"
        rules.write_text('{"version": 218}', encoding="utf-8")
        drift = data / "drift.json"
        drift.write_text('{"k":2}', encoding="utf-8")

        scope = {"entries": [
            {"path": archived_rel, "abs": str(data / "cards" / "old.sqlite3"),
             "sha256": "f" * 64},
            {"path": "data/same.json", "abs": str(same), "sha256": sha256_file(same)},
            {"path": "data/current-rules-v218.json", "abs": str(rules), "sha256": "e" * 64},
        ]}
        fp = fingerprint(scope, tmp / "scope.json", repo)
        if fp["skipped"] is not None:
            failures.append("给了 scope 时 skipped 应为 None")
        if fp["mismatches"]:
            failures.append("归档 missing + 可再生 sha 变化都不该算漂移: {}".format(fp["mismatches"]))
        if not fp["ok"]:
            failures.append("无真漂移时 ok 应为 True")
        if [a["path"] for a in fp["archived"]] != [archived_rel]:
            failures.append("missing 且在归档清单里应记 archived")
        if [r["path"] for r in fp["regenerated"]] != ["data/current-rules-v218.json"]:
            failures.append("可再生白名单应记 regenerated")

        bad = {"entries": [{"path": "data/drift.json", "abs": str(drift), "sha256": "e" * 64}]}
        fp_bad = fingerprint(bad, tmp / "scope.json", repo)
        if fp_bad["ok"] or len(fp_bad["mismatches"]) != 1:
            failures.append("真实漂移必须记 mismatch 且 ok=False")
        elif fp_bad["mismatches"][0]["reason"] != "sha256_mismatch":
            failures.append("漂移原因应为 sha256_mismatch")

        none_fp = fingerprint(None, None, repo)
        if none_fp["skipped"] != "scope_not_specified":
            failures.append("未给 --scope 应 skipped=scope_not_specified")
        if not none_fp["ok"] or none_fp["mismatches"]:
            failures.append("未给 --scope 不应判漂移（exit 0 前提）")

        if not is_regenerable("data/current-rules-v218.json"):
            failures.append("current-rules-v218.json 应在可再生白名单")
        if is_regenerable("data/cards/main.sqlite3"):
            failures.append("普通数据文件不该在可再生白名单")
        if resolve_scope_path(None) is not None:
            failures.append("无 --scope 时应返回 None")
    except Exception as exc:
        failures.append("{}: {}".format(type(exc).__name__, exc))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        out("selftest FAIL ({} 项)".format(len(failures)))
        for item in failures:
            out("  - " + item)
        return 1
    out("selftest OK: 显式 scope / archived / regenerated / 真漂移 用例通过")
    return 0


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="data_retire.py",
        description="KDIY-02 data/ 归档工具（默认 dry-run，不改盘）",
    )
    parser.add_argument("--dry-run", action="store_true", help="只读盘：列出目标与副本（默认）")
    parser.add_argument("--apply", action="store_true", help="只做归档移动")
    parser.add_argument("--apply-chain", action="store_true", help="归档->清单->基线->统一->审计->对账")
    parser.add_argument("--verify", action="store_true", help="对账归档结果")
    parser.add_argument("--json", default=None, help="报告落盘路径")
    parser.add_argument("--data-root", default=None, help="覆盖 data/ 根目录")
    parser.add_argument("--scope", default=None,
                        help="显式指纹基线文件（绝对路径）；不给则 fingerprint.skipped=scope_not_specified")
    parser.add_argument("--card", default=None, help="报告 card 字段；缺省为空串")
    parser.add_argument("--date", default=None, help="归档目录日期 YYYY-MM-DD（默认今天，不继承旧快照）")
    parser.add_argument("--repo-root", default=None, help="仓库根（默认脚本上两级）")
    parser.add_argument("--selftest", action="store_true", help="跑内置自检（临时目录，不写仓库）")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()

    chosen = [n for n in ("dry_run", "apply", "apply_chain", "verify") if getattr(args, n)]
    if len(chosen) > 1:
        die("只能选择一种模式：{}".format(", ".join(chosen)))
    mode = chosen[0] if chosen else "dry_run"

    repo = Path(args.repo_root).resolve() if args.repo_root else default_repo_root()
    if not repo.is_dir():
        die("仓库根不存在：{}".format(repo))
    date = args.date or datetime.date.today().isoformat()
    args.dry_run_only_check = False

    if mode == "dry_run":
        return cmd_dry_run(args, repo, date)
    if mode == "apply":
        return cmd_apply(args, repo, date)
    if mode == "apply_chain":
        return cmd_apply_chain(args, repo, date)
    return cmd_verify(args, repo, date)


if __name__ == "__main__":
    sys.exit(main())
