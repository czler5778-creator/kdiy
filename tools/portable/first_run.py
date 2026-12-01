#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIY 便携包首次运行：找 DSH、接 profiles、收 key、自检、启动。

    python tools/portable/first_run.py --check        # 只自检，输出 JSON
    python tools/portable/first_run.py                # 配置后启动桌面窗口
    python tools/portable/first_run.py --no-gui       # 启动 HTTP，浏览器打开
    python tools/portable/first_run.py --no-launch    # 只配置，不启动

不联网、不装依赖；缺什么会明确说缺什么。
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / "desktop"
LOCAL_CONFIG = DESKTOP / "ai.config.local.json"
KEY_PATH = ROOT / "ai_key.local.json"
DATA_REQUIRED = [
    "desktop/data/cards-index.json",
    "desktop/data/cards-detail.json",
    "desktop/data/cards-veterans.json",
    "desktop/data/cards-rarities.json",
    "desktop/data/cards-derived.json",
    "desktop/data/cards-usage.json",
    "desktop/data/cards-roots.json",
    "desktop/data/i18n.json",
    "platform/local/card-dossiers.json",
    "platform/local/card-occupancy-v0.json",
    "platform/local/review-readiness-v1.json",
    "tools/card_analysis/meta-review-v2.json",
    "artifacts/item-0003/official-verification.json",
]


def load_config():
    data = {}
    for path in (DESKTOP / "ai.config.json", LOCAL_CONFIG):
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(loaded, dict):
            data.update(loaded)
    return data


def find_dsh(config):
    candidates = [os.environ.get("DSH_CLI"), config.get("dsh_cli")]
    for name in ("dsh", "dsh.cmd", "dsh.exe"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for root in (os.environ.get("DSH_ROOT"), os.environ.get("DSH_HOME")):
        if root:
            candidates.append(str(Path(root) / "resources/runtime/cli/bin/dsh.cmd"))
            candidates.append(str(Path(root) / "bin/dsh"))
    candidates.extend([
        str(Path.home() / ".dsh" / "bin" / "dsh"),
        "/usr/local/bin/dsh",
        "/opt/dsh/bin/dsh",
    ])
    for item in candidates:
        if item and Path(str(item)).is_file():
            return str(Path(str(item)).resolve())
    return ""


def find_profiles():
    candidates = [os.environ.get("DSH_PROFILES")]
    home = os.environ.get("DSH_HOME")
    if home:
        candidates.append(str(Path(home) / "profiles"))
    candidates.append(str(Path.home() / ".dsh" / "profiles"))
    for item in candidates:
        if item and Path(item).is_dir():
            return str(Path(item).resolve())
    return ""


def link_or_copy(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        try:
            subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)],
                           check=True, capture_output=True)
            return "junction"
        except (OSError, subprocess.CalledProcessError):
            pass
    else:
        try:
            os.symlink(src, dst, target_is_directory=True)
            return "symlink"
        except OSError:
            pass
    shutil.copytree(src, dst, dirs_exist_ok=True)
    return "copied"


def ensure_profiles(home: Path, source: str):
    target = home / "profiles"
    if target.exists():
        return "existing"
    if not source:
        return "missing"
    return link_or_copy(Path(source), target)


def ensure_local_config(dsh_cli: str, home: Path):
    config = load_config()
    config.update({
        "dsh_cli": dsh_cli,
        "dsh_home": str(home),
        "enabled": bool(config.get("enabled", True)),
    })
    LOCAL_CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    return config


def key_present(config):
    env = str(config.get("key_env") or "KDIY_AI_KEY")
    if os.environ.get(env, "").strip():
        return True, "env:" + env
    try:
        data = json.loads(KEY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, ""
    if str((data or {}).get("api_key") or "").strip():
        return True, str(KEY_PATH)
    return False, ""


def prompt_key():
    if not sys.stdin.isatty():
        return
    try:
        value = getpass.getpass("DeepSeek API key（回车跳过，稍后可写 ai_key.local.json）: ").strip()
    except (EOFError, KeyboardInterrupt):
        return
    if value:
        KEY_PATH.write_text(json.dumps({"api_key": value}, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        print("已写入 %s" % KEY_PATH)


def data_status():
    missing = [rel for rel in DATA_REQUIRED if not (ROOT / rel).is_file()]
    sqlite = list((ROOT / "data/cards").glob("*.sqlite3"))
    if not sqlite:
        missing.append("data/cards/*.sqlite3")
    return missing, len(sqlite)


def deps_status():
    out = {}
    for name in ("webview", "deepseek_harness"):
        try:
            __import__(name)
            out[name] = True
        except Exception:
            out[name] = False
    return out


def headless_ready(config=None):
    try:
        sys.path.insert(0, str(ROOT))
        from desktop import ai_bridge
        config = config or load_config()
        return bool(ai_bridge.resolve_headless_cli(config) and ai_bridge.load_dsh_key())
    except Exception:  # noqa: BLE001
        return False


def check():
    config = load_config()
    dsh = find_dsh(config)
    source = find_profiles()
    home = Path(config.get("dsh_home") or (ROOT / ".czlh/ai/dsh-home"))
    profiles_state = "existing" if (home / "profiles").exists() else ("ready:" + source if source else "missing")
    key, key_source = key_present(config)
    headless = headless_ready(config)
    missing, sqlite_count = data_status()
    deps = deps_status()
    result = {
        "ok": not missing,
        "python": sys.version.split()[0],
        "package": str(ROOT),
        "deps": deps,
        "dsh_cli": dsh,
        "dsh_home": str(home),
        "profiles": profiles_state,
        "key_present": key,
        "key_source": key_source,
        "headless_ready": headless,
        "data_missing": missing,
        "sqlite_files": sqlite_count,
        "ai_ready": bool((dsh and (home / "profiles").exists() and key and deps["deepseek_harness"])
                         or headless),
        "ai_help": ("AI 评审需要 KDIY/DEEPSEEK key，或可用的 DSH headless；"
                    "两者都不可用时程序筛查仍可用。"),
    }
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["ok"] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 便携包首次运行")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--no-launch", action="store_true")
    parser.add_argument("--no-gui", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args(argv)

    if args.check:
        return check()

    missing, _ = data_status()
    if missing:
        print("数据不完整，缺少：%s" % "、".join(missing), file=sys.stderr)
        return 2

    config = load_config()
    dsh = find_dsh(config)
    source = find_profiles()
    home = Path(config.get("dsh_home") or (ROOT / ".czlh/ai/dsh-home"))
    profiles_state = ensure_profiles(home, source)
    ensure_local_config(dsh, home)
    key, _ = key_present(config)
    headless = headless_ready(config)
    if not key and not headless and not args.no_launch:
        prompt_key()
    deps = deps_status()

    print("KDIY 便携包")
    print("  DSH CLI   : %s" % (dsh or "未找到（AI 不可用；分析仍可用）"))
    print("  DSH home  : %s" % home)
    print("  profiles  : %s" % profiles_state)
    print("  API key   : %s" % ("已配置" if key_present(load_config())[0]
                                else ("未配置（使用 DSH headless）" if headless else "未配置")))
    if not key_present(load_config())[0] and not headless:
        print("  AI 配置   : 设置 DEEPSEEK_API_KEY 或 ai_key.local.json；需要 DSH CLI + profiles")
    elif headless and not key_present(load_config())[0]:
        print("  AI 配置   : DSH headless 可用（复用 ~/.dsh 凭据）")
    print("  pywebview : %s" % ("有" if deps["webview"] else "无（将用浏览器）"))
    if not deps["deepseek_harness"]:
        print("  提示：pip install -r requirements.txt 安装 AI 依赖")
    if args.no_launch:
        return 0

    use_gui = deps["webview"] and not args.no_gui
    cmd = [sys.executable, str(DESKTOP / "app.py")]
    if not use_gui:
        port = args.port or 8899
        cmd += ["--no-gui", "--port", str(port)]
        print("启动：http://127.0.0.1:%d/ （Ctrl+C 退出）" % port)
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open("http://127.0.0.1:%d/" % port)),
                         daemon=True).start()
    else:
        if args.port:
            cmd += ["--port", str(args.port)]
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    sys.exit(main())
