#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PACK-01c 桌面冒烟自检。

校验对象固定为 <repo-root>/desktop/ 四项（绝对路径，不依赖 cwd）：
  1. app_py          desktop/app.py        语法编译通过（mode=compile，不执行模块）
  2. shell_html      desktop/shell.html    三栏 id + 四模式
  3. mode_cards_js   desktop/mode_cards.js 存在且非空
  4. mode_session_js desktop/mode_session.js 存在且非空

栏识别正则（PACK-01c）：left|center|centre|right + col|column|pane|side|rail|栏|列。
四项全过 exit 0，并写 artifacts/desktop/smoke.json；任一缺失/不过 exit 非 0。

用法：
  python desktop/smoke_check.py                 # 缺省 repo-root = 本文件向上两级
  python desktop/smoke_check.py --repo-root D:\\proj --out artifacts/desktop/smoke.json
  python desktop/smoke_check.py --selftest      # 用临时夹具自测，不碰真实仓库
"""
from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

CARD = "CARD-0085"
PACK = "PACK-01c"

# 栏识别 token：left|center|centre|right（本卡新增）+ 保留 col|column|pane|side|rail|栏|列
COLUMN_TOKEN = r"left|center|centre|right|col|column|pane|side|rail"
ID_ATTR_RE = re.compile(r"""id\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
# 词切分：camelCase + 非字母数字（含 - _ 空格）为边界，故 left-pane / leftPane / col1 都算栏 id，
# 而 collapse / panel / toolbar 不算（按整词比较，避免子串误命中）。
WORD_SPLIT_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+")
CAMEL_SPLIT_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
COL_TOKEN_RE = re.compile(r"^(?:" + COLUMN_TOKEN + r")s?\d*$", re.IGNORECASE)
REQUIRED_MODES = ("cards", "deck", "diy", "single")
MIN_COLUMNS = 3
MODE_ATTR_RE = re.compile(r"""data-mode\s*=\s*["']([A-Za-z0-9_-]+)["']""", re.IGNORECASE)
MODE_FALLBACK_RE = re.compile(r"""mode[-_]([A-Za-z0-9]+)""", re.IGNORECASE)


def _dedupe(seq):
    out = []
    for item in seq:
        key = item.lower()
        if key not in [x.lower() for x in out]:
            out.append(item)
    return out


def is_column_id(ident: str) -> bool:
    """id 是否为栏 id：按词命中 COL_TOKEN_RE（left|center|right|col|column|pane|side|rail），
    中文「栏/列」直接包含即算。"""
    if "栏" in ident or "列" in ident:
        return True
    words = WORD_SPLIT_RE.split(CAMEL_SPLIT_RE.sub("-", ident))
    return any(COL_TOKEN_RE.match(w) for w in words if w)


def extract_columns(html: str):
    """按 id 属性抽取栏 id（去重、保持文档顺序）。"""
    return _dedupe([i for i in ID_ATTR_RE.findall(html) if is_column_id(i)])


def extract_modes(html: str):
    modes = MODE_ATTR_RE.findall(html)
    if len(_dedupe(modes)) < len(REQUIRED_MODES):
        modes = modes + MODE_FALLBACK_RE.findall(html)
    return _dedupe(modes)


def check_app_py(desktop: Path) -> dict:
    path = desktop / "app.py"
    ev = {"path": str(path), "mode": "compile"}
    if not path.is_file():
        return {"name": "app_py", "ok": False, "detail": "desktop/app.py 缺失", "evidence": ev}
    try:
        src = path.read_text(encoding="utf-8", errors="replace")
        compile(src, str(path), "exec")
    except SyntaxError as exc:
        ev["error"] = f"{exc.__class__.__name__}: {exc}"
        return {"name": "app_py", "ok": False, "detail": "语法编译失败", "evidence": ev}
    except OSError as exc:
        ev["error"] = str(exc)
        return {"name": "app_py", "ok": False, "detail": "读取失败", "evidence": ev}
    ev["bytes"] = path.stat().st_size
    return {
        "name": "app_py",
        "ok": True,
        "detail": "语法编译通过（mode=compile，不执行模块）",
        "evidence": ev,
    }


def check_shell_html(desktop: Path) -> dict:
    path = desktop / "shell.html"
    ev = {"path": str(path), "columns": [], "modes": [], "required_modes": list(REQUIRED_MODES)}
    if not path.is_file():
        return {"name": "shell_html", "ok": False, "detail": "desktop/shell.html 缺失", "evidence": ev}
    html = path.read_text(encoding="utf-8", errors="replace")
    cols = extract_columns(html)
    modes = extract_modes(html)
    missing = [m for m in REQUIRED_MODES if m.lower() not in [x.lower() for x in modes]]
    found_req = [m for m in REQUIRED_MODES if m.lower() in [x.lower() for x in modes]]
    ev.update({"columns": cols, "modes": modes, "missing_modes": missing,
               "bytes": path.stat().st_size})
    ok = len(cols) >= MIN_COLUMNS and not missing
    detail = (f"desktop/shell.html 三栏 id={len(cols)}/{MIN_COLUMNS} {cols}；"
              f"四模式={len(found_req)}/{len(REQUIRED_MODES)} {modes}")
    return {"name": "shell_html", "ok": ok, "detail": detail, "evidence": ev}


def check_js(desktop: Path, filename: str, name: str) -> dict:
    path = desktop / filename
    ev = {"path": str(path)}
    if not path.is_file():
        return {"name": name, "ok": False, "detail": f"desktop/{filename} 缺失", "evidence": ev}
    size = path.stat().st_size
    ev["bytes"] = size
    if size <= 0:
        return {"name": name, "ok": False, "detail": f"desktop/{filename} 为空", "evidence": ev}
    return {"name": name, "ok": True,
            "detail": f"desktop/{filename} 存在，{size} 字节", "evidence": ev}


def run_checks(repo_root: Path) -> dict:
    repo_root = Path(repo_root).resolve()
    desktop = repo_root / "desktop"
    checks = [
        check_app_py(desktop),
        check_shell_html(desktop),
        check_js(desktop, "mode_cards.js", "mode_cards_js"),
        check_js(desktop, "mode_session.js", "mode_session_js"),
    ]
    failed = [c["name"] for c in checks if not c["ok"]]
    shell = next((c for c in checks if c["name"] == "shell_html"), {})
    return {
        "card": CARD,
        "pack": PACK,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "ok": not failed,
        "failed": failed,
        "total": len(checks),
        "passed": len(checks) - len(failed),
        "columns": shell.get("evidence", {}).get("columns", []),
        "modes": shell.get("evidence", {}).get("modes", []),
        "repo_root": str(repo_root),
        "desktop_dir": str(desktop),
        "cwd": str(Path.cwd()),
        "python": platform.python_version(),
        "checks": checks,
    }


def write_artifact(result: dict, out_path: Path) -> str:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return str(out_path.resolve())


# ------------------------------- selftest -------------------------------
_FIX_HTML = """<!doctype html><html><body>
<div class="layout">
  <section id="left" class="pane">A</section>
  <section id="center" class="pane">B</section>
  <section id="right" class="pane">C</section>
</div>
<nav>
  <button data-mode="cards">cards</button>
  <button data-mode="deck">deck</button>
  <button data-mode="diy">diy</button>
  <button data-mode="single">single</button>
</nav>
</body></html>
"""
_NOCOL_HTML = _FIX_HTML.replace('id="left"', 'id="alpha"').replace(
    'id="center"', 'id="beta"').replace('id="right"', 'id="gamma"')


def _make_fixture(root: Path, html: str = _FIX_HTML, drop: str = "") -> Path:
    desktop = root / "desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    (desktop / "app.py").write_text("def main():\n    return 0\n", encoding="utf-8")
    (desktop / "shell.html").write_text(html, encoding="utf-8")
    for fn in ("mode_cards.js", "mode_session.js"):
        if fn != drop:
            (desktop / fn).write_text("// fixture\n", encoding="utf-8")
    return root


def selftest(out=None) -> int:
    tmp = Path(tempfile.mkdtemp(prefix="smoke01c-"))
    problems = []
    try:
        good = run_checks(_make_fixture(tmp / "good"))
        if not good["ok"]:
            problems.append(f"good 夹具未全过: {good['failed']}")
        if good["columns"] != ["left", "center", "right"]:
            problems.append(f"栏识别不对: {good['columns']}")
        id_cases = {"left": True, "centerStage": True, "right-pane": True,
                    "columns": True, "col1": True, "sidebar-rail": True,
                    "collapse": False, "panel": False, "toolbar": False}
        for ident, want in id_cases.items():
            if is_column_id(ident) != want:
                problems.append(f"is_column_id({ident!r}) 应为 {want}")
        if len(good["modes"]) != 4:
            problems.append(f"四模式识别不对: {good['modes']}")
        nocol = run_checks(_make_fixture(tmp / "nocol", html=_NOCOL_HTML))
        if nocol["ok"] or "shell_html" not in nocol["failed"]:
            problems.append("缺栏夹具应只挂 shell_html")
        nojs = run_checks(_make_fixture(tmp / "nojs", drop="mode_cards.js"))
        if nojs["ok"] or "mode_cards_js" not in nojs["failed"]:
            problems.append("缺 mode_cards.js 应 fail")
        good["provenance"] = "selftest-fixture"
        good["note"] = ("本结果是 --selftest 临时夹具输出，不是真实仓库运行；"
                        "验收请在真实仓库复跑：python desktop/smoke_check.py")
        art = write_artifact(good, Path(out) if out else tmp / "artifacts" / "desktop" / "smoke.json")
        reloaded = json.loads(Path(art).read_text(encoding="utf-8"))
        if reloaded.get("ok") is not True:
            problems.append("落盘 artifact ok!=true")
        print(json.dumps({
            "selftest_ok": not problems,
            "problems": problems,
            "fixture_columns": good["columns"],
            "fixture_modes": good["modes"],
            "nocol_failed": nocol["failed"],
            "nojs_failed": nojs["failed"],
            "artifact_written": art,
        }, ensure_ascii=False))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not problems else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PACK-01c desktop smoke check")
    ap.add_argument("--repo-root", default=None,
                    help="仓库根；缺省为本文件向上两级（desktop/x.py -> repo）")
    ap.add_argument("--out", default=None,
                    help="结果 json 路径；缺省为 cwd/artifacts/desktop/smoke.json")
    ap.add_argument("--selftest", action="store_true", help="用临时夹具自测")
    ap.add_argument("--version", action="version", version=f"{CARD} {PACK} smoke_check 1.0")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest(args.out)

    repo_root = Path(args.repo_root) if args.repo_root else Path(__file__).resolve().parent.parent
    out = Path(args.out) if args.out else Path.cwd() / "artifacts" / "desktop" / "smoke.json"
    result = run_checks(repo_root)
    result["artifact"] = write_artifact(result, out)
    print(f"[smoke] {CARD} ok={result['ok']} {result['passed']}/{result['total']} "
          f"failed={result['failed']} -> {result['artifact']}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
