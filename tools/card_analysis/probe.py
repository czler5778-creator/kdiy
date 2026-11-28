# -*- coding: utf-8 -*-
"""L2：单卡受控实测探针（真实 SimulationSession）。

场景：
  · 单位：部署（按类型选阵线）→ 过一回合 → 攻击敌方总部（验证"行动后"链路）
  · 指令：play_order（优先带目标，其次 choice=0）
  · 反制：引擎未建模，记录"未执行"而不是假装通过

输出只写卡牌档案（kind=probe）；失败也记录原因，供覆盖状态与 AI 如实说明。
"""
from __future__ import annotations

import argparse
import json

from . import common, dossier

UNIT_TYPES = ("infantry", "tank", "artillery", "fighter", "bomber")
KEEP_EVENTS = ("deploy", "promote", "promoted", "hq_damage", "damage", "draw", "drawn",
               "discard", "heal", "buff", "summon", "destroy", "death", "attack",
               "counter", "order_played", "slot_loss", "cp_loss", "event")


def _safe(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


def _trim_events(events, limit=30):
    out = []
    for entry in events[:limit]:
        if isinstance(entry, (list, tuple)):
            kind = str(entry[0]) if entry else ""
            if kind == "hq_damage" and len(entry) > 3 and str(entry[3]) == "疲劳":
                continue  # 最小卡组的疲劳噪声，与卡牌作用无关
            if kind in KEEP_EVENTS or kind.startswith(("deploy", "promote", "damage", "draw")):
                out.append(_safe(list(entry)))
        else:
            out.append(_safe(entry))
    return out


def _summary(events, steps):
    text = []
    for entry in events:
        if not isinstance(entry, (list, tuple)) or not entry:
            continue
        kind = str(entry[0])
        side = entry[1] if len(entry) > 1 else ""
        if kind == "hq_damage" and side == "opp" and len(entry) > 2:
            text.append("对敌方总部造成 %s 点伤害" % entry[2])
        elif kind in ("promote", "promoted"):
            text.append("晋升为老兵")
        elif kind == "draw" and side == "self" and len(entry) > 2:
            text.append("抽到 %s" % (entry[2] or "1 张牌"))
        elif kind == "discard" and len(entry) > 2:
            text.append("弃牌 %s" % entry[2])
        elif kind == "destroy" and len(entry) > 2:
            text.append("消灭 %s" % entry[2])
    if not text:
        reasons = [s.get("reason") for s in steps if not s.get("ok") and s.get("reason")]
        text.append("无可观察结果" + ("（%s）" % reasons[-1] if reasons else ""))
    return "；".join(dict.fromkeys(text))


def _unit_summary(events, steps, card_text):
    """单位探针只保留与这张卡相关的事件，去掉回合开始抽牌等噪声。"""
    parts = []
    for entry in events:
        if not isinstance(entry, (list, tuple)) or not entry:
            continue
        kind = str(entry[0])
        side = entry[1] if len(entry) > 1 else ""
        if kind in ("promote", "promoted"):
            parts.append("行动后晋升为老兵")
        elif kind == "hq_damage" and side == "opp" and len(entry) > 2:
            parts.append("攻击敌方总部造成 %s 点伤害" % entry[2])
        elif kind == "discard" and side == "self" and len(entry) > 2:
            parts.append("弃牌 %s" % entry[2])
        elif kind == "destroy" and side == "self" and len(entry) > 2:
            parts.append("消灭 %s" % entry[2])
    if not parts:
        reasons = [s.get("reason") for s in steps if not s.get("ok") and s.get("reason")]
        parts.append("只验证了部署/行动，未观察到额外效果"
                     + ("（%s）" % reasons[-1] if reasons else ""))
    return "；".join(dict.fromkeys(parts))


def _not_exercised(card_text, card_type):
    """探针没有覆盖到的触发面，必须如实列出。"""
    out = []
    if "亡计" in card_text:
        out.append("亡计（探针中单位未死亡）")
    if "回合开始时" in card_text or "回合开始" in card_text:
        out.append("回合开始触发")
    if "回合结束时" in card_text or "回合结束" in card_text:
        out.append("回合结束触发")
    if card_type == "order" and "抉择" in card_text:
        out.append("抉择分支（只尝试了 choice 0/1）")
    return out


def _delta(before, after):
    out = {}
    for side in ("self", "opp"):
        for key in ("hq", "cp"):
            if before[side][key] != after[side][key]:
                out["%s.%s" % (side, key)] = after[side][key] - before[side][key]
        for zone in ("frontline", "support"):
            if before[side][zone] != after[side][zone]:
                out["%s.%s" % (side, zone)] = {"before": before[side][zone],
                                               "after": after[side][zone]}
        if side == "self" and before[side].get("hand") != after[side].get("hand"):
            out["self.hand"] = {"before": before[side].get("hand"),
                                "after": after[side].get("hand")}
    return out


def probe_card(card_id, catalog=None):
    catalog = catalog or common.load_catalog()
    import deck_trajectory as dt

    facts = common.card_facts(catalog, card_id)
    card_type = facts.get("type")
    cards = [{"card_id": card_id, "count": 1}]
    if card_id != "panzer_iic":
        cards.append({"card_id": "panzer_iic", "count": 10})  # 填牌库，避免疲劳噪声
    deck = {"main": "Germany", "ally": None, "hq": "", "cards": cards}
    has_enemy = card_type == "order"
    session = dt.make_session(deck, hand=[card_id], cp=10, seed=1,
                              opp_frontline=["t34_1942"] if has_enemy else ())
    inst = dt.hand_inst(session, card_id)
    start = len(session.gs.log)
    before = dt._snapshot(session)
    steps = []
    scenario = ""
    if card_type in UNIT_TYPES:
        zone = "support" if card_type in ("artillery", "fighter", "bomber") else "frontline"
        scenario = "deploy_act_%s" % zone
        req = {"kind": "deploy", "inst": inst, "zone": zone}
        result = session.execute("self", req)
        steps.append({"request": req, "ok": bool(result.get("ok")), "reason": result.get("reason")})
        if result.get("ok"):
            for side in ("self", "opp"):
                r = session.execute(side, {"kind": "end_turn"})
                steps.append({"request": {"kind": "end_turn", "side": side},
                              "ok": bool(r.get("ok")), "reason": r.get("reason")})
            req2 = {"kind": "attack", "inst": inst, "face": True}
            res2 = session.execute("self", req2)
            steps.append({"request": req2, "ok": bool(res2.get("ok")), "reason": res2.get("reason")})
    elif card_type == "order":
        scenario = "order_probe"
        import order_lab
        result = order_lab.probe_order_combo(card_id)
        changes = [str(c) for c in (result.get("changes") or [])]
        noisy = ("self_cp", "self_hand", "self_deck", "self_slots", "self_discard",
                 "l:used_cards", "d:orders_by_turn")
        observable = [c for c in changes if not any(c.startswith(prefix) for prefix in noisy)]
        steps = [{"request": {"kind": "play_order", "mode": result.get("mode"),
                              "choice": result.get("choice")},
                  "ok": bool(observable), "reason": result.get("reason")}]
        summary = "；".join(observable[:6]) or "无可观察结果（仅费用/计数变化）"
        return {
            "scenario": scenario, "ok": bool(observable), "reason": result.get("reason"),
            "steps": steps, "events": [], "changes": changes, "summary": summary,
            "not_exercised": _not_exercised(facts.get("text") or "", card_type),
            "deltas": {}, "state_hash": None,
        }
    else:
        scenario = "counter"
        steps.append({"request": {"kind": "activate_counter", "inst": inst},
                      "ok": False, "reason": "反制未建模，不执行"})

    events = _trim_events(session.gs.log[start:])
    after = dt._snapshot(session)
    ok = any(step.get("ok") for step in steps)
    reason = next((s.get("reason") for s in reversed(steps) if not s.get("ok")), None)
    card_text = facts.get("text") or ""
    summary = (_unit_summary(events, steps, card_text) if card_type in UNIT_TYPES
               else _summary(events, steps))
    return {
        "scenario": scenario,
        "scope": "deploy+act" if card_type in UNIT_TYPES else "play",
        "ok": ok,
        "reason": reason,
        "steps": steps,
        "events": events,
        "summary": summary,
        "not_exercised": _not_exercised(card_text, card_type),
        "deltas": _delta(before, after),
        "state_hash": dt._state_hash(session),
    }


def record_probe(card_id, catalog=None):
    facts = probe_card(card_id, catalog)
    result = dossier.record(card_id, source="card_probe", kind="probe", facts=facts,
                            evidence="tools/sim/match_session.py",
                            confidence="simulated", catalog=catalog)
    return facts, result


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY L2 单卡实测探针")
    parser.add_argument("--card", default="")
    parser.add_argument("--ids", default="", help="逗号分隔的多个 card_id")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args(argv)
    catalog = common.load_catalog()
    ids = [args.card] if args.card else [x.strip() for x in args.ids.split(",") if x.strip()]
    if args.limit:
        ids = ids[:args.limit]
    if not ids:
        print("需要 --card 或 --ids")
        return 2
    out = []
    for card_id in ids:
        try:
            facts, result = record_probe(card_id, catalog)
            out.append({"card_id": card_id, "ok": facts["ok"],
                        "summary": facts["summary"], "appended": result["appended"]})
        except Exception as exc:  # noqa: BLE001
            out.append({"card_id": card_id, "ok": False,
                        "error": "%s: %s" % (type(exc).__name__, str(exc)[:200])})
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
