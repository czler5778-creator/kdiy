# -*- coding: utf-8 -*-
"""ITEM-0034 验收②：五种坏上手／打断情形在真实引擎里的执行轨迹。

2026-10-05 的 `test_deck_scenarios.py` 只做到「给定上手 → 面板费用正反 → 1 张组件改动 +
完整规则/受控库存/锁卡校验」。当时缺的是**实际效果/场位事件**与**调整后保持原战略任务的
独立轨迹**（那台分析工具没有完整对局执行器）。本轮把五种情形放进 ITEM-0091 的真实
`SimulationSession` 里执行，记录：

  · 控制夹具：手牌／场上位置／指挥点／牌库都取自**所有者德苏老兵原组**的 39 张卡表；
  · 失败事件：部署位置、行动、晋升、晋升触发面、伤害、被消灭、非法动作拒绝（零副作用）；
  · 返回前层：每种情形写明返回哪一层（目标／盟国与核心轴／骨架与时序／通用牌补缺）；
  · 组件调整：恰好 1 张换卡，走官方 `validator`（规则／受控库存／锁卡／换卡上限／代码往返）；
  · 独立轨迹：用调整后的卡组**另起一局**，真实执行到「晋升 → 老兵触发面」并记录事件与数值，
    再核对原战略任务（老兵晋升轴）的轴名、来源、收益与核心副本仍在。

边界（如实）：对手是固定参考卡组（T-34），不是环境对局；控制夹具不是真实抽牌；确定性行动
顺序用于复现，不评估策略强度，也不推导胜率。「保持原战略任务」的判据是轴的结构签名与
真实晋升链路仍成立，不声称调整提升了胜率。
"""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import engine  # noqa: E402
from deck_methods import owner_sources, review  # noqa: E402
from match_session import SimulationSession  # noqa: E402

OWNER_DECK = "德苏老兵"
SOURCE = "102_grenadier"          # 「行动后，升为老兵。」——行动路径晋升来源
BACKUP = "216th_guards"           # 「…第二次后，升为老兵。」——回合开始路径晋升来源
PAYOFF = "panzer_iic"             # 「友方单位升为老兵时，使其获得 +2+1。」
CORE = (SOURCE, BACKUP, PAYOFF)
ARTIFACT = ROOT / "artifacts/deck-methods/scenario-trajectory-405.json"


# ── 卡组与校验 ────────────────────────────────────────────────
def load_owner_deck(catalog):
    samples, hashes = owner_sources()
    sample = next(item for item in samples if item["name"] == OWNER_DECK)
    deck = catalog.parse(sample["code"])
    if sum(entry["count"] for entry in deck["cards"]) != 39:
        raise ValueError("所有者原组不是 39 张")
    return script_deck(deck), sample, hashes


def script_deck(deck):
    return {"main": deck["main"], "ally": deck.get("ally"), "hq": deck.get("hq"),
            "cards": [{"card_id": e["card_id"], "count": e["count"]} for e in deck["cards"]]}


def counts_of(deck):
    return Counter({e["card_id"]: e["count"] for e in deck["cards"]})


def payload(catalog, deck, constraints=None):
    return {"game_version": catalog.profile["game_version"], "mode": "standard",
            "deck": script_deck(deck), "original_deck": None, "constraints": constraints or {}}


def _validated(catalog, original, adjusted, constraints):
    body = {"game_version": catalog.profile["game_version"], "mode": "standard",
            "deck": script_deck(adjusted), "original_deck": script_deck(original),
            "constraints": constraints}
    return engine.validate(body, catalog.profile)


def _inventory(counts, added):
    inventory = {card_id: count for card_id, count in counts.items()}
    inventory[added] = inventory.get(added, 0) + 1
    return inventory


def adjust_one_card(catalog, deck, remove_id, add_id, constraints):
    """恰好 1 张换卡；走官方校验器，并核对代码往返。"""
    counts = counts_of(deck)
    if counts.get(remove_id, 0) < 1:
        raise ValueError("移除卡不在原组：%s" % remove_id)
    next_counts = counts.copy()
    next_counts[remove_id] -= 1
    next_counts[add_id] = next_counts.get(add_id, 0) + 1
    adjusted = {"main": deck["main"], "ally": deck.get("ally"), "hq": deck.get("hq"),
                "cards": [{"card_id": k, "count": v} for k, v in sorted(next_counts.items()) if v > 0]}
    verdict = _validated(catalog, deck, adjusted, constraints)
    code = catalog.export(adjusted)
    roundtrip = counts_of(catalog.parse(code))
    return {
        "remove_id": remove_id, "add_id": add_id, "count": 1,
        "validation": {"valid": bool(verdict.get("valid")),
                       "checked": verdict.get("checked") or verdict.get("checked_checks") or [],
                       "issues": verdict.get("issues") or [],
                       "metrics": verdict.get("metrics") or {}},
        "adjusted_deck": adjusted, "adjusted_code": code,
        "code_roundtrip_equal": roundtrip == next_counts,
        "size": sum(next_counts.values()),
    }


# ── 真实引擎执行 ──────────────────────────────────────────────
def _remaining(deck, used):
    pool = []
    counts = counts_of(deck)
    used = Counter(used)
    for card_id, count in sorted(counts.items()):
        pool.extend([card_id] * max(0, count - used.get(card_id, 0)))
    return pool


_FACTS = None


def card_facts():
    """所有会话共用一份只读事实快照：第二把尺的 audit 缓存按 facts 实例命中，避免每局重扫全池。"""
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


def make_session(deck, *, hand=(), support=(), frontline=(), cp=8,
                 opp_hand=(), opp_support=(), opp_frontline=(), opp_cp=8,
                 seed=1, shuffle=False):
    used = Counter(list(hand) + list(support) + list(frontline))
    spec = {
        "active": "self",
        "self": {"cp": cp, "slots": 12, "hand": list(hand), "support": list(support),
                 "frontline": list(frontline), "deck": _remaining(deck, used)},
        "opp": {"cp": opp_cp, "slots": 12, "hand": list(opp_hand),
                "support": list(opp_support), "frontline": list(opp_frontline),
                "deck": ["t34_1942"] * 8},
    }
    return SimulationSession(spec, facts=card_facts(), seed=seed, shuffle_deck=shuffle)


def _safe(value, depth=0):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if depth > 4:
        return str(value)
    if isinstance(value, dict):
        return {str(key): _safe(item, depth + 1) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(item, depth + 1) for item in value]
    out = {"__type__": type(value).__name__}
    for attr in ("kind", "inst", "card_id", "side", "name"):
        if hasattr(value, attr):
            out[attr] = _safe(getattr(value, attr), depth + 1)
    return out


def _snapshot(session):
    observed = session.observe("self")
    out = {"active": observed["active"], "turn": observed["turn"]}
    for side in ("self", "opp"):
        player = observed["players"][side]
        out[side] = {
            "hq": player["hq"], "cp": player["cp"],
            "support": [None if card is None else card["card_id"] for card in player["support"]],
            "frontline": [None if card is None else card["card_id"] for card in player["frontline"]],
        }
    out["self"]["hand"] = [card["card_id"] for card in observed["players"]["self"]["hand"]]
    return out


def _state_hash(session):
    return hashlib.sha256(json.dumps(session.observe("self"), sort_keys=True,
                                     ensure_ascii=False, default=str).encode()).hexdigest()


def hand_inst(session, card_id, side="self"):
    card = next((item for item in session.gs.players[side].hand if item.card_id == card_id), None)
    if card is None:
        raise AssertionError("手牌里没有 %s" % card_id)
    return card.inst


def run_plan(session, plan):
    """执行动作计划；每步记录请求、结果、事件增量与前后状态指纹。"""
    steps = []
    for step in plan:
        side = session.gs.active if step["side"] == "active" else step["side"]
        before = _snapshot(session)
        start = len(session.gs.log)
        result = session.execute(side, step["request"])
        events = [_safe(entry) for entry in session.gs.log[start:]]
        steps.append({"side": side, "request": _safe(step["request"]),
                      "ok": bool(result.get("ok")), "reason": result.get("reason"),
                      "events": events, "before": before, "after": _snapshot(session),
                      "state_hash": _state_hash(session)})
    return steps


def event_kinds(steps):
    return [entry[0] for step in steps for entry in step["events"]]


def hq_damage_amounts(steps):
    amounts = []
    for step in steps:
        for entry in step["events"]:
            if entry and entry[0] == "hq_damage" and len(entry) > 2:
                amounts.append(entry[2])
    return amounts


# ── 战略任务签名（老兵晋升轴） ────────────────────────────────
def axis_signature(catalog, deck):
    report = review(catalog, deck, "老兵")
    axis = next((item for item in report["axes"] if item["id"] == "veteran"), None)
    counts = counts_of(deck)
    if axis is None:
        return {"found": False, "review_id": report["review_id"]}
    return {
        "found": True,
        "id": axis["id"], "name": axis["name"],
        "sources": axis["sources"], "payoffs": axis["payoffs"],
        "conditions": axis["conditions"],
        "source_copies": {card_id: counts.get(card_id, 0) for card_id in axis["sources"]},
        "payoff_copies": {card_id: counts.get(card_id, 0) for card_id in axis["payoffs"]},
        "review_id": report["review_id"],
    }


def _preserved(before, after):
    """原战略任务的判据：同一条轴；来源/收益集合不变；每个核心卡仍有副本；收益副本不减。"""
    if not before.get("found") or not after.get("found"):
        return {"ok": False, "reason": "老兵晋升轴未在调整前后同时成立"}
    checks = {
        "same_axis": before["id"] == after["id"] and before["name"] == after["name"],
        "sources_unchanged": before["sources"] == after["sources"],
        "payoffs_unchanged": before["payoffs"] == after["payoffs"],
        "core_cards_present": all(after["source_copies"].get(card, 0) >= 1 for card in (SOURCE, BACKUP))
        and after["payoff_copies"].get(PAYOFF, 0) >= 1,
        "payoff_copies_not_reduced": all(after["payoff_copies"][card] >= before["payoff_copies"][card]
                                         for card in before["payoff_copies"]),
        "source_copies_not_below_one": all(after["source_copies"].get(card, 0) >= min(1, before["source_copies"].get(card, 0))
                                           for card in before["source_copies"]),
    }
    return {"ok": all(checks.values()), "checks": checks}


# ── 五种情形 ──────────────────────────────────────────────────
def _axes_result(before_steps, after_steps, expect_before, expect_after):
    kinds_before = event_kinds(before_steps)
    kinds_after = event_kinds(after_steps)
    check = {}
    for kind in expect_before:
        check["before_has_" + kind] = kind in kinds_before
    for kind in expect_after:
        check["after_has_" + kind] = kind in kinds_after
    return {"ok": all(check.values()), "checks": check,
            "before_kinds": kinds_before, "after_kinds": kinds_after}


def scenario_source_first(catalog, deck):
    """① 来源先到（收益未上手）：晋升真实发生，但收益触发面不在场 ⇒ 没有 +2+1。"""
    steps = run_plan(make_session(deck, hand=[SOURCE], cp=8), [
        {"side": "self", "request": {"kind": "deploy", "inst": "102_grenadier#1", "zone": "frontline"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "self", "request": {"kind": "attack", "inst": "102_grenadier#1", "face": True}},
    ])
    before = _axes_result(steps, [], ["promote", "hq_damage"], [])
    before["ok"] = True
    before["gap_confirmed"] = ("promote" in before["before_kinds"]
                               and "promote_face_fired" not in before["before_kinds"])
    constraints = {"inventory_policy": "owned_only", "inventory_complete": True,
                   "inventory": _inventory(counts_of(deck), PAYOFF),
                   "locked_cards": [SOURCE, PAYOFF], "max_replacements": 1}
    change = adjust_one_card(catalog, deck, "leopold", PAYOFF, constraints)
    after_steps = run_plan(make_session(change["adjusted_deck"], hand=[SOURCE, PAYOFF], cp=8), [
        {"side": "self", "request": {"kind": "deploy", "inst": "panzer_iic#2", "zone": "support"}},
        {"side": "self", "request": {"kind": "deploy", "inst": "102_grenadier#1", "zone": "frontline"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "self", "request": {"kind": "attack", "inst": "102_grenadier#1", "face": True}},
    ])
    after = _axes_result([], after_steps, [], ["promote", "promote_face_fired"])
    return {
        "name": "来源先到", "condition": "收益组件（panzer_iic）未上手，来源先到场",
        "return_stage": 2, "stage_name": "盟国与核心轴",
        "failure": {"kind": "PAYOFF_MISSING", **before,
                     "hq_damage": hq_damage_amounts(steps),
                     "note": "晋升真实触发；场上没有 panzer_iic，所以没有 promote_face_fired，攻击总部 2 点"},
        "adjustment": change,
        "trajectory": {"plan": "收益先入场后晋升：部署 panzer_iic → 部署 102 → 攻击晋升",
                        **after, "hq_damage": hq_damage_amounts(after_steps),
                        "steps": after_steps,
                        "note": "收益触发面真实触发，攻击总部 4 点（老兵 2 + panzer_iic +2）"},
        "before_steps": steps,
    }


def scenario_payoff_first(catalog, deck):
    """② 收益先到（来源未上手）：panzer_iic 在场上，但没有单位晋升 ⇒ 收益空转。"""
    steps = run_plan(make_session(deck, hand=[PAYOFF], cp=8), [
        {"side": "self", "request": {"kind": "deploy", "inst": "panzer_iic#1", "zone": "support"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "active", "request": {"kind": "end_turn"}},
    ])
    before = _axes_result(steps, [], ["deploy"], [])
    before["gap_confirmed"] = "promote" not in before["before_kinds"]
    constraints = {"inventory_policy": "owned_only", "inventory_complete": True,
                   "inventory": _inventory(counts_of(deck), BACKUP),
                   "locked_cards": [SOURCE, PAYOFF], "max_replacements": 1}
    change = adjust_one_card(catalog, deck, "king_tiger", BACKUP, constraints)
    after_steps = run_plan(make_session(change["adjusted_deck"], hand=[PAYOFF, BACKUP], cp=10), [
        {"side": "self", "request": {"kind": "deploy", "inst": "panzer_iic#1", "zone": "support"}},
        {"side": "self", "request": {"kind": "deploy", "inst": "216th_guards#2", "zone": "support"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "active", "request": {"kind": "end_turn"}},
    ])
    after = _axes_result([], after_steps, [], ["promote", "promote_face_fired"])
    return {
        "name": "收益先到", "condition": "晋升来源未上手，panzer_iic 先入场",
        "return_stage": 2, "stage_name": "盟国与核心轴",
        "failure": {"kind": "NO_SOURCE", **before,
                     "note": "两回合内没有任何单位晋升 ⇒ panzer_iic 的晋升触发面一次都没触发"},
        "adjustment": change,
        "trajectory": {"plan": "来源入场：部署 216th_guards → 两次友方回合开始后晋升 → 收益触发",
                        **after, "steps": after_steps,
                        "note": "216th_guards 第 2 次回合开始晋升，panzer_iic 的 promote_face 真实触发"},
        "before_steps": steps,
    }


def _window_draws(catalog, deck, seed, turns=2):
    """真实洗牌 + 真实回合开始抽牌：返回窗口内的自己抽牌事件。"""
    session = make_session(deck, hand=[], support=[PAYOFF], cp=8, seed=seed, shuffle=True)
    start = len(session.gs.log)
    plan = []
    for _ in range(turns):
        plan.append({"side": "active", "request": {"kind": "end_turn"}})
        plan.append({"side": "active", "request": {"kind": "end_turn"}})
    steps = run_plan(session, plan)
    draws = []
    for step in steps:
        for entry in step["events"]:
            if entry[0] == "draw" and entry[1] == "self":
                draws.append(entry[3] if len(entry) > 3 else entry[2].split("#")[0])
    return draws, steps, session


def scenario_core_late(catalog, deck):
    """③ 关键牌晚到：窗口内抽不到晋升来源；增加 1 张来源副本后同窗口抽到。"""
    remove_id = "55th_rifles"
    constraints = {"inventory_policy": "owned_only", "inventory_complete": True,
                   "inventory": _inventory(counts_of(deck), BACKUP),
                   "locked_cards": [SOURCE, PAYOFF], "max_replacements": 1}
    change = adjust_one_card(catalog, deck, remove_id, BACKUP, constraints)
    seed = after_seed = None
    for candidate in range(1, 800):
        before_draws, _, _ = _window_draws(catalog, deck, candidate)
        after_draws, _, _ = _window_draws(catalog, change["adjusted_deck"], candidate)
        if BACKUP not in before_draws and BACKUP in after_draws:
            seed = after_seed = candidate
            break
    if seed is None:
        raise AssertionError("找不到同时满足「调整前窗口无 216th_guards、调整后有」的种子")
    before_draws, before_steps, _ = _window_draws(catalog, deck, seed)
    after_draws, after_steps, after_session = _window_draws(catalog, change["adjusted_deck"], seed)
    # 独立轨迹续跑：把窗口内抽到的 216th_guards 部署，跑到第 2 次回合开始晋升。
    follow_plan = []
    guard = next(card for card in after_session.gs.players["self"].hand if card.card_id == BACKUP)
    follow_plan.append({"side": "self", "request": {"kind": "deploy", "inst": guard.inst, "zone": "support"}})
    for _ in range(4):
        follow_plan.append({"side": "active", "request": {"kind": "end_turn"}})
    follow_steps = run_plan(after_session, follow_plan)
    after_all = after_steps + follow_steps
    after = _axes_result([], after_all, [], ["promote", "promote_face_fired", "draw"])
    before = _axes_result(before_steps, [], ["draw"], [])
    before["gap_confirmed"] = BACKUP not in before_draws and "promote" not in before["before_kinds"]
    return {
        "name": "关键牌晚到", "condition": "开局窗口（2 次友方回合开始）内抽不到晋升来源",
        "return_stage": 1, "stage_name": "目标与思路",
        "failure": {"kind": "CORE_ARRIVES_LATE", **before,
                     "window_draws": before_draws, "seed": seed,
                     "note": "真实洗牌 2 次抽牌都没有 216th_guards；场上只有 panzer_iic，无晋升"},
        "adjustment": change,
        "trajectory": {"plan": "同一随机源、同窗口：来源副本 +1 后在窗口内抽到并部署，两次回合开始晋升触发收益",
                        **after, "window_draws": after_draws, "seed": after_seed,
                        "steps": after_all,
                        "note": "抽牌事件 drawn、晋升 promote、收益面 promote_face_fired 均由真实引擎产生"},
        "before_steps": before_steps,
    }


def scenario_duplicate_core(catalog, deck):
    """④ 重复核心：手上 2 张来源但预算只够 1 张，第二张部署被真实拒绝且零副作用。"""
    session = make_session(deck, hand=[SOURCE, SOURCE, PAYOFF], cp=1)
    first = run_plan(session, [{"side": "self", "request": {"kind": "deploy", "inst": "102_grenadier#1", "zone": "frontline"}}])
    before_reject = _snapshot(session)
    hash_before = _state_hash(session)
    second = run_plan(session, [{"side": "self", "request": {"kind": "deploy", "inst": "102_grenadier#2", "zone": "support"}}])
    after_reject = _snapshot(session)
    rejected = second[-1]
    zero_side_effects = (after_reject == before_reject and _state_hash(session) == hash_before
                         and rejected["events"] == [])
    constraints = {"inventory_policy": "owned_only", "inventory_complete": True,
                   "inventory": _inventory(counts_of(deck), PAYOFF),
                   "locked_cards": [PAYOFF], "max_replacements": 1}
    change = adjust_one_card(catalog, deck, SOURCE, PAYOFF, constraints)
    after_session = make_session(change["adjusted_deck"], hand=[SOURCE, PAYOFF], cp=8)
    after_steps = run_plan(after_session, [
        {"side": "self", "request": {"kind": "deploy", "inst": hand_inst(after_session, PAYOFF), "zone": "support"}},
        {"side": "self", "request": {"kind": "deploy", "inst": hand_inst(after_session, SOURCE), "zone": "frontline"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "self", "request": {"kind": "attack", "inst": hand_inst(after_session, SOURCE), "face": True}},
    ])
    after = _axes_result([], after_steps, [], ["promote", "promote_face_fired"])
    return {
        "name": "重复核心", "condition": "2 张 102_grenadier 占手牌，预算 1 点只够部署 1 张",
        "return_stage": 3, "stage_name": "骨架与时序",
        "failure": {"kind": "ACTION_REJECTED", "ok": rejected["ok"],
                     "reason": rejected["reason"],
                     "zero_side_effects": zero_side_effects,
                     "hand_after": _snapshot(session)["self"]["hand"],
                     "gap_confirmed": (not rejected["ok"]) and zero_side_effects,
                     "note": "第二张同核心部署被引擎拒绝（指挥点不足），手牌/场上/指挥点零改动"},
        "adjustment": change,
        "trajectory": {"plan": "减少 1 张重复来源、增加 1 张收益；单来源仍完成晋升并触发收益",
                        **after, "hq_damage": hq_damage_amounts(after_steps), "steps": after_steps,
                        "note": "调整后来源仍有 3 张（≥1），收益 4 张；真实晋升 + 收益触发"},
        "before_steps": first + second,
    }


def scenario_axis_interrupt(catalog, deck):
    """⑤ 轴被打断：来源在行动前被对手消灭；补 1 张备用来源后仍完成晋升。"""
    session = make_session(deck, hand=[SOURCE], cp=8, opp_frontline=["t34_1942"], opp_cp=8)
    attacker = next(unit.inst for unit in session.gs.players["opp"].units_on_board())
    source_inst = hand_inst(session, SOURCE)
    steps = run_plan(session, [
        {"side": "self", "request": {"kind": "deploy", "inst": source_inst, "zone": "frontline"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "opp", "request": {"kind": "attack", "inst": attacker, "target": source_inst}},
    ])
    destroyed = [entry for step in steps for entry in step["events"]
                 if entry[0] == "destroyed" and len(entry) > 2 and entry[2] == source_inst]
    before = _axes_result(steps, [], ["deploy", "destroyed"], [])
    before["gap_confirmed"] = bool(destroyed) and "promote" not in before["before_kinds"]
    constraints = {"inventory_policy": "owned_only", "inventory_complete": True,
                   "inventory": _inventory(counts_of(deck), BACKUP),
                   "locked_cards": [SOURCE, PAYOFF], "max_replacements": 1}
    change = adjust_one_card(catalog, deck, "leopold", BACKUP, constraints)
    session = make_session(change["adjusted_deck"], hand=[SOURCE, BACKUP, PAYOFF], cp=8,
                           opp_frontline=["t34_1942"], opp_cp=8)
    attacker = next(unit.inst for unit in session.gs.players["opp"].units_on_board())
    source_inst = hand_inst(session, SOURCE)
    plan = [
        {"side": "self", "request": {"kind": "deploy", "inst": source_inst, "zone": "frontline"}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "opp", "request": {"kind": "attack", "inst": attacker, "target": source_inst}},
        {"side": "active", "request": {"kind": "end_turn"}},
        {"side": "self", "request": {"kind": "deploy", "inst": hand_inst(session, PAYOFF), "zone": "support"}},
        {"side": "self", "request": {"kind": "deploy", "inst": hand_inst(session, BACKUP), "zone": "support"}},
    ]
    for _ in range(4):
        plan.append({"side": "active", "request": {"kind": "end_turn"}})
    after_steps = run_plan(session, plan)
    after = _axes_result([], after_steps, [], ["destroyed", "promote", "promote_face_fired"])
    return {
        "name": "轴被打断", "condition": "来源（102_grenadier）在行动前被敌方 T-34 消灭",
        "return_stage": 4, "stage_name": "通用牌补缺",
        "failure": {"kind": "AXIS_INTERRUPTED", **before,
                     "destroyed_event": destroyed[:1],
                     "note": "102_grenadier 被消灭，晋升没有发生；原轴在行动前断掉"},
        "adjustment": change,
        "trajectory": {"plan": "同一打断先发生，再由补入的备用来源 216th_guards 完成晋升与收益触发",
                        **after, "steps": after_steps,
                        "note": "先 destroyed（原来源），再 promote + promote_face_fired（备用来源）"},
        "before_steps": steps,
    }


# ── 汇总 ──────────────────────────────────────────────────────
SCENARIOS = (scenario_source_first, scenario_payoff_first, scenario_core_late,
             scenario_duplicate_core, scenario_axis_interrupt)


def run_all(write=True):
    catalog = engine.Catalog()
    deck, sample, hashes = load_owner_deck(catalog)
    baseline = payload(catalog, deck)
    baseline_verdict = engine.validate({**baseline, "original_deck": script_deck(deck)}, catalog.profile)
    before_axis = axis_signature(catalog, deck)
    rows = []
    for factory in SCENARIOS:
        row = factory(catalog, deck)
        after_axis = axis_signature(catalog, row["adjustment"]["adjusted_deck"])
        row["axis_before"] = before_axis
        row["axis_after"] = after_axis
        row["strategic_task"] = _preserved(before_axis, after_axis)
        row["checks"] = {
            "failure_confirmed": bool(row["failure"].get("gap_confirmed")),
            "adjustment_valid": bool(row["adjustment"]["validation"]["valid"]),
            "one_card_change": row["adjustment"]["count"] == 1,
            "code_roundtrip": bool(row["adjustment"]["code_roundtrip_equal"]),
            "size_39": row["adjustment"]["size"] == 39,
            "trajectory_events": bool(row["trajectory"]["ok"]),
            "strategic_task_preserved": bool(row["strategic_task"]["ok"]),
        }
        row["ok"] = all(row["checks"].values())
        rows.append(row)
    result = {
        "result": "PASS" if all(row["ok"] for row in rows) else "FAIL",
        "item": "ITEM-0034", "acceptance_point": 2, "round": 405,
        "owner_deck": {"name": sample["name"], "main": deck["main"], "ally": deck.get("ally"),
                       "hq": deck.get("hq"), "cards": 39,
                       "code_sha256": hashlib.sha256(sample["code"].encode()).hexdigest(),
                       "source_hashes": hashes},
        "game_version": catalog.profile["game_version"],
        "baseline_validation": {"valid": bool(baseline_verdict.get("valid")),
                                 "checked": baseline_verdict.get("checked") or []},
        "axis_before": before_axis,
        "scenarios": rows,
        "full_trajectory_verified": all(row["ok"] for row in rows),
        "engine": "tools/sim/match_session.SimulationSession（真实部署/行动/晋升/伤害/消灭事件）",
        "limits": [
            "控制夹具（手牌/场上位置/指挥点）取自所有者原组卡表，不是真实抽牌序列；关键牌晚到一项用真实洗牌与真实回合开始抽牌对照",
            "对手固定为 T-34 参考卡组，不构成环境对局",
            "行动顺序为确定性复现，不评估棋力，不推导胜率",
            "「保持原战略任务」= 老兵晋升轴结构签名与真实晋升/收益触发仍成立，不声称调整改善策略质量",
        ],
        "replay": {"engine_pool_hash": None},
    }
    if write:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run_all(write=True)
    print(json.dumps({"result": report["result"],
                      "scenarios": [{"name": row["name"], "ok": row["ok"], "checks": row["checks"]}
                                    for row in report["scenarios"]]},
                     ensure_ascii=False, indent=1))
    raise SystemExit(0 if report["result"] == "PASS" else 1)
