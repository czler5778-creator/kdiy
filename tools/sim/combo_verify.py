# -*- coding: utf-8 -*-
"""W-35：通用组合验证器（spec → 执行 → 正例判定 + 反例 + 回放/状态哈希）。

验证器按 spec.verification_handler 分派到已注册 handler；handler 负责把 spec 变成可执行场景并
返回 observed/负例结果。通用层负责：schema 校验、正例断言、负例必检、证据落盘。
"""
import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import capability_spec as spec_schema  # noqa: E402

# 轮 412（性能）：组合验证会连跑十几个会话；`CardFacts()` 每建一次都要重跑第二把尺
# audit（约 6–10s）。事实层只读，整个进程共用一份即可（audit/unsupported 缓存按实例命中）。
_SHARED_FACTS = None


def shared_facts():
    global _SHARED_FACTS
    if _SHARED_FACTS is None:
        from facts import CardFacts
        _SHARED_FACTS = CardFacts()
    return _SHARED_FACTS


ART = ROOT / "artifacts" / "sim" / "full-pool-20261016"


def _bie4_loop(spec):
    import combo_bie4_verify as bie4
    payload = bie4.build()
    verification = payload["verification"]
    observed = verification["main"]["observed"]
    expected_ok = all(observed.get(key) == value for key, value in spec["expected"].items())
    negatives = verification["negatives"]
    negative_checks = {
        name: {key: value for key, value in row.items() if key != "observed"}
        for name, row in negatives.items()
    }
    negatives_ok = (len(negatives) >= 2
                    and all(all(bool(value) for value in flags.values())
                            for flags in negative_checks.values()))
    return {
        "handler": "bie4_loop",
        "observed": observed,
        "expected_ok": expected_ok,
        "negatives": negative_checks,
        "negatives_count": len(negatives),
        "negatives_ok": negatives_ok,
        "fingerprint": verification["main"]["fingerprint"],
        "initial_state": verification["main"]["initial_state"],
        "rule_sources": verification.get("rule_sources"),
    }


def _aura_summon(spec):
    import cross_mechanism_matrix as cm
    cell = cm.cell_aura_x_summon()
    detail = cell["detail"]
    observed = {"deploy_ok": bool(detail.get("deploy_ok")),
                "summoned": bool(detail.get("summoned")),
                "aura_bonus": ((detail.get("attack_with_aura") or 0)
                               - (detail.get("base_attack") or 0))}
    expected_ok = all(observed.get(k) == v for k, v in spec["expected"].items())

    def _deploy(frontline=(), support=()):
        sim = cm._session(cm._scenario(hand_self=["654th_rifles"],
                                       frontline_self=list(frontline),
                                       support_self=list(support)))
        sim.gs.active = "self"
        unit = sim.gs.players["self"].hand[0]
        result = sim.execute("self", {"kind": "deploy", "inst": unit.inst,
                                      "zone": "support"})
        units = {u.card_id: u for u in sim.gs.players["self"].units_on_board()}
        summoned = units.get("t70") or units.get("t70_1942")
        if not summoned:
            return {"summoned": False, "bonus": 0, "deploy_ok": bool(result.get("ok"))}
        stats = summoned.current_stats(sim.gs.facts, sim.gs)
        base = (sim.gs.facts.get(summoned.card_id).get("attack") or 0)
        return {"summoned": True, "bonus": stats["attack"] - base,
                "deploy_ok": bool(result.get("ok"))}

    no_aura = _deploy()
    wrong_zone = _deploy(support=["m8_greyhound"])
    negatives = {
        "without_aura": {"no_buff": no_aura["summoned"] and no_aura["bonus"] == 0},
        "aura_outside_frontline": {"no_buff": wrong_zone["summoned"] and wrong_zone["bonus"] == 0},
    }
    return {"handler": "aura_summon", "observed": observed,
            "expected_ok": expected_ok, "negatives": negatives,
            "negatives_count": len(negatives),
            "negatives_ok": all(all(flags.values()) for flags in negatives.values()),
            "fingerprint": {"cell": cell["cell"], "detail": detail},
            "initial_state": "hand=[654th_rifles], frontline=[m8_greyhound]",
            "rule_sources": None}


def _counter_deathrattle(spec):
    import cross_mechanism_matrix as cm
    from actions import Actions
    from damage import damage_unit
    cell = cm.cell_counter_x_deathrattle()
    d = cell["detail"]
    observed = {"cancelled": bool(d.get("cancelled")),
                "attacker_alive": bool(d.get("attacker_alive")),
                "death_triggers": int(d.get("death_triggers") or 0)}
    # 反例：不激活反制 → 攻击伤害不被取消、攻击者存活、亡计不触发
    sim = cm._session(cm._scenario(hq_opp=20, frontline_self=["5th_sasebo_snlf"]))
    sim.gs.active = "opp"
    sim.execute("opp", {"kind": "end_turn"})
    death = sim.gs.players["self"].frontline[0]
    hq_before = sim.gs.players["opp"].hq
    attacks = [a for a in sim.legal_actions("self") if a["kind"] == "attack"]
    result = sim.execute("self", attacks[0]) if attacks else {}
    alive = any(u.inst == death.inst for u in sim.gs.players["self"].units_on_board())
    negatives = {"no_counter_activated": {
        "not_cancelled": not bool(result.get("attack_damage_cancelled_by_counter")),
        "attacker_survives": alive,
        "hq_damaged": sim.gs.players["opp"].hq < hq_before}}
    return {"handler": "counter_deathrattle", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"cell": cell["cell"], "detail": d},
            "initial_state": "counter_strike 已激活；带亡计单位攻击总部"}


def _counter_weather(spec):
    import cross_mechanism_matrix as cm
    from actions import Actions
    import weather_forecast as wf
    cell = cm.cell_counter_x_weather()
    d = cell["detail"]
    observed = {"cancelled": bool(d.get("cancelled")),
                "weather_in_hand": bool(d.get("weather_in_hand"))}
    # 反例：不激活反制 → 攻击伤害不被取消
    sim = cm._session(cm._scenario(frontline_self=["1_infantry_regiment"]))
    sim.gs.active = "self"
    forecast = wf.forecast(Actions(sim.gs), "self", direction="gale", pick=0)
    sim.execute("self", {"kind": "end_turn"})
    sim.execute("opp", {"kind": "end_turn"})
    attacks = [a for a in sim.legal_actions("self") if a["kind"] == "attack"]
    result = sim.execute("self", attacks[0]) if attacks else {}
    negatives = {"no_counter_activated": {
        "not_cancelled": not bool(result.get("attack_damage_cancelled_by_counter")),
        "weather_kept": forecast["chosen"] in
                       [c.card_id for c in sim.gs.players["self"].hand]}}
    return {"handler": "counter_weather", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"cell": cell["cell"], "detail": d},
            "initial_state": "counter_strike 激活＋已预报天气"}


def _aura_deathrattle(spec):
    import cross_mechanism_matrix as cm
    from actions import Actions
    from damage import damage_unit
    cell = cm.cell_aura_x_deathrattle()
    d = cell["detail"]
    observed = {"dead_removed": bool(d.get("dead_removed")),
                "death_logs_positive": int(d.get("death_logs") or 0) > 0,
                "aura_unit_alive": bool(d.get("aura_unit_alive"))}
    # 反例：无光环 → 亡计仍触发（死亡链不依赖光环），但攻击力无光环加成
    sim = cm._session(cm._scenario(support_self=["5th_sasebo_snlf"]))
    sim.gs.active = "self"
    dead = sim.gs.players["self"].support[0]
    base = dead.current_stats(sim.gs.facts, sim.gs)["attack"]
    damage_unit(Actions(sim.gs), dead, dead.current_stats(sim.gs.facts, sim.gs)["defense"])
    gone = dead not in sim.gs.players["self"].units_on_board()
    negatives = {"without_aura": {
        "death_still_triggers": gone,
        "attack_is_base": base == (sim.gs.facts.get("5th_sasebo_snlf").get("attack") or 0)}}
    return {"handler": "aura_deathrattle", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"cell": cell["cell"], "detail": d},
            "initial_state": "m8_greyhound 前线光环＋支援阵线 5th_sasebo_snlf"}


def _case_nichi_selfbomb(spec):
    """案例「日波自炸」：114th 使友方亡计触发两次；失去 3 槽时 144th 亡计 2×3=6 点总部伤害。"""
    from actions import Actions
    from scenario import build_state
    from triggers import RuleRegistry
    facts = shared_facts()

    def _run(support, lost):
        gs = build_state(facts, {"self": {"cp": 10, "slots": 10,
                                          "support": support,
                                          "hand": ["deadly_duty"],
                                          "deck": ["102nd_rifles"] * 6},
                                "opp": {"cp": 10, "slots": 10, "support": [],
                                        "deck": ["102nd_rifles"] * 6}})
        gs.active = "self"
        if lost is not None:
            gs.slots_lost = {"self": lost}
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        order = gs.players["self"].hand[0]
        target = next(u for u in gs.players["self"].units_on_board()
                      if u.card_id == "144th_infantry_regiment")
        before = gs.players["opp"].hq
        result = actions.play_order("self", order, target=target)
        dead = not any(u.card_id == "144th_infantry_regiment"
                       for u in gs.players["self"].units_on_board())
        return {"ok": bool(result.get("ok")), "hq_damage": before - gs.players["opp"].hq,
                "dead_removed": dead}

    main = _run(["114th_infantry_regiment", "144th_infantry_regiment"], 3)
    no_114 = _run(["144th_infantry_regiment"], 3)
    no_lost = _run(["114th_infantry_regiment", "144th_infantry_regiment"], None)
    observed = {"hq_damage": main["hq_damage"], "dead_removed": main["dead_removed"],
                "double_trigger": main["hq_damage"] == 6}
    negatives = {"without_114th": {"single_trigger": no_114["hq_damage"] == 3},
                 "without_lost_slots": {"no_damage": no_lost["hq_damage"] == 0}}
    return {"handler": "case_nichi_selfbomb", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"main": main, "no_114": no_114, "no_lost": no_lost},
            "initial_state": "场：[114th,144th]；手：deadly_duty；slots_lost=3"}


def _case_vet_promotion(spec):
    """案例「德苏老兵」：观察者 12th_guards_mechanised 使 4 攻坦克部署时升为老兵（W65 修正）。"""
    from actions import Actions
    from scenario import build_state
    from triggers import RuleRegistry
    facts = shared_facts()

    def _deploy(observer, tank):
        support = [observer] if observer else []
        gs = build_state(facts, {"self": {"cp": 10, "slots": 12, "support": support,
                                          "hand": [tank], "deck": ["102nd_rifles"] * 3},
                                "opp": {"cp": 10, "slots": 12, "deck": ["102nd_rifles"] * 3}})
        gs.active = "self"
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = gs.players["self"].hand[0]
        result = actions.deploy("self", unit, zone="support")
        ids = [u.card_id for u in gs.players["self"].units_on_board()]
        return {"ok": bool(result.get("ok")), "ids": ids,
                "deployed_promoted": (tank + "_vet") in ids,
                "observer_promoted": (observer + "_vet") in ids if observer else False}

    main = _deploy("12th_guards_mechanised", "panzer_iiij_late")
    no_observer = _deploy(None, "panzer_iiij_late")
    weak_tank = _deploy("12th_guards_mechanised", "102_grenadier")
    observed = {"promoted_deployed": main["deployed_promoted"],
                "observer_unchanged": not main["observer_promoted"]}
    negatives = {"without_observer": {"no_promotion": not no_observer["deployed_promoted"]},
                 "below_attack_threshold": {"no_promotion": not weak_tank["deployed_promoted"]}}
    return {"handler": "case_vet_promotion", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"main": main, "no_observer": no_observer, "weak": weak_tank},
            "initial_state": "场：12th_guards；手：panzer_iiij_late（4 攻）"}


def _weather_veteran(spec):
    """天气×老兵：热浪 +攻击 与老兵面板叠加（正向 +2；负面：无天气不加成）。"""
    import cross_mechanism_matrix as cm
    cell = cm.cell_weather_x_veteran()
    d = cell["detail"]
    base, after = d.get("veteran_attack"), d.get("after_weather")
    observed = {"weather_bonus": (after - base) if (base is not None and after is not None) else None,
                "veteran_alive": bool(base is not None)}
    sim = cm._session(cm._scenario(support_self=["102_grenadier_vet"]))
    sim.gs.active = "self"
    unit = sim.gs.players["self"].support[0]
    no_weather = unit.current_stats(sim.gs.facts, sim.gs)["attack"]
    negatives = {"without_weather": {"no_bonus": no_weather == base}}
    return {"handler": "weather_veteran", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"cell": cell["cell"], "detail": d},
            "initial_state": "支援阵线 102_grenadier_vet；天气热浪"}


def _case_king_tiger_ramp(spec):
    """案例「虎王 OTK」的引擎组件：部署后每有 1 个友方德国单位获得 2 指挥点。

    观测口径：`cp_gain` 日志的 (gain, count)。自身计入德国单位；非德国友军不计（反例）。
    """
    from match_session import SimulationSession

    def _deploy(support):
        session = SimulationSession({
            "active": "self",
            "self": {"cp": 20, "slots": 12, "hand": ["king_tiger"], "support": list(support),
                     "deck": ["102_grenadier"] * 4},
            "opp": {"cp": 10, "slots": 12, "hand": [], "deck": ["t34_1942"] * 4}},
            facts=shared_facts(), seed=1)
        result = session.execute("self", {"kind": "deploy", "inst": "king_tiger#1",
                                          "zone": "support"})
        gains = [entry for entry in session.gs.log if entry[0] == "cp_gain"]
        gain = gains[-1][3] if gains else 0
        count = gains[-1][4] if gains else 0
        return {"ok": bool(result.get("ok")), "gain": gain, "german_count": count,
                "cp_after": session.gs.players["self"].command_points}

    main = _deploy(["panzer_iic", "102_grenadier"])
    alone = _deploy([])
    non_german = _deploy(["t34_1942"])
    observed = {"gain": main["gain"], "german_count": main["german_count"]}
    negatives = {"alone_only_self": {"gain_2": alone["gain"] == 2},
                 "non_german_not_counted": {"gain_2": non_german["gain"] == 2}}
    return {"handler": "case_king_tiger_ramp", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"main": main, "alone": alone, "non_german": non_german},
            "initial_state": "手：king_tiger；支援阵线：panzer_iic＋102_grenadier（德国）"}


def _case_engineers_frontline_ramp(spec):
    """案例「美英铺场小跳」的引擎组件：工兵营按前线占位数加槽，并给全体友军等量加攻。

    观测口径：slots 增量与参照友军（216th_guards）的攻击增量；空前线为反例。
    """
    from match_session import SimulationSession

    def _deploy(frontline, support=("216th_guards",)):
        session = SimulationSession({
            "active": "self",
            "self": {"cp": 20, "slots": 12, "hand": ["15th_engineers"],
                     "support": list(support), "frontline": list(frontline),
                     "deck": ["102_grenadier"] * 4},
            "opp": {"cp": 10, "slots": 12, "hand": [], "deck": ["t34_1942"] * 4}},
            facts=shared_facts(), seed=1)
        reference = next(unit for unit in session.gs.players["self"].units_on_board()
                         if unit.card_id == "216th_guards")
        before_slots = session.gs.players["self"].slots
        before_attack = reference.current_stats(session.gs.facts, session.gs)["attack"]
        result = session.execute("self", {"kind": "deploy", "inst": "15th_engineers#1",
                                          "zone": "support"})
        after_reference = next(unit for unit in session.gs.players["self"].units_on_board()
                               if unit.card_id == "216th_guards")
        after_attack = after_reference.current_stats(session.gs.facts, session.gs)["attack"]
        return {"ok": bool(result.get("ok")),
                "slot_gain": session.gs.players["self"].slots - before_slots,
                "friendly_attack_bonus": after_attack - before_attack}

    main = _deploy(["panzer_iic", "102_grenadier"])
    empty = _deploy([])
    observed = {"slot_gain": main["slot_gain"],
                "friendly_attack_bonus": main["friendly_attack_bonus"]}
    negatives = {"empty_frontline": {"no_slot_gain": empty["slot_gain"] == 0,
                                     "no_attack_bonus": empty["friendly_attack_bonus"] == 0}}
    return {"handler": "case_engineers_frontline_ramp", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"main": main, "empty": empty},
            "initial_state": "手：15th_engineers；前线：panzer_iic＋102_grenadier；支援：216th_guards"}


def _case_ki30_hq_chip(spec):
    """案例「日德剃头」：Ki-30 每次攻击都对敌方总部造成 2 点额外伤害（与攻击目标无关）。

    观测口径：`hq_damage` 中 reason='效果' 的累计值。反例：不出手一回合 → 0。
    """
    from match_session import SimulationSession

    def _run(attack):
        session = SimulationSession({
            "active": "self",
            "self": {"cp": 20, "slots": 12, "hand": ["ki30_ann"],
                     "deck": ["102_grenadier"] * 4},
            "opp": {"cp": 10, "slots": 12, "support": ["t34_1942"],
                    "deck": ["t34_1942"] * 4}}, facts=shared_facts(), seed=1)
        deployed = session.execute("self", {"kind": "deploy", "inst": "ki30_ann#1",
                                            "zone": "frontline"})
        session.execute("self", {"kind": "end_turn"})
        session.execute("opp", {"kind": "end_turn"})
        hq_before = session.gs.players["opp"].hq
        target_unit = False
        if attack:
            request = next((row for row in session.legal_actions("self")
                            if row["kind"] == "attack" and row.get("target")), None)
            if request is not None:
                target_unit = True
                session.execute("self", request)
        effect = sum(entry[2] for entry in session.gs.log
                     if entry[0] == "hq_damage" and entry[1] == "opp"
                     and len(entry) > 3 and entry[3] == "效果")
        return {"ok": bool(deployed.get("ok")), "target_unit": target_unit,
                "effect_hq_damage": effect,
                "hq_loss": hq_before - session.gs.players["opp"].hq}

    main = _run(True)
    idle = _run(False)
    observed = {"effect_hq_damage": main["effect_hq_damage"],
                "target_was_unit": main["target_unit"]}
    negatives = {"idle_turn": {"no_chip": idle["effect_hq_damage"] == 0}}
    return {"handler": "case_ki30_hq_chip", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"main": main, "idle": idle},
            "initial_state": "手：ki30_ann；敌方支援阵线：t34_1942（攻击目标是单位）"}


def _case_michigan_high_op(spec):
    """案例「美法高油」：2nd_michigan 让行动费≥3 的友军移动/攻击时获得 2 指挥点。

    观测口径：`michigan_cp` 事件（after-before）。反例：行动费=1 的友军、或场上没有 2nd_michigan。
    """
    from match_session import SimulationSession

    def _act(op_card, with_michigan):
        support = ([ "2nd_michigan"] if with_michigan else []) + [op_card]
        session = SimulationSession({
            "active": "self",
            "self": {"cp": 10, "slots": 12, "support": support,
                     "deck": ["102_grenadier"] * 4},
            "opp": {"cp": 10, "slots": 12, "deck": ["t34_1942"] * 4}},
            facts=shared_facts(), seed=1)
        actor = next(unit for unit in session.gs.players["self"].units_on_board()
                     if unit.card_id == op_card)
        request = next((row for row in session.legal_actions("self")
                        if row.get("inst") == actor.inst and row["kind"] in ("move", "attack")), None)
        if request is None:
            return {"ok": False, "triggered": False, "cp_gain": 0}
        before = session.gs.players["self"].command_points
        result = session.execute("self", request)
        gains = [entry for entry in session.gs.log if entry[0] == "michigan_cp"]
        return {"ok": bool(result.get("ok")), "triggered": bool(gains),
                "cp_gain": (gains[-1][5] - gains[-1][4]) if gains else 0,
                "cp_net": session.gs.players["self"].command_points - before,
                "action": request["kind"]}

    main = _act("leopold", True)
    low_op = _act("102_grenadier", True)
    no_michigan = _act("leopold", False)
    observed = {"cp_gain": main["cp_gain"], "triggered": main["triggered"]}
    negatives = {"low_operation_cost": {"no_gain": low_op["cp_gain"] == 0},
                 "without_2nd_michigan": {"no_gain": no_michigan["cp_gain"] == 0}}
    return {"handler": "case_michigan_high_op", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"main": main, "low_op": low_op, "no_michigan": no_michigan},
            "initial_state": "2nd_michigan＋leopold 在支援阵线；leopold 行动费 3"}


def _case_maus_sweep(spec):
    """案例「德美大跳」：鼠式部署消灭所有费≤3单位，每消灭 1 个对敌方目标造成 2 点伤害。

    观测口径：`destroyed` 条数与 `damage` 累计。反例：只剩低费单位时无后续目标伤害；无低费单位时不消灭。
    """
    from match_session import SimulationSession

    def _run(opp_support):
        session = SimulationSession({
            "active": "self",
            "self": {"cp": 30, "slots": 12, "hand": ["maus"], "deck": ["102_grenadier"] * 4},
            "opp": {"cp": 10, "slots": 12, "support": list(opp_support),
                    "deck": ["t34_1942"] * 4}}, facts=shared_facts(), seed=1)
        result = session.execute("self", {"kind": "deploy", "inst": "maus#1",
                                          "zone": "support"})
        destroyed = [entry for entry in session.gs.log if entry[0] == "destroyed"]
        damage = sum(entry[3] for entry in session.gs.log
                     if entry[0] == "damage" and len(entry) > 3)
        return {"ok": bool(result.get("ok")), "destroyed_low_cost": len(destroyed),
                "damage_total": damage}

    main = _run(["20th_infantry_regiment", "34th_infantry_regiment", "t34_1942"])
    low_only = _run(["20th_infantry_regiment", "34th_infantry_regiment"])
    no_low = _run(["t34_1942"])
    observed = {"destroyed_low_cost": main["destroyed_low_cost"],
                "damage_total": main["damage_total"]}
    negatives = {"only_low_cost_no_followup": {"no_damage": low_only["damage_total"] == 0},
                 "no_low_cost_units": {"nothing_destroyed": no_low["destroyed_low_cost"] == 0}}
    return {"handler": "case_maus_sweep", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"main": main, "low_only": low_only, "no_low": no_low},
            "initial_state": "手：maus；敌方支援阵线：2 张 1 费＋1 张 5 费"}


def _case_usaaf_filtered_draw(spec):
    """案例「美英跳」：usaaf 抽 1 张美国轰炸机＋1 张美国战斗机；缺任一类型时明确拒绝。

    观测口径：打牌后手牌新增的牌型；反例：牌库没有美国空军时被拒绝（指令留在手牌，零副作用）。
    """
    from scenario import build_state
    from actions import Actions
    from triggers import RuleRegistry
    facts = shared_facts()

    def _run(deck):
        gs = build_state(facts, {"self": {"cp": 10, "slots": 12, "hand": ["usaaf"],
                                          "deck": list(deck)},
                                 "opp": {"cp": 10, "slots": 12, "deck": ["t34_1942"] * 4}})
        gs.active = "self"
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        order = gs.players["self"].hand[0]
        result = actions.play_order("self", order)
        hand = [card.card_id for card in gs.players["self"].hand]
        return {"ok": bool(result.get("ok")), "reason": result.get("reason"),
                "drawn": hand, "types": [facts.get(card_id)["type"] for card_id in hand]}

    main = _run(["sbd_3_dauntless", "duck", "102_grenadier", "t34_1942"] * 2)
    no_air = _run(["102_grenadier", "t34_1942"] * 2)
    observed = {"drawn_bomber": main["types"].count("bomber"),
                "drawn_fighter": main["types"].count("fighter")}
    negatives = {"no_usa_air_rejected": {"rejected": no_air["ok"] is False,
                                         "order_kept": no_air["drawn"] == ["usaaf"]}}
    return {"handler": "case_usaaf_filtered_draw", "observed": observed,
            "expected_ok": all(observed.get(k) == v for k, v in spec["expected"].items()),
            "negatives": negatives, "negatives_count": len(negatives),
            "negatives_ok": all(all(f.values()) for f in negatives.values()),
            "fingerprint": {"main": main, "no_air": no_air},
            "initial_state": "手：usaaf；牌库含 1 张美国轰炸机与 1 张美国战斗机"}


HANDLERS = {"bie4_loop": _bie4_loop, "aura_summon": _aura_summon,
            "weather_veteran": _weather_veteran,
            "case_nichi_selfbomb": _case_nichi_selfbomb,
            "case_king_tiger_ramp": _case_king_tiger_ramp,
            "case_engineers_frontline_ramp": _case_engineers_frontline_ramp,
            "case_ki30_hq_chip": _case_ki30_hq_chip,
            "case_michigan_high_op": _case_michigan_high_op,
            "case_maus_sweep": _case_maus_sweep,
            "case_usaaf_filtered_draw": _case_usaaf_filtered_draw,
            "counter_deathrattle": _counter_deathrattle,
            "counter_weather": _counter_weather,
            "aura_deathrattle": _aura_deathrattle}


def verify_spec(spec, *, write=True):
    errors = spec_schema.validate_spec(spec, handlers=HANDLERS)
    if errors:
        raise ValueError("规格校验失败：%s" % "；".join(errors))
    result = HANDLERS[spec["verification_handler"]](spec)
    result["replay_hash"] = hashlib.sha256(
        json.dumps({"fingerprint": result["fingerprint"],
                    "observed": result["observed"]}, sort_keys=True,
                   ensure_ascii=False).encode("utf-8")).hexdigest()
    verified = bool(result["expected_ok"] and result["negatives_ok"])
    payload = {
        "schema": 1, "task": "combo-verify",
        "combo_id": spec["combo_id"], "version": spec["version"],
        "capability_level": spec["capability_level"],
        "evidence_grade": spec["evidence_grade"],
        "verified": verified,
        "verification": result,
        "limits": ["反例为 handler 定义的失败模式；未覆盖的边界须在 spec.failure_modes 补全",
                   "版本变更后须重验（W-38）"],
        "officially_verified": False,
    }
    if write:
        path = ART / ("combo-verified-%s-%s.json"
                      % (spec["combo_id"], spec["version"]))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
        payload["artifact"] = str(path.relative_to(ROOT))
    return payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", required=True)
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args()
    spec = spec_schema.load_spec(args.spec)
    payload = verify_spec(spec, write=not args.no_write)
    print(json.dumps({"combo_id": payload["combo_id"], "verified": payload["verified"],
                      "capability_level": payload["capability_level"],
                      "evidence_grade": payload["evidence_grade"],
                      "artifact": payload.get("artifact")},
                     ensure_ascii=False))
    return 0 if payload["verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
