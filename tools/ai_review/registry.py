# -*- coding: utf-8 -*-
"""Tool registry and argument validation for the AI review loop."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout

from .tools import TOOLS, ToolError, _fail

ALLOWED = {
    "get_card": {"card_id": str},
    "get_prior_overlay": {"card_id": str},
    "search_cards": {"query": str, "nation": str, "type": str,
                     "cost_min": int, "cost_max": int, "limit": int},
    "review_card": {"card_id": str},
    "review_deck": {"code": str, "mode": str, "goal": str},
    "optimize_deck": {"code": str, "mode": str, "goal": str, "max_changes": int},
    "validate_deck": {"code": str, "mode": str, "goal": str},
    "get_deck_signals": {"code": str, "mode": str, "goal": str},
    "get_effect_ast": {"card_id": str},
}


def validate_request(tool, args):
    if tool not in ALLOWED:
        raise ToolError("TOOL_DENIED", "工具不在白名单：%s" % tool)
    if not isinstance(args, dict):
        raise ToolError("INVALID_ARGUMENT", "args 必须是对象")
    allowed = ALLOWED[tool]
    for key, expected in allowed.items():
        if key not in args:
            continue
        value = args[key]
        if expected is str and not isinstance(value, str):
            raise ToolError("INVALID_ARGUMENT", "%s 必须是字符串" % key)
        if expected is int and (not isinstance(value, int) or isinstance(value, bool)):
            raise ToolError("INVALID_ARGUMENT", "%s 必须是整数" % key)
    unknown = sorted(set(args) - set(allowed))
    if unknown:
        raise ToolError("INVALID_ARGUMENT", "未知参数：%s" % "、".join(unknown))
    return {key: value for key, value in args.items() if value is not None}


def call(tool, args=None, timeout=None):
    try:
        clean = validate_request(tool, args or {})
        limit = timeout or {"review_deck": 15, "optimize_deck": 25,
                            "get_deck_signals": 15}.get(tool, 8)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(TOOLS[tool], **clean)
            try:
                return future.result(timeout=limit)
            except FutureTimeout:
                future.cancel()
                return _fail("TOOL_TIMEOUT", "工具超时：%s（%ss）" % (tool, limit))
    except ToolError as exc:
        return _fail(exc.code, str(exc))
    except Exception as exc:  # noqa: BLE001 - tool boundary
        return _fail("TOOL_FAILED", "%s: %s" % (type(exc).__name__, str(exc)[:400]))
