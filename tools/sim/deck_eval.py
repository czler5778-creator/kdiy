# -*- coding: utf-8 -*-
"""W-22：卡组评价（同条件对照、可追溯、不推导无依据胜率）。

输入：两份卡组 payload（`deckbuilder.build_deck` 的产物，或显式 39 张列表包装）。
输出：同种子、同模式、同策略、同 max_steps 下的**环境读数**（终止原因/步数/回放/合法性），
      以及"改一张再测"的**同条件对照**（variant）。
明确不宣称：胜率、强度排名、任何统计显著性（n 很小；`officially_verified=false`）。
所有读数带种子与哈希，可逐场重放。
"""
import copy
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

import deckbuilder  # noqa: E402
import legal_deck_batch as ldb  # noqa: E402

SCOPE = ("卡组评价=机器对局环境读数（同种子/同模式/同策略/同步数上限）；"
         "不据此推导胜率、强度排名或统计显著性；officially_verified=false")


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     default=str).encode("utf-8")).hexdigest()


def deck_signature(payload):
    """卡组签名：主国/盟国/模式/卡牌计数（排序后）。"""
    deck = payload["deck"]
    cards = sorted((e["card_id"], e["count"]) for e in deck["cards"])
    return _hash({"main": deck["main"], "ally": deck.get("ally"),
                  "mode": payload.get("mode"), "cards": cards})


def _payload_from(payload_or_spec, mode="standard"):
    """接受 deckbuilder payload，或 {'main','ally','cards':[(id,count)]} 简写。"""
    if "deck" in payload_or_spec:
        return payload_or_spec
    spec = payload_or_spec
    profile = deckbuilder.load_profile()
    return {
        "game_version": profile["game_version"],
        "mode": spec.get("mode", mode),
        "deck": {
            "main": spec["main"],
            "ally": spec.get("ally"),
            "hq": spec.get("hq") or profile["nations"][spec["main"]]["hq"],
            "cards": [{"card_id": cid, "count": count}
                      for cid, count in spec["cards"]],
        },
    }


def _validate(payload):
    validator = ldb._validator()
    result = validator.validate(payload, deckbuilder.load_profile())
    return {"valid": bool(result.get("valid")), "status": result.get("status"),
            "issues": result.get("issues") or [],
            "cards": sum(e["count"] for e in payload["deck"]["cards"])}


def evaluate(deck_self, deck_opp, seeds, *, max_steps=120, main=None, opp_main=None):
    """在给定种子上评价：A 为 self、B 为 opp。返回可追溯报告。"""
    decks = {"self": _payload_from(deck_self), "opp": _payload_from(deck_opp)}
    validations = {side: _validate(payload) for side, payload in decks.items()}
    rows = []
    for seed in list(seeds):
        match = ldb.play_match(seed,
                               main=decks["self"]["deck"]["main"],
                               opp_main=decks["opp"]["deck"]["main"],
                               ally=decks["self"]["deck"].get("ally"),
                               mode=decks["self"].get("mode", "standard"),
                               max_steps=max_steps)
        rows.append({
            "seed": seed,
            "outcome": match["outcome"],
            "winner": (match["outcome"] or {}).get("winner"),
            "steps": match["steps"],
            "turns": match["turns"],
            "terminated_by": match["terminated_by"],
            "replay_ok": match["replay_ok"],
            "state_hash": match["state_hash"],
            "record_hash": match["record_hash"],
        })
    summary = {
        "n": len(rows),
        "outcome": sum(1 for r in rows if r["terminated_by"] == "outcome"),
        "step_cap": sum(1 for r in rows if r["terminated_by"] == "step_cap"),
        "no_legal_action": sum(1 for r in rows if r["terminated_by"] == "no_legal_action"),
        "illegal_from_legal_list": sum(
            1 for r in rows if r["terminated_by"] == "illegal_action_from_legal_list"),
        "replay_ok": sum(1 for r in rows if r["replay_ok"]),
        "steps_total": sum(r["steps"] for r in rows),
        "avg_steps": round(sum(r["steps"] for r in rows) / len(rows), 2) if rows else 0,
        "winner_self": sum(1 for r in rows if r["winner"] == "self"),
        "winner_opp": sum(1 for r in rows if r["winner"] == "opp"),
    }
    report = {
        "schema": 1,
        "task": "W-22",
        "decks": {side: {"signature": deck_signature(p), "validation": validations[side]}
                  for side, p in decks.items()},
        "traceability": {
            "mode": decks["self"].get("mode", "standard"),
            "seeds": list(seeds),
            "max_steps": max_steps,
            "policy": "batch_matches._choose（确定性随机）",
            "game_version": deckbuilder.load_profile()["game_version"],
        },
        "summary": summary,
        "rows": rows,
        "batch_hash": _hash([(r["seed"], r["steps"], r["state_hash"], r["terminated_by"])
                             for r in rows]),
        "scope": SCOPE,
        "officially_verified": False,
    }
    return report


def replace_card(payload, from_id, to_id):
    """把卡组里 1 张 from_id 换成 to_id（用于同条件对照；不校合法性——由 evaluate 校验并如实报）。"""
    new = copy.deepcopy(payload)
    cards = new["deck"]["cards"]
    for entry in cards:
        if entry["card_id"] == from_id and entry["count"] > 0:
            entry["count"] -= 1
            if entry["count"] == 0:
                cards.remove(entry)
            hit = next((e for e in cards if e["card_id"] == to_id), None)
            if hit is not None:
                hit["count"] += 1
            else:
                cards.append({"card_id": to_id, "count": 1})
            return new
    raise ValueError("卡组里没有 %s" % from_id)


def evaluate_variant(base_self, base_opp, from_id, to_id, seeds, *, max_steps=120):
    """同条件对照：基础卡组 vs 改一张后的卡组（同一批种子/模式/策略）。"""
    base = evaluate(base_self, base_opp, seeds, max_steps=max_steps)
    variant_payload = replace_card(_payload_from(base_self), from_id, to_id)
    variant = evaluate(variant_payload, base_opp, seeds, max_steps=max_steps)
    diff = {
        "signature_changed": (base["decks"]["self"]["signature"]
                              != variant["decks"]["self"]["signature"]),
        "validation_changed": (base["decks"]["self"]["validation"]["status"]
                               != variant["decks"]["self"]["validation"]["status"]),
        "steps_delta": variant["summary"]["steps_total"] - base["summary"]["steps_total"],
        "outcomes_changed": (base["summary"]["outcome"] != variant["summary"]["outcome"]),
        "replay_ok_both": (base["summary"]["replay_ok"] == base["summary"]["n"]
                           and variant["summary"]["replay_ok"] == variant["summary"]["n"]),
        "note": "同种子同条件对照；步数/终止变化只作环境读数，不代表强弱",
    }
    return {"base": base, "variant": variant, "diff": diff,
            "scope": SCOPE, "officially_verified": False}
