# -*- coding: utf-8 -*-
"""W-39：卡组模拟证据（精确卡表 → 确定性复跑/状态哈希）。

与 deck_eval 的区别：本模块用**用户实际卡表**构造对局；同种子复跑校验状态哈希一致
（动作级回放对异卡表仍待支持，已在 limits 注明）。产物给产品 /api/deck-sim 使用。
"""
import hashlib
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
MVP = ROOT / "tools" / "mvp"
for path in (SIM, MVP):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import batch_matches as bm  # noqa: E402
import deckbuilder  # noqa: E402
import legal_deck_batch as ldb  # noqa: E402
from match_session import SimulationSession  # noqa: E402


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                     default=str).encode("utf-8")).hexdigest()


def _parse(code, mode):
    import engine
    catalog = engine.Catalog()
    deck = catalog.parse(code)
    payload = {"game_version": catalog.profile["game_version"], "mode": mode,
               "deck": {"main": deck.get("main") or deck.get("nation"),
                        "ally": deck.get("ally"), "hq": deck.get("hq"),
                        "cards": [{"card_id": c["card_id"], "count": c["count"]}
                                  for c in deck["cards"]]}}
    validation = ldb._validator().validate(payload, deckbuilder.load_profile())
    if not validation.get("valid"):
        raise ValueError("卡组未通过合法性校验：%s" % (validation.get("issues") or validation))
    import mode_rules
    mode_check = mode_rules.validate_deck_mode(payload, mode)
    if not mode_check["ok"]:
        raise ValueError("模式校验失败：%s" % mode_check["issues"])
    return payload


def _new_session(payload, *, seed, mode, opp_main):
    opp_payload = deckbuilder.build_deck(opp_main, mode=mode, seed=seed + 1000)
    players = deckbuilder.scenario_players(payload, opp_payload)
    session = SimulationSession({"self": dict(players["self"], hand=[]),
                                 "opp": dict(players["opp"], hand=[]),
                                 "active": "self"}, seed=seed, mode=mode,
                                shuffle_deck=True)
    session.deck_start = {"main": payload["deck"]["main"],
                          "opp_main": opp_main, "ally": payload["deck"].get("ally")}
    session.mulligan_open = True
    session.deck.draw("self", 4)
    session.deck.draw("opp", 5)
    session.gs.players["opp"].command_points += 1
    session.gs.log.append(("starting_hands", {"self": 4, "opp": 5}))
    return session


def _mulligans(session, seed):
    rng = random.Random("policy-legal-deck-%d" % seed)
    done = {"self": ldb._mulligan_policy(session, "self", rng),
            "opp": ldb._mulligan_policy(session, "opp", rng)}
    if session.mulligan_open:
        session.execute("self", {"kind": "mulligan", "insts": []})
        session.execute("opp", {"kind": "mulligan", "insts": []})
    return done


def _play_once(payload, *, seed, mode, opp_main, max_steps):
    session = _new_session(payload, seed=seed, mode=mode, opp_main=opp_main)
    mulligans = _mulligans(session, seed)
    rng = random.Random("policy-deck-sim-%d" % seed)
    steps = 0
    illegal = None
    while session.outcome() is None and steps < max_steps:
        request, side = bm._choose(session, rng)
        if request is None:
            break
        result = session.execute(side, request)
        if not result.get("ok"):
            illegal = {"request": request, "result": result}
            break
        steps += 1
    observe = session.observe("self")
    record = session.export_replay()
    return {"session": session, "steps": steps, "illegal": illegal,
            "observe": observe, "record": record, "mulligans": mulligans}


def simulate_deck(code, *, mode="standard", seeds=(1,), max_steps=60,
                  opp_main="Soviet"):
    payload = _parse(code, mode)
    games = []
    for seed in list(seeds):
        first = _play_once(payload, seed=seed, mode=mode, opp_main=opp_main,
                           max_steps=max_steps)
        second = _play_once(payload, seed=seed, mode=mode, opp_main=opp_main,
                            max_steps=max_steps)
        state_hash = _hash(first["observe"])
        rerun_ok = state_hash == _hash(second["observe"])
        session = first["session"]
        outcome = session.outcome()
        games.append({
            "seed": seed, "steps": first["steps"], "turns": session.gs.turn,
            "outcome": outcome, "winner": (outcome or {}).get("winner"),
            "terminated_by": ("illegal_action" if first["illegal"] is not None else
                              "outcome" if outcome else
                              "step_cap" if first["steps"] >= max_steps else "no_legal_action"),
            "illegal": first["illegal"], "mulligans": first["mulligans"],
            "state_hash": state_hash, "record_hash": _hash(first["record"]),
            "rerun_state_hash": _hash(second["observe"]),
            "deterministic_reproduction": rerun_ok,
            "deck_sizes": {"self": len(session.gs.players["self"].deck),
                           "opp": len(session.gs.players["opp"].deck)},
        })
    summary = {
        "games": len(games),
        "finished_by_outcome": sum(1 for g in games if g["terminated_by"] == "outcome"),
        "finished_by_step_cap": sum(1 for g in games if g["terminated_by"] == "step_cap"),
        "illegal": sum(1 for g in games if g["illegal"]),
        "deterministic_reproduction": sum(1 for g in games if g["deterministic_reproduction"]),
        "policy": "deterministic_random（非棋力评估）",
        "warning": "确定性策略模拟，只用于结构/执行证据，不推导胜率",
    }
    return {"status": "ok", "mode": mode, "opp_main": opp_main,
            "summary": summary, "games": games, "policy": summary["policy"],
            "limits": ["同种子复跑校验状态哈希；异卡表的动作级回放仍待支持", "对手为同模式参考卡组"]}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", required=True)
    parser.add_argument("--mode", default="standard")
    parser.add_argument("--seeds", default="1")
    args = parser.parse_args()
    seeds = tuple(int(x) for x in args.seeds.split(",") if x.strip())
    print(json.dumps(simulate_deck(args.code, mode=args.mode, seeds=seeds),
                     ensure_ascii=False, indent=1))
