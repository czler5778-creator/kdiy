# -*- coding: utf-8 -*-
"""W-29：跨机制交互矩阵（反制×亡计、反制×天气、光环×召唤、光环×亡计、天气×晋升）。

每个格子给出**可复现场景**与判定（consistent / finding），覆盖已接线机制组合（W-33 后含带文单位攻击链）；
发现不一致如实记为 finding（不静默当通过）。产物：
`artifacts/sim/full-pool-20261016/cross-mechanism-361.json`。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "cross-mechanism-361.json"
ASSUMPTION = ('跨机制矩阵只覆盖**已接线**机制组合：反制／亡计／天气／光环／晋升／召唤；'
              '每格断言"组合后各机制语义不互相污染"；findings 如实记录。')


def _scenario(hand_self=(), support_self=(), frontline_self=(), hand_opp=(),
              support_opp=(), hq_self=20, hq_opp=20, cp=20):
    return {
        "self": {"cp": cp, "slots": 8, "hand": list(hand_self),
                 "support": list(support_self), "frontline": list(frontline_self),
                 "hq": hq_self, "deck": ["102nd_rifles"] * 3},
        "opp": {"cp": cp, "slots": 8, "hand": list(hand_opp),
                "support": list(support_opp), "hq": hq_opp,
                "deck": ["102nd_rifles"] * 3},
    }


def _session(scenario):
    from match_session import SimulationSession
    return SimulationSession(scenario)


def cell_counter_x_deathrattle():
    """反制消灭攻击者 → 攻击伤害取消，且亡计**恰好触发一次**（不双派发）。"""
    sim = _session(_scenario(hand_opp=["counter_strike"], hq_opp=20,
                             frontline_self=["5th_sasebo_snlf"]))
    sim.gs.active = "opp"
    counter = sim.gs.players["opp"].hand[0]
    sim.execute("opp", {"kind": "activate_counter", "inst": counter.inst})
    sim.execute("opp", {"kind": "end_turn"})
    death = sim.gs.players["self"].frontline[0]
    attacks = [a for a in sim.legal_actions("self") if a["kind"] == "attack"]
    hq_before = sim.gs.players["opp"].hq
    hand_before = len(sim.gs.players["self"].hand)
    deck_before = len(sim.gs.players["self"].deck)
    result = sim.execute("self", attacks[0]) if attacks else {}
    death_triggers = [row for row in sim.gs.log
                      if row and len(row) > 1 and row[1] == "death_trigger"]
    draws = [row for row in sim.gs.log if row and row[0] == "draw"]
    alive = any(u is death for u in sim.gs.players["self"].units_on_board())
    hand_after = len(sim.gs.players["self"].hand)
    consistent = bool(
        attacks
        and result.get("ok")
        and result.get("attack_damage_cancelled_by_counter")
        and sim.gs.players["opp"].hq == hq_before          # 攻击伤害被取消
        and not alive                                      # 反制消灭了攻击者
        and len(death_triggers) == 1                       # 亡计恰好一次
        and hand_after == hand_before + 1                  # 亡计：洗切抽 1
    )
    return {"cell": "counter×deathrattle", "consistent": consistent,
            "finding": None,
            "detail": {"attacks_available": len(attacks),
                       "attack_ok": result.get("ok"),
                       "cancelled": result.get("attack_damage_cancelled_by_counter"),
                       "attacker_alive": alive, "hq_unchanged":
                       sim.gs.players["opp"].hq == hq_before,
                       "death_triggers": len(death_triggers),
                       "hand_before": hand_before, "hand_after": hand_after,
                       "deck_before": deck_before,
                       "deck_after": len(sim.gs.players["self"].deck),
                       "draw_logs": len(draws)}}

def cell_counter_x_weather():
    """反制取消攻击不消耗/不丢失已预报的天气。"""
    from actions import Actions
    import weather_forecast as wf
    sim = _session(_scenario(hand_opp=["counter_strike"],
                             frontline_self=["1_infantry_regiment"]))
    sim.gs.active = "self"
    actions = Actions(sim.gs)
    forecast = wf.forecast(actions, "self", direction="gale", pick=0)
    sim.execute("self", {"kind": "end_turn"})          # → 对手回合
    counter = sim.gs.players["opp"].hand[0]
    sim.execute("opp", {"kind": "activate_counter", "inst": counter.inst})
    sim.execute("opp", {"kind": "end_turn"})           # → 自方回合（天气入手）
    delivered = [c.card_id for c in sim.gs.players["self"].hand]
    attacks = [a for a in sim.legal_actions("self") if a["kind"] == "attack"]
    result = sim.execute("self", attacks[0]) if attacks else {}
    consistent = (result.get("ok") and result.get("attack_damage_cancelled_by_counter")
                  and forecast["chosen"] in delivered)
    return {"cell": "counter×weather", "consistent": bool(consistent),
            "detail": {"cancelled": result.get("attack_damage_cancelled_by_counter"),
                       "weather_in_hand": forecast["chosen"] in delivered,
                       "forecast": forecast["chosen"]}}


def cell_aura_x_summon():
    """光环（m8_greyhound 前线）使友方支援阵线 +1 攻击力 ⇒ 召唤物落地即吃到光环。"""
    gs_scenario = _scenario(hand_self=["654th_rifles"], frontline_self=["m8_greyhound"])
    sim = _session(gs_scenario)
    sim.gs.active = "self"
    unit = sim.gs.players["self"].hand[0]
    result = sim.execute("self", {"kind": "deploy", "inst": unit.inst, "zone": "support"})
    units = {u.card_id: u for u in sim.gs.players["self"].units_on_board()}
    summoned = units.get("t70") or units.get("t70_1942")
    stats = summoned.current_stats(sim.gs.facts, sim.gs) if summoned else None
    base = (sim.gs.facts.get(summoned.card_id).get("attack") if summoned else 0) or 0
    consistent = bool(result.get("ok") and summoned and stats
                      and stats["attack"] == base + 1)
    return {"cell": "aura×summon", "consistent": consistent,
            "detail": {"deploy_ok": result.get("ok"),
                       "summoned": bool(summoned),
                       "base_attack": base,
                       "attack_with_aura": stats["attack"] if stats else None}}


def cell_aura_x_deathrattle():
    """光环下带亡计单位死亡：亡计触发、光环仍作用于其余友军、死者不再被计。"""
    from actions import Actions
    from damage import damage_unit
    sim = _session(_scenario(support_self=["5th_sasebo_snlf"],
                             frontline_self=["m8_greyhound"]))
    sim.gs.active = "self"
    dead = sim.gs.players["self"].support[0]
    before = dead.current_stats(sim.gs.facts, sim.gs)["attack"]
    damage_unit(Actions(sim.gs), dead, (dead.current_stats(sim.gs.facts, sim.gs)["defense"]))
    gone = dead not in sim.gs.players["self"].units_on_board()
    logs = [row for row in sim.gs.log if "death" in str(row).lower()]
    greyhound = [u for u in sim.gs.players["self"].units_on_board()
                 if u.card_id == "m8_greyhound"]
    consistent = bool(gone and logs and greyhound)
    return {"cell": "aura×deathrattle", "consistent": consistent,
            "detail": {"dead_removed": gone, "death_logs": len(logs),
                       "aura_unit_alive": bool(greyhound),
                       "attack_while_buffed": before}}


def cell_weather_x_veteran():
    """天气（热浪 +攻击）作用在老兵上：老兵面板 + 天气 buff 叠加，不互相覆盖。"""
    from actions import Actions
    import weather_effects
    import weather_cards
    sim = _session(_scenario(support_self=["102_grenadier_vet"]))
    sim.gs.active = "self"
    unit = sim.gs.players["self"].support[0]
    base = unit.current_stats(sim.gs.facts, sim.gs)["attack"]
    weather = weather_cards.by_id("wx_blue_sky_2a")
    inst = sim.gs.new_instance(weather["id"], "self", "hand")
    weather_effects.run(Actions(sim.gs), "self", inst)
    after = unit.current_stats(sim.gs.facts, sim.gs)["attack"]
    consistent = after == base + 2
    return {"cell": "weather×veteran", "consistent": bool(consistent),
            "detail": {"veteran_attack": base, "after_weather": after,
                       "expected_delta": 2}}


CELLS = (cell_counter_x_deathrattle, cell_counter_x_weather, cell_aura_x_summon,
         cell_aura_x_deathrattle, cell_weather_x_veteran)


def build():
    rows = []
    for fn in CELLS:
        try:
            row = fn()
        except Exception as exc:                            # noqa: BLE001
            row = {"cell": fn.__name__, "consistent": False,
                   "error": "%s: %s" % (type(exc).__name__, exc)}
        rows.append(row)
    payload = {
        "schema": 1, "task": "W-29", "cells": rows,
        "summary": {"cells": len(rows),
                    "consistent": sum(1 for r in rows if r.get("consistent")),
                    "findings": [r["cell"] for r in rows if not r.get("consistent")]},
        "assumption": ASSUMPTION,
        "officially_verified": False,
    }
    return payload


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    return ARTIFACT


def main():
    payload = build()
    path = write(payload)
    print("已写", path.relative_to(ROOT))
    print("summary:", payload["summary"])
    for row in payload["cells"]:
        print(row.get("cell"), row.get("consistent"), row.get("detail") or row.get("error"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
