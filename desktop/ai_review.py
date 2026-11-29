# -*- coding: utf-8 -*-
"""AI review orchestrator (Phase 2).

The model may request a small whitelist of read-only tools. The server executes
them and feeds results back; the model must finish with ``kdiy.ai-review/1``.
No shell, file write, network tool, or prior writeback is allowed.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.ai_review import registry, schema
from tools.ai_review.tools import ToolError

MAX_STEPS = 6
MAX_TOKENS = 1800
SYSTEM_PROMPT = """你是 KDIY 的 AI 卡组评审员。只输出 JSON，不要 Markdown 代码围栏。

你可以先请求工具，最多 6 步。工具请求格式：
{"action":"tool","tool":"review_deck","args":{"code":"%%...","mode":"standard","goal":"..."}}

允许的工具：
get_card, search_cards, review_card, review_deck, optimize_deck,
validate_deck, get_deck_signals, get_effect_ast

最终必须输出 kdiy.ai-review/1：
{
 "schema":"kdiy.ai-review/1",
 "status":"ok",
 "verdict":"一句话结论",
 "summary":"3-6 句；至少引用两条证据",
 "dimensions":{},
 "evidence":[{"kind":"card|tool","card_id":"...","tool":"...","field":"...","quote":"..."}],
 "disagreements":[],
 "confidence":"low|medium|high",
 "proposed_changes":[{"remove":"card_id","add":"card_id","reason":"...","expected_effect":"...","validated":false}],
 "prior_audit":[{"card_id":"...","status":"accepted|challenged|supplemented","base_prior":{},"ai_reading":{},"evidence":[],"proposed_changes":[],"writeback":false,"confidence":"low|medium|high"}],
 "unverified":[],
 "tool_calls":[]
}

规则：
1. 不得编造卡 ID、卡文、数值、规则；不确定写进 unverified。
2. 不能预测胜率，不得把结构评级说成胜率。
3. 评分是先验，不是事实；低置信时明确降级。
4. 先验审计只能提案，writeback 必须 false。
5. 换卡建议必须说明代价；未验证时 validated=false。
"""


class AIConfigError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def status():
    url = str(os.environ.get("KDIY_AI_URL") or "").strip()
    key = str(os.environ.get("KDIY_AI_KEY") or "").strip()
    return {"ok": bool(url and key),
            "configured": bool(url and key),
            "model": str(os.environ.get("KDIY_AI_MODEL") or "deepseek-chat"),
            "code": "" if (url and key) else "AI_DISABLED",
            "message": "" if (url and key) else "未配置 KDIY_AI_URL / KDIY_AI_KEY"}


def _http_chat(messages):
    url = str(os.environ.get("KDIY_AI_URL") or "").strip()
    key = str(os.environ.get("KDIY_AI_KEY") or "").strip()
    model = str(os.environ.get("KDIY_AI_MODEL") or "deepseek-chat").strip()
    if not url or not key:
        raise AIConfigError("AI_DISABLED",
                            "未配置 KDIY_AI_URL / KDIY_AI_KEY；程序筛查仍可用")
    body = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": MAX_TOKENS,
        "response_format": {"type": "json_object"},
    }, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + key,
    })
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - model endpoint boundary
        raise AIConfigError("AI_CALL_FAILED", "%s: %s" % (type(exc).__name__, str(exc)[:300]))
    try:
        return str(payload["choices"][0]["message"]["content"] or "")
    except (KeyError, IndexError, TypeError):
        raise AIConfigError("AI_CALL_FAILED", "模型响应缺少 choices[0].message.content")


def _parse_json(text):
    raw = str(text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except ValueError:
        start, end = raw.find("{"), raw.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(raw[start:end + 1])
            except ValueError:
                pass
    raise AIConfigError("AI_SCHEMA_INVALID", "模型没有返回合法 JSON")


def _evidence_packet(payload):
    code = str(payload.get("code") or "").strip()
    mode = str(payload.get("mode") or "standard")
    goal = str(payload.get("goal") or "")
    packet = {}
    for name, args in (
        ("validate_deck", {"code": code, "mode": mode, "goal": goal}),
        ("review_deck", {"code": code, "mode": mode, "goal": goal}),
        ("get_deck_signals", {"code": code, "mode": mode, "goal": goal}),
    ):
        result = registry.call(name, args)
        packet[name] = result
        if not result["ok"]:
            raise AIConfigError(result["error"]["code"], result["error"]["message"])
    return packet


def _guardrails(review):
    ok, message = schema.validate_final(review)
    if not ok:
        raise AIConfigError("AI_SCHEMA_INVALID", message)
    seen_cards = set()
    try:
        from tools.card_analysis import common
        catalog = common.load_catalog()
        seen_cards = set(catalog.cards)
    except Exception:  # noqa: BLE001 - guardrail is best-effort on card existence
        pass
    for item in review.get("evidence") or []:
        card_id = item.get("card_id")
        if card_id and seen_cards and card_id not in seen_cards:
            raise AIConfigError("AI_EVIDENCE_INVALID", "引用不存在卡牌：%s" % card_id)
    for audit in review.get("prior_audit") or []:
        if audit.get("writeback") is not False:
            raise AIConfigError("AI_WRITEBACK_DENIED", "prior_audit.writeback 必须为 false")
        if audit.get("status") in ("challenged", "supplemented") and not audit.get("evidence"):
            raise AIConfigError("AI_EVIDENCE_MISSING", "先验批判缺少证据")
    return review


def review(payload, chat: Callable | None = None):
    code = str(payload.get("code") or "").strip()
    if not code:
        return {"status": "error", "error": {"code": "INVALID_ARGUMENT",
                                             "message": "缺少卡组代码"}}
    try:
        packet = _evidence_packet(payload)
    except AIConfigError as exc:
        return {"status": "error", "error": {"code": exc.code, "message": str(exc)}}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "确定性证据包：\n" + json.dumps(packet, ensure_ascii=False)[:24000]
         + "\n\n用户问题：" + str(payload.get("question") or "请评审这套卡组。")},
    ]
    tool_calls = []
    try:
        for _ in range(MAX_STEPS):
            raw = (chat or _http_chat)(messages)
            parsed = _parse_json(raw)
            if isinstance(parsed, dict) and parsed.get("action") == "tool":
                ok, message = schema.validate_tool_request(parsed)
                if not ok:
                    raise AIConfigError("AI_SCHEMA_INVALID", message)
                result = registry.call(str(parsed.get("tool")), parsed.get("args") or {})
                tool_calls.append({"tool": parsed.get("tool"), "ok": result["ok"]})
                messages.append({"role": "assistant", "content": json.dumps(parsed, ensure_ascii=False)})
                messages.append({"role": "user", "content": "工具结果：\n"
                                 + json.dumps(result, ensure_ascii=False)[:16000]})
                continue
            if not isinstance(parsed, dict):
                raise AIConfigError("AI_SCHEMA_INVALID", "最终输出不是对象")
            parsed["tool_calls"] = tool_calls
            _guardrails(parsed)
            return {"status": "ok", "review": parsed, "tool_calls": tool_calls,
                    "evidence_packet": packet}
    except AIConfigError as exc:
        return {"status": "error", "error": {"code": exc.code, "message": str(exc)},
                "tool_calls": tool_calls}
    return {"status": "error", "error": {"code": "AI_MAX_STEPS",
                                          "message": "模型在 %d 步内未给出最终评审" % MAX_STEPS},
            "tool_calls": tool_calls}
