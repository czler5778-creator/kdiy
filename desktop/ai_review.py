# -*- coding: utf-8 -*-
"""AI review orchestrator (Phase 2).

The model may request a small whitelist of read-only tools. The server executes
them and feeds results back; the model must finish with ``kdiy.ai-review/1``.
No shell, file write, network tool, or prior writeback is allowed.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.ai_review import registry, schema
from tools.ai_review.tools import ToolError, owner_note
from tools.card_analysis import context_notes, context_value, unit_viability

MAX_STEPS = 6
MAX_TOKENS = 8192
PROMPT_VERSION = "ai-review/25"
CACHE_PATH = ROOT / "desktop" / ".ai-review-cache.json"
QUEUE_PATH = ROOT / "desktop" / ".prior-review-queue.json"
OVERLAY_PATH = ROOT / "platform" / "local" / "prior-overlay-v1.json"
CACHE_TTL_SECONDS = 24 * 60 * 60
SYSTEM_PROMPT = """你是 KDIY 的 AI 卡组评审员。只输出 JSON，不要 Markdown 代码围栏。

你可以先请求工具，最多 6 步。工具请求格式：
{"action":"tool","tool":"review_deck","args":{"code":"%%...","mode":"standard","goal":"..."}}

允许的工具：
get_card, search_cards, review_card, review_deck, optimize_deck,
validate_deck, get_deck_signals, get_effect_ast, get_prior_overlay

最终必须输出 kdiy.ai-review/1：
{
 "schema":"kdiy.ai-review/1",
 "status":"ok",
 "verdict":"一句话结论",
 "summary":"3-5 句；至少引用两条证据",
 "confidence":"low|medium|high",
 "evidence":[{"kind":"card|tool","card_id":"...","tool":"...","field":"...","quote":"..."}],
 "proposed_changes":[{"remove":"card_id","add":"card_id","reason":"...","expected_effect":"...","when":"适用环境","keep_when":"保留原卡的条件","validated":false}],
 "alternatives":[{"remove":"card_id","add":"card_id","pros":"...","cons":"...","when":"...","keep_when":"..."}],
 "unverified":[]
}

规则：
1. 不得编造卡 ID、卡文、数值、规则；不确定写进 unverified。
2. 不能预测胜率，不得把结构评级说成胜率。
3. 评分是先验，不是事实；低置信时明确降级。
4. 先验审计只能提案，writeback 必须 false。
5. 换卡建议必须说明代价；未验证时 validated=false。
6. 问题提到候选卡时，先查看 mentioned_cards 或调用 get_card/search_cards；未查询前不得声称卡 ID/卡文不存在。
7. 用户要求具体换卡时，先调用 optimize_deck 获取候选；可以质疑其分数，但必须核对候选卡证据和 validator，证据不足时说明拒绝原因。
8. 任何具体换卡都必须写入 proposed_changes；不要只在 verdict/summary 里写“去掉 X 补 Y”。没有结构化变更就不算可执行建议。
9. 建议增加副本数量前，必须核对 copy_limit；不得建议超过上限的张数。
10. 若你写“没有可靠证据/证据不足/不建议”，proposed_changes 必须为空；不得一边否定一边仍给换卡。
11. 判断资源是否不足时，须同时核对抽牌/回手回收、跳费槽、临时指挥点和预报衍生。`ramp.quality=0` 不能推出“没有资源”；若缺触发率或兑现时机，只说不确定，不笼统称“资源支撑薄”。
12. 换卡建议须在 proposed_changes 填 when 与 keep_when，说明适用环境与保留原卡的条件。未给快攻/慢速等环境时，把取舍写成条件方案，不能称某个替换普遍更优。
13. 高费、油费高、无部署/立即收益的身材件不能仅凭身材或重甲当作慢速合格大件；必须写明空过回合、被解风险和油费。若问题前提是该卡适合慢速，必须指出前提不成立并默认不建议换入，而不是给条件换卡。卡牌数据里的 owner_note 是所有者裁决，优先于理论分。
14. 评价任何 7+ 费单位时，先用 unit_viability 的 cost/operation_cost/immediate_impact/meaningful_effect/tempo_risk/removal_risk 解释它如何立即影响场面；不要只复述 owner_note。纯身材、无立即收益、油费高的大单位在慢速也常空过，默认不推荐换入；有立即效果或正向静态功能的卡要单独说明其功能与代价。owner_note 是约束，不是唯一判据。
15. 评价高费单位还必须结合上下文：看 combo_context 的组合件是否在场/接近成立，看 nation_context 的主国倾向，看卡组里的德国单位数、跳费、回手再部署与闪击来源。组合技成立或接近成立时，不能只凭“高费/纯身材”一刀切，要说明它在组合中的角色、缺口与代价；主国倾向只是先验，不是硬规则。
16. 组合技里的“铺场”必须先看 board_width：单位数、低费单位数、低费占比、铺场产出/群体增益共同决定。ramp/control 卡组即使德国单位数量够，也可能不能稳定铺场（如德澳大跳）；参考卡组里苏澳进攻、日苏、日澳、美苏、苏美快攻属于宽卡组。board_width 是启发式，不是胜负预测。
17. weather.payoff 只统计卡文显式提到天气牌/晴天/降雨/风暴的卡，不是天气价值的前提；预报本身会生成天气，变体收益需局面。优先用 weather_context.variant_utility 的 27 张变体理论值（19 有值/8 缺局面，未校准），不得仅凭 payoff=0 或“天气包不完整”断言天气轴弱；无法定价时写无法判断。
18. PACKAGE_INCOMPLETE 和 ramp.quality=0 是按 primary_role 的归类结果；必须交叉核对 resource_context 的 ramp_slots / temporary_command_points / production_sources。有跳费槽或“生产”牌时，不能写成“没有跳费”；应写成“按主角色归类未识别到跳费启动，但资源证据显示……”。
19. cards[].effect 与 meta_effects.source_template 是卡牌作用的直接证据；primary_role/packages 只是启发式。attack_delta/self_buff/defense_delta 且没有“友方”时是自身强化，不是团队 buff；不得把这种卡当成 buff enabler 或宽场增益件。判断卡牌作用前先读卡文；读不到就写“角色标签可能误分类”，不要补脑。
20. 只输出上面列出的字段；不要输出 dimensions、disagreements、prior_audit、tool_calls。summary 3-5 句；evidence 2-3 条，关键 quote 可到 120 字；proposed_changes 最多 1 条且必须含 when/keep_when；不要复述证据包。总输出控制在 1500 字以内，避免被 max-tokens 截断。
21. 带 derivatives 的卡，删除/替换前必须看 derivatives[].text 与 value。`select_from_deck_top` 是“看卡组顶 N 张选 1 张抽取”，属于过牌/选牌，不是单纯生成；不得把战利品这类产物当“没有过牌价值”。研发链（研发→扩展→合成机油/高级）必须按 derivatives 的递归价值看；合成机油是 0 费下回合 10 指挥点 + 抽 1，不能把 3 费研发当“没有收益/空过”。
22. 如果不存在单一最佳替换，proposed_changes 可以为空，并在 alternatives 给 2-3 个候选；如果已有明确主方案，alternatives 给 1-2 个备选。每个候选必须写 pros/cons/when/keep_when，不能只写“可以换”。没有 optimize_deck 证据时，不得称任一候选“最佳”。
23. “移除本单位，直到下个友方回合开始”是临时回场，不是永久消灭；不得把它当成单位永久损失、空军数量永久减少。评价这类卡要按回场后的持续攻击/站场计算；cards[].temporary_return 是直接标记。
24. 带 `temporary_return` / `recurring_attack` 的单位是回场循环：每回合攻击后离场、下回合回来，可反复攻击和触发。不得按一次性单位估值，也不得用低费拖延牌换掉而不计算持续压力；除非明确说明卡组需要降速/抗快且这是有意的代价。
25. 补牌/资源判断必须把 derivatives 产物里的抽牌/滤牌算进去：如第 46 突击队给“计划”（抽 1）、汉普郡团开发“HX 175 护航队”（抽 2）、第 2 西非旅抽最低费指令。不得只看 `draw_package` 的直接数量就说补牌少；`resource_context.derivative_draw_sources` / `draw_bundle` 是直接证据。
26. 换卡先看角色冗余与速度：慢速德国/前期弱卡组对快环境，低费互动是过渡资源，优先砍高费清场/终端，不要一刀切砍低费去除；只有慢环境或卡组本身快时，才优先砍冗余低费去除。`redundancy_context` 是证据；无论砍哪边都要写清失去什么。**低费互动指 ≤2 费；4 费岛屿防御是防守/过牌，不算低费抗快，换入会抬高曲线，必须写明。**
27. `axis_weighted` 是 G3 的显式幅度筛选分（解场/补牌/跳费），不是胜率；可以引用 score/components/gap 解释结构，但不得把分数写成“更强/胜率更高”。当 removal_copies≥18 且 draw_copies≤6 时，优先补牌；反之补解场。
"""


class AIConfigError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def status():
    url = str(os.environ.get("KDIY_AI_URL") or "").strip()
    key = str(os.environ.get("KDIY_AI_KEY") or "").strip()
    if url and key:
        return {"ok": True, "configured": True, "mode": "direct",
                "model": str(os.environ.get("KDIY_AI_MODEL") or "deepseek-chat"),
                "code": "", "message": ""}
    try:
        from desktop import ai_bridge
        out = ai_bridge.status(str(ROOT))
        if out.get("ok"):
            return {"ok": True, "configured": True, "mode": "dsh",
                    "model": out.get("model"), "code": "", "message": ""}
        return {"ok": False, "configured": False, "mode": "dsh",
                "model": out.get("model"), "code": out.get("code") or "AI_DISABLED",
                "message": out.get("message") or "DSH 未就绪"}
    except Exception as exc:  # noqa: BLE001 - status boundary
        return {"ok": False, "configured": False, "mode": "none",
                "model": "", "code": "AI_DISABLED",
                "message": "%s: %s" % (type(exc).__name__, str(exc)[:200])}


def _dsh_chat(messages):
    from desktop import ai_bridge
    prompt = "\n\n".join("%s: %s" % (item.get("role"), item.get("content"))
                         for item in messages if item.get("role") != "system")
    final = None
    for event in ai_bridge.stream(str(ROOT), prompt, "", {}, MAX_TOKENS,
                                  system_prompt=SYSTEM_PROMPT):
        if event.get("type") == "final":
            final = event
        elif event.get("type") == "error":
            raise AIConfigError(event.get("code") or "AI_CALL_FAILED",
                                event.get("message") or "DSH 调用失败")
    if not final or not final.get("response"):
        raise AIConfigError("AI_CALL_FAILED", "DSH 没有返回文本")
    response = str(final["response"])
    try:
        folder = ROOT / "artifacts" / "ai-review"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "last-model-raw.txt").write_text(response, encoding="utf-8")
        (folder / "last-model-meta.json").write_text(
            json.dumps({"chars": len(response),
                        "finish_reason": final.get("finish_reason") or "",
                        "session_id": final.get("session_id") or ""},
                       ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except OSError:
        pass
    return response


def _model_chat(messages):
    url = str(os.environ.get("KDIY_AI_URL") or "").strip()
    key = str(os.environ.get("KDIY_AI_KEY") or "").strip()
    if url and key:
        return _http_chat(messages)
    return _dsh_chat(messages)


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


def _model_packet(packet):
    """Evidence variant that stays valid JSON under the 24k prompt budget.

    The previous code did ``json.dumps(packet)[:24000]``; after card texts were
    added the packet crossed 24k and the cut landed mid-object. The model then
    received malformed evidence and could return non-JSON. Keep a compact,
    valid packet instead of a byte cut.
    """
    data = copy.deepcopy(packet)
    # resource_context is already prepended as a separate block.
    data.pop("resource_context", None)
    # get_deck_signals duplicates review_deck summary/packages.
    data["get_deck_signals"] = {"ok": True,
                                "data": {"note": "duplicate omitted; use review_deck"}}
    review = (data.get("review_deck") or {}).get("data") or {}
    # context_state duplicates top-level resource/weather/board/nation context.
    review.pop("context_state", None)
    # packages/package_graph and validate_deck/review.validation are duplicates.
    review.pop("packages", None)
    review.pop("validation", None)
    review.pop("top_changes", None)
    for card in review.get("cards") or []:
        roles = card.get("roles") or []
        card["effect"] = str(card.get("effect") or "")[:120]
        if any(role in roles for role in ("pressure", "buff", "ramp", "resource")):
            card["meta_effects"] = [
                {"verb": meta.get("verb"), "source_template": meta.get("source_template")}
                for meta in (card.get("meta_effects") or [])[:6]
            ]
        else:
            card.pop("meta_effects", None)
        card.pop("role_detail", None)
    return data


def _evidence_text(packet):
    text = json.dumps(_model_packet(packet), ensure_ascii=False)
    if len(text) > 24000:
        raise AIConfigError("AI_EVIDENCE_TOO_LARGE",
                            "证据包超过 24000 字符，拒绝发送被截断的 JSON")
    return text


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
    from tools.card_analysis import common
    code = str(payload.get("code") or "").strip()
    mode = str(payload.get("mode") or "standard")
    goal = str(payload.get("goal") or "")
    packet = {"mentioned_cards": []}
    question = str(payload.get("question") or "").casefold()
    if question:
        catalog = common.load_catalog()
        found = sorted((card for card in catalog.cards.values()
                        if len(str(card.get("name") or "")) >= 4
                        and str(card["name"]).casefold() in question),
                       key=lambda card: (-len(card["name"]), card["card_id"]))[:3]
        for card in found:
            result = registry.call("get_card", {"card_id": card["card_id"]})
            if result["ok"]:
                packet["mentioned_cards"].append(result["data"])
    for name, args in (
        ("validate_deck", {"code": code, "mode": mode, "goal": goal}),
        ("review_deck", {"code": code, "mode": mode, "goal": goal}),
        ("get_deck_signals", {"code": code, "mode": mode, "goal": goal}),
        ("get_prior_overlay", {}),
    ):
        result = registry.call(name, args)
        packet[name] = result
        if not result["ok"]:
            raise AIConfigError(result["error"]["code"], result["error"]["message"])
    reviewed = packet["review_deck"]["data"]
    packages = {row.get("axis"): row for row in reviewed.get("packages") or []}
    axes = (reviewed.get("context_state") or {}).get("axes") or {}
    ramp = axes.get("ramp_high") or {}
    weather = axes.get("weather") or {}
    catalog = common.load_catalog()
    deck_counts = (reviewed.get("context_state") or {}).get("deck_counts") or {}
    deck = catalog.parse(code)
    packet["nation_context"] = context_notes.nation_context(deck.get("main"), deck.get("ally"))
    packet["board_width"] = context_notes.board_width_context(deck_counts)
    for card in packet.get("mentioned_cards") or []:
        combo = context_notes.combo_context(card.get("card_id"), deck_counts)
        if combo:
            card["combo_context"] = combo
    reuse = []
    for card_id, count in deck_counts.items():
        card = catalog.cards.get(card_id) or {}
        effect = str(card.get("effect") or "")
        if "友方" in effect and "单位" in effect and ("返回手牌" in effect or "撤退" in effect):
            reuse.append({"card_id": card_id, "count": count, "effect": effect})
    big_units = {}
    for card_id, count in deck_counts.items():
        profile = unit_viability.profile(card_id, deck_counts=deck_counts)
        if profile:
            big_units[card_id] = {"count": count, **profile}
    packet["big_unit_profiles"] = big_units
    cheap_removal = []
    high_cost_core = []
    air_units = []
    for card in reviewed.get("cards") or []:
        roles = card.get("roles") or []
        cost = card.get("cost")
        entry = {"card_id": card.get("card_id"), "name": card.get("name"),
                 "count": card.get("count"), "cost": cost, "type": card.get("type")}
        if "removal" in roles and isinstance(cost, int) and cost <= 2:
            cheap_removal.append(entry)
        if isinstance(cost, int) and cost >= 6 and any(
                role in roles for role in ("removal", "defense", "buff")):
            high_cost_core.append(entry)
        if card.get("type") in ("fighter", "bomber"):
            air_units.append(entry)
    packet["redundancy_context"] = {
        "cheap_removal_copies": sum(int(row["count"] or 1) for row in cheap_removal),
        "cheap_removal_cards": cheap_removal,
        "high_cost_core_cards": high_cost_core,
        "air_unit_cards": air_units,
        "guidance": ("低费去除副本多不等于先砍：慢速德国对快环境先保低费抗快、"
                     "砍高费清场；慢环境才考虑砍冗余低费去除。低费互动指≤2费；"
                     "4费岛屿防御是防守/过牌，不算低费抗快，换入会抬高曲线。"),
    }
    production_sources = []
    for card_id, count in deck_counts.items():
        card = catalog.cards.get(card_id) or {}
        effect = str(card.get("effect") or "")
        if "生产" in effect:
            production_sources.append({
                "card_id": card_id, "count": count, "effect": effect,
                "potential_cp": count,
            })
    derivative_draw = []
    for card in reviewed.get("cards") or []:
        source_id = card.get("card_id")
        source_count = int(card.get("count") or 1)
        for event in card.get("derivatives") or []:
            candidates = []
            if event.get("card_id") and event.get("text"):
                candidates.append((event.get("card_id"), event.get("text")))
            for candidate_id in event.get("candidate_ids") or []:
                candidate_text = str((catalog.cards.get(candidate_id) or {}).get("effect") or "")
                if candidate_text:
                    candidates.append((candidate_id, candidate_text))
            for candidate_id, candidate_text in candidates:
                if "抽" not in candidate_text and "draw" not in candidate_text.lower():
                    continue
                derivative_draw.append({
                    "source_card_id": source_id, "source_count": source_count,
                    "output_card_id": candidate_id,
                    "output_name": (catalog.cards.get(candidate_id) or {}).get("name"),
                    "text": candidate_text[:120],
                    "pool": len(event.get("candidate_ids") or []) > 1,
                })
    weather_summary = (reviewed.get("summary") or {}).get("weather") or {}
    try:
        _, generated_cards = context_value.load()
        variant_rows = [
            context_value.weather_utility(card)
            for card in generated_cards.values()
            if (card.get("source") or {}).get("kind") == "weather_variant"
        ]
        variant_values = [row["value"] for row in variant_rows
                          if isinstance(row.get("value"), (int, float))]
        variant_utility = {
            "total": len(variant_rows),
            "priced": len(variant_values),
            "unpriced": len(variant_rows) - len(variant_values),
            "min": min(variant_values) if variant_values else None,
            "max": max(variant_values) if variant_values else None,
            "mean": round(sum(variant_values) / len(variant_values), 3)
            if variant_values else None,
            "scope": "theoretical_uncalibrated; requires board state",
        }
    except Exception:  # noqa: BLE001 - optional context must not break review
        variant_utility = {"status": "unavailable"}
    packet["weather_context"] = {
        "forecast_cards": weather_summary.get("forecast_cards") or [],
        "forecast": weather_summary.get("forecast"),
        "explicit_payoff": weather_summary.get("payoff"),
        "payoff_scope": weather_summary.get("payoff_scope") or "explicit_text_only",
        "variant_utility": variant_utility,
        "caution": "payoff=0 只表示卡文没有显式提到天气；预报本身会生成天气，不是天气弱",
    }
    ramp_total = sum(int(row.get("count") or 0) for row in ramp.get("direct_supply") or [])
    temp_total = sum(int(row.get("count") or 0) for row in ramp.get("command_points") or [])
    production_total = sum(int(row.get("count") or 0) for row in production_sources)
    packet["resource_context"] = {
        "draw_package": {key: packages.get("draw", {}).get(key)
                         for key in ("count", "status", "quality")},
        "ramp_slots": ramp.get("direct_supply") or [],
        "temporary_command_points": ramp.get("command_points") or [],
        "forecast_sources": weather.get("derivative_sources") or [],
        "production_sources": production_sources,
        "derivative_draw_sources": derivative_draw,
        "draw_bundle": {
            "direct_count": packages.get("draw", {}).get("count"),
            "derivative_source_count": sum(int(row.get("source_count") or 0)
                                          for row in derivative_draw),
            "note": "补牌判断必须加 derivatives 产物里的抽牌/滤牌；如突击队给计划、汉普郡团开发护航队",
        },
        "burst_resource_summary": {
            "ramp_slots": ramp_total,
            "temporary_command_points": temp_total,
            "production_cards": production_total,
            "production_potential_cp": production_total,
            "forecast_sources": sum(int(row.get("count") or 0)
                                    for row in weather.get("derivative_sources") or []),
            "note": "生产牌为 0 费获得 1 指挥点；按张数上限估算，实际看抽到/打出时机",
        },
        "friendly_return_reuse_text_candidates": reuse,
        "labels": {
            "draw_package": "补牌/续航包；status=充足/可用/薄弱",
            "ramp_slots": "永久增加指挥点槽（跳费）",
            "temporary_command_points": "临时指挥点，不是跳费槽",
            "production_sources": "给“生产”的牌；每张生产=0 费获得 1 指挥点",
            "forecast_sources": "预报来源，生成天气衍生牌",
            "friendly_return_reuse_text_candidates": "把友方单位返回手牌/撤退以复用的卡文候选",
        },
        "scope": "structural_evidence_only; timing_and_realized_value_unverified"}
    return packet


def _cache_key(payload):
    material = json.dumps({
        "code": payload.get("code"), "mode": payload.get("mode"),
        "goal": payload.get("goal"), "question": payload.get("question"),
        "model": os.environ.get("KDIY_AI_MODEL") or "deepseek-chat",
        "prompt": PROMPT_VERSION,
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _cache_get(path, key):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    item = (data.get("items") or {}).get(key)
    if not item or time.time() - float(item.get("created") or 0) > CACHE_TTL_SECONDS:
        return None
    return item.get("result")


def _cache_put(path, key, result):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    items = data.get("items") if isinstance(data.get("items"), dict) else {}
    items[key] = {"created": time.time(), "result": result}
    data = {"schema": 1, "items": items}
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                              encoding="utf-8")
    except OSError:
        pass


def _record_prior_audit(review, path=QUEUE_PATH):
    audits = review.get("prior_audit") or []
    if not audits:
        return 0
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {"schema": 1, "items": []}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    existing = {item.get("dedupe") for item in items}
    added = 0
    for audit in audits:
        if audit.get("status") not in ("challenged", "supplemented"):
            continue
        material = json.dumps({"card_id": audit.get("card_id"),
                               "status": audit.get("status"),
                               "evidence": audit.get("evidence"),
                               "proposed": audit.get("proposed_changes")},
                              ensure_ascii=False, sort_keys=True)
        dedupe = hashlib.sha256(material.encode("utf-8")).hexdigest()
        if dedupe in existing:
            continue
        items.append({"dedupe": dedupe, "card_id": audit.get("card_id"),
                      "status": audit.get("status"), "evidence": audit.get("evidence"),
                      "proposed_changes": audit.get("proposed_changes"),
                      "base_prior": audit.get("base_prior"),
                      "ai_reading": audit.get("ai_reading"),
                      "writeback": False, "created": time.time()})
        existing.add(dedupe)
        added += 1
    if added:
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps({"schema": 1, "items": items},
                                             ensure_ascii=False, indent=1) + "\n",
                                  encoding="utf-8")
        except OSError:
            return 0
    return added


def prior_queue(path=QUEUE_PATH, status=None):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"schema": 1, "items": []}
    items = [item for item in (data.get("items") or [])
             if status is None or item.get("decision") == status]
    items.sort(key=lambda item: float(item.get("created") or 0), reverse=True)
    return {"schema": 1, "items": items[:50]}


def decide_prior(audit_id, decision, reason="", path=QUEUE_PATH, reviewer="local"):
    if decision not in ("accepted", "rejected", "pending"):
        raise AIConfigError("INVALID_DECISION", "decision 只能是 accepted/rejected/pending")
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {"schema": 1, "items": []}
    found = None
    for item in data.get("items") or []:
        if item.get("dedupe") == audit_id:
            item["decision"] = decision
            item["decision_reason"] = str(reason or "")[:500]
            item["reviewer"] = str(reviewer or "local")[:80]
            item["decided_at"] = time.time()
            item["writeback"] = False
            found = item
            break
    if not found:
        raise AIConfigError("PRIOR_NOT_FOUND", "找不到先验提案：%s" % audit_id)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                          encoding="utf-8")
    return found


def prior_overlay(path=OVERLAY_PATH):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    return {"schema": 1, "version": data.get("version") or "",
            "updated": data.get("updated") or "", "items": items}


def apply_prior(audit_id, path=QUEUE_PATH, overlay_path=OVERLAY_PATH):
    """Write an accepted proposal to the AI overlay, never to occupancy."""
    queue = prior_queue(path, status="accepted")
    target = next((item for item in queue.get("items") or []
                   if item.get("dedupe") == audit_id), None)
    if not target:
        raise AIConfigError("PRIOR_NOT_ACCEPTED", "提案未 accepted：%s" % audit_id)
    if not target.get("evidence"):
        raise AIConfigError("PRIOR_EVIDENCE_MISSING", "提案缺少证据")
    current = prior_overlay(overlay_path)
    items = [item for item in current.get("items") or []
             if item.get("card_id") != target.get("card_id")]
    items.append({
        "card_id": target.get("card_id"),
        "overlay": {
            "base_prior": target.get("base_prior"),
            "ai_reading": target.get("ai_reading"),
            "proposed_changes": target.get("proposed_changes"),
        },
        "evidence": target.get("evidence"),
        "status": target.get("status"),
        "source_audit": audit_id,
        "accepted_at": target.get("decided_at"),
    })
    version = hashlib.sha256(json.dumps(items, ensure_ascii=False,
                                       sort_keys=True).encode("utf-8")).hexdigest()
    data = {"schema": 1, "version": version, "updated": time.time(),
            "items": items, "history": (current.get("items") or [])}
    Path(overlay_path).parent.mkdir(parents=True, exist_ok=True)
    Path(overlay_path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                                  encoding="utf-8")
    return {"version": version, "card_id": target.get("card_id"),
            "items": len(items), "writeback": "overlay_only",
            "occupancy_modified": False}


def prior_writeback_plan(path=QUEUE_PATH):
    """L3 gate preview: never mutates occupancy; lists what would be required."""
    queue = prior_queue(path, status="accepted")
    items = []
    for item in queue.get("items") or []:
        items.append({
            "card_id": item.get("card_id"),
            "status": item.get("status"),
            "evidence": item.get("evidence"),
            "proposed_changes": item.get("proposed_changes"),
            "base_prior": item.get("base_prior"),
            "ai_reading": item.get("ai_reading"),
            "requirements": ["independent_review", "occupancy_version", "manual_apply"],
        })
    return {"schema": 1, "ready": False, "items": items,
            "writeback": False,
            "note": "L3 写回未启用；当前只生成审核计划，不修改占用数据"}


def _apply_changes(code, mode, goal, changes):
    from tools.card_analysis import common
    catalog = common.load_catalog()
    deck = catalog.parse(code)
    counts = {entry["card_id"]: entry["count"] for entry in deck["cards"]}
    limits = catalog.profile["rules"]["copy_limits"]
    for change in changes:
        remove = str(change.get("remove") or "")
        add = str(change.get("add") or "")
        if not remove or not add:
            raise AIConfigError("AI_CHANGE_INVALID", "换卡缺少 remove/add")
        if remove not in catalog.cards or add not in catalog.cards:
            raise AIConfigError("AI_CHANGE_INVALID", "换卡包含未知卡 ID")
        if counts.get(remove, 0) <= 0:
            raise AIConfigError("AI_CHANGE_INVALID", "要移除的卡不在卡组：%s" % remove)
        limit = limits.get(catalog.cards[add].get("rarity"), 4)
        if counts.get(add, 0) + 1 > limit:
            raise AIConfigError("AI_CHANGE_INVALID", "加入后超过副本上限：%s" % add)
        counts[remove] -= 1
        if counts[remove] <= 0:
            counts.pop(remove)
        counts[add] = counts.get(add, 0) + 1
    new_deck = {"main": deck["main"], "ally": deck["ally"],
                "hq": deck["hq"],
                "cards": [{"card_id": card_id, "count": count}
                          for card_id, count in sorted(counts.items())]}
    new_code = catalog.export(new_deck)
    result = registry.call("validate_deck", {"code": new_code, "mode": mode, "goal": goal})
    if not result["ok"] or not result["data"].get("valid"):
        raise AIConfigError("AI_CHANGE_INVALID", "换卡后卡组不合法")
    return new_code


_RESOURCE_CLAIM_PHRASES = ("资源不足", "资源支撑薄", "资源薄", "缺乏资源",
                            "没有资源", "缺资源", "跳费偏薄", "跳费支撑偏薄",
                            "跳费不足", "跳费薄")
_VAGUE_ENVIRONMENTS = {"任何情况", "任何环境", "任何对局", "所有情况", "所有环境",
                       "所有对局", "普遍适用", "无条件", "无", "不需要", "always",
                       "any", "all"}
_NEGATION_MARKERS = ("不能", "不可", "不应", "不是", "并非", "未曾", "未",
                     "无法", "没有", "不支持")
_STALE_VALIDATION_RE = re.compile(
    r"(未.{0,12}(?:validator|validate_deck)|validated\s*=\s*false|未重新.{0,8}校验)",
    re.IGNORECASE)


def _has_unnegated_claim(text, phrases):
    """A phrase in a negated sentence ("不能断言……普遍更优") is not a claim."""
    for phrase in phrases:
        start = 0
        while True:
            index = text.find(phrase, start)
            if index < 0:
                break
            prefix = text[max(0, index - 12):index]
            if not any(marker in prefix for marker in _NEGATION_MARKERS):
                return True
            start = index + len(phrase)
    return False


def _resource_claim_conflict(text, resource):
    """A blanket shortage claim is unsupported when the packet lists real supply."""
    if not resource or not _has_unnegated_claim(text, _RESOURCE_CLAIM_PHRASES):
        return False
    status = str((resource.get("draw_package") or {}).get("status") or "")
    support = 2 if status == "充足" else 1 if status == "可用" else 0
    for key in ("ramp_slots", "temporary_command_points", "forecast_sources"):
        support += min(2, sum(int(row.get("count") or 0)
                              for row in resource.get(key) or []))
    if resource.get("friendly_return_reuse_text_candidates"):
        support += 1
    return support >= 3


def _vague_environment(value):
    return str(value or "").strip().casefold() in _VAGUE_ENVIRONMENTS


def _has_unnegated_swap_text(text):
    """Text-only *action* ("去掉/补入") is a problem when it is not a refusal.

    ``换成``/``替换`` are deliberately excluded: they also appear in hypotheses
    such as "换成 8 费虎式会砍掉低费交互", which is an argument, not a proposal.
    """
    for match in re.finditer(r"(去掉|删除|补入)", text):
        prefix = text[max(0, match.start() - 12):match.start()]
        if any(marker in prefix for marker in ("不", "没", "未", "无", "并非")):
            continue
        if re.search(r"(张|个|→|->)", text[match.end():match.end() + 30]):
            return True
    return False


def _guardrails(review, code, mode, goal, resource=None, question=""):
    ok, message = schema.validate_final(
        review, require_alternatives=any(token in question for token in
                                         ("换卡", "替换", "改卡", "优化")))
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
    changes = review.get("proposed_changes") or []
    valid_changes = []
    unverified = review.setdefault("unverified", [])
    text = " ".join(str(review.get(field) or "") for field in ("verdict", "summary"))
    if _resource_claim_conflict(text, resource):
        unverified.append("AI 称资源不足，但证据包显示存在抽牌/跳费槽/临时指挥点/预报/"
                          "回手回收资源；该结论未核实")
        review["resource_claim_conflict"] = True
        if str(review.get("confidence") or "").lower() == "high":
            review["confidence"] = "medium"
    if _has_unnegated_claim(text, ("普遍更优", "一定更好", "无论如何都",
                                   "总是更好", "无条件更优")):
        unverified.append("AI 把换卡写成绝对结论；未证明适用于所有对局")
    negative = ("没有可靠证据", "无可靠证据", "证据不足", "不建议", "不应换",
                "无法支持", "会加重", "不推荐")
    if changes and any(phrase in text for phrase in negative):
        unverified.append("AI 文字否定换卡，但结构化输出仍提案；已过滤，避免自相矛盾")
        changes = []
    if not changes and _has_unnegated_swap_text(text):
        unverified.append("AI 文字给出具体换卡，但 proposed_changes 为空；未应用")
    if re.search(r"第\s*[4-9]\s*张", text):
        unverified.append("AI 文字出现第 4 张以上加卡；未经过副本上限校验")
    for change in changes:
        if not str(change.get("when") or "").strip() or not str(change.get("keep_when") or "").strip():
            unverified.append("换卡被过滤：缺少适用环境或保留原卡条件")
            continue
        if _vague_environment(change.get("when")) or _vague_environment(change.get("keep_when")):
            unverified.append("换卡被过滤：适用环境或保留条件过于笼统")
            continue
        context = " ".join(str(change.get(key) or "") for key in
                           ("when", "reason", "expected_effect")) + " " + str(goal or "")
        slow_context = any(token in context for token in
                           ("慢速", "控制", "后期", "终结", "大件"))
        note = owner_note(change.get("add"))
        if note and note.get("verdict") == "not_qualified" and slow_context:
            unverified.append("换卡被过滤：%s 被所有者判定为不适合慢速大件（%s）"
                              % (change.get("add"), note.get("reason") or ""))
            continue
        profile = unit_viability.profile(change.get("add"))
        if profile and profile.get("slow_deck_fit") == "not_qualified" and slow_context:
            unverified.append("换卡被过滤：%s 为高费纯身材单位（%s），不能作为慢速大件"
                              % (change.get("add"), profile.get("reason") or ""))
            continue
        try:
            _apply_changes(code, mode, goal, [change])
            valid_changes.append(change)
        except AIConfigError as exc:
            unverified.append("换卡被过滤：%s（%s）" % (
                str(change.get("remove") or "?") + "→" + str(change.get("add") or "?"),
                str(exc)))
    if valid_changes:
        try:
            after_code = _apply_changes(code, mode, goal, valid_changes)
            for change in valid_changes:
                change["validated"] = True
                change["validation_scope"] = "deck_legality_only"
                change["effect_applicability"] = "not_checked"
            review["after_code"] = after_code
            # The server validated the exported deck even when the model did not.
            # Do not display the model's stale "not validated" caveat as current state.
            review["unverified"] = [item for item in unverified
                                    if not (isinstance(item, str)
                                            and ("未执行改动后的 validate_deck" in item
                                                 or _STALE_VALIDATION_RE.search(item)))]
            review["validation_note"] = "换后卡组已由程序执行 validate_deck；仅校验构筑合法性，未验证效果收益。"
        except AIConfigError as exc:
            unverified.append("组合换卡被过滤：%s" % exc)
            valid_changes = []
    review["proposed_changes"] = valid_changes
    alternatives = review.get("alternatives") or []
    valid_alternatives = []
    for alt in alternatives:
        try:
            _apply_changes(code, mode, goal, [alt])
            alt["validated"] = True
            alt["validation_scope"] = "deck_legality_only"
            alt["applied"] = False
            valid_alternatives.append(alt)
        except AIConfigError as exc:
            unverified.append("备选被过滤：%s→%s（%s）" % (
                str(alt.get("remove") or "?"), str(alt.get("add") or "?"), str(exc)))
    review["alternatives"] = valid_alternatives
    return review


def review(payload, chat: Callable | None = None, use_cache=True, cache_path=None,
           queue_path=None, emit=None, schema_retry=True):
    def notify(event):
        if emit:
            try:
                emit(event)
            except Exception:  # noqa: BLE001 - streaming must not break review
                pass
    code = str(payload.get("code") or "").strip()
    if not code:
        return {"status": "error", "error": {"code": "INVALID_ARGUMENT",
                                             "message": "缺少卡组代码"}}
    notify({"type": "stage", "stage": "start"})
    key = _cache_key(payload)
    cache_file = cache_path or CACHE_PATH
    if use_cache:
        cached = _cache_get(cache_file, key)
        if cached:
            cached["cached"] = True
            notify({"type": "final", "result": cached})
            return cached
    try:
        notify({"type": "stage", "stage": "evidence"})
        packet = _evidence_packet(payload)
        notify({"type": "stage", "stage": "evidence_ready",
                "summary": (packet.get("review_deck") or {}).get("data", {}).get("summary")})
    except AIConfigError as exc:
        return {"status": "error", "error": {"code": exc.code, "message": str(exc)}}
    mode = str(payload.get("mode") or "standard")
    goal = str(payload.get("goal") or "")
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "资源与环境证据：\n"
         + json.dumps(packet["resource_context"], ensure_ascii=False)[:4000]
         + "\n确定性证据包：\n" + _evidence_text(packet)
         + "\n\n用户问题：" + str(payload.get("question") or "请评审这套卡组。")},
    ]
    tool_calls = []
    retries = 0
    try:
        for _ in range(MAX_STEPS):
            notify({"type": "stage", "stage": "model"})
            raw = (chat or _model_chat)(messages)
            try:
                parsed = _parse_json(raw)
                if isinstance(parsed, dict) and parsed.get("action") == "tool":
                    ok, message = schema.validate_tool_request(parsed)
                    if not ok:
                        raise AIConfigError("AI_SCHEMA_INVALID", message)
                    result = registry.call(str(parsed.get("tool")), parsed.get("args") or {})
                    tool_calls.append({"tool": parsed.get("tool"), "ok": result["ok"]})
                    notify({"type": "tool", "tool": parsed.get("tool"), "ok": result["ok"]})
                    messages.append({"role": "assistant", "content": json.dumps(parsed, ensure_ascii=False)})
                    messages.append({"role": "user", "content": "工具结果：\n"
                                     + json.dumps(result, ensure_ascii=False)[:16000]})
                    continue
                if not isinstance(parsed, dict):
                    raise AIConfigError("AI_SCHEMA_INVALID", "最终输出不是对象")
                parsed["tool_calls"] = tool_calls
                _guardrails(parsed, code, mode, goal, resource=packet.get("resource_context"),
                            question=str(payload.get("question") or ""))
            except AIConfigError as exc:
                if retries < 1 and schema_retry and exc.code in ("AI_SCHEMA_INVALID", "AI_EVIDENCE_INVALID"):
                    retries += 1
                    messages.append({"role": "user", "content":
                                     "上一次输出不符合 schema：%s。请只输出合法 JSON，"
                                     "必须包含 schema/status/verdict/summary/confidence/evidence/proposed_changes/prior_audit。"
                                     % exc})
                    continue
                raise
            result = {"status": "ok", "review": parsed, "tool_calls": tool_calls,
                      "evidence_packet": packet}
            _record_prior_audit(parsed, queue_path or QUEUE_PATH)
            if use_cache:
                _cache_put(cache_file, key, result)
            notify({"type": "final", "result": result})
            return result
    except AIConfigError as exc:
        result = {"status": "error", "error": {"code": exc.code, "message": str(exc)},
                  "tool_calls": tool_calls}
        notify({"type": "final", "result": result})
        return result
    result = {"status": "error", "error": {"code": "AI_MAX_STEPS",
                                            "message": "模型在 %d 步内未给出最终评审" % MAX_STEPS},
              "tool_calls": tool_calls}
    notify({"type": "final", "result": result})
    return result


CARD_SYSTEM_PROMPT = """你是 KDIY 的单卡评审员。只输出 JSON，不要 Markdown 代码围栏。

必须输出 kdiy.ai-card-review/1；禁止输出 kdiy.ai-review/1、summary、dimensions 或 proposed_changes。
先按需请求工具，最多 6 步：
{"action":"tool","tool":"get_effect_ast","args":{"card_id":"..."}}

允许工具：
get_card, get_effect_ast, review_card, get_prior_overlay, search_cards

最终输出 kdiy.ai-card-review/1：
{
 "schema":"kdiy.ai-card-review/1",
 "status":"ok",
 "card_id":"...",
 "verdict":"一句话结论",
 "function_reading":"这个效果做什么、何时触发、目标/条件/代价",
 "meta_functions":["draw","removal"],
 "context_fit":"在给定卡组/目标中的适配或不适配",
 "strength_prior":{"band":"...","confidence":"low|medium|high","agreement":"agree|challenge|uncertain","reason":"..."},
 "alternatives":[{"card_id":"...","reason":"..."}],
 "evidence":[{"kind":"card|tool","card_id":"...","tool":"...","field":"...","quote":"..."}],
 "prior_audit":[{"card_id":"...","status":"accepted|challenged|supplemented","base_prior":{},"ai_reading":{},"evidence":[],"proposed_changes":[],"writeback":false,"confidence":"low|medium|high"}],
 "unverified":[],
 "confidence":"low|medium|high"
}

规则：
1. 不编造卡 ID/卡文/数值；不确定写 unverified。
2. 评分是先验；可以质疑，但必须引用证据。
3. 不能预测胜率。
4. prior_audit.writeback 必须 false。
"""


def _card_cache_key(payload):
    material = json.dumps({
        "card_id": payload.get("card_id"), "question": payload.get("question"),
        "deck_code": payload.get("deck_code"), "goal": payload.get("goal"),
        "model": os.environ.get("KDIY_AI_MODEL") or "deepseek-chat",
        "prompt": "ai-card-review/1",
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _card_evidence(card_id):
    packet = {}
    calls = (
        ("get_card", {"card_id": card_id}),
        ("get_effect_ast", {"card_id": card_id}),
        ("review_card", {"card_id": card_id}),
        ("get_prior_overlay", {"card_id": card_id}),
    )
    for name, args in calls:
        result = registry.call(name, args)
        if not result["ok"]:
            raise AIConfigError(result["error"]["code"], result["error"]["message"])
        packet[name] = result
    return packet


def _card_guardrails(review, card_id):
    ok, message = schema.validate_card_final(review)
    if not ok:
        raise AIConfigError("AI_SCHEMA_INVALID", message)
    if review.get("card_id") != card_id:
        raise AIConfigError("AI_CARD_MISMATCH", "评审卡 ID 与请求不一致")
    try:
        catalog = __import__("tools.card_analysis.common", fromlist=["load_catalog"]).load_catalog()
        known = set(catalog.cards)
    except Exception:  # noqa: BLE001
        known = set()
    for item in review.get("evidence") or []:
        cid = item.get("card_id")
        if cid and known and cid not in known:
            raise AIConfigError("AI_EVIDENCE_INVALID", "引用不存在卡牌：%s" % cid)
    for alt in review.get("alternatives") or []:
        cid = alt.get("card_id")
        if cid and known and cid not in known:
            raise AIConfigError("AI_CARD_MISMATCH", "替代卡不存在：%s" % cid)
    for audit in review.get("prior_audit") or []:
        if audit.get("writeback") is not False:
            raise AIConfigError("AI_WRITEBACK_DENIED", "prior_audit.writeback 必须为 false")
    return review


def _normalize_card_review(payload, card_id):
    if not isinstance(payload, dict) or payload.get("schema") == "kdiy.ai-card-review/1":
        return payload
    if payload.get("schema") != "kdiy.ai-review/1":
        return payload
    dims = payload.get("dimensions") or {}
    return {
        "schema": "kdiy.ai-card-review/1",
        "status": "ok",
        "card_id": card_id,
        "verdict": payload.get("verdict") or "",
        "function_reading": payload.get("summary") or "",
        "meta_functions": [],
        "context_fit": str(dims.get("deck_fit") or dims.get("card_role") or ""),
        "strength_prior": {
            "band": str(dims.get("cost_efficiency") or "未校准"),
            "confidence": payload.get("confidence") or "low",
            "agreement": "uncertain",
            "reason": "模型按卡组 schema 输出，服务端归一化为单卡 schema",
        },
        "alternatives": [],
        "evidence": payload.get("evidence") or [],
        "prior_audit": payload.get("prior_audit") or [],
        "unverified": payload.get("unverified") or [],
        "confidence": payload.get("confidence") or "low",
    }


def review_card(payload, chat: Callable | None = None, use_cache=True, cache_path=None,
                queue_path=None, emit=None, schema_retry=True):
    card_id = str(payload.get("card_id") or "").strip()
    if not card_id:
        return {"status": "error", "error": {"code": "INVALID_ARGUMENT",
                                             "message": "缺少 card_id"}}

    def notify(event):
        if emit:
            try:
                emit(event)
            except Exception:  # noqa: BLE001
                pass

    notify({"type": "stage", "stage": "start"})
    key = _card_cache_key(payload)
    cache_file = cache_path or CACHE_PATH
    if use_cache:
        cached = _cache_get(cache_file, key)
        if cached:
            cached["cached"] = True
            notify({"type": "final", "result": cached})
            return cached
    try:
        notify({"type": "stage", "stage": "evidence"})
        packet = _card_evidence(card_id)
    except AIConfigError as exc:
        return {"status": "error", "error": {"code": exc.code, "message": str(exc)}}
    messages = [
        {"role": "system", "content": CARD_SYSTEM_PROMPT},
        {"role": "user", "content": "卡牌证据：\n" + json.dumps(packet, ensure_ascii=False)[:24000]
         + "\n\n用户问题：" + str(payload.get("question") or "请解读这张卡在给定卡组中的功能。")},
    ]
    tool_calls = []
    retries = 0
    try:
        for _ in range(MAX_STEPS):
            notify({"type": "stage", "stage": "model"})
            raw = (chat or _model_chat)(messages)
            try:
                parsed = _parse_json(raw)
                if isinstance(parsed, dict) and parsed.get("action") == "tool":
                    ok, message = schema.validate_tool_request(parsed)
                    if not ok:
                        raise AIConfigError("AI_SCHEMA_INVALID", message)
                    result = registry.call(str(parsed.get("tool")), parsed.get("args") or {})
                    tool_calls.append({"tool": parsed.get("tool"), "ok": result["ok"]})
                    notify({"type": "tool", "tool": parsed.get("tool"), "ok": result["ok"]})
                    messages.append({"role": "assistant",
                                     "content": json.dumps(parsed, ensure_ascii=False)})
                    messages.append({"role": "user", "content": "工具结果：\n"
                                     + json.dumps(result, ensure_ascii=False)[:16000]})
                    continue
                if not isinstance(parsed, dict):
                    raise AIConfigError("AI_SCHEMA_INVALID", "最终输出不是对象")
                parsed = _normalize_card_review(parsed, card_id)
                parsed["tool_calls"] = tool_calls
                _card_guardrails(parsed, card_id)
            except AIConfigError as exc:
                if retries < 1 and schema_retry and exc.code in (
                        "AI_SCHEMA_INVALID", "AI_EVIDENCE_INVALID", "AI_CARD_MISMATCH"):
                    retries += 1
                    messages.append({"role": "user", "content":
                                     "上一次输出不符合 card schema：%s。请只输出 kdiy.ai-card-review/1 合法 JSON。"
                                     % exc})
                    continue
                raise
            result = {"status": "ok", "review": parsed, "tool_calls": tool_calls,
                      "evidence_packet": packet}
            _record_prior_audit(parsed, queue_path or QUEUE_PATH)
            if use_cache:
                _cache_put(cache_file, key, result)
            notify({"type": "final", "result": result})
            return result
    except AIConfigError as exc:
        result = {"status": "error", "error": {"code": exc.code, "message": str(exc)},
                  "tool_calls": tool_calls}
        notify({"type": "final", "result": result})
        return result
    result = {"status": "error", "error": {"code": "AI_MAX_STEPS",
                                            "message": "模型在 %d 步内未给出卡牌评审" % MAX_STEPS},
              "tool_calls": tool_calls}
    notify({"type": "final", "result": result})
    return result


FOLLOWUP_SYSTEM_PROMPT = """你是 KDIY 的 AI 评审助手。用户已经拿到一份卡组评审，现在追问。
只输出 JSON，不要 Markdown 代码围栏。

可以用工具核对证据，最多 4 步：
{"action":"tool","tool":"get_card","args":{"card_id":"..."}}

最终输出 kdiy.ai-followup/1：
{
 "schema":"kdiy.ai-followup/1",
 "status":"ok",
 "answer":"直接回答追问，2-6 句",
 "evidence":[{"kind":"card|tool","card_id":"...","tool":"...","field":"...","quote":"..."}],
 "confidence":"low|medium|high",
 "unverified":[]
}

规则：
- 不编造卡 ID/卡文/数值；
- 不预测胜率；
- 不自动改卡组；
- 不确定写 unverified。
"""


def _followup_cache_key(payload):
    material = json.dumps({
        "code": payload.get("code"), "question": payload.get("question"),
        "prior": (payload.get("review") or {}).get("verdict"),
        "prompt": "ai-followup/1",
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _normalize_followup(payload):
    if not isinstance(payload, dict) or payload.get("schema") == "kdiy.ai-followup/1":
        return payload
    answer = payload.get("answer") or payload.get("summary") or payload.get("verdict")
    if not answer:
        return payload
    return {
        "schema": "kdiy.ai-followup/1", "status": "ok",
        "answer": str(answer),
        "evidence": payload.get("evidence") or [],
        "confidence": payload.get("confidence") or "low",
        "unverified": payload.get("unverified") or [],
    }


def followup(payload, chat: Callable | None = None, use_cache=True, cache_path=None,
             emit=None):
    code = str(payload.get("code") or "").strip()
    question = str(payload.get("question") or "").strip()
    if not code or not question:
        return {"status": "error", "error": {"code": "INVALID_ARGUMENT",
                                             "message": "缺少 code/question"}}

    def notify(event):
        if emit:
            try:
                emit(event)
            except Exception:  # noqa: BLE001
                pass

    notify({"type": "stage", "stage": "start"})
    key = _followup_cache_key(payload)
    cache_file = cache_path or CACHE_PATH
    if use_cache:
        cached = _cache_get(cache_file, key)
        if cached:
            cached["cached"] = True
            notify({"type": "final", "result": cached})
            return cached
    try:
        notify({"type": "stage", "stage": "evidence"})
        packet = _evidence_packet({"code": code, "mode": payload.get("mode"),
                                   "goal": payload.get("goal")})
    except AIConfigError as exc:
        return {"status": "error", "error": {"code": exc.code, "message": str(exc)}}
    prior = payload.get("review") or {}
    messages = [
        {"role": "system", "content": FOLLOWUP_SYSTEM_PROMPT},
        {"role": "user", "content": "卡组证据：\n"
         + json.dumps(packet, ensure_ascii=False)[:16000]
         + "\n\n上一次评审：\n" + json.dumps({
             "verdict": prior.get("verdict"), "summary": prior.get("summary"),
             "confidence": prior.get("confidence"),
             "unverified": prior.get("unverified"),
         }, ensure_ascii=False)[:5000]
         + "\n\n用户追问：" + question},
    ]
    tool_calls = []
    try:
        for _ in range(MAX_STEPS):
            notify({"type": "stage", "stage": "model"})
            raw = (chat or _model_chat)(messages)
            parsed = _parse_json(raw)
            if isinstance(parsed, dict) and parsed.get("action") == "tool":
                ok, message = schema.validate_tool_request(parsed)
                if not ok:
                    raise AIConfigError("AI_SCHEMA_INVALID", message)
                result = registry.call(str(parsed.get("tool")), parsed.get("args") or {})
                tool_calls.append({"tool": parsed.get("tool"), "ok": result["ok"]})
                notify({"type": "tool", "tool": parsed.get("tool"), "ok": result["ok"]})
                messages.append({"role": "assistant",
                                 "content": json.dumps(parsed, ensure_ascii=False)})
                messages.append({"role": "user", "content": "工具结果：\n"
                                 + json.dumps(result, ensure_ascii=False)[:16000]})
                continue
            if not isinstance(parsed, dict):
                raise AIConfigError("AI_SCHEMA_INVALID", "最终输出不是对象")
            parsed = _normalize_followup(parsed)
            ok, message = schema.validate_followup(parsed)
            if not ok:
                raise AIConfigError("AI_SCHEMA_INVALID", message)
            parsed["tool_calls"] = tool_calls
            result = {"status": "ok", "followup": parsed, "tool_calls": tool_calls}
            if use_cache:
                _cache_put(cache_file, key, result)
            notify({"type": "final", "result": result})
            return result
    except AIConfigError as exc:
        result = {"status": "error", "error": {"code": exc.code, "message": str(exc)},
                  "tool_calls": tool_calls}
        notify({"type": "final", "result": result})
        return result
    result = {"status": "error", "error": {"code": "AI_MAX_STEPS",
                                            "message": "模型在 %d 步内未给出追问回答" % MAX_STEPS},
              "tool_calls": tool_calls}
    notify({"type": "final", "result": result})
    return result


def card_followup(payload, chat: Callable | None = None, use_cache=True,
                  cache_path=None, emit=None):
    card_id = str(payload.get("card_id") or "").strip()
    question = str(payload.get("question") or "").strip()
    if not card_id or not question:
        return {"status": "error", "error": {"code": "INVALID_ARGUMENT",
                                             "message": "缺少 card_id/question"}}

    def notify(event):
        if emit:
            try:
                emit(event)
            except Exception:  # noqa: BLE001
                pass

    key = hashlib.sha256(json.dumps({
        "card_id": card_id, "question": question,
        "prior": (payload.get("review") or {}).get("verdict"),
        "prompt": "ai-card-followup/1",
    }, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    cache_file = cache_path or CACHE_PATH
    if use_cache:
        cached = _cache_get(cache_file, key)
        if cached:
            cached["cached"] = True
            notify({"type": "final", "result": cached})
            return cached
    try:
        packet = _card_evidence(card_id)
    except AIConfigError as exc:
        return {"status": "error", "error": {"code": exc.code, "message": str(exc)}}
    prior = payload.get("review") or {}
    messages = [
        {"role": "system", "content": FOLLOWUP_SYSTEM_PROMPT},
        {"role": "user", "content": "卡牌证据：\n"
         + json.dumps(packet, ensure_ascii=False)[:16000]
         + "\n\n上一次单卡评审：\n" + json.dumps({
             "verdict": prior.get("verdict"), "function_reading": prior.get("function_reading"),
             "confidence": prior.get("confidence"), "unverified": prior.get("unverified"),
         }, ensure_ascii=False)[:5000] + "\n\n用户追问：" + question},
    ]
    tool_calls = []
    try:
        for _ in range(MAX_STEPS):
            raw = (chat or _model_chat)(messages)
            parsed = _parse_json(raw)
            if isinstance(parsed, dict) and parsed.get("action") == "tool":
                ok, message = schema.validate_tool_request(parsed)
                if not ok:
                    raise AIConfigError("AI_SCHEMA_INVALID", message)
                result = registry.call(str(parsed.get("tool")), parsed.get("args") or {})
                tool_calls.append({"tool": parsed.get("tool"), "ok": result["ok"]})
                notify({"type": "tool", "tool": parsed.get("tool"), "ok": result["ok"]})
                messages.append({"role": "assistant",
                                 "content": json.dumps(parsed, ensure_ascii=False)})
                messages.append({"role": "user", "content": "工具结果：\n"
                                 + json.dumps(result, ensure_ascii=False)[:16000]})
                continue
            if not isinstance(parsed, dict):
                raise AIConfigError("AI_SCHEMA_INVALID", "最终输出不是对象")
            parsed = _normalize_followup(parsed)
            ok, message = schema.validate_followup(parsed)
            if not ok:
                raise AIConfigError("AI_SCHEMA_INVALID", message)
            parsed["tool_calls"] = tool_calls
            result = {"status": "ok", "followup": parsed, "tool_calls": tool_calls}
            if use_cache:
                _cache_put(cache_file, key, result)
            notify({"type": "final", "result": result})
            return result
    except AIConfigError as exc:
        result = {"status": "error", "error": {"code": exc.code, "message": str(exc)},
                  "tool_calls": tool_calls}
        notify({"type": "final", "result": result})
        return result
    result = {"status": "error", "error": {"code": "AI_MAX_STEPS",
                                            "message": "模型在 %d 步内未给出卡牌追问" % MAX_STEPS},
              "tool_calls": tool_calls}
    notify({"type": "final", "result": result})
    return result
