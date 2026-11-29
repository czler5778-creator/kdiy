#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIY 便携包构建器：挑最小可运行子集 + 生成启动/自检脚本 + 清单 + zip。

用法（在 KDIY 根目录）：
    python tools/portable/build_package.py
    python tools/portable/build_package.py --out dist/portable --no-zip
    python tools/portable/build_package.py --skip-check

产出：
    dist/portable/kdiy-portable-<date>/      可直接拷贝的目录
    dist/portable/kdiy-portable-<date>.zip   同内容压缩包
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SAMPLE = "%%38|5ChHjQp2s0zjzq;5Z6wpetFzw;5Bp1p6pczpzs;zi"
IGNORE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules"}
IGNORE_FILES = {".DS_Store", "Thumbs.db", "ai.config.local.json", ".ai-usage.json"}

DIRS = [
    "desktop",
    "data/cards",
    "data/rules",
    "data/provenance",
    "tools/card_analysis",
    "tools/ai_review",
    "tools/mvp",
    "tools/sim",
    "tools/deck_rules",
    "tools/provenance",
]
FILES = [
    "platform/local/card-dossiers.json",
    "platform/local/card-occupancy-v0.json",
    "platform/local/derived-cards-v1.json",
    "platform/local/review-readiness-v1.json",
    "platform/local/weather-evaluation-v1.json",
    "tools/card_analysis/meta-review-v2.json",
    "artifacts/item-0003/official-verification.json",
]

REQUIREMENTS = """# KDIY 便携包 Python 依赖（已在 Windows + Python 3.13 验证）
pywebview==6.2.1
deepseek-harness-sdk==0.2.1rc2
"""

LAUNCH_BAT = """@echo off
setlocal
cd /d "%~dp0"
rem 清除网络下载标记；首次双击 bat 仍可能先弹一次 Windows 警告
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%~dp0' -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue" >nul 2>nul
set "PY="
if defined DSH_PYTHON if exist "%DSH_PYTHON%" set "PY=%DSH_PYTHON%"
rem 优先选择已装依赖的 PATH Python（有 pywebview + DSH SDK 时可开窗/用 AI）
if not defined PY for /f "delims=" %%P in ('where python 2^>nul') do (
  if not defined PY (
    "%%P" -c "import webview, deepseek_harness" >nul 2>nul
    if not errorlevel 1 set "PY=%%P"
  )
)
rem DSH 自带 Python（至少可跑 --no-gui 浏览器模式）
if not defined PY if defined DSH_ROOT if exist "%DSH_ROOT%\\resources\\runtime\\primary-runtime\\dependencies\\python\\python.exe" set "PY=%DSH_ROOT%\\resources\\runtime\\primary-runtime\\dependencies\\python\\python.exe"
if not defined PY for %%R in ("%LOCALAPPDATA%\\Programs\\DSH" "%ProgramFiles%\\DSH" "D:\\DSHLL") do if not defined PY if exist "%%~R\\resources\\runtime\\primary-runtime\\dependencies\\python\\python.exe" set "PY=%%~R\\resources\\runtime\\primary-runtime\\dependencies\\python\\python.exe"
rem 最后回退到任意 Python
if not defined PY for /f "delims=" %%P in ('where python 2^>nul') do if not defined PY set "PY=%%P"
if not defined PY (
  echo 未找到 Python。请安装 Python 3.10+，或设置 DSH_PYTHON 指向 DSH 自带 python.exe。
  pause
  exit /b 1
)
set PYTHONUTF8=1
"%PY%" tools\\portable\\first_run.py %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" pause
exit /b %CODE%
"""

LAUNCH_SH = """#!/usr/bin/env sh
cd "$(dirname "$0")"
exec python3 tools/portable/first_run.py "$@"
"""

README = """# KDIY 便携包（一键迁移）

这个目录是 KDIY 桌面端的**最小可运行子集**：卡牌库、卡组评审与优化、智能组建、DIY、单卡探针、AI 会话。

> 第一次使用请先读 **[README-DEMO.md](README-DEMO.md)**：安装、5 分钟演示路线、功能与逻辑框架。

## 包含什么

| 路径 | 内容 |
|---|---|
| `desktop/` | 桌面壳（pywebview + HTTP）、前端、`desktop/data/` 卡表索引/详情/卡图地址/老兵/i18n |
| `data/cards/` | 官方卡库 sqlite（v{game_version}）+ 上下文 |
| `data/rules/`、`data/provenance/` | 规则 profile 与版本快照 |
| `platform/local/card-dossiers.json` | 单卡理解档案（模板/实测/覆盖/历史 revision） |
| `platform/local/review-readiness-v1.json` | 来源绑定的单卡评审状态；所有占模数值仍仅供筛查 |
| `tools/card_analysis/` | 分析层（L1 模板 / L2 模拟探针 / 档案 / 卡组评审 / 优化器 / 组建器） |
| `tools/mvp/`、`tools/sim/`、`tools/deck_rules/`、`tools/provenance/` | 引擎、模拟器、构筑校验、版本路径 |
| `data/mechanics/library-v{game_version}.json` | 旧版 DIY 制作/评审的机制库（约 15 MB） |
| `artifacts/item-0003/official-verification.json` | 数据版本校验（必需） |

**不含**：`data/mechanics`（1.46 GB）、`artifacts` 其余（3.8 GB）、旧 8767 工作台、API 密钥。

## 依赖

1. **Python 3.10+**（本包在 3.13 上验证）
2. Python 包：`pip install -r requirements.txt`
   - `pywebview` 用于桌面窗口；不想装可 `--no-gui` 用浏览器
   - `deepseek-harness-sdk` 用于 AI 会话（DSH Python SDK）
3. **DSH**（DeepSeek Harness）：提供 `dsh` CLI 与 `sdk-minimal` profile
   - 本机已装 DSH 的，`first_run.py` 会自动找 `dsh`
   - 也可用环境变量 `DSH_CLI=/path/to/dsh` 指定
4. **DeepSeek API key**（二选一）
   - 文件 `ai_key.local.json`：`{{"api_key": "sk-..."}}`
   - 环境变量 `KDIY_AI_KEY`
5. **外网**：卡图来自 `www.kards.com`；AI 需要 `api.deepseek.com`。离线时分析仍可用，卡图显示占位。

## 三步启动

```bash
# 1) 装 Python 依赖
pip install -r requirements.txt

# 2) 首次自检/配置（会找 dsh、接 profiles、可选输入 key）
python tools/portable/first_run.py --check

# 3) 启动（Windows 双击 launch.bat；macOS/Linux: sh launch.sh）
python tools/portable/first_run.py
```

启动后：

- `卡牌库`：点卡出卡图 + 单卡评析；
- `卡组评审`：贴 `%%` 代码 → 原卡组/优化后两行代码、上下两个 4×10 矩阵；右栏卡组解析/优劣/轴包/方向；
- `智能组建`：主国/盟国/目标/风格/核心 → 生成合法种子，右栏说明，再采用并评审；
- `DIY`：旧版制作/评审。

> 卡组评审与智能组建是**结构分析**，不是胜率；AI 会话需要 DSH + key。

## AI 配置（不配也能用分析）

`tools/portable/first_run.py` 会生成 `desktop/ai.config.local.json`：

```json
{{"enabled": true, "dsh_cli": "<自动找到的 dsh>", "dsh_home": "<包内 .czlh/ai/dsh-home>"}}
```

DSH profile：脚本会尝试把 `~/.dsh/profiles`（或 `DSH_PROFILES`）链接/复制到包内 `.czlh/ai/dsh-home/profiles`。
失败时 AI 不可用，但卡牌库/卡组分析不受影响；按提示手动放 profiles 即可。

## 数据版本

- 游戏版本：**{game_version}**
- 卡表：**{card_count}** 张；老兵对：**{vet_count}**；卡池：现役 {active} / 预备 {reserve}
- 单卡档案：**{dossier_count}** 张
- 卡文/模拟器/分析层任一变化，档案会按 `text_sha + sim_version + analysis_version` 判 stale，需重跑探针；数据版本变化需重新导出数据包。

## 常见问题

| 现象 | 处理 |
|---|---|
| `DSH_CLI_MISSING` | 装 DSH，或 `export DSH_CLI=/path/to/dsh`，或写进 `desktop/ai.config.local.json` |
| `DSH_PROFILES_MISSING` | 把 DSH 的 `profiles` 复制/链接到 `.czlh/ai/dsh-home/profiles` |
| 窗口打不开 | `pip install pywebview`；或 `python tools/portable/first_run.py --no-gui` |
| 卡图空白 | 需要外网访问 kards.com；不影响分析 |
| 档案显示 stale | 正常：卡文/模拟器/分析层版本变了，重跑 `python -m tools.card_analysis.probe --card <id>` |

## 安全

- **不要把 `ai_key.local.json` 发给别人**；本包不包含密钥。
- 档案和卡表是本地数据，可按需删改；删档案不会影响卡表。
"""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def copy_tree(src: Path, dst: Path):
    for base, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS)
        rel = Path(base).relative_to(src)
        target = dst / rel
        target.mkdir(parents=True, exist_ok=True)
        for name in sorted(files):
            if name in IGNORE_FILES or name.endswith((".pyc", ".pyo")):
                continue
            shutil.copy2(Path(base) / name, target / name)


def build(out_root: Path, name: str, do_zip: bool, skip_check: bool) -> Path:
    package = out_root / name
    if package.exists():
        shutil.rmtree(package)
    package.mkdir(parents=True)
    print("BUILD %s" % package)

    for rel in DIRS:
        src = ROOT / rel
        if not src.is_dir():
            raise SystemExit("缺少目录：%s" % src)
        copy_tree(src, package / rel)
        print("  + %s" % rel)
    for rel in FILES:
        src = ROOT / rel
        if not src.is_file():
            raise SystemExit("缺少文件：%s" % src)
        dst = package / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        print("  + %s" % rel)

    # AI 配置：去掉本机绝对路径，交给 first_run 自动探测/写 local 覆盖
    config_src = ROOT / "desktop" / "ai.config.json"
    config = json.loads(config_src.read_text(encoding="utf-8"))
    config["dsh_cli"] = ""
    config["dsh_home"] = ""
    (package / "desktop" / "ai.config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (package / "ai_key.local.example.json").write_text(
        json.dumps({"api_key": "sk-替换成你的-DeepSeek-key"}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")

    tools_portable = package / "tools" / "portable"
    tools_portable.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path(__file__), tools_portable / "build_package.py")
    shutil.copy2(Path(__file__).with_name("first_run.py"), tools_portable / "first_run.py")

    (package / "requirements.txt").write_text(REQUIREMENTS, encoding="utf-8")
    (package / "launch.bat").write_text(LAUNCH_BAT, encoding="utf-8")
    (package / "launch.sh").write_text(LAUNCH_SH, encoding="utf-8")

    # 版本/数据摘要
    index = json.loads((package / "desktop/data/cards-index.json").read_text(encoding="utf-8"))
    veterans = json.loads((package / "desktop/data/cards-veterans.json").read_text(encoding="utf-8"))
    pools_path = package / "desktop/data/cards-pools.json"
    pools = json.loads(pools_path.read_text(encoding="utf-8")) if pools_path.is_file() else {"items": {}}
    dossier_path = package / "platform/local/card-dossiers.json"
    dossiers = json.loads(dossier_path.read_text(encoding="utf-8")) if dossier_path.is_file() else {}
    active = sum(1 for value in (pools.get("items") or {}).values() if value == "active")
    reserve = sum(1 for value in (pools.get("items") or {}).values() if value == "reserve")
    game_version = "?"
    game_version_label = ""
    verify = package / "artifacts/item-0003/official-verification.json"
    if verify.is_file():
        try:
            verification = json.loads(verify.read_text(encoding="utf-8"))
            game_version = str(verification.get("game_version_id")
                               or verification.get("version") or "?")
            game_version_label = str(verification.get("game_version_label") or "")
        except ValueError:
            pass

    # 旧版 DIY 评审需要机制库（约 15 MB），按当前版本带入
    library_rel = ""
    if game_version != "?":
        library_rel = "data/mechanics/library-v%s.json" % game_version
        library_src = ROOT / library_rel
        if library_src.is_file():
            library_dst = package / library_rel
            library_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(library_src, library_dst)
            print("  + %s" % library_rel)

    readme = README.format(
        game_version=game_version, card_count=len(index.get("items") or []),
        vet_count=len(veterans.get("items") or {}), active=active, reserve=reserve,
        dossier_count=len(dossiers.get("cards") or dossiers),
    )
    (package / "README-迁移.md").write_text(readme, encoding="utf-8")
    demo_readme = ROOT / "tools/portable/README-DEMO.md"
    if demo_readme.is_file():
        shutil.copy2(demo_readme, package / "README-DEMO.md")
    windows_note = ROOT / "tools/portable/WINDOWS-首次使用.txt"
    if windows_note.is_file():
        shutil.copy2(windows_note, package / "WINDOWS-首次使用.txt")

    # 自检：包内直接跑一次真实卡组分析
    check = {"ok": False}
    if not skip_check:
        readiness = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-m", "tools.card_analysis.review_readiness", "--check"],
            cwd=str(package), capture_output=True, timeout=120,
        )
        check["review_readiness"] = readiness.stdout.decode("utf-8", "replace").strip()
        if readiness.returncode != 0:
            raise SystemExit("包内评审索引失效：%s %s" % (
                check["review_readiness"], readiness.stderr.decode("utf-8", "replace")[:300]))
        print("  SELF-CHECK %s" % check["review_readiness"])
        theory = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-m", "desktop.theory_review"],
            cwd=str(package), capture_output=True, timeout=120,
        )
        check["theory_review"] = theory.stdout.decode("utf-8", "replace").strip()
        if theory.returncode != 0 or "THEORY_REVIEW_OK total=1646" not in check["theory_review"]:
            raise SystemExit("包内理论测评检查失败：%s %s" % (
                check["theory_review"], theory.stderr.decode("utf-8", "replace")[:300]))
        print("  SELF-CHECK %s" % check["theory_review"])
        theory_consistency = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-m", "tools.card_analysis.theory_consistency"],
            cwd=str(package), capture_output=True, timeout=120,
        )
        check["theory_consistency"] = theory_consistency.stdout.decode("utf-8", "replace").strip()
        if theory_consistency.returncode != 0:
            raise SystemExit("包内理论账数检查失败：%s %s" % (
                check["theory_consistency"],
                theory_consistency.stderr.decode("utf-8", "replace")[:300]))
        print("  SELF-CHECK %s" % check["theory_consistency"])
        derived = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-m", "tools.card_analysis.derived_cards", "--check"],
            cwd=str(package), capture_output=True, timeout=120,
        )
        if derived.returncode != 0:
            raise SystemExit("包内衍生候选表失效：%s %s" % (
                derived.stdout.decode("utf-8", "replace")[:300],
                derived.stderr.decode("utf-8", "replace")[:300]))
        print("  SELF-CHECK %s" % derived.stdout.decode("utf-8", "replace").strip())
        derivative_coverage = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-c",
             "from tools.card_analysis import context_value as c; "
             "r,g=c.load(); x=c.coverage(records=r,generated=g); "
             "print('DERIVATIVE_STATUS',x['source_cards'],x['events'],x['priced'])"],
            cwd=str(package), capture_output=True, timeout=120,
        )
        check["derivative_coverage"] = derivative_coverage.stdout.decode("utf-8", "replace").strip()
        if derivative_coverage.returncode != 0 or "DERIVATIVE_STATUS 216 248" not in check["derivative_coverage"]:
            raise SystemExit("包内衍生事件状态失效：%s %s" % (
                check["derivative_coverage"],
                derivative_coverage.stderr.decode("utf-8", "replace")[:300]))
        print("  SELF-CHECK %s" % check["derivative_coverage"])
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-m", "tools.card_analysis.deck_service",
             "--code", DEFAULT_SAMPLE],
            cwd=str(package), capture_output=True, timeout=180,
        )
        raw = proc.stdout.decode("utf-8", "replace").strip()
        try:
            data = json.loads(raw)
        except ValueError:
            raise SystemExit("包内自检失败（非 JSON）：%s %s" % (raw[:300], proc.stderr.decode("utf-8", "replace")[:300]))
        if data.get("status") != "ok" or data.get("deck", {}).get("total") != 39:
            raise SystemExit("包内自检失败：%s" % raw[:500])
        check = {
            "ok": True,
            "game_version": data.get("version", {}).get("game_version"),
            "deck_total": data.get("deck", {}).get("total"),
            "deck_distinct": data.get("deck", {}).get("distinct"),
            "coverage": data.get("coverage", {}),
        }
        print("  SELF-CHECK deck=%s/%s coverage=%s" % (
            data.get("deck", {}).get("total"), data.get("deck", {}).get("distinct"),
            data.get("coverage", {})))

        diy_script = (
            "import sys,json;"
            "sys.path[:0]=['tools/mvp','tools/provenance'];"
            "from engine import Catalog;"
            "from diy import DesignReviewer;"
            "d=DesignReviewer(Catalog());"
            "r=d.review({'schema_version':1,'name':'自检','nation':'Germany','type':'infantry',"
            "'rarity':'Special','cost':2,'attack':2,'defense':2,'operation_cost':1,'keywords':[],"
            "'effect':'部署：抽1张牌。','intent':'','positive_scenario':'','negative_scenario':'',"
            "'mode':'standard','benchmark_ids':[],'story':''});"
            "print(json.dumps({'review':r['review_status'],'benchmarks':len(r['benchmarks']),"
            "'mechanisms':len(r['mechanisms'])},ensure_ascii=False))"
        )
        diy_proc = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", diy_script],
                                  cwd=str(package), capture_output=True, timeout=120)
        diy_raw = diy_proc.stdout.decode("utf-8", "replace").strip()
        try:
            diy = json.loads(diy_raw)
        except ValueError:
            raise SystemExit("包内 DIY 自检失败：%s %s" % (
                diy_raw[:300], diy_proc.stderr.decode("utf-8", "replace")[:300]))
        check["diy"] = diy
        print("  SELF-CHECK DIY review=%s benchmarks=%s mechanisms=%s" % (
            diy.get("review"), diy.get("benchmarks"), diy.get("mechanisms")))

    data_files = [
        "desktop/data/cards-index.json", "desktop/data/cards-detail.json",
        "desktop/data/cards-images.json", "desktop/data/cards-veterans.json",
        "desktop/data/cards-pools.json", "desktop/data/cards-rarities.json", "desktop/data/cards-derived.json", "desktop/data/cards-usage.json", "desktop/data/cards-roots.json", "desktop/data/i18n.json",
        "platform/local/card-dossiers.json",
        "platform/local/card-occupancy-v0.json",
        "platform/local/derived-cards-v1.json",
        "platform/local/review-readiness-v1.json",
        "tools/card_analysis/meta-review-v2.json",
        "artifacts/item-0003/official-verification.json",
    ]
    if library_rel:
        data_files.append(library_rel)
    hashes = {rel: sha256(package / rel) for rel in data_files if (package / rel).is_file()}
    size = sum(p.stat().st_size for p in package.rglob("*") if p.is_file())
    manifest = {
        "schema": "kdiy.portable/1",
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": str(ROOT),
        "package": name,
        "game_version": game_version,
        "game_version_label": game_version_label,
        "data": {
            "cards": len(index.get("items") or []),
            "veteran_pairs": len(veterans.get("items") or {}),
            "active": active,
            "reserve": reserve,
            "dossiers": len(dossiers.get("cards") or dossiers),
        },
        "files": sum(1 for p in package.rglob("*") if p.is_file()),
        "bytes": size,
        "sha256": hashes,
        "self_check": check,
    }
    (package / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("  MANIFEST %s files, %.1f MB" % (manifest["files"], size / 1048576))

    if do_zip:
        archive = out_root / (name + ".zip")
        if archive.exists():
            archive.unlink()
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for path in sorted(package.rglob("*")):
                if path.is_file():
                    zf.write(path, path.relative_to(package.parent))
        print("  ZIP %s (%.1f MB)" % (archive, archive.stat().st_size / 1048576))
    return package


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 便携包构建")
    parser.add_argument("--out", default=str(ROOT / "dist" / "portable"))
    parser.add_argument("--name", default="kdiy-portable-" + time.strftime("%Y%m%d"))
    parser.add_argument("--no-zip", action="store_true")
    parser.add_argument("--skip-check", action="store_true")
    args = parser.parse_args(argv)
    out_root = Path(args.out).expanduser().resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    package = build(out_root, args.name, not args.no_zip, args.skip_check)
    print("PORTABLE_OK %s" % package)
    return 0


if __name__ == "__main__":
    sys.exit(main())
