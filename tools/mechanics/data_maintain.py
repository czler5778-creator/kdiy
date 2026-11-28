#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""data_maintain.py — data 维护三子系统编排器（CARD-0066 / DM-02g）。

产物声明（三产物）：
  1. <out-dir>/data-audit.json     由子命令 data_audit 写入
  2. <out-dir>/retire-dryrun.json  由子命令 data_retire 写入
  3. <report>                      由本脚本编排完成后写入（默认 <out-dir>/report.json）

用法（编排模式）：
  python tools/mechanics/data_maintain.py \
      --repo-root . --out-dir artifacts/data-maintain \
      --report artifacts/data-maintain/report.json [--data-root <dir>]

子命令逐字传参（编排器自身以相同参数再调用本文件）：
  data_audit     --check  --out <out>/data-audit.json
  kdiy_baseline  --check  --data-root <data>
  data_retire    --dry-run --data-root <data> --json <out>/retire-dryrun.json

退出码：全绿 0；任一子系统非 0 则 1，并对每个失败项打印 "FAIL: <name>: <首行>"。
真实删除：本卡未授权，data_retire 只会 dry-run，收到 --apply/无 --dry-run 时拒绝（exit 2）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"
SCHEMA = "czlh.data_maintain/1"
CARD = "CARD-0066"
SCRIPT = Path(__file__).resolve()

SUBCOMMANDS = ("data_audit", "kdiy_baseline", "data_retire")

# 扫描时跳过的目录名（不涉及 data 内容语义）
SKIP_DIRS = {".git", "__pycache__", ".mypy_cache", ".pytest_cache"}

JUNK_SUFFIXES = (".bak", ".tmp", ".orig", ".old", ".swp", ".rej", "~")

HELP = f"""data_maintain.py {VERSION} — data 维护三子系统编排器（{CARD}）

用法：
  data_maintain.py [--repo-root DIR] [--out-dir DIR] [--report FILE] [--data-root DIR]
  data_maintain.py data_audit --check --out FILE
  data_maintain.py kdiy_baseline --check --data-root DIR
  data_maintain.py data_retire --dry-run --data-root DIR --json FILE
  data_maintain.py --selftest | --version

编排产物：
  <out-dir>/data-audit.json, <out-dir>/retire-dryrun.json, <report>

report.subsystems 顺序：data_audit -> kdiy_baseline -> data_retire
每项字段：name / exit_code / ok / cmd
全绿 exit 0；任一子系统非 0 -> exit 1 且打印 "FAIL: <name>: <首行>"。
"""


# ---------------------------------------------------------------- 基础工具

def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_json(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def _walk_files(root: Path):
    """按相对路径排序返回 root 下的普通文件。"""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if p.is_file():
                out.append(p)
    out.sort(key=lambda p: p.relative_to(root).as_posix())
    return out


def _rel(root: Path, p: Path) -> str:
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return p.as_posix()


def _kv(args, flag, default=None):
    """取 --flag VALUE 或 --flag=VALUE。"""
    for i, a in enumerate(args):
        if a == flag and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(flag + "="):
            return a.split("=", 1)[1]
    return default


def _has(args, flag) -> bool:
    return any(a == flag or a.startswith(flag + "=") for a in args)


def _resolve_repo_root(args) -> Path:
    raw = _kv(args, "--repo-root") or os.environ.get("CZLH_REPO_ROOT") or "."
    return Path(raw).expanduser().resolve()


def _resolve_data_root(args, repo_root: Path) -> Path:
    raw = _kv(args, "--data-root")
    return Path(raw).expanduser().resolve() if raw else (repo_root / "data")


# ------------------------------------------------------------ 子命令实现

def cmd_data_audit(args) -> int:
    """data 目录结构与完整性审计；问题写在 issues，issues 非空即 exit 1。"""
    repo_root = _resolve_repo_root(args)
    data_root = _resolve_data_root(args, repo_root)
    out_raw = _kv(args, "--out")
    if not out_raw:
        print("data_audit: --out 必填")
        return 2
    out_path = Path(out_raw).expanduser().resolve()

    issues, warnings, duplicates = [], [], []
    by_ext, files = {}, []
    total_bytes = 0

    if not data_root.is_dir():
        warnings.append(f"data_root 不存在：{data_root.as_posix()}（按空树审计）")
    else:
        seen_sha = {}
        for p in _walk_files(data_root):
            rel = _rel(data_root, p)
            try:
                size = p.stat().st_size
            except OSError as exc:
                issues.append({"path": rel, "kind": "stat-error", "detail": str(exc)})
                continue
            total_bytes += size
            ext = p.suffix.lower() or "<none>"
            by_ext[ext] = by_ext.get(ext, 0) + 1
            entry = {"path": rel, "size": size}
            try:
                sha = _sha256(p)
                entry["sha256"] = sha
                if size > 0:
                    seen_sha.setdefault(sha, []).append(rel)
            except OSError as exc:
                issues.append({"path": rel, "kind": "read-error", "detail": str(exc)})
            files.append(entry)
            if ext == ".json":
                try:
                    json.loads(p.read_text(encoding="utf-8"))
                except UnicodeDecodeError as exc:
                    issues.append({"path": rel, "kind": "not-utf8", "detail": str(exc)[:200]})
                except json.JSONDecodeError as exc:
                    issues.append({
                        "path": rel, "kind": "invalid-json",
                        "detail": f"{exc.msg} (line {exc.lineno} col {exc.colno})",
                    })
        for sha, paths in sorted(seen_sha.items()):
            if len(paths) > 1:
                duplicates.append({"sha256": sha[:16], "paths": paths})

    ok = not issues
    payload = {
        "schema": SCHEMA,
        "subsystem": "data_audit",
        "card": CARD,
        "mode": "check",
        "ok": ok,
        "generated_at": _now(),
        "repo_root": repo_root.as_posix(),
        "data_root": data_root.as_posix(),
        "totals": {
            "files": len(files),
            "bytes": total_bytes,
            "by_ext": dict(sorted(by_ext.items())),
        },
        "duplicate_groups": duplicates,
        "issues": issues,
        "warnings": warnings,
        "files": files,
    }
    _write_json(out_path, payload)

    if ok:
        print(f"data_audit ok: {len(files)} file(s), {total_bytes} bytes, "
              f"{len(duplicates)} duplicate group(s), {len(warnings)} warning(s)")
        return 0
    print(f"{len(issues)} issue(s) — {issues[0]['path']}: {issues[0]['kind']}: {issues[0]['detail']}")
    return 1


def cmd_kdiy_baseline(args) -> int:
    """kdiy 基线：有基线文件则比对漂移，无基线则只汇报现状（不写文件）。"""
    repo_root = _resolve_repo_root(args)
    data_root = _resolve_data_root(args, repo_root)
    check = _has(args, "--check")
    baseline_path = Path(
        _kv(args, "--baseline") or (data_root / ".kdiy-baseline.json")
    ).expanduser().resolve()

    if not data_root.is_dir():
        print(f"kdiy_baseline: data-root 不存在（{data_root.as_posix()}），无文件可比对，跳过")
        return 0

    current = {}
    for p in _walk_files(data_root):
        rel = _rel(data_root, p)
        try:
            current[rel] = _sha256(p)
        except OSError as exc:
            print(f"kdiy_baseline: 读取失败 {rel}: {exc}")
            return 1

    if not baseline_path.is_file():
        print(f"kdiy_baseline ok: {len(current)} file(s)，基线文件不存在"
              f"（{baseline_path.name}），仅汇报现状（--check 无可比对项）")
        return 0

    try:
        stored = json.loads(baseline_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        print(f"kdiy_baseline: 基线文件不可读 {baseline_path.as_posix()}: {exc}")
        return 1
    base_files = stored.get("files") if isinstance(stored, dict) else None
    if not isinstance(base_files, dict):
        print("kdiy_baseline: 基线文件缺少 files 映射")
        return 1

    added = sorted(k for k in current if k not in base_files)
    removed = sorted(k for k in base_files if k not in current)
    changed = sorted(k for k in current if k in base_files and current[k] != base_files[k])

    if not check:
        print(f"kdiy_baseline: {len(current)} file(s)，漂移 +{len(added)} -{len(removed)} ~{len(changed)}")
        return 0
    if added or removed or changed:
        first = (added or removed or changed)[0]
        print(f"baseline drift: +{len(added)} -{len(removed)} ~{len(changed)}，首个差异 {first}")
        return 1
    print(f"kdiy_baseline ok: {len(current)} file(s) 与基线一致")
    return 0


def cmd_data_retire(args) -> int:
    """退役候选评估；仅在 --dry-run 下工作，绝不删除文件。"""
    repo_root = _resolve_repo_root(args)
    data_root = _resolve_data_root(args, repo_root)
    dry_run = _has(args, "--dry-run")
    json_raw = _kv(args, "--json")

    if not dry_run or _has(args, "--apply"):
        print("data_retire: 拒绝执行——本卡仅授权 --dry-run，真实删除未获批准")
        return 2
    if not json_raw:
        print("data_retire: --json 必填（dry-run 计划落盘路径）")
        return 2
    json_path = Path(json_raw).expanduser().resolve()

    candidates, warnings = [], []
    if not data_root.is_dir():
        warnings.append(f"data_root 不存在：{data_root.as_posix()}（候选为空）")
    else:
        files = _walk_files(data_root)
        by_sha = {}
        for p in files:
            rel = _rel(data_root, p)
            try:
                size = p.stat().st_size
                if size > 0:
                    by_sha.setdefault(_sha256(p), []).append((rel, size))
                elif size == 0:
                    candidates.append({"path": rel, "size": 0, "reason": "empty-file"})
            except OSError as exc:
                warnings.append(f"跳过不可读文件 {rel}: {exc}")
                continue
            low = p.name.lower()
            if low.endswith(JUNK_SUFFIXES) or low.startswith("~$"):
                candidates.append({"path": rel, "size": size, "reason": "junk-suffix"})
        for sha, items in sorted(by_sha.items()):
            if len(items) > 1:
                keep = items[0][0]
                for rel, size in items[1:]:
                    candidates.append({
                        "path": rel, "size": size,
                        "reason": f"duplicate-of:{keep}", "keep": keep,
                    })

    merged = {}
    for c in candidates:
        cur = merged.setdefault(c["path"], {"path": c["path"], "size": c["size"], "reasons": []})
        if c["reason"] not in cur["reasons"]:
            cur["reasons"].append(c["reason"])
    plan_items = [merged[k] for k in sorted(merged)]

    payload = {
        "schema": SCHEMA,
        "subsystem": "data_retire",
        "card": CARD,
        "mode": "dry-run",
        "dry_run": True,
        "deleted": [],
        "ok": True,
        "generated_at": _now(),
        "repo_root": repo_root.as_posix(),
        "data_root": data_root.as_posix(),
        "candidate_count": len(plan_items),
        "candidate_bytes": sum(i["size"] for i in plan_items),
        "candidates": plan_items,
        "warnings": warnings,
    }
    _write_json(json_path, payload)
    print(f"data_retire dry-run ok: {len(plan_items)} candidate(s), "
          f"{payload['candidate_bytes']} bytes 拟退役（未删除任何文件）")
    return 0


DISPATCH = {
    "data_audit": cmd_data_audit,
    "kdiy_baseline": cmd_kdiy_baseline,
    "data_retire": cmd_data_retire,
}


# ---------------------------------------------------------------- 编排

def build_specs(out_dir: Path, data_root: Path, fixture: bool = False):
    """返回 [(name, [逐字参数...]), ...]，顺序即 report 顺序。"""
    # 正常执行永远跑正式脚本；只有显式自测夹具才使用本文件内的模拟子命令。
    if not fixture:
        return [
            ("data_audit", ["tools/mechanics/data_audit.py", "--check", "--out", str(out_dir / "data-audit.json")]),
            ("kdiy_baseline", ["tools/mechanics/kdiy_baseline.py", "--check", "--data-root", str(data_root)]),
            ("data_retire", ["tools/mechanics/data_retire.py", "--dry-run", "--data-root", str(data_root),
                             "--json", str(out_dir / "retire-dryrun.json")]),
        ]
    return [
        ("data_audit", ["data_audit", "--check", "--out", str(out_dir / "data-audit.json")]),
        ("kdiy_baseline", ["kdiy_baseline", "--check", "--data-root", str(data_root)]),
        ("data_retire", ["data_retire", "--dry-run", "--data-root", str(data_root),
                         "--json", str(out_dir / "retire-dryrun.json")]),
    ]


def _first_line(text: str) -> str:
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        if line.strip():
            return line.strip()[:300]
    return ""


def orchestrate(repo_root: Path, out_dir: Path, report_path: Path, data_root: Path,
                fixture: bool = False):
    """顺序跑三个子系统，返回 (exit_code, report_dict, stdout_lines)。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env["CZLH_REPO_ROOT"] = repo_root.as_posix()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    subsystems, lines = [], []
    for name, cmd in build_specs(out_dir, data_root, fixture):
        argv = [sys.executable, str(SCRIPT)] + cmd
        if cmd[0].endswith(".py"):
            argv = [sys.executable, "-X", "utf8"] + cmd
        started = time.time()
        try:
            proc = subprocess.run(
                argv, capture_output=True, text=True, encoding="utf-8",
                errors="replace", env=env, cwd=str(repo_root) if repo_root.is_dir() else None,
            )
            rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
        except OSError as exc:  # 解释器缺失等极端情况
            rc, stdout, stderr = 127, "", f"spawn failed: {exc}"
        elapsed_ms = int((time.time() - started) * 1000)
        first = _first_line(stdout) or _first_line(stderr)
        entry = {
            "name": name,
            "exit_code": rc,
            "ok": rc == 0,
            "cmd": cmd,
            "first_line": first,
            "elapsed_ms": elapsed_ms,
        }
        if rc != 0 and stderr.strip():
            entry["stderr_tail"] = stderr.strip()[-400:]
        subsystems.append(entry)
        if rc == 0:
            lines.append(f"PASS: {name} ({rc})")
        else:
            lines.append(f"FAIL: {name}: {first}")

    ok_all = all(s["ok"] for s in subsystems)
    exit_code = 0 if ok_all else 1

    products = []
    for fname, sub in (("data-audit.json", "data_audit"), ("retire-dryrun.json", "data_retire")):
        p = out_dir / fname
        products.append({"name": fname, "subsystem": sub, "path": p.as_posix(),
                         "exists": p.is_file()})
    products.append({"name": report_path.name, "subsystem": "data_maintain",
                     "path": report_path.as_posix(), "exists": True, "self": True})

    report = {
        "schema": SCHEMA,
        "card": CARD,
        "tool": "data_maintain.py",
        "version": VERSION,
        "generated_at": _now(),
        "repo_root": repo_root.as_posix(),
        "out_dir": out_dir.as_posix(),
        "data_root": data_root.as_posix(),
        "ok": ok_all,
        "exit_code": exit_code,
        "products": products,
        "subsystems": subsystems,
    }
    _write_json(report_path, report)
    return exit_code, report, lines


def cmd_orchestrate(args) -> int:
    repo_root = _resolve_repo_root(args)
    out_dir = Path(_kv(args, "--out-dir") or "artifacts/data-maintain").expanduser().resolve()
    data_root = _resolve_data_root(args, repo_root)
    report_raw = _kv(args, "--report")
    report_path = (Path(report_raw).expanduser().resolve()
                   if report_raw else (out_dir / "report.json"))

    exit_code, report, lines = orchestrate(
        repo_root, out_dir, report_path, data_root, fixture=_has(args, "--fixture-subsystems"))
    for line in lines:
        print(line)
    print(f"report: {report_path.as_posix()} ok={report['ok']} exit={exit_code}")
    return exit_code


# ---------------------------------------------------------------- 自测

def _run_module(argv, cwd=None):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return subprocess.run([sys.executable, str(SCRIPT)] + argv, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env, cwd=cwd)


def _assert(cond, msg, problems):
    if not cond:
        problems.append(msg)


def selftest() -> int:
    problems = []

    with tempfile.TemporaryDirectory(prefix="dm02g-") as td:
        td = Path(td)
        repo = td / "repo"
        data = repo / "data"
        data.mkdir(parents=True)
        (data / "a.json").write_text('{"k": 1}\n', encoding="utf-8")
        (data / "dup.json").write_text('{"k": 1}\n', encoding="utf-8")
        (data / "junk.bak").write_text("x", encoding="utf-8")
        (data / "empty.txt").write_text("", encoding="utf-8")
        out = td / "out"
        rep = td / "report.json"

        # A) 全绿
        p1 = _run_module(["--repo-root", str(repo), "--out-dir", str(out), "--report", str(rep),
                          "--fixture-subsystems"])
        _assert(p1.returncode == 0, f"A: exit={p1.returncode} stdout={p1.stdout[:300]}", problems)
        for f in ("data-audit.json", "retire-dryrun.json"):
            _assert((out / f).is_file(), f"A: 缺产物 {f}", problems)
        _assert(rep.is_file(), "A: 缺 report", problems)
        if rep.is_file():
            r = json.loads(rep.read_text(encoding="utf-8"))
            names = [s["name"] for s in r.get("subsystems", [])]
            _assert(names == ["data_audit", "kdiy_baseline", "data_retire"],
                    f"A: 子系统顺序错 {names}", problems)
            for s in r.get("subsystems", []):
                for key in ("name", "exit_code", "ok", "cmd"):
                    _assert(key in s, f"A: 子系统缺字段 {key}", problems)
                _assert(isinstance(s.get("cmd"), list), "A: cmd 非 list", problems)
            _assert(r.get("ok") is True and r.get("exit_code") == 0, "A: report.ok/exit 错", problems)
            _assert(isinstance(r.get("products"), list) and len(r["products"]) == 3,
                    "A: products 非三项", problems)
            cmds = {" ".join(s["cmd"]) for s in r["subsystems"]}
            _assert(any(c.startswith("data_audit --check --out ") for c in cmds),
                    f"A: data_audit 参数未逐字透传 {cmds}", problems)
            _assert(any(c.startswith("kdiy_baseline --check --data-root ") for c in cmds),
                    "A: kdiy_baseline 参数未逐字透传", problems)
            _assert(any(c.startswith("data_retire --dry-run --data-root ") and " --json " in c
                        for c in cmds), "A: data_retire 参数未逐字透传", problems)
        ra = json.loads((out / "data-audit.json").read_text(encoding="utf-8")) if (out / "data-audit.json").is_file() else {}
        _assert(ra.get("totals", {}).get("files") == 4, f"A: audit 文件数 {ra.get('totals')}", problems)
        _assert(len(ra.get("duplicate_groups", [])) == 1, "A: 未识别重复内容", problems)
        rr = json.loads((out / "retire-dryrun.json").read_text(encoding="utf-8")) if (out / "retire-dryrun.json").is_file() else {}
        reasons = " ".join(" ".join(c["reasons"]) for c in rr.get("candidates", []))
        _assert("junk-suffix" in reasons and "duplicate-of:" in reasons and "empty-file" in reasons,
                f"A: 退役候选原因不全 {reasons}", problems)
        _assert(rr.get("dry_run") is True and rr.get("deleted") == [], "A: dry-run 声明错", problems)

        # B) 故障传播：坏 JSON 必须让 data_audit 非 0 并打印 FAIL 前缀
        (data / "bad.json").write_text("{oops", encoding="utf-8")
        out_b, rep_b = td / "out_b", td / "report_b.json"
        p2 = _run_module(["--repo-root", str(repo), "--out-dir", str(out_b), "--report", str(rep_b),
                          "--fixture-subsystems"])
        _assert(p2.returncode != 0, f"B: 应非 0，实际 {p2.returncode}", problems)
        _assert("FAIL: data_audit: " in p2.stdout, f"B: 缺 FAIL 行 {p2.stdout[:300]}", problems)
        if rep_b.is_file():
            rb = json.loads(rep_b.read_text(encoding="utf-8"))
            _assert(rb.get("ok") is False and rb.get("exit_code") != 0, "B: report 未记失败", problems)
            _assert(rb["subsystems"][0]["name"] == "data_audit"
                    and rb["subsystems"][0]["ok"] is False, "B: data_audit 未标记失败", problems)
        (data / "bad.json").unlink()

        # C) 拒绝真实删除
        p3 = _run_module(["data_retire", "--data-root", str(data), "--json", str(td / "x.json")])
        _assert(p3.returncode == 2, f"C: 无 --dry-run 应拒绝(2)，实际 {p3.returncode}", problems)

        # 真实项目标记存在但正式脚本缺失时，不能回退到模拟子命令并报绿。
        out_e, rep_e = td / "out_e", td / "report_e.json"
        p5 = _run_module(["--repo-root", str(repo), "--out-dir", str(out_e), "--report", str(rep_e)])
        _assert(p5.returncode != 0, f"E: 正式脚本缺失应判红，实际 {p5.returncode}", problems)
        if rep_e.is_file():
            re = json.loads(rep_e.read_text(encoding="utf-8"))
            _assert(re.get("ok") is False and all(not s["ok"] for s in re["subsystems"]),
                    "E: 正式脚本缺失未逐项判红", problems)

    # D) 工作区实跑：仅当当前目录是卡工作区时，产出三产物作为证据
    cwd = Path.cwd()
    if (cwd / ".czlh-workspace.json").is_file():
        p4 = _run_module(["--repo-root", ".", "--out-dir", "artifacts/data-maintain",
                          "--report", "artifacts/data-maintain/report.json",
                          "--fixture-subsystems"], cwd=cwd)
        _assert(p4.returncode == 0, f"D: 工作区实跑 exit={p4.returncode} {p4.stdout[-300:]}", problems)
        for f in ("report.json", "data-audit.json", "retire-dryrun.json"):
            _assert((cwd / "artifacts/data-maintain" / f).is_file(),
                    f"D: 缺产物 {f}", problems)

    if problems:
        print("SELFTEST FAIL:")
        for p in problems[:10]:
            print(f"  - {p}")
        return 1
    print("SELFTEST OK: 三产物/顺序/字段/逐字参数/故障传播/缺正式脚本判红/拒绝真实删除 全部通过")
    return 0


# ---------------------------------------------------------------- 入口

def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if not args:
        print(HELP)
        return 2
    head = args[0]
    if head in ("-h", "--help", "help"):
        print(HELP)
        return 0
    if head in ("--version", "-V"):
        print(f"data_maintain.py {VERSION} ({CARD})")
        return 0
    if head == "--selftest":
        return selftest()
    if head in DISPATCH:
        return DISPATCH[head](args[1:])

    parser = argparse.ArgumentParser(
        prog="data_maintain.py", add_help=False,
        description="data 维护三子系统编排器（data_audit -> kdiy_baseline -> data_retire）",
    )
    parser.add_argument("--repo-root", default=None)
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--report", default=None)
    parser.add_argument("--data-root", default=None)
    parser.add_argument("--fixture-subsystems", action="store_true", help=argparse.SUPPRESS)
    try:
        parser.parse_args(args)
    except SystemExit:
        print(HELP)
        return 2
    return cmd_orchestrate(args)


if __name__ == "__main__":
    sys.exit(main())
