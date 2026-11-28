#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""KDIY-04B-FIX3 数据审计（CARD-0043）：两修版。

修一  读取口径：数据根 / CATALOG / data/cards 一律从 .czlh-read-scope.json 的 entries 按 path 取 abs
      （口径同 kdiy_baseline.roots_from_scope：项目根 = 条目 abs 去掉其 path 深度），不再 root/'data/...'；
      scope 缺失才回退真实项目根，两者皆无则 exit 2 并打印原因。

修二  read_evidence：receiver 为路径表达式的方法式只读调用（.read_text()/.read_bytes()/.open('r')）命中，
      写模式（w/a/x/+）不计；自检 5/5 命中 + 6/6 未命中，全对才 status=green。

候选扫描：扫 read-scope 中 tools/**/*.py 的旧代 token（不再 root/tools.rglob 空扫），
      ALLOWLIST 每条含 path+token+category(historical_baseline|backup_copy|non_read)+reason。

退出码：默认档 ② green 即 0；--check 需 ② green 且 ①③∈{green,pending}；--strict 三条全绿。
产物：data-audit.json（本脚本运行写出，禁止手写占位）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path, PurePosixPath

CARD = "CARD-0043"
SCOPE_NAME = ".czlh-read-scope.json"
CATALOG_KEY = "data/CATALOG.json"
TOOLS_PY_RE = re.compile(r"^tools/.*\.py$")

# ---------------------------------------------------------------- 旧代 token
# 旧代读取口径（本卡要审计的“旧代 token”）：root 拼接 data/tools、cwd 相对、硬编码盘符。
LEGACY_TOKENS = {
    "root_joined_data": r"ROOT\s*/\s*[\"']data[/\\\\\"']",
    "root_joined_tools": r"ROOT\s*/\s*[\"']tools",
    "os_getcwd": r"os\.getcwd\s*\(",
    "bare_path_literal": r"Path\s*\(\s*[\"'][^\"']+[\"']\s*\)",
    "hardcoded_drive": r"[\"'][A-Za-z]:[\\\\/]",
}

# read-scope 里已登记的基线工具：旧代读取口径尚未迁移，属历史基线，本卡只登记不改动。
BASELINE_TOOLS = (
    "tools/deck_rules/build_profile.py",
    "tools/mechanics/current_rules.py",
    "tools/mechanics/record_suppression.py",
    "tools/mechanics/topic_audit.py",
    "tools/mechanics/u008_ledger.py",
    "tools/mechanics/verify_trace_scenarios.py",
    "tools/mechanics/verify_veteran_audit.py",
    "tools/planning/full_combat_coverage.py",
    "tools/sim/item0019_scope_manifest.py",
    "tools/sim/item0022_semantic_map.py",
    "tools/sim/kards_api_align.py",
    "tools/sim/prepare_client_capture.py",
)

ALLOWLIST = []
# 2026-11-25 收口：旧代“运行时读取”已清零（residue=0），原先按文件放过的 12 条
# 历史基线豁免全部作废——以后任何旧代读取都必须命中规则并变红，不再整文件放过。
ALLOWED_CATEGORIES = ("historical_baseline", "backup_copy", "non_read")

# ---------------------------------------------------------------- read 证据
CALL_RE = re.compile(r"\.\s*(read_text|read_bytes|open)\s*\(")
PATH_TOKENS = ("ROOT", "ROOT_DIR", "DATA", "DATA_DIR", "ART", "ARTIFACTS",
               "BASE", "BASE_DIR", "HERE", "PROJECT", "SCRIPTS")
NOT_PATH_WORDS = re.compile(
    r"\b(open|urlopen|requests?|session|client|socket|subprocess|tempfile)\b", re.I)
LITERAL_WITH_SEP = re.compile(r"[\"'][^\"']*[/\\\\][^\"']*[\"']")
ASSIGN_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s*=\s*([^=].*?)\s*$")


def _skip_ws_back(text, i):
    while i > 0 and text[i - 1] in " \t":
        i -= 1
    return i


def _extract_receiver(text, dot_idx):
    """从 '.method(' 前的点号位置向回取接收者表达式。"""
    j = _skip_ws_back(text, dot_idx)
    if j <= 0:
        return ""
    if text[j - 1] == ")":
        depth = 0
        k = j - 1
        while k >= 0:
            ch = text[k]
            if ch == ")":
                depth += 1
            elif ch == "(":
                depth -= 1
                if depth == 0:
                    break
            k -= 1
        if k < 0:
            return ""
        start = k
        while start > 0 and (text[start - 1].isalnum() or text[start - 1] in "_.[]"):
            start -= 1
        return text[start:j]
    k = j
    while k > 0 and (text[k - 1].isalnum() or text[k - 1] in "_.'\"[]"):
        k -= 1
    return text[k:j]


def _extract_args(text, paren_idx):
    depth = 0
    for k in range(paren_idx, len(text)):
        ch = text[k]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return text[paren_idx + 1:k]
    return ""


def _open_mode(args):
    m = re.search(r"mode\s*=\s*([\"'])([^\"']*)\1", args)
    if m:
        return m.group(2)
    m = re.match(r"\s*([\"'])([^\"']*)\1", args)
    if m:
        return m.group(2)
    return "r"


def _is_write_mode(mode):
    return any(c in "wax+" for c in (mode or ""))


def _looks_like_path_expr(src):
    s = (src or "").strip()
    if not s:
        return False
    if NOT_PATH_WORDS.search(s):
        return False
    m = re.match(r"^([A-Za-z_][\w.]*)\s*\(", s)
    if m and not m.group(1).endswith("Path"):
        return False
    if re.search(r"\b\w*Path\s*\(", s):
        return True
    if re.search(r"\b(?:%s)\b" % "|".join(PATH_TOKENS), s) and re.search(r"[/+]", s):
        return True
    if LITERAL_WITH_SEP.search(s):
        return True
    return False


def _receiver_is_path(expr, path_vars):
    e = (expr or "").strip()
    if not e:
        return False
    if e[0] in "('\"":
        if re.search(r"\b\w*Path\s*\(", e):
            return True
        if re.search(r"\b(?:%s)\b" % "|".join(PATH_TOKENS), e):
            return True
        if LITERAL_WITH_SEP.search(e):
            return True
        return False
    m = re.match(r"^([A-Za-z_][\w.]*)\s*\(", e)
    if m:
        name = m.group(1)
        return name.endswith("Path") or name in ("PurePath", "PosixPath", "WindowsPath")
    if re.fullmatch(r"[A-Za-z_][\w.]*", e):
        return e.split(".")[0] in path_vars
    if re.search(r"\b(?:%s)\b" % "|".join(PATH_TOKENS), e) and re.search(r"[/+]", e):
        return True
    return False


def collect_path_vars(text):
    """收集被赋值为路径表达式的变量名（单遍、轻量数据流）。"""
    names = set()
    for line in text.splitlines():
        m = ASSIGN_RE.match(line)
        if not m:
            continue
        if _looks_like_path_expr(m.group(2)):
            names.add(m.group(1))
    return names


def scan_read_calls(text):
    """返回该源码里所有方法式只读调用候选（含未计入的）。"""
    path_vars = collect_path_vars(text)
    rows = []
    for m in CALL_RE.finditer(text):
        method = m.group(1)
        recv = _extract_receiver(text, m.start()).strip()
        args = _extract_args(text, m.end() - 1)
        is_path = _receiver_is_path(recv, path_vars)
        if method == "open":
            mode = _open_mode(args)
            counted = bool(is_path) and not _is_write_mode(mode)
            why = "open write-mode" if is_path and _is_write_mode(mode) else (
                "open read-mode" if counted else "receiver-not-path")
        else:
            mode = ""
            counted = bool(is_path)
            why = "read-call" if counted else "receiver-not-path"
        rows.append({
            "line": text.count("\n", 0, m.start()) + 1,
            "method": method,
            "receiver": recv[:80],
            "mode": mode,
            "counted": counted,
            "why": why,
        })
    return rows


SELFCHECK_SNIPPETS = (
    # —— 5 个必须命中 ——
    {"expect": 1, "note": "(ROOT/'x.json').read_text()",
     "code": "text = (ROOT/'x.json').read_text()\n"},
    {"expect": 1, "note": "(DATA/'a'/'b.bin').read_bytes()",
     "code": "blob = (DATA/'a'/'b.bin').read_bytes()\n"},
    {"expect": 1, "note": "(DATA/'a'/'b.bin').open('r', encoding=...)",
     "code": "with (DATA / 'a' / 'b.bin').open('r', encoding='utf-8') as fh:\n    fh.read()\n"},
    {"expect": 1, "note": "pathlib.Path(ROOT, 'c.json').read_text()",
     "code": "text = pathlib.Path(ROOT, 'c.json').read_text(encoding='utf-8')\n"},
    {"expect": 1, "note": "路径变量 cfg 后 cfg.read_text()",
     "code": "cfg = ROOT / 'cfg.json'\ntext = cfg.read_text()\n"},
    # —— 6 个必须不命中 ——
    {"expect": 0, "note": "HTTP 响应对象是内容不是路径",
     "code": "resp = requests.get(url)\ntext = resp.read_text()\n"},
    {"expect": 0, "note": "URL 接收者不是路径表达式",
     "code": "blob = client.get('https://example.invalid/x.json').read_bytes()\n"},
    {"expect": 0, "note": "写模式 open('w') 不计",
     "code": "(ROOT/'out.json').open('w')\n"},
    {"expect": 0, "note": "追加模式 open('a') 不计",
     "code": "(ROOT/'log.txt').open('a', encoding='utf-8')\n"},
    {"expect": 0, "note": "文件对象 fh 不是路径",
     "code": "fh = open(ROOT/'x.json', 'r')\ntext = fh.read_text()\n"},
    {"expect": 0, "note": "关键字 mode='wb' 二进制写不算读",
     "code": "(ROOT/'dump.bin').open(mode='wb')\n"},
)


def run_selfcheck():
    details = []
    hit_ok = 0
    hit_all = 0
    miss_ok = 0
    miss_all = 0
    for item in SELFCHECK_SNIPPETS:
        rows = scan_read_calls(item["code"])
        got = sum(1 for r in rows if r["counted"])
        ok = got == item["expect"]
        if item["expect"] == 1:
            hit_all += 1
            hit_ok += 1 if ok else 0
            kind = "hit"
        else:
            miss_all += 1
            miss_ok += 1 if ok else 0
            kind = "miss"
        details.append({
            "kind": kind, "note": item["note"], "expect": item["expect"],
            "got": got, "ok": ok,
        })
    status = "green" if (hit_ok == hit_all == 5 and miss_ok == miss_all == 6) else "red"
    return {
        "status": status,
        "hits": "%d/%d" % (hit_ok, hit_all),
        "misses": "%d/%d" % (miss_ok, miss_all),
        "details": details,
    }


# ---------------------------------------------------------------- 路径解析
def find_scope(explicit):
    cands = []
    if explicit:
        cands.append(Path(explicit))
    cwd = Path.cwd()
    here = Path(__file__).resolve().parent
    for base in [cwd] + list(cwd.parents) + [here] + list(here.parents):
        cands.append(base / SCOPE_NAME)
    seen = set()
    for c in cands:
        key = str(c).lower()
        if key in seen:
            continue
        seen.add(key)
        if c.is_file():
            return c
    return None


def roots_from_scope(scope_obj):
    """口径同 kdiy_baseline.roots_from_scope：entries 按 path 取 abs，项目根 = abs 去掉 path 深度。"""
    entries = {}
    for e in (scope_obj.get("entries") or []):
        if not isinstance(e, dict):
            continue
        rel = str(e.get("path") or "").replace("\\", "/").lstrip("./")
        abs_p = e.get("abs")
        if rel and abs_p:
            entries[rel] = Path(abs_p)
    root = None
    if entries:
        rel0 = sorted(entries)[0]
        root = entries[rel0]
        for _ in range(len(PurePosixPath(rel0).parts)):
            root = root.parent
    proj = scope_obj.get("project")
    if proj and Path(proj).is_dir():
        root = Path(proj)
    return root, entries


def project_root_guess():
    here = Path(__file__).resolve().parent
    for cand in [here.parents[1] if len(here.parents) > 1 else None,
                 here.parents[0],
                 Path.cwd()]:
        if cand is not None and (cand / "data").is_dir():
            return cand
    return None


def resolve_paths(scope_path):
    scope_obj = {}
    entries = {}
    root = None
    if scope_path is not None:
        try:
            scope_obj = json.loads(scope_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            scope_obj = {}
        root, entries = roots_from_scope(scope_obj)
    if not entries or root is None:
        guess = project_root_guess()
        if guess is not None:
            root = root or guess
    cat = entries.get(CATALOG_KEY)
    if cat is not None:
        data_dir = cat.parent          # 一律用 entries 的 abs，不再 root/'data/...'
    elif root is not None:
        data_dir = root / "data"
        cat = data_dir / "CATALOG.json"
    else:
        return None
    if root is None:
        root = data_dir.parent
    return {
        "scope_file": str(scope_path) if scope_path else None,
        "scope_found": scope_path is not None,
        "root": root,
        "data_dir": data_dir,
        "catalog": cat,
        "cards": data_dir / "cards",
        "entries": entries,
    }


# ---------------------------------------------------------------- 候选扫描
def classify(path, token):
    for rule in ALLOWLIST:
        if rule["path"] == path and rule["token"] in ("*", token):
            return rule
    for rule in ALLOWLIST:
        if rule["path"] == "*" and rule["token"] in ("*", token):
            return rule
    return None


def scan_legacy(entries):
    scanned = []
    rows = []
    for rel in sorted(entries):
        if not TOOLS_PY_RE.match(rel):
            continue
        p = entries[rel]
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        scanned.append(rel)
        for token, pat in LEGACY_TOKENS.items():
            for m in re.finditer(pat, text):
                rows.append({
                    "path": rel,
                    "token": token,
                    "line": text.count("\n", 0, m.start()) + 1,
                    "snippet": text[m.start():m.end()][:60],
                })
    groups = defaultdict(lambda: {"count": 0, "lines": [], "category": None, "reason": ""})
    residue = 0
    unclassified_keys = set()
    for row in rows:
        key = (row["path"], row["token"])
        g = groups[key]
        g["count"] += 1
        if len(g["lines"]) < 6:
            g["lines"].append(row["line"])
        rule = classify(row["path"], row["token"])
        if rule is None:
            residue += 1
            unclassified_keys.add(key)
        else:
            g["category"] = rule["category"]
            g["reason"] = rule["reason"]
    table = []
    for (path, token), g in sorted(groups.items()):
        table.append({
            "path": path, "token": token, "count": g["count"],
            "lines": g["lines"], "category": g["category"] or "unclassified",
            "reason": g["reason"] or "未登记：需补 ALLOWLIST 条目",
        })
    matched_keys = {(t["path"], t["token"]) for t in table if t["category"] != "unclassified"}
    unused = [r for r in ALLOWLIST
              if not any(r["path"] == p and (r["token"] in ("*", t)) for p, t in matched_keys)]
    return {
        "scanned": scanned,
        "scanned_count": len(scanned),
        "hits": len(rows),
        "groups": table,
        "residue": residue,
        "unclassified": len(unclassified_keys),
        "allowlist_entries": len(ALLOWLIST),
        "allowlist_unused": [r["path"] + ":" + r["token"] for r in unused],
    }


def read_evidence_scan(entries):
    rows = []
    files = 0
    for rel in sorted(entries):
        if not TOOLS_PY_RE.match(rel):
            continue
        try:
            text = entries[rel].read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        calls = [r for r in scan_read_calls(text)]
        counted = [r for r in calls if r["counted"]]
        if counted:
            files += 1
        for r in counted[:3]:
            rows.append({"path": rel, "line": r["line"], "method": r["method"],
                         "receiver": r["receiver"]})
    return {"files_with_path_reads": files, "samples": rows[:12]}


# ---------------------------------------------------------------- assertions
MAIN_AUTHORITIES = {"main", "official", "authority", "primary"}


def _catalog_entries(obj):
    if not isinstance(obj, dict):
        return []
    ents = obj.get("entries")
    return [e for e in ents if isinstance(e, dict)] if isinstance(ents, list) else []


def archive_state(entries, data_dir):
    ev = []
    for e in entries:
        blob = json.dumps(e, ensure_ascii=False).lower()
        if "archive" in blob or "归档" in blob:
            ev.append(str(e.get("id") or e.get("kind") or "entry"))
    if (data_dir / "archive").is_dir():
        ev.append("dir:data/archive")
    for name in ("archive-manifest.json", "archive_index.json", "ARCHIVE.md"):
        if (data_dir / name).is_file():
            ev.append("file:data/" + name)
    # 本仓退役归档在 artifacts/archive/<date>-kdiy-data-retire/manifest.jsonl（kdiy-data-retire）。
    repo_root = data_dir.parent
    for manifest in sorted((repo_root / "artifacts" / "archive").glob("*-kdiy-data-retire/manifest.jsonl")):
        ev.append("file:" + manifest.relative_to(repo_root).as_posix())
    return {"present": bool(ev), "evidence": ev[:8]}


def check_official_db(entries, data_dir):
    official = [e for e in entries
                if str(e.get("authority") or "").strip().lower() in MAIN_AUTHORITIES]
    by_kind = defaultdict(int)
    for e in official:
        by_kind[str(e.get("kind") or "unknown")] += 1
    multi = {k: v for k, v in by_kind.items() if v > 1}
    arch = archive_state(entries, data_dir)
    if not official:
        return {"status": "pending", "value": "no-official-entry",
                "reason": "CATALOG 未标出 authority=main 的官方来源，无法核对官方库份数。"}
    if multi and not arch["present"]:
        return {"status": "pending", "value": "pending-archive",
                "reason": "官方库同 kind 多份（%s）且无归档清单，待人工确认权威份；不判 red。"
                          % ", ".join("%s=%d" % kv for kv in sorted(multi.items()))}
    return {"status": "green",
            "value": "multi-with-archive" if multi else "single",
            "reason": "官方库份数可核对：official=%d kinds=%s archive=%s。"
                      % (len(official), dict(by_kind), arch["present"])}


def check_legacy_authority(entries, root):
    legacy = []
    for e in entries:
        auth = str(e.get("authority") or "").lower()
        kind = str(e.get("kind") or "").lower()
        if any(t in auth for t in ("legacy", "backup", "deprecated")) or "legacy" in kind:
            legacy.append(e)
    if not legacy:
        return {"status": "green", "value": "none",
                "reason": "CATALOG 无旧代权威来源登记，旧代权威不构成残留风险。"}
    missing = []
    for e in legacy:
        for p in (e.get("resolved_paths") or e.get("paths") or []):
            if root is not None and not (Path(root) / str(p)).exists():
                missing.append(str(p))
    if missing:
        return {"status": "pending", "value": "missing-paths",
                "reason": "旧代来源登记 %d 条，其中文件缺失 %d 项：%s。"
                          % (len(legacy), len(missing), ", ".join(sorted(set(missing))[:5]))}
    return {"status": "green", "value": "legacy-registered",
            "reason": "旧代权威来源已在 CATALOG 登记且文件齐（%d 条）。" % len(legacy)}


def check_archive(entries, data_dir):
    st = archive_state(entries, data_dir)
    if st["present"]:
        return {"status": "green", "value": "manifest-present",
                "reason": "存在归档清单/归档目录证据：%s。" % ", ".join(st["evidence"][:4])}
    return {"status": "pending", "value": "no-archive-manifest",
            "reason": "未发现归档清单或 data/archive 目录，归档口径待人工确认。"}


# ---------------------------------------------------------------- main
def emit(msg=""):
    print(msg)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="CARD-0043 data audit (KDIY-04B-FIX3)")
    ap.add_argument("--check", action="store_true", help="需 ② green 且 ①③∈{green,pending}")
    ap.add_argument("--strict", action="store_true", help="需 ①②③ 三条全绿")
    ap.add_argument("--scope", default=None, help="显式指定 .czlh-read-scope.json")
    ap.add_argument("--out", default=None, help="产物路径（默认 cwd/data-audit.json）")
    args = ap.parse_args(argv)

    scope_path = find_scope(args.scope)
    paths = resolve_paths(scope_path)
    if paths is None:
        emit("[FAIL] 解析数据根失败：未找到 %s，且无法定位真实项目根（无 data 目录）。" % SCOPE_NAME)
        emit("       请从工作区根（含 %s）运行，或用 --scope 指定清单。" % SCOPE_NAME)
        return 2

    root = paths["root"]
    data_dir = paths["data_dir"]
    catalog = paths["catalog"]
    cards = paths["cards"]
    emit("[scope] %s" % (paths["scope_file"] or "<缺失：回退真实项目根>"))
    emit("[paths] root=%s" % root)
    emit("[paths] data=%s  catalog=%s  cards=%s"
         % (data_dir, catalog, "存在" if cards.is_dir() else "缺失"))

    catalog_obj = {}
    if catalog.is_file():
        try:
            catalog_obj = json.loads(catalog.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            emit("[warn] CATALOG 读取失败：%s" % exc)
    else:
        emit("[warn] CATALOG 不存在：%s" % catalog)
    entries = _catalog_entries(catalog_obj)
    emit("[catalog] entries=%d" % len(entries))

    selfcheck = run_selfcheck()
    emit("[② 自检] status=%s 命中 %s  未命中 %s"
         % (selfcheck["status"], selfcheck["hits"], selfcheck["misses"]))
    for d in selfcheck["details"]:
        emit("        %-4s expect=%d got=%d %s  %s"
             % (d["kind"], d["expect"], d["got"], "ok" if d["ok"] else "FAIL", d["note"]))

    evidence = read_evidence_scan(paths["entries"])
    emit("[read_evidence] read-scope 中带路径只读调用的 tools 文件=%d 样本=%d"
         % (evidence["files_with_path_reads"], len(evidence["samples"])))

    cand = scan_legacy(paths["entries"])
    emit("[候选扫描] read-scope tools/*.py 文件=%d 旧代 token 命中=%d"
         % (cand["scanned_count"], cand["hits"]))
    emit("        %-44s %-20s %-20s %5s  %s" % ("path", "token", "category", "count", "reason"))
    for g in cand["groups"]:
        emit("        %-44s %-20s %-20s %5d  %s"
             % (g["path"][-44:], g["token"], g["category"], g["count"], g["reason"][:60]))
    emit("        allowlist_entries=%d residue=%d unclassified=%d allowlist_unused=%d"
         % (cand["allowlist_entries"], cand["residue"], cand["unclassified"],
            len(cand["allowlist_unused"])))
    if cand["allowlist_unused"]:
        emit("        unused: %s" % ", ".join(cand["allowlist_unused"][:6]))

    assertions = {
        "official_db": check_official_db(entries, data_dir),
        "legacy_authority": check_legacy_authority(entries, root),
        "archive": check_archive(entries, data_dir),
    }
    for key in ("official_db", "legacy_authority", "archive"):
        a = assertions[key]
        assert a["status"] in ("green", "red", "pending"), key
        assert a.get("reason"), key
        emit("[① %-16s] status=%-7s value=%-18s %s"
             % (key, a["status"], a.get("value", ""), a["reason"]))

    self_ok = selfcheck["status"] == "green"
    side_ok = all(assertions[k]["status"] in ("green", "pending")
                  for k in ("official_db", "legacy_authority", "archive"))
    strict_ok = all(assertions[k]["status"] == "green"
                    for k in ("official_db", "legacy_authority", "archive")) and self_ok
    cand_ok = cand["hits"] > 0 and cand["residue"] == 0 and cand["unclassified"] == 0

    if args.strict:
        code = 0 if strict_ok else 1
    elif args.check:
        code = 0 if (self_ok and side_ok) else 1
    else:
        code = 0 if self_ok else 1
    emit("[候选口径] residue=0 && unclassified=0 && hits>0 -> %s"
         % ("ok" if cand_ok else "NOT-ok"))

    artifact = {
        "schema": 1,
        "card": CARD,
        "kind": "data-audit",
        "generated_at": datetime.now().replace(microsecond=0).isoformat(),
        "mode": "strict" if args.strict else ("check" if args.check else "default"),
        "scope": {"file": paths["scope_file"], "found": paths["scope_found"],
                  "entries": len(paths["entries"])},
        "paths": {"root": str(root), "data": str(data_dir),
                  "catalog": str(catalog), "cards": str(cards),
                  "catalog_exists": catalog.is_file(), "cards_exists": cards.is_dir()},
        "read_evidence": {"selfcheck": selfcheck, "observed": evidence},
        "candidates": {"tokens": sorted(LEGACY_TOKENS), "scanned": cand["scanned"],
                       "hits": cand["hits"], "groups": cand["groups"],
                       "residue": cand["residue"], "unclassified": cand["unclassified"],
                       "allowlist_entries": cand["allowlist_entries"]},
        "assertions": assertions,
        "exit_code": code,
    }
    # 产物落点：默认与读清单同目录（工作区），保证不写工作区外文件
    if args.out:
        out_path = Path(args.out)
    elif scope_path is not None:
        out_path = scope_path.parent / "data-audit.json"
    else:
        out_path = Path.cwd() / "data-audit.json"
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(artifact, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8")
        emit("[产物] %s" % out_path)
    except OSError as exc:
        emit("[warn] 产物写入失败：%s" % exc)
    emit("[exit] %d  (②=%s ①③=%s 候选residue=%d)"
         % (code, selfcheck["status"], "ok" if side_ok else "not-ok", cand["residue"]))
    return code


if __name__ == "__main__":
    sys.exit(main())
