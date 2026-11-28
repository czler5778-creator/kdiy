# -*- coding: utf-8 -*-
"""W-21：**合法 39 张卡组**的批量对局 ＋ 同种子确定性回放（轮 353）。

与 `batch_matches` 的区别（该模块自己是测试场景、不冒充官方卡组）：
  · 每局由 W-19 `deckbuilder` 生成**通过官方规则校验**的 39 张卡组（主国/盟国按种子确定）；
  · 开局走 W-20 `SimulationSession.from_deck`（先手 4／后手 5＋1CP）并执行**起手换牌**
    （策略：确定性地换掉费用 ≥6 的牌，最多 3 张）；
  · 对局仍用 `batch_matches._choose` 的确定性随机策略；每局导出回放并**独立回放校验**
    （终局哈希＋动作序列），同种子两次批量必须逐场一致。
不宣称：策略强度/胜率；回放只能证明"同种子同轨迹"。

产出：`artifacts/sim/full-pool-20261016/legal-deck-batch-353.json`（--build）。
"""
import argparse
import copy
import hashlib
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

import batch_matches as bm  # noqa: E402
import deckbuilder  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "legal-deck-batch-353.json"
MAX_STEPS = 160


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     default=str).encode("utf-8")).hexdigest()


def _mulligan_policy(session, side, rng):
    """确定性换牌：换掉费用 ≥6 的起始手牌（最多 3 张；不换则空操作）。"""
    hand = list(session.gs.players[side].hand)
    picks = [inst for inst in hand
             if (session.facts.get(inst.card_id).get("cost") or 0) >= 6][:3]
    # 走 execute 以便**进入 history**（回放必须能复现换牌动作）；空选择＝保留全部。
    return session.execute(side, {"kind": "mulligan",
                                  "insts": [inst.inst for inst in picks]})


def play_match(seed, *, main="Germany", opp_main="Soviet", ally=None,
               mode="standard", max_steps=MAX_STEPS, facts=None):
    from match_session import SimulationSession
    session = SimulationSession.from_deck(main=main, opp_main=opp_main, ally=ally,
                                          seed=seed, mode=mode, facts=facts)
    rng = random.Random("policy-legal-deck-%d" % seed)
    mulligans = {
        "self": _mulligan_policy(session, "self", rng),
        "opp": _mulligan_policy(session, "opp", rng),
    }
    if session.mulligan_open:
        # 理论上两侧已各提交一次；若仍开着，用"保留全部"显式关闭。
        session.execute("self", {"kind": "mulligan", "insts": []})
        session.execute("opp", {"kind": "mulligan", "insts": []})
    # 若先手换牌后 legal_actions 仍停在换牌窗口，显式关闭（执行一次空换牌以外的方法：先手若已换完，
    # 窗口仍在直到对方也换；这里直接调用 opp 换牌后窗口关闭）。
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
    record = session.export_replay()
    state_hash = _hash(session.observe("self"))
    try:
        from match_session import SimulationSession as SS
        replayed = SS.replay(copy.deepcopy(record))
        replay_ok = _hash(replayed.observe("self")) == state_hash
        replay_note = "ok" if replay_ok else "终局哈希不一致"
        from match_session import _canonical as _canon
        replay_actions_match = ([_canon(row) for row in replayed.history]
                                == [_canon(row) for row in session.history])
    except Exception as exc:                                # noqa: BLE001
        replay_ok, replay_note, replay_actions_match = False, "%s: %s" % (
            type(exc).__name__, exc), False
    terminated = ("illegal_action_from_legal_list" if illegal is not None
                  else "outcome" if session.outcome() else
                  "step_cap" if steps >= max_steps else "no_legal_action")
    return {
        "seed": seed,
        "steps": steps,
        "turns": session.gs.turn,
        "outcome": session.outcome(),
        "terminated_by": terminated,
        "illegal": illegal,
        "mulligans": mulligans,
        "deck_start": session.deck_start,
        "deck_sizes": {"self": len(session.gs.players["self"].deck),
                       "opp": len(session.gs.players["opp"].deck)},
        "state_hash": state_hash,
        "record_hash": _hash(record),
        "replay_ok": replay_ok,
        "replay_note": replay_note,
        "replay_actions_match": replay_actions_match,
        "engine_rng_calls": getattr(getattr(session.deck, "rng", None), "calls", None),
    }


def _valid_decks(seed, main, opp_main, ally, mode):
    validator = _validator()
    payloads = [deckbuilder.build_deck(main, ally=ally, mode=mode, seed=seed),
                deckbuilder.build_deck(opp_main, mode=mode, seed=seed + 1000)]
    out = []
    for payload in payloads:
        result = validator.validate(payload, deckbuilder.load_profile())
        out.append({"valid": bool(result.get("valid")),
                    "status": result.get("status"),
                    "cards": sum(e["count"] for e in payload["deck"]["cards"])})
    return out


def _validator():
    import pathlib as _pathlib
    path = ROOT / "tools" / "deck_rules"
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
    import validator
    return validator


def run_batch(seeds, *, main="Germany", opp_main="Soviet", ally=None,
              mode="standard", max_steps=MAX_STEPS, facts=None):
    seeds = list(seeds)
    matches = []
    for seed in seeds:
        match = play_match(seed, main=main, opp_main=opp_main, ally=ally,
                           mode=mode, max_steps=max_steps, facts=facts)
        match["decks"] = _valid_decks(seed, main, opp_main, ally, mode)
        matches.append(match)
    summary = {
        "matches": len(matches),
        "finished_by_outcome": sum(1 for m in matches if m["terminated_by"] == "outcome"),
        "finished_by_step_cap": sum(1 for m in matches if m["terminated_by"] == "step_cap"),
        "no_legal_action": sum(1 for m in matches if m["terminated_by"] == "no_legal_action"),
        "illegal_from_legal_list": sum(1 for m in matches
                                       if m["terminated_by"] == "illegal_action_from_legal_list"),
        "replay_ok": sum(1 for m in matches if m["replay_ok"]),
        "mulligan_executed": sum(1 for m in matches
                                 if m["mulligans"]["self"].get("ok")
                                 or m["mulligans"]["opp"].get("ok")),
        "decks_valid": sum(1 for m in matches if all(d["valid"] for d in m["decks"])),
        "total_steps": sum(m["steps"] for m in matches),
        "winner_self": sum(1 for m in matches
                           if (m["outcome"] or {}).get("winner") == "self"),
        "winner_opp": sum(1 for m in matches
                          if (m["outcome"] or {}).get("winner") == "opp"),
    }
    batch_hash = _hash([{k: m[k] for k in ("seed", "steps", "state_hash", "record_hash",
                                           "terminated_by")} for m in matches])
    return {"seeds": seeds, "summary": summary, "batch_hash": batch_hash,
            "matches": matches, "officially_verified": False,
            "scope": ("合法 39 张卡组（W-19 deckbuilder＋官方校验）＋起手换牌（W-20）＋确定性策略；"
                      "回放证明同种子同轨迹，不代表棋力/胜率")}


def main(argv=None):
    parser = argparse.ArgumentParser(description="W-21 合法卡组批量对局")
    parser.add_argument("--seeds", type=int, default=24)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args(argv)
    report = run_batch(range(1, args.seeds + 1))
    if args.build:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8")
        print("已写", ARTIFACT.relative_to(ROOT))
    print("summary:", report["summary"])
    print("batch_hash:", report["batch_hash"][:16])
    return 0


if __name__ == "__main__":
    sys.exit(main())
