#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIY 自己的 AI 会话桥（不依赖 CZLH）。

- 会话机制用 **DSH 的 SDK**（`deepseek_harness.DeepSeekHarness`），跑的是 DSH 会话；
  profile/patch 都在本目录，密钥与配置也只在 KDIY（`desktop/ai.config.json` +
  `ai_key.local.json`），不读 CZLH 的任何文件。
- 只读：`dsh-chat.patch.yml` 关掉全部 shell/终端，模型只能用服务端构造的卡池上下文回答。
- 用法（由 desktop/app.py 调用）：
    stdin  {"project": "...", "message": "...", "session": "...", "filters": {...}}
    stdout NDJSON {"type":"delta"|"final"|"error", ...}
  或   {"project": "...", "status": true}
  自测：python desktop/ai_bridge.py --selftest
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

DESKTOP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = DESKTOP_DIR.parent
CONFIG_PATH = DESKTOP_DIR / "ai.config.json"
LOCAL_CONFIG_PATH = DESKTOP_DIR / "ai.config.local.json"  # 迁移时由 first_run 写入，覆盖上面的路径
KEY_PATH = PROJECT_ROOT / "ai_key.local.json"
USAGE_PATH = DESKTOP_DIR / ".ai-usage.json"

DEFAULT_MAX_TOKENS = 1500
MAX_CONTEXT_CARDS = 12
MAX_TEXT_CHARS = 140
DEFAULT_CONFIG = {
    "enabled": False,
    "provider": "deepseek-official",
    "model": "deepseek-flash",
    "base_url": "https://api.deepseek.com/anthropic",
    "dsh_cli": "",
    "dsh_home": "",
    "profile": "sdk-minimal",
    "backend": "auto",
    "headless_cli": "",
    "headless_profile": "headless",
    "patch": "dsh-chat.patch.yml",
    "max_tokens": DEFAULT_MAX_TOKENS,
    "reasoning_effort": "low",
    "daily_limit": 200,
    "key_env": "KDIY_AI_KEY",
}


# ---------------------------------------------------------------- 配置/凭据
def load_config():
    data = dict(DEFAULT_CONFIG)
    for path in (CONFIG_PATH, LOCAL_CONFIG_PATH):
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(loaded, dict):
            data.update(loaded)
    return data


def resolve_dsh_cli(config):
    """按 配置 → DSH_CLI → PATH → 常见安装位置 找 dsh，迁移到别的机器不用改代码。"""
    candidates = [config.get("dsh_cli"), os.environ.get("DSH_CLI")]
    for name in ("dsh", "dsh.cmd", "dsh.exe"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    roots = [os.environ.get("DSH_ROOT"), os.environ.get("DSH_HOME")]
    for root in roots:
        if root:
            candidates.append(str(Path(root) / "resources" / "runtime" / "cli" / "bin" / "dsh.cmd"))
    candidates.extend([
        str(Path.home() / ".dsh" / "bin" / "dsh"),
        "/usr/local/bin/dsh",
        "/opt/dsh/bin/dsh",
    ])
    for item in candidates:
        if item and Path(str(item)).is_file():
            return str(item)
    return ""


def resolve_dsh_home(config):
    return Path(str(config.get("dsh_home") or (PROJECT_ROOT / ".czlh" / "ai" / "dsh-home")))


def load_api_key(config):
    env_name = str(config.get("key_env") or "").strip()
    for name in (env_name, "DEEPSEEK_API_KEY"):
        if name:
            value = os.environ.get(name, "").strip()
            if value:
                return value
    try:
        data = json.loads(KEY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str((data or {}).get("api_key") or "").strip()


def load_dsh_key():
    """Reuse DSH's local credential ref for headless mode; never logs it."""
    path = Path.home() / ".dsh" / ".credentials.yaml"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("DEEPSEEK_API_KEY:"):
            return stripped.split(":", 1)[1].strip().strip("'\"")
    return ""


def resolve_headless_cli(config):
    candidates = [
        config.get("headless_cli"),
        os.environ.get("KDIY_DSH_HEADLESS_CLI"),
        r"D:\DSHLL\resources\runtime\cli\bin\dsh.cmd",
        shutil.which("dsh"),
    ]
    for item in candidates:
        if item and Path(str(item)).is_file():
            return str(item)
    return ""


def _headless_stream(prompt, config, project_root):
    cli = resolve_headless_cli(config)
    key = load_dsh_key()
    if not cli:
        yield {"type": "error", "code": "DSH_HEADLESS_CLI_MISSING",
               "message": "找不到可用的 DSH headless CLI；设置 headless_cli 或 KDIY_DSH_HEADLESS_CLI"}
        return
    if not key:
        yield {"type": "error", "code": "DSH_HEADLESS_KEY_MISSING",
               "message": "DSH headless 没有可复用凭据（~/.dsh/.credentials.yaml）"}
        return
    patch = Path(str(config.get("patch") or "dsh-chat.patch.yml"))
    if not patch.is_absolute():
        patch = DESKTOP_DIR / patch
    env = dict(os.environ)
    env["DEEPSEEK_API_KEY"] = key
    env["DSH_HOME"] = str(Path.home() / ".dsh")
    args = [cli, "--profile", str(config.get("headless_profile") or "headless"),
            "--patch", str(patch), "--json", "-"]
    if os.name == "nt" and cli.lower().endswith((".cmd", ".bat")):
        args = ["cmd.exe", "/c"] + args
    try:
        proc = subprocess.run(args, input=prompt.encode("utf-8"),
                              cwd=str(project_root), env=env,
                              capture_output=True, timeout=300)
    except Exception as exc:  # noqa: BLE001
        yield {"type": "error", "code": "DSH_HEADLESS_FAILED",
               "message": "%s: %s" % (type(exc).__name__, str(exc)[:300])}
        return
    text = ""
    session = ""
    for raw in (proc.stdout or b"").splitlines():
        try:
            event = json.loads(raw.decode("utf-8", "replace"))
        except ValueError:
            continue
        if event.get("type") == "final":
            text = str(event.get("text") or "")
            session = str(event.get("sessionId") or "")
    if not text.strip():
        err = (proc.stderr or b"").decode("utf-8", "replace").strip()
        yield {"type": "error", "code": "DSH_HEADLESS_EMPTY",
               "message": err[-500:] or "headless 没有返回文本"}
        return
    record_usage()
    yield {"type": "final", "ok": True, "session_id": session,
           "response": text, "matched": [], "finish_reason": "headless"}


def load_usage():
    try:
        data = json.loads(USAGE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return data if isinstance(data, dict) else {}


def _today():
    from datetime import date
    return date.today().isoformat()


def check_quota(config):
    usage = load_usage()
    used = int(usage.get(_today(), 0))
    limit = int(config.get("daily_limit") or 0)
    if limit and used >= limit:
        return False, used, limit
    return True, used, limit


def record_usage():
    usage = load_usage()
    day = _today()
    usage[day] = int(usage.get(day, 0)) + 1
    # 只保留最近 30 天，避免文件无限增长
    for key in sorted(usage):
        if key < day[:4] and len(usage) > 30:
            usage.pop(key, None)
    USAGE_PATH.write_text(json.dumps(usage, ensure_ascii=False, indent=1) + "\n",
                          encoding="utf-8")


# ---------------------------------------------------------------- 数据上下文
def _read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def load_kdiy_data(project_root):
    root = Path(project_root).resolve()
    desktop = root / "desktop"
    index = _read_json(desktop / "data" / "cards-index.json", {})
    detail = _read_json(desktop / "data" / "cards-detail.json", {})
    i18n = _read_json(desktop / "data" / "i18n.json", {})
    items = index.get("items") if isinstance(index, dict) else index
    if not isinstance(items, list):
        items = []
    details = detail.get("items") if isinstance(detail, dict) else {}
    return {
        "root": root,
        "items": items,
        "details": details if isinstance(details, dict) else {},
        "i18n": i18n if isinstance(i18n, dict) else {},
        "total": int(index.get("total") or len(items)) if isinstance(index, dict) else len(items),
    }


def _label(group_table, value):
    raw = str(value or "").strip()
    if not raw:
        return ""
    if isinstance(group_table, dict):
        if raw in group_table:
            return str(group_table[raw])
        low = raw.lower()
        for key, label in group_table.items():
            if str(key).lower() == low:
                return str(label)
    return raw


def _aliases(data):
    i18n = data["i18n"]
    out = {"set": {}, "type": {}, "nation": {}}
    for group, field in (("sets", "set"), ("types", "type"), ("nations", "nation")):
        table = i18n.get(group) if isinstance(i18n.get(group), dict) else {}
        for key, label in table.items():
            out[field][str(key)] = str(key)
            out[field][str(label)] = str(key)
    return out


def _counts(items):
    def tally(field):
        table = {}
        for item in items:
            value = str(item.get(field) or "")
            if value:
                table[value] = table.get(value, 0) + 1
        return dict(sorted(table.items(), key=lambda pair: -pair[1]))
    return {"set": tally("set"), "type": tally("type"), "nation": tally("nation")}


def _match_filters(item, filters):
    for field in ("set", "type", "nation"):
        wanted = str((filters or {}).get(field) or "").strip()
        if wanted and str(item.get(field) or "") != wanted:
            return False
    cost = str((filters or {}).get("cost") or "").strip()
    if cost:
        try:
            value = float(item.get("cost"))
        except (TypeError, ValueError):
            return False
        match = re.match(r"^(<=|>=|<|>|=)?\s*(\d+(?:\.\d+)?)$", cost)
        if match:
            op, target = match.group(1) or "=", float(match.group(2))
            if op == "<=" and not value <= target: return False
            if op == ">=" and not value >= target: return False
            if op == "<" and not value < target: return False
            if op == ">" and not value > target: return False
            if op == "=" and value != target: return False
    return True


def _question_cost(text):
    match = re.search(r"(<=|>=|<|>|=)?\s*(\d+(?:\.\d+)?)\s*费", text)
    if match:
        return (match.group(1) or "=", float(match.group(2)))
    match = re.search(r"费用\s*(<=|>=|<|>|=)?\s*(\d+(?:\.\d+)?)", text)
    if match:
        return (match.group(1) or "=", float(match.group(2)))
    return None


def _cost_hit(item, wanted):
    if not wanted:
        return False
    try:
        value = float(item.get("cost"))
    except (TypeError, ValueError):
        return False
    op, target = wanted
    return {
        "=": value == target, "<=": value <= target, ">=": value >= target,
        "<": value < target, ">": value > target,
    }.get(op, False)


def _keyword_labels(i18n, values):
    table = i18n.get("keywords") if isinstance(i18n.get("keywords"), dict) else {}
    hide = set(i18n.get("keywordsHide") or [])
    labels = []
    for value in values or []:
        key = str(value).split(":")[0]
        if key in hide:
            continue
        labels.append(str(table.get(key) or key))
    return labels


def _snippet(data, card):
    detail = data["details"].get(str(card.get("id") or "")) or {}
    keywords = _keyword_labels(data["i18n"], detail.get("keywords") or [])
    text = str(detail.get("text") or "")[:MAX_TEXT_CHARS]
    parts = [
        str(card.get("name") or card.get("id") or "?"),
        "id=" + str(card.get("id") or ""),
        "包=" + _label(data["i18n"].get("sets"), card.get("set")),
        "类型=" + _label(data["i18n"].get("types"), card.get("type")),
        "国家=" + _label(data["i18n"].get("nations"), card.get("nation")),
        "费=" + str(card.get("cost") if card.get("cost") is not None else "?"),
    ]
    if detail.get("attack") is not None or detail.get("defense") is not None:
        parts.append("攻防=%s/%s" % (detail.get("attack"), detail.get("defense")))
    if keywords:
        parts.append("关键词=" + "、".join(keywords))
    if text:
        parts.append("卡文=" + text)
    return " | ".join(parts)


def search_cards(data, message, filters):
    text = str(message or "")
    low = text.lower()
    aliases = _aliases(data)
    wanted = {
        field: [token for token, value in aliases[field].items()
                 if token and token.lower() in low]
        for field in ("set", "type", "nation")
    }
    cost = _question_cost(text)
    hits = []
    for item in data["items"]:
        if not _match_filters(item, filters):
            continue
        detail = data["details"].get(str(item.get("id") or "")) or {}
        score = 0
        name = str(item.get("name") or "")
        if name and name in text:
            score += 5
        effect = str(detail.get("text") or "")
        if effect and text[:20] and text[:20] in effect:
            score += 1
        for field in ("set", "type", "nation"):
            value = str(item.get(field) or "")
            if value and value in wanted[field]:
                score += 2
        for keyword in detail.get("keywords") or []:
            if str(keyword) and str(keyword).lower() in low:
                score += 3
        if _cost_hit(item, cost):
            score += 4
        if score:
            hits.append((score, item))
    hits.sort(key=lambda pair: -pair[0])
    return [item for _, item in hits[:MAX_CONTEXT_CARDS]]


def build_context(project_root, message, filters):
    data = load_kdiy_data(project_root)
    total = data["total"] or len(data["items"])
    matched = [item for item in data["items"] if _match_filters(item, filters)]
    counts = _counts(data["items"])
    picked = search_cards(data, message, filters)
    if not picked:
        picked = matched[:MAX_CONTEXT_CARDS]
    lines = [
        "## KDIY 数据上下文（服务端只读摘要）",
        "- 卡池总数：%d 张（数据版本：desktop/data/cards-index.json）" % total,
        "- 当前筛选：%s" % (json.dumps(filters or {}, ensure_ascii=False)),
        "- 当前筛选命中：%d 张" % len(matched),
        "- 卡包分布：%s" % "、".join(
            "%s=%d" % (_label(data["i18n"].get("sets"), key), count)
            for key, count in list(counts["set"].items())[:8]),
        "- 类型分布：%s" % "、".join(
            "%s=%d" % (_label(data["i18n"].get("types"), key), count)
            for key, count in list(counts["type"].items())[:8]),
        "- 与问题相关的卡（最多 %d 张）：" % MAX_CONTEXT_CARDS,
    ]
    for item in picked:
        lines.append("  - " + _snippet(data, item))
    return "\n".join(lines), len(matched)


def _system_prompt(context):
    return (
        "你是 KDIY（KARDS DIY）的卡牌助手，用中文回答。\n"
        "硬规则：\n"
        "1. 只依据下面的「数据上下文」回答；上下文没有的信息就说「数据里没有」，不要编造卡名、数值或规则。\n"
        "2. 引用卡时带上 id，例如「第 101 空降师（101st_airborne）」。\n"
        "3. 包名若上下文给的是英文标识（如 TheatersOfWar），就照原样写，不要自己翻译。\n"
        "4. 回答要短，先给结论，再给依据；需要的时候用列表。\n"
        "5. 你不能改任何文件，也不能执行命令；只能回答和给建议。\n\n"
        + context
    )


# ---------------------------------------------------------------- DSH 会话
def stream(project_root, message, session_id, filters=None, max_tokens=None,
           system_prompt=None):
    config = load_config()
    if not config.get("enabled"):
        yield {"type": "error", "code": "AI_DISABLED",
               "message": "会话未启用（desktop/ai.config.json enabled=false）"}
        return
    key = load_api_key(config)
    allowed, used, limit = check_quota(config)
    if not allowed:
        yield {"type": "error", "code": "AI_QUOTA_EXCEEDED",
               "message": "今日调用已达上限 %s 次（desktop/ai.config.json daily_limit）" % limit}
        return

    root = Path(project_root).resolve()
    context, matched = build_context(root, message, filters or {})
    try:
        import card_context
        block = card_context.prompt_block(message)
    except Exception:  # 档案缺失不影响回答
        block = ""
    if system_prompt is None:
        prompt = _system_prompt(context + ("\n\n" + block if block else "")) \
            + "\n\n---\n用户问题：" + str(message or "").strip()
    else:
        prompt = str(system_prompt) + "\n\n---\n" + str(message or "").strip()

    if not key:
        backend = str(config.get("backend") or "auto")
        if backend in ("auto", "dsh"):
            yield from _headless_stream(prompt, config, root)
            return
        yield {"type": "error", "code": "AI_KEY_MISSING",
               "message": "缺少密钥（ai_key.local.json、DEEPSEEK_API_KEY 或 %s）"
                          % (config.get("key_env") or "KDIY_AI_KEY")}
        return

    try:
        from deepseek_harness import DeepSeekHarness  # 延迟导入；缺失时报错不崩
    except Exception as exc:  # noqa: BLE001
        yield {"type": "error", "code": "DSH_SDK_MISSING",
               "message": "deepseek_harness 不可用：%s" % str(exc)[:200]}
        return

    patch = Path(str(config.get("patch") or "dsh-chat.patch.yml"))
    if not patch.is_absolute():
        patch = DESKTOP_DIR / patch
    if not patch.is_file():
        yield {"type": "error", "code": "AI_PATCH_MISSING",
               "message": "只读 patch 不存在：%s" % patch}
        return
    cli = resolve_dsh_cli(config)
    if not cli:
        yield {"type": "error", "code": "DSH_CLI_MISSING",
               "message": "找不到 dsh（desktop/ai.config.json dsh_cli、DSH_CLI 或 PATH）；"
                          "迁移后用 tools/portable/first_run.py 生成 ai.config.local.json"}
        return
    home = resolve_dsh_home(config)
    if not (home / "profiles").exists():
        yield {"type": "error", "code": "DSH_PROFILES_MISSING",
               "message": "DSH profile 目录不存在：%s/profiles（把 DSH 的 profiles 复制或链接进来）" % home}
        return

    env = dict(os.environ)
    env["DEEPSEEK_API_KEY"] = key
    env["DEEPSEEK_BASE_URL"] = str(config.get("base_url") or "")
    home.mkdir(parents=True, exist_ok=True)
    env["DSH_HOME"] = str(home)
    args = [cli, "--profile", str(config.get("profile") or "sdk-minimal"),
            "--patch", str(patch)]
    if os.name == "nt" and cli.lower().endswith((".cmd", ".bat")):
        args = ["cmd.exe", "/c"] + args

    deltas = []

    def emit(event):
        payload = getattr(event, "payload", None) or {}
        if getattr(event, "method", "") == "agent/assistant-stream":
            frame = payload.get("frame") or {}
            chunk = frame.get("chunk") or {}
            if isinstance(chunk, dict) and chunk.get("type") == "text-delta" and chunk.get("text"):
                deltas.append(str(chunk["text"]))

    sid = str(session_id or "").strip()
    final = None
    error = None
    try:
        record_usage()
        with DeepSeekHarness(
            provider=str(config.get("provider") or "deepseek-official"),
            model=str(config.get("model") or "deepseek-flash"),
            max_tokens=int(max_tokens or config.get("max_tokens") or DEFAULT_MAX_TOKENS),
            reasoning_effort=str(config.get("reasoning_effort") or "low"),
            cwd=str(root),
            env=env,
            _launch_args=args,
        ) as harness:
            def run_once(on_notification):
                if sid:
                    return harness.resume_session(sid).run(prompt, on_notification=on_notification)
                return harness.run(prompt, on_notification=on_notification)

            try:
                final = run_once(emit)
            except Exception:
                if not sid:
                    raise
                final = harness.run(prompt, on_notification=emit)
    except Exception as exc:  # noqa: BLE001
        error = "%s: %s" % (type(exc).__name__, str(exc)[:400])

    for text in deltas:
        yield {"type": "delta", "text": text}
    response = getattr(final, "final_response", "") or "".join(deltas)
    finish = str(getattr(final, "finish_reason", "") or "")
    if error and not str(response).strip():
        yield {"type": "error", "code": "AI_SESSION_FAILED", "message": error}
        return
    if not str(response).strip():
        code = "AI_TRUNCATED" if finish == "max-tokens" else "AI_EMPTY"
        yield {"type": "error", "code": code,
               "message": "模型没有返回文本（finish=%s）" % (finish or "?")}
        return
    yield {"type": "final", "ok": True, "session_id": sid or getattr(final, "session_id", ""),
           "response": response, "matched": matched, "finish_reason": finish}


def status(project_root):
    config = load_config()
    key = load_api_key(config)
    allowed, used, limit = check_quota(config)
    headless_ready = bool(resolve_headless_cli(config) and load_dsh_key())
    backend = str(config.get("backend") or "auto")
    ai_ready = bool(key or (backend in ("auto", "dsh") and headless_ready))
    out = {
        "ok": bool(config.get("enabled") and ai_ready and allowed),
        "enabled": bool(config.get("enabled")),
        "backend": backend,
        "ai_ready": ai_ready,
        "headless_ready": headless_ready,
        "provider": config.get("provider"),
        "model": config.get("model"),
        "key_present": bool(key),
        "quota": {"used": used, "limit": limit, "ok": allowed},
        "project": str(Path(project_root).resolve()),
        "config": str(CONFIG_PATH),
        "dsh_cli": resolve_dsh_cli(config),
        "dsh_home": str(resolve_dsh_home(config)),
        "profiles_ok": (resolve_dsh_home(config) / "profiles").exists(),
    }
    if not config.get("enabled"):
        out["code"] = "AI_DISABLED"
        out["message"] = "会话未启用（desktop/ai.config.json）"
    elif not ai_ready:
        out["code"] = "AI_KEY_MISSING"
        out["message"] = "缺少密钥；DSH headless 也不可用（headless_cli / ~/.dsh/.credentials.yaml）"
    elif not allowed:
        out["code"] = "AI_QUOTA_EXCEEDED"
        out["message"] = "今日调用已达上限 %s 次" % limit
    return out


def selftest():
    """离线自测：不联网、不建 DSH 会话。"""
    problems = []

    def ok(cond, label):
        if not cond:
            problems.append(label)

    ok(_question_cost("举 2 张 2 费苏联步兵") == ("=", 2.0), "读 2 费")
    ok(_question_cost("费用<=2") == ("<=", 2.0), "读 费用<=2")
    ok(_question_cost("有哪些苏联步兵") is None, "无费用不误判")
    labels = _keyword_labels({"keywords": {"ambush": "伏击"}, "keywordsHide": ["BecomesVeteran"]},
                             ["ambush", "BecomesVeteran:x", "unknown"])
    ok(labels == ["伏击", "unknown"], "词条映射/隐藏")
    config = load_config()
    ok(isinstance(config, dict) and "enabled" in config, "配置可读")
    out = status(str(PROJECT_ROOT))
    ok(isinstance(out, dict) and "ok" in out, "状态可算")
    if problems:
        print("AI_SELFTEST FAIL (%d)" % len(problems))
        for item in problems:
            print("  - " + item)
        return 1
    print("AI_SELFTEST OK")
    return 0


def main(argv=None):
    if argv and "--selftest" in argv:
        return selftest()
    raw = sys.stdin.read() if not sys.stdin.isatty() else "{}"
    try:
        request = json.loads(raw or "{}")
    except ValueError as exc:
        print(json.dumps({"type": "error", "code": "REQUEST_INVALID", "message": str(exc)},
                         ensure_ascii=False), flush=True)
        return 2
    project = request.get("project") or str(PROJECT_ROOT)
    if request.get("status"):
        print(json.dumps(status(project), ensure_ascii=False), flush=True)
        return 0
    for event in stream(project, request.get("message") or "",
                        request.get("session") or "", request.get("filters") or {},
                        request.get("max_tokens")):
        print(json.dumps(event, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
