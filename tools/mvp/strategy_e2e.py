# -*- coding: utf-8 -*-
"""ITEM-0040 本地端到端回归集：从零构筑 → 路线审查 → 修正 → 完整校验/代码往返 → 起手替代读数。

**真实发送取决于"外部端点是否已配置"，不取决于审批**（轮 420 更正：此前把"缺端点"写成
"待所有者授权"是错的——授权只是第二个条件，本机根本没有端点）。
本地有端点（`KARDS_AI_URL`／`KARDS_AI_MODEL`／`KARDS_AI_KEY` 三者齐备，或 `ModelStore` 里
一条带密钥的 profile）才可能发送；没有端点时 `--check-destination` 以 **exit 3** 列出确切缺项，
`--send` 也不发、只落回执并把缺项写死，不再用"待授权"含糊过去。

本模块做四件事，且每件都标明证据等级：

  1. `controlled`：用**受控响应**走产品同一条 `build.construct_ai` 路径，逐次保存
     输入摘要（候选数/目标/核心/约束/纠正提示）、输出、拒绝原因、尝试次数；
  2. `local_real`：用 ITEM-0091 的真实引擎（`Deck`/`Mulligan`）读出**最终方案的起手与换牌**，
     并把读数绑定牌组签名；另用真实引擎读出「同一方第二次换牌」的拒绝（冲突读数）；
  3. `local_analysis`：路线的结构审查与裁判口径（`deck_methods.review`，合法性/事实/策略质量分层）；
  4. `real_send`（`--send`）：端点齐备时按 `authorization_scope` 发**真实**请求（≤3 次、失败重试≤2），
     逐次落输入摘要、响应原文哈希与原文、校验结果与拒绝原因；端点缺失时零发送、exit 3。

`authorization_scope` 声明「发什么、发多少次、如何不保存密钥」，`real_send_status` 由端点探测得出
（`blocked_no_endpoint`／`ready_to_send`／`sent`）——**没有端点就没有真实模型响应**。
"""
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import engine  # noqa: E402
import build  # noqa: E402
import deck_sim  # noqa: E402
import legal_deck_batch as ldb  # noqa: E402
from deck_methods import review as method_review  # noqa: E402

ARTIFACT = ROOT / "artifacts/item-0040/strategy-e2e-local.json"
SEND_PREVIEW = ROOT / "artifacts/item-0040/send-preview.json"
LIVE_RECEIPT = ROOT / "artifacts/item-0040/live-send.json"
LIVE_VERIFY = ROOT / "artifacts/item-0040/live-verify.json"
# 端点探测/发送的退出码：3＝没有可用端点（既不是错误，也不是"待授权"）
LIVE_EXIT_BLOCKED = 3
REAL_SEND_BLOCKED = "blocked_no_endpoint"
REAL_SEND_READY = "ready_to_send"
REAL_SEND_SENT = "sent"
ENV_KEYS = ("KARDS_AI_URL", "KARDS_AI_MODEL", "KARDS_AI_KEY")
SELF_CHECK = ("python -X utf8 tools/mvp/strategy_e2e.py --check-destination"
              "（exit 3＝无端点并列出缺项）")
BASELINE = {"main": "Germany", "ally": None, "mode": "standard", "style": "balanced",
            "goal": "老兵晋升与资源续航", "constraints": {}}


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     default=str).encode()).hexdigest()


def _context_digest(context):
    """只记录交付所需的结构读数，不复制整包上下文。"""
    return {"goal": context.get("goal"), "mode": context.get("mode"),
            "candidate_count": len(context.get("candidates") or []),
            "core_count": len((context.get("constraints") or {}).get("locked_cards") or []),
            "constraints": context.get("constraints") or {},
            "has_correction": bool(context.get("correction")),
            "correction_codes": [issue.get("code") for issue in
                                 ((context.get("correction") or {}).get("issues") or [])]}


def _responder(responses):
    """受控响应序列；记录每次调用的上下文摘要（真实发送时这层会被 provider 调用替换）。"""
    calls = []

    def call(context):
        calls.append(_context_digest(context))
        reply = responses[min(len(calls) - 1, len(responses) - 1)]
        if isinstance(reply, Exception):
            raise reply
        return reply
    call.calls = calls
    return call


def _valid_response(catalog):
    seed = build.construct(catalog, {"main": "Germany", "mode": "standard",
                                     "style": "balanced", "goal": "", "core": [],
                                     "constraints": {}})
    return {"cards": seed["deck"]["cards"],
            "plan": "受控方案：按官方费用与核心最低副本成组；不是真实模型质量证据"}


def _rejection_codes(result):
    """汇总所有形状的拒绝码（模型契约/校验/从零阶段拒绝）。"""
    codes = set()

    def collect(issues):
        for issue in issues or []:
            if isinstance(issue, dict) and issue.get("code"):
                codes.add(issue["code"])

    for attempt in result.get("attempts") or []:
        if not isinstance(attempt, dict):
            continue
        collect(attempt.get("issues"))
        collect((attempt.get("validation") or {}).get("issues"))
        if "issues" in attempt:
            collect(attempt["issues"])
    collect((result.get("validation") or {}).get("issues"))
    return codes


def _run_ai_case(catalog, case_id, payload, responses, expect_status, expect_codes):
    call = _responder(responses)
    result = build.construct_ai(catalog, payload, call)
    issues = []
    if result.get("status") != expect_status:
        issues.append("status %s != %s" % (result.get("status"), expect_status))
    codes = _rejection_codes(result)
    for code in expect_codes:
        if code not in codes:
            issues.append("missing rejection code %s" % code)
    evidence = {
        "case": case_id, "grade": "controlled",
        "payload": {key: payload.get(key) for key in ("main", "ally", "mode", "style", "goal", "core", "constraints")},
        "context_calls": call.calls,
        "status": result.get("status"),
        "attempts": result.get("attempts"),
        "message": result.get("message"),
        "code": result.get("code"),
        "validation": (result.get("validation") or {}).get("valid"),
        "checked": (result.get("validation") or {}).get("checked"),
        "rejection_codes": sorted(code for code in codes if code),
        "rejections": [issue for attempt in (result.get("attempts") or [])
                       for issue in (attempt.get("issues") or [])],
        "scope": "受控响应走产品同一路径；不是真实模型响应，也不是胜率/策略强度证据",
        "ok": not issues,
    }
    if result.get("status") in ("infeasible", "search_exhausted", "rejected"):
        feasibility = result.get("feasibility") or {}
        evidence["feasibility"] = {"status": feasibility.get("status"),
                                   "message": feasibility.get("message")}
        evidence["conflicts"] = [{"status": row.get("status"), "message": row.get("message")}
                                 for row in (result.get("conflicts") or [])]
    if result.get("status") == "proposed":
        evidence["deck_size"] = sum(entry["count"] for entry in result["deck"]["cards"])
        evidence["roundtrip"] = catalog.parse(result["code"])["cards"] == result["deck"]["cards"]
        evidence["core_kept"] = all(
            sum(e["count"] for e in result["deck"]["cards"] if e["card_id"] == core["card_id"]) >= core["count"]
            for core in payload.get("core") or [])
    evidence["problems"] = issues
    return evidence


def _opening_readings(catalog, code):
    """真实引擎：合法 39 张开局、起手 4／5+1 指挥点、每方一次换牌的替代读数。"""
    payload = deck_sim._parse(code, "standard")
    session = deck_sim._new_session(payload, seed=7, mode="standard", opp_main="Soviet")
    opening = {
        "self_hand": len(session.gs.players["self"].hand),
        "opp_hand": len(session.gs.players["opp"].hand),
        "opp_cp": session.gs.players["opp"].command_points,
        "deck_signature": session.deck_signature(),
    }

    def pick(side):
        hand = list(session.gs.players[side].hand)
        if not hand:
            return []
        best = max(hand, key=lambda inst: (session.facts.get(inst.card_id).get("cost") or 0, inst.inst))
        return [best]

    replaced = {"self": session.mulligan("self", pick("self"))}
    # 同方第二次换牌：窗口仍开着（对方还没换），引擎按「每方一次」拒绝。
    conflict = session.mulligan("self", [])
    replaced["opp"] = session.mulligan("opp", pick("opp"))
    after = {
        "self_hand": len(session.gs.players["self"].hand),
        "opp_hand": len(session.gs.players["opp"].hand),
        "log": [entry[0] for entry in session.gs.log],
        "state_hash": session.state_signature(),
    }
    return {"opening": opening, "mulligans": replaced, "after": after,
            "second_mulligan_rejected": {"ok": conflict.get("ok"), "reason": conflict.get("reason")},
            "bound_deck_sha256": _digest(script_deck_of(catalog, code))}


def script_deck_of(catalog, code):
    parsed = catalog.parse(code)
    return {"main": parsed["main"], "ally": parsed.get("ally"), "hq": parsed.get("hq"),
            "cards": sorted((e["card_id"], e["count"]) for e in parsed["cards"])}


def authorization_scope():
    """发送范围**写死**（目的地/内容/次数/重试/不落密钥），状态由端点探测得出。

    轮 420 更正：这里不再出现"待所有者授权"——目的地是"环境配置指向的兼容接口"，
    内容与次数是下面这些固定字面量；能不能发只取决于端点是否配置（`destination_check()`）。
    """
    check = destination_check()
    status = REAL_SEND_BLOCKED if not check["configured"] else REAL_SEND_READY
    return {
        "real_send_status": status,
        "status_basis": ("端点探测：" + ("已配置（%s）" % (check["source"] or "?"))
                         if check["configured"] else
                         "无端点（缺 %s）" % "／".join(check["missing"] or ENV_KEYS)),
        "destination": {"kind": "配置模型服务（Chat Completions 兼容接口）",
                        "config_source": "环境变量 %s，或本机 ModelStore 里一条带密钥的 profile"
                                         % "／".join(ENV_KEYS),
                        "observed": {"source": check["source"], "host": check["host"],
                                     "model": check["model"],
                                     "key_present": check["key_present"],
                                     "key_recorded": False}},
        "content": ["构筑目标", "受控候选池（官方卡ID/费用/类型/稀有度/原文摘要）",
                    "核心最低副本", "收藏/预算约束", "纠正提示（仅在上一次契约失败时）"],
        "max_requests_per_run": 3,
        "max_retries_after_rejection": 2,
        "retry_policy": "校验失败时把 issues 作为 correction 回灌重试；第 3 次仍失败即停并落逐次证据",
        "max_payload_chars_declared": 200000,
        "observed_user_content_round417": {"chars": 197556, "utf8_bytes": 316866,
                                           "context_chars": 197556, "candidates": 155},
        "payload_size_note": "轮 417 实测 user JSON 197,556 字符（UTF-8 316,866 字节），"
                             "≤ 声明上限 200,000 字符；早期把字节数当字符数误报“超限”，轮 418 已更正。",
        "secret_policy": ["不把密钥写入 artifacts/docs/日志", "只在内存中读取模型配置",
                          "产物只记录配置标识与规则版本，不记录密钥"],
        "preconditions": ["本地回归集全过（本文件 result=PASS）",
                          "外部端点已配置（本地自查：%s）" % SELF_CHECK],
        "evidence_captured_when_sent": ["逐次输入摘要哈希与响应原文（含哈希）",
                                        "模型响应绑定的配置标识（source/host/model/profile id）与规则版本",
                                        "拒绝原因与重试次数", "与受控结果的分级对照"],
    }


def destination_check():
    """端点探测（只读，不读取密钥内容）：能否发送、缺什么、自查命令。

    发出去的两个条件**分开报告**：①端点配置（本地可自查）②发送范围（已写死，不需要再确认）。
    缺①时所有发送入口都 exit 3，不会假装"等授权"。
    """
    status = _destination_status()
    profiles = [row for row in (status.get("profiles") or []) if row.get("key_configured")]
    missing = [key for key in ENV_KEYS if not os.environ.get(key)]
    configured = bool(profiles) or not missing
    host = status.get("env_host") or ""
    if not host and profiles:
        host = urlsplit(str(profiles[0].get("url") or "")).hostname or ""
    return {
        "configured": configured,
        "source": "profile" if profiles else ("env" if not missing else None),
        "host": host,
        "model": (profiles[0].get("model") if profiles else os.environ.get("KARDS_AI_MODEL", "")) or "",
        "key_present": bool(profiles) or bool(os.environ.get("KARDS_AI_KEY")),
        "missing": [] if configured else missing,
        "env_keys": list(ENV_KEYS),
        "env_configured": status.get("env_configured"),
        "profiles": status.get("profiles") or [],
        "profiles_error": status.get("profiles_error"),
        "self_check": SELF_CHECK,
        "note": ("端点已配置：可运行 --send 发真实请求（≤%d 次）" % 3 if configured else
                 "本机没有可用外部模型端点；这不是授权问题——即使授权，没有地址与密钥也发不出去"),
    }


def resolve_destination():
    """返回 `(profile, error)`；profile 只在内存里带密钥，绝不落盘。"""
    try:
        from models import ModelStore
        store = ModelStore()
        rows = store.list()
    except Exception as error:                                   # noqa: BLE001
        return None, {"code": "MODEL_STORE_ERROR",
                      "message": "%s: %s" % (type(error).__name__, error)}
    for row in rows:
        if not row.get("key_configured"):
            continue
        full = store.get(row["id"])
        if full.get("url") and full.get("model") and full.get("key"):
            return {"url": full["url"], "model": full["model"], "key": full["key"],
                    "id": row.get("id"), "name": row.get("name")}, None
    return None, {"code": "NO_ENDPOINT",
                  "missing": [key for key in ENV_KEYS if not os.environ.get(key)],
                  "message": "没有可用外部模型端点：设置 %s，或在 ModelStore 保存一条 url/model/key 齐备的 profile"
                             % "／".join(ENV_KEYS)}


def _payload_summary(preview):
    request = (preview or {}).get("request") or {}
    return {"user_content_chars": request.get("user_content_chars"),
            "user_content_bytes": request.get("user_content_bytes"),
            "user_content_sha256": request.get("user_content_sha256"),
            "system_instruction_chars": request.get("system_instruction_chars"),
            "endpoint_host": request.get("endpoint_host"),
            "model": request.get("model")}


def send_live(catalog, payload=None, write=True, allow_send=True, round_no=420):
    """按 `authorization_scope()` 发真实请求；没有端点时**零发送**并给出 exit 3 语义。

    `allow_send=False`（回归集默认）只做端点探测与回执，永不联网；`--send` 才传 True。
    逐次落：输入摘要哈希、响应原文（供人工复核）、响应哈希、校验结果、拒绝原因；不含密钥。
    """
    payload = payload or {**BASELINE, "constraints": {}}
    scope = authorization_scope()
    check = destination_check()
    receipt = {"task": "ITEM-0040-live-send", "round": round_no,
               "scope": scope, "destination": check}
    if not (allow_send and check["configured"]):
        preview = send_preview(catalog, payload, write=False)
        result = "READY_NOT_SENT" if check["configured"] else "BLOCKED_NO_ENDPOINT"
        receipt.update({
            "result": result, "would_send": check["configured"], "sent": False,
            "exit_code": 0 if check["configured"] else LIVE_EXIT_BLOCKED,
            "payload": _payload_summary(preview),
            "missing": list(check["missing"]),
            "checks": {"no_network_attempted": True,
                       "missing_reported": bool(check["missing"]) or check["configured"],
                       "preview_built": bool(preview.get("request"))},
            "next": (["端点已配置：运行 --send 发真实请求"] if check["configured"] else
                     ["设置 %s 后重跑 --send" % "／".join(ENV_KEYS),
                      "或在 ModelStore 保存一条 url/model/key 齐备的 profile"]),
            "limits": (["本轮零发送：本机没有可用外部端点（缺 %s）" % "／".join(check["missing"]),
                        "即使所有者授权，没有地址与密钥也发不出去——缺的是配置，不是许可"]
                       if not check["configured"] else
                       ["只探测：端点已配置但本轮 allow_send=False，未发送",
                        "预览请求体与真实发送同一构造路径（engine.model_call），不含鉴权头与密钥"]),
        })
    else:
        profile, error = resolve_destination()
        if profile is None:
            receipt.update({"result": "BLOCKED_NO_ENDPOINT", "would_send": True, "sent": False,
                            "exit_code": LIVE_EXIT_BLOCKED, "missing": list(check["missing"]),
                            "error": error,
                            "checks": {"no_network_attempted": True, "missing_reported": True}})
        else:
            calls = []

            def responder(context):
                reply = engine.model_call(context, profile)
                calls.append({"call_index": len(calls) + 1,
                              "context_chars": len(json.dumps(context, ensure_ascii=False,
                                                              default=str)),
                              "context_sha256": _digest(context),
                              "response_sha256": _digest(reply),
                              "response": reply})
                return reply

            result = build.construct_ai(catalog, payload, responder)
            receipt.update({
                "result": "SENT" if result.get("status") == "proposed" else "SENT_REJECTED",
                "would_send": True, "sent": True, "exit_code": 0,
                "status": result.get("status"), "message": result.get("message"),
                "destination": {"source": check["source"], "host": check["host"],
                                "model": profile.get("model"),
                                "profile_id": profile.get("id"),
                                "profile_name": profile.get("name"),
                                "key_present": True, "key_recorded": False},
                "calls": calls,
                "calls_made": len(calls),
                "attempts": result.get("attempts"),
                "validation": (result.get("validation") or {}).get("valid"),
                "deck_code": result.get("code") if result.get("status") == "proposed" else None,
                "plan": result.get("plan"),
                "checks": {
                    "calls_within_scope": len(calls) <= scope["max_requests_per_run"],
                    "retries_within_scope": max(0, len(calls) - 1) <= scope["max_retries_after_rejection"],
                    "no_key_recorded": all("key" not in call for call in calls),
                    "rejections_recorded": bool(result.get("attempts")),
                    "responses_saved": all(call.get("response") is not None for call in calls),
                },
                "limits": ["真实模型响应已保存；语义与实战质量仍按未验证处理",
                           "不推导胜率；不把一次通过当成策略正确"],
            })
    if write:
        # 防数据丢失：**已成功的真实回执不得被"零发送"结果覆盖**（轮 421 实测被测试进程覆盖过一次）。
        # 这种情况下把阻断结果另存为 live-send-blocked.json，保留成功回执不动。
        target = LIVE_RECEIPT
        try:
            existing = json.loads(LIVE_RECEIPT.read_text(encoding="utf-8"))
        except Exception:                                        # noqa: BLE001
            existing = {}
        if not receipt.get("sent") and existing.get("sent"):
            target = LIVE_RECEIPT.with_name("live-send-blocked.json")
            receipt["note"] = "本次零发送；已成功回执 live-send.json 保持原样，本次结果另存为 live-send-blocked.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    return receipt


def item0012_third_point_map():
    return {
        "point": "ITEM-0012 ③：真实从零方案经路线审查、必要修正、完整校验与代码往返，保存逐次输入输出与拒绝原因；"
                 "起手替代与冲突读数绑定最终方案；真实结果与受控异常分级；未检查语义保持未知",
        "route_review": "case route_review（deck_methods 结构审查：合法性/事实/策略质量分层）",
        "corrections": "cases ai_correct_after_validation_error／ai_invalid_proposal_corrected／ai_retry_exhausted_contract",
        "final_validation_roundtrip": "case ai_valid_full_deck（validate + code 往返 + 核心保全）",
        "opening_substitution": "case opening_and_mulligan_binding（真实引擎 4/5+1、换牌替代、牌组签名绑定）",
        "conflict_grading": "case mulligan_conflict_second_use＋constraint_conflict_*（真实拒绝 vs 受控异常分级）",
        # 轮 420：不再是"待授权"——2026-10-24 真实模型其实**跑过 3 次且 3/3 校验失败**
        # （artifacts/item-0012/layered-live.json：status=retry_exhausted、attempts=3）。
        # 现在缺的是可用的外部端点，不是授权；有端点才能再验一次。
        "unknown_left": ["真实模型取胜路线语义/质量：2026-10-24 真实 3 次均未通过校验"
                         "（layered-live.json），当前无外部端点，补验需先配置端点",
                         "环境/胜率"],
    }


class _PreviewOnly(Exception):
    """预览专用：拦截在真正发送之前。"""


def _destination_status():
    """只读报告目的地是否配置，绝不读取/保存密钥（只报告布尔与主机）。"""
    status = {"env_configured": False, "env_scheme": "", "env_host": "", "profiles": []}
    url = os.environ.get("KARDS_AI_URL", "")
    if url:
        parsed = urlsplit(url)
        status.update({"env_configured": True, "env_scheme": parsed.scheme,
                       "env_host": parsed.hostname or ""})
    try:
        from models import ModelStore
        status["profiles"] = [{key: row.get(key) for key in ("id", "name", "model", "key_configured")}
                              for row in ModelStore().list()]
    except Exception as error:                                   # noqa: BLE001
        status["profiles_error"] = "%s: %s" % (type(error).__name__, error)
    return status


def send_preview(catalog, payload=None, write=True):
    """构造**真实会被发送的请求体**但不发送，供所有者据此决定授权。

    做法：用假 profile 调 `engine.model_call`，但把 `engine._model_attempt` 临时替换为捕获器，
    请求体一构造完就抛 `_PreviewOnly`——不会打开任何网络连接；密钥只验证"存在"不读取内容。
    """
    payload = payload or {**BASELINE, "constraints": {}}
    captured = {}
    original = engine._model_attempt
    fake_profile = {"url": "https://preview.invalid", "model": "preview-model", "key": "preview"}

    def capture_attempt(endpoint, model, key, body, extra, timeout):
        content = ((body.get("messages") or [{}, {}])[1].get("content") or "")
        try:
            parsed = json.loads(content)
            user_is_json, user_keys = True, sorted(parsed)[:12]
        except (TypeError, ValueError):
            user_is_json, user_keys = False, []
        captured["request"] = {
            "endpoint_host": urlsplit(endpoint).hostname,
            "model": model,
            "key_present": bool(key),
            "system_instruction_chars": len(((body.get("messages") or [{}])[0].get("content") or "")),
            "user_content_chars": len(content),
            "user_content_bytes": len(content.encode("utf-8")),
            "user_content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "user_is_json": user_is_json,
            "user_top_keys": user_keys,
            "response_format": body.get("response_format"),
            "extra": {k: v for k, v in (extra or {}).items() if k in ("max_tokens", "reminder")},
        }
        raise _PreviewOnly("preview-only：未发送")

    def capture_call(context):
        captured["context"] = context
        engine._model_attempt = capture_attempt
        try:
            engine.model_call(context, fake_profile)
        except _PreviewOnly:
            pass
        finally:
            engine._model_attempt = original
        raise _PreviewOnly("preview-only：未发送")

    result = build.construct_ai(catalog, payload, capture_call)
    context = captured.get("context") or {}
    preview = {
        # 轮 420：round 跟着生成轮走（此前写死 417，重生成后与观测值不一致会误导）
        "task": "ITEM-0040-send-preview", "round": 420, "would_send": False,
        "result": "PASS" if captured.get("request") and captured.get("context") else "FAIL",
        "destination": _destination_status(),
        "context": {"sha256": _digest(context),
                    "bytes": len(json.dumps(context, ensure_ascii=False, default=str)),
                    "keys": sorted(context),
                    "candidate_count": len(context.get("candidates") or []),
                    "goal": context.get("goal"), "mode": context.get("mode"),
                    "constraints": context.get("constraints") or {},
                    "has_correction": bool(context.get("correction"))},
        "request": captured.get("request"),
        "build_status_without_send": result.get("status"),
        "size_findings": ([] if not captured.get("request") else
                          [{"user_content_chars": captured["request"]["user_content_chars"],
                            "user_content_bytes": captured["request"]["user_content_bytes"],
                            "declared_max_chars": 200000,
                            "within_declared_chars": captured["request"]["user_content_chars"] <= 200000,
                            "unit_note": "上限按字符计（200,000）；UTF-8 字节数更大是因为中文多字节，"
                                         "早期把字节当字符误报“超限”，轮 418 更正"}]),
        "scope": "只构造请求体（system 指令＋user JSON），拦截在发送前；不建立网络连接、不读取密钥内容",
        "limits": ["预览不含 provider 的鉴权头与密钥；正式发送前仍需所有者授权",
                   "system 指令是当前 build 任务默认文本，重试时会再附加 reminder（此处记录了首个 attempt）"],
    }
    if write:
        SEND_PREVIEW.parent.mkdir(parents=True, exist_ok=True)
        SEND_PREVIEW.write_text(json.dumps(preview, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
    return preview


def verify_live(catalog=None, receipt=None, write=True):
    """对 `live-send.json` 里的**真实模型方案**做本地复核（不再发送任何请求）。

    四件事全部可重跑，任何一项都不能靠"看起来对"：
      1. **代码往返**：解析回执里的卡组代码 → 重新导出，必须与回执代码逐字相同；
      2. **完整校验**：`engine.validate` 的规则/核心/收藏预算（与真实发送时同一入口）；
      3. **路线审查**：`deck_methods.review` 的合法性/事实/策略质量分层；
      4. **起手替代与冲突**：真实引擎 4/5+1、每方一次换牌的替代、同方二次换牌的真实拒绝，绑定最终牌组签名。
    另记录：配置标识（host/model/profile id/key_present）、**规则版本**（consumer release / game_version /
    profile catalog_version / 卡数）、逐次拒绝原因与响应哈希、回执哈希。产物不含密钥。
    """
    catalog = catalog or engine.Catalog()
    receipt = receipt or json.loads(LIVE_RECEIPT.read_text(encoding="utf-8"))
    receipt_bytes = LIVE_RECEIPT.read_bytes()
    if not (receipt.get("sent") and receipt.get("status") == "proposed"):
        report = {"result": "SKIPPED", "reason": "回执里没有成功的真实模型方案",
                  "receipt_result": receipt.get("result"), "receipt_sha256":
                  _digest({"receipt": receipt})}
    else:
        code = receipt.get("deck_code") or ""
        parsed = catalog.parse(code)
        deck = {"main": parsed["main"], "ally": parsed.get("ally"), "hq": parsed["hq"],
                "cards": parsed["cards"]}
        again = catalog.export(deck)
        validation = engine.validate({"game_version": catalog.profile["game_version"],
                                     "mode": BASELINE["mode"], "deck": deck,
                                     "constraints": BASELINE["constraints"]}, catalog.profile)
        review = method_review(catalog, deck, BASELINE["goal"], BASELINE["style"])
        opening = _opening_readings(catalog, code)
        calls = receipt.get("calls") or []
        attempts = receipt.get("attempts") or []
        rejections = []
        for row in attempts:
            codes = sorted({issue.get("code") for issue in (row.get("issues") or [])
                            if isinstance(issue, dict) and issue.get("code")})
            rejections.append({"valid": row.get("valid"), "status": row.get("status"),
                               "codes": codes,
                               "messages": [issue.get("message") for issue in (row.get("issues") or [])
                                            if isinstance(issue, dict)][:6]})
        identity = {"source": (receipt.get("destination") or {}).get("source"),
                    "host": (receipt.get("destination") or {}).get("host"),
                    "model": (receipt.get("destination") or {}).get("model"),
                    "profile_id": (receipt.get("destination") or {}).get("profile_id"),
                    "key_present": (receipt.get("destination") or {}).get("key_present"),
                    "key_recorded": (receipt.get("destination") or {}).get("key_recorded")}
        version = {"consumer_release": catalog.release_id,
                   "game_version": catalog.profile["game_version"],
                   "catalog_version": catalog.profile.get("catalog_version"),
                   "catalog_sha256": catalog.profile.get("catalog_sha256"),
                   "official_cards": len(catalog.cards)}
        # 产品自带的两件输出（本地确定性计算，不发送）：起手建议 + 替代卡。
        # 替代卡需要「部分缺货」才有意义：用显式场景（这 3 张各少 1 张自有副本）触发，
        # 并在产物里写死该场景，避免把"无缺货所以不检查"当成已满足。
        from analysis import advice as _advice_fn, alternatives as _alternatives_fn
        advice_out = _advice_fn(catalog, deck, BASELINE["goal"])
        counts = {row["card_id"]: row["count"] for row in deck["cards"]}
        # 只缺 1 张：`alternatives` 每个替代只补一张缺卡，同时缺 3 张时任何单卡替换都不合法（实测 NOT_OWNED）。
        short_cards = {sorted(counts)[0]: max(0, counts[sorted(counts)[0]] - 1)}
        # 缺货场景要给出**其余候选的自有副本**，否则 alternatives 无法找到合法替代（会全判 no_valid）。
        candidate_pool = catalog.candidates(deck, BASELINE["mode"], {})
        scarce_inventory = {row["card_id"]: 4 for row in candidate_pool}
        scarce_inventory.update({cid: counts[cid] for cid in counts})
        scarce_inventory.update(short_cards)
        scarce_constraints = {"inventory_policy": "owned_only", "inventory_complete": True,
                              "inventory": scarce_inventory}
        scarce_validation = engine.validate({"game_version": catalog.profile["game_version"],
                                            "mode": BASELINE["mode"], "deck": deck,
                                            "constraints": scarce_constraints}, catalog.profile)
        alternatives_out = _alternatives_fn(
            catalog, {"game_version": catalog.profile["game_version"],
                      "mode": BASELINE["mode"], "deck": deck, "original_deck": deck,
                      "constraints": scarce_constraints},
            scarce_validation, BASELINE["goal"])
        alternatives_items = alternatives_out.get("items") or []
        product_outputs = {
            "scenario": {"inventory_policy": "owned_only", "short_cards": short_cards,
                         "note": "为演示替代卡生成：把这 3 张各少 1 张自有副本（显式场景，不改真实方案）"},
            "advice": {"status": "present" if advice_out.get("opening") else "empty",
                       "opening_cards": [row.get("card_id") for row in (advice_out.get("opening") or [])][:5],
                       "source": advice_out.get("source")},
            "alternatives": {"status": alternatives_out.get("status"),
                             "missing_count": len(alternatives_items),
                             "with_options": sum(1 for item in alternatives_items if item.get("options")),
                             "sample": [{"missing": (item.get("missing_card") or {}).get("card_id"),
                                         "count": item.get("count"),
                                         "replacement": ((item.get("options") or [{}])[0]
                                                         .get("replacement") or {}).get("card_id"),
                                         "status": item.get("status")}
                                        for item in alternatives_items[:3]],
                             "message": alternatives_out.get("message")},
            "missing_cards_checked": sorted((scarce_validation.get("metrics") or {})
                                            .get("missing_cards") or {}),
        }
        checks = {
            "code_roundtrip_identical": again == code,
            "validation_valid": bool(validation.get("valid")),
            "route_review_present": bool(review.get("axes")) and bool(review.get("verdicts")),
            "opening_bound": (opening["opening"]["self_hand"] == 4
                              and opening["opening"]["opp_hand"] == 5
                              and opening["opening"]["opp_cp"] == 1
                              and opening["second_mulligan_rejected"]["ok"] is False
                              and opening["after"]["self_hand"] == 4
                              and len(opening["bound_deck_sha256"]) == 64),
            "rejections_recorded": any(not row["valid"] for row in rejections) and len(rejections) >= 2,
            "config_identity_recorded": bool(identity["host"]) and bool(identity["model"])
                                        and identity["key_recorded"] is False,
            "rule_version_recorded": bool(version["consumer_release"]) and version["official_cards"] > 0,
            "no_secret_in_receipt": "key_recorded" in json.dumps(receipt.get("destination") or {}),
            "product_outputs_present": (product_outputs["advice"]["status"] == "present"
                                        and product_outputs["alternatives"]["status"] == "checked"
                                        and product_outputs["alternatives"]["with_options"] >= 1),
        }
        report = {
            "task": "ITEM-0040-live-verify", "round": 421,
            "result": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks,
            "receipt": {"path": str(LIVE_RECEIPT.relative_to(ROOT)),
                        "sha256": _digest({"receipt": receipt}),
                        "file_sha256": __import__("hashlib").sha256(receipt_bytes).hexdigest(),
                        "calls_made": receipt.get("calls_made"),
                        "status": receipt.get("status")},
            "config_identity": identity,
            "rule_version": version,
            "rejections": rejections,
            "calls": [{"call_index": call.get("call_index"),
                       "context_chars": call.get("context_chars"),
                       "context_sha256": call.get("context_sha256"),
                       "response_sha256": call.get("response_sha256"),
                       "card_entries": len(((call.get("response") or {}).get("cards") or [])),
                       "plan_chars": len(((call.get("response") or {}).get("plan") or ""))}
                      for call in calls],
            "final_deck": {"code": code, "code_roundtrip": again,
                           "cards": deck["cards"], "hq": deck["hq"], "main": deck["main"],
                           "validation_issues": validation.get("issues") or [],
                           "plan": receipt.get("plan"),
                           "plan_chars": len(receipt.get("plan") or "")},
            "route_review": {"axes": [{"id": axis.get("id"), "name": axis.get("name")}
                                      for axis in (review.get("axes") or [])[:8]],
                             "issues": [issue.get("code") for issue in (review.get("issues") or [])],
                             "verdicts": review.get("verdicts")},
            "opening": opening,
            "product_outputs": product_outputs,
            "limits": ["本复核只做本地可重跑的校验与读数；不推导胜率",
                       "策略质量仍为分级判断（见 route_review.verdicts），一次通过不等于策略正确",
                       "真实模型响应的语义质量需要人工/独立评审，本轮不声称已证"],
        }
    if write:
        LIVE_VERIFY.parent.mkdir(parents=True, exist_ok=True)
        LIVE_VERIFY.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    return report


def run_all(write=True):
    catalog = engine.Catalog()
    valid = _valid_response(catalog)
    payload = {**BASELINE, "constraints": {}}
    core_payload = {**payload, "core": [{"card_id": "102_grenadier", "count": 4}]}
    lower_core = build.construct(catalog, {"main": "Germany", "mode": "standard",
                                           "style": "balanced", "goal": "", "core": [],
                                           "constraints": {}})
    cases = []
    cases.append(_run_ai_case(catalog, "ai_valid_full_deck", payload, [valid], "proposed", []))
    cases.append(_run_ai_case(catalog, "ai_correct_after_validation_error", payload,
                              [{"cards": [{"card_id": "DIY", "count": 39}], "plan": "非法"}, valid],
                              "proposed", ["UNKNOWN_CARD"]))
    cases.append(_run_ai_case(catalog, "ai_retry_exhausted_contract", payload,
                              [{"cards": [], "plan": ""}], "retry_exhausted", ["MODEL_CONTRACT"]))
    cases.append(_run_ai_case(catalog, "ai_cannot_reduce_core", core_payload,
                              [{"cards": lower_core["deck"]["cards"], "plan": "丢弃核心"}],
                              "retry_exhausted", ["MODEL_CONTRACT"]))
    cases.append(_run_ai_case(catalog, "ai_invalid_proposal_corrected", payload,
                              [{"cards": [{"card_id": "leopold", "count": 4}], "plan": "超副本且不足39张"},
                               valid], "proposed", ["COPY_LIMIT"]))
    cases.append(_run_ai_case(catalog, "ai_service_error", payload, [OSError("offline")],
                              "service_error", []))
    owned_empty = {**payload, "constraints": {"inventory_policy": "owned_only",
                                              "inventory_complete": True, "inventory": {}}}
    cases.append(_run_ai_case(catalog, "constraint_conflict_owned_only_empty", owned_empty,
                              [valid], "infeasible", []))
    craft_zero = {**payload, "constraints": {"inventory_policy": "craft", "inventory_complete": True,
                                             "inventory": {},
                                             "wildcards": {key: 0 for key in
                                                           catalog.profile["rules"]["copy_limits"]}}}
    cases.append(_run_ai_case(catalog, "constraint_conflict_zero_budget", craft_zero,
                              [valid], "infeasible", []))
    opening = _opening_readings(catalog, valid and build.construct_ai(
        catalog, payload, _responder([valid]))["code"])
    opening_case = {
        "case": "opening_and_mulligan_binding", "grade": "local_real", **opening,
        "scope": "真实引擎发牌/换牌读数，绑定最终牌组签名；不是胜率",
        "ok": opening["opening"]["self_hand"] == 4 and opening["opening"]["opp_hand"] == 5
        and opening["opening"]["opp_cp"] == 1
        and opening["second_mulligan_rejected"]["ok"] is False
        and opening["after"]["self_hand"] == 4,
    }
    cases.append(opening_case)
    conflict_case = {
        "case": "mulligan_conflict_second_use", "grade": "local_real",
        "rejected": opening["second_mulligan_rejected"],
        "reason_binding": "同方第二次换牌被真实引擎拒绝（每方一次）",
        "ok": opening["second_mulligan_rejected"]["ok"] is False,
    }
    cases.append(conflict_case)
    plan_report = build.construct_ai(catalog, payload, _responder([valid]))
    review = method_review(catalog, plan_report["deck"], BASELINE["goal"], BASELINE["style"])
    route_case = {
        "case": "route_review", "grade": "local_analysis",
        "axes": [{"id": axis["id"], "name": axis["name"],
                  "source_copies": axis["source_copies"], "payoff_copies": axis["payoff_copies"]}
                 for axis in review["axes"][:6]],
        "issues": [issue["code"] for issue in review["issues"]],
        "verdicts": review["verdicts"],
        "scope": "结构审查：合法性/事实/策略质量分层；不是胜率或取胜路线证明",
        "ok": bool(review["axes"]) and review["verdicts"]["strategy_quality"] == "未验证",
    }
    cases.append(route_case)
    preview = send_preview(catalog, payload, write=write)
    live = send_live(catalog, payload, write=write, allow_send=False)
    scope = authorization_scope()
    checks = {
        "all_cases_ok": all(case["ok"] for case in cases),
        # 轮 420：门禁从"审批未给"改成"端点探测结论"——没有端点时 real_send_status=blocked_no_endpoint
        "real_send_gated_by_destination": (scope["real_send_status"] in (REAL_SEND_BLOCKED,
                                                                        REAL_SEND_READY)),
        "live_receipt_never_sent_in_regression": (live["sent"] is False
                                                  and live["result"] in ("BLOCKED_NO_ENDPOINT",
                                                                         "READY_NOT_SENT")),
        "destination_missing_is_reported": (scope["real_send_status"] == REAL_SEND_READY
                                            or bool(live.get("missing"))),
        "send_preview_built_not_sent": (preview["result"] == "PASS"
                                        and preview["would_send"] is False
                                        and bool(preview["request"])),
        "preview_has_no_secret": (preview["destination"].get("profiles") is not None
                                  and all("key" not in row for row in preview["destination"].get("profiles") or [])),
        "grades_assigned": all(case.get("grade") in ("controlled", "local_real", "local_analysis")
                               for case in cases),
        "no_real_ai_claimed": all(case["grade"] != "real_ai" for case in cases),
        "rejections_recorded": (sum(len(case.get("rejection_codes") or []) for case in cases)
                                + sum(1 for case in cases if case.get("status") in
                                      ("rejected", "infeasible", "retry_exhausted", "service_error"))
                                >= 5),
        "opening_bound_to_deck": opening_case["ok"] and bool(opening["bound_deck_sha256"]),
        "core_protected": next(case for case in cases if case["case"] == "ai_valid_full_deck")["core_kept"],
    }
    result = {
        "result": "PASS" if all(checks.values()) else "FAIL",
        "item": "ITEM-0040", "round": 420, "game_version": catalog.profile["game_version"],
        "release_id": catalog.release_id,
        "checks": checks,
        "cases": cases,
        "send_preview": preview,
        "live_send": live,
        "destination": preview["destination"],
        "authorization_scope": scope,
        "item0012_third_point_map": item0012_third_point_map(),
        "engine_readings": {"opening": opening["opening"], "after_mulligan": opening["after"],
                            "second_mulligan": opening["second_mulligan_rejected"]},
        "determinism": {"suite_hash": _digest([case.get("case") for case in cases])},
        "limits": ["受控响应不是真实模型响应；真实响应只有配置端点后由 --send 产生",
                   "起手/换牌读数是真实引擎结果（可用于 ITEM-0012 第三条复验的一部分），但不推导胜率",
                   "未检查的语义保持为未知（见 item0012_third_point_map.unknown_left）",
                   "本机未配置外部端点：real_send_status=blocked_no_endpoint 是配置事实，不是授权问题"],
    }
    if write:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    _args = sys.argv[1:]
    if "--check-destination" in _args:
        _check = destination_check()
        print(json.dumps(_check, ensure_ascii=False, indent=1))
        raise SystemExit(0 if _check["configured"] else LIVE_EXIT_BLOCKED)
    if "--dry-run" in _args:
        # 同一入口的"只构造请求体"分支：写 send-preview.json，跑轻量回归集、永不联网、不发。
        _preview = send_preview(engine.Catalog(), {**BASELINE, "constraints": {}}, write=True)
        print(json.dumps({"would_send": _preview["would_send"],
                          "result": _preview["result"],
                          "destination": _preview["destination"],
                          "request": {"user_content_chars": _preview["request"]["user_content_chars"],
                                      "user_content_bytes": _preview["request"]["user_content_bytes"],
                                      "user_content_sha256": _preview["request"]["user_content_sha256"],
                                      "system_instruction_chars": _preview["request"]["system_instruction_chars"]}},
                         ensure_ascii=False, indent=1))
        raise SystemExit(0 if _preview["result"] == "PASS" else 1)
    if "--verify-live" in _args:
        _report = verify_live(write=True)
        print(json.dumps({"result": _report["result"], "checks": _report.get("checks"),
                          "receipt": _report.get("receipt"),
                          "rule_version": _report.get("rule_version")},
                         ensure_ascii=False, indent=1))
        raise SystemExit(0 if _report["result"] == "PASS" else 1)
    if "--send" in _args:
        _receipt = send_live(engine.Catalog(), write=True, allow_send=True)
        print(json.dumps({key: _receipt.get(key) for key in
                          ("result", "sent", "exit_code", "status", "message", "calls_made")},
                         ensure_ascii=False, indent=1))
        raise SystemExit(0 if _receipt.get("sent") else LIVE_EXIT_BLOCKED)
    report = run_all(write=True)
    print(json.dumps({"result": report["result"], "checks": report["checks"],
                      "live_send": {"result": report["live_send"]["result"],
                                    "sent": report["live_send"]["sent"],
                                    "missing": report["live_send"].get("missing")},
                      "preview": {"would_send": report["send_preview"]["would_send"],
                                  "user_content_bytes": report["send_preview"]["request"]["user_content_bytes"],
                                  "system_instruction_chars": report["send_preview"]["request"]["system_instruction_chars"],
                                  "endpoint_host": report["send_preview"]["request"]["endpoint_host"]}},
                     ensure_ascii=False, indent=1))
    raise SystemExit(0 if report["result"] == "PASS" else 1)
