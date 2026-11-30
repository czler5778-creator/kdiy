# -*- coding: utf-8 -*-
"""KDIY 卡组分析服务：代码 → 39 张 → 校验 → 曲线/角色 → 逐卡档案 → 结构化 JSON。

用途：给桌面 UI / AI 会话提供确定性分析结果；不调用 LLM。
逐卡信息来自 card dossier：L1 模板（全池可离线）+ L2 实测（有则用，无则标注未实测）。
"""
from __future__ import annotations

import argparse
import json
import sys

from . import common, compile as compile_mod, dossier


def _validation_payload(catalog, deck, mode):
    from validator import validate
    body = {"game_version": catalog.profile["game_version"], "mode": mode,
            "deck": deck, "original_deck": deck, "constraints": {}}
    return validate(body, catalog.profile)


def _ensure_l1(card_ids, catalog):
    store = dossier.load()
    missing = []
    for card_id in card_ids:
        row = store.get("cards", {}).get(str(card_id))
        current = {"text_sha": common.card_text_sha(catalog, card_id),
                   "sim_version": common.sim_version(),
                   "analysis_version": common.analysis_version()}
        if (row is None
                or row.get("version") != current
                or not _latest_live(row, "compile")):
            missing.append(card_id)
    if not missing:
        return 0
    items = [{"card_id": card_id, "source": "effect_snapshot", "kind": "compile",
              "facts": compile_mod.compile_facts(card_id, catalog),
              "evidence": "tools/sim/effect_lang.py", "confidence": "static"}
             for card_id in missing]
    dossier.record_many(items, catalog)
    return len(items)


def _latest_live(row, kind):
    for rev in reversed((row or {}).get("revisions", [])):
        if rev.get("kind") == kind and not rev.get("stale"):
            return rev
    return None


def card_view(card_id, catalog):
    facts = common.card_facts(catalog, card_id)
    row = dossier.get(card_id) or {}
    compile_rev = _latest_live(row, "compile")
    probe_rev = _latest_live(row, "probe")
    compile_facts = (compile_rev or {}).get("facts") or {}
    probe_facts = (probe_rev or {}).get("facts") or {}
    current = {"text_sha": common.card_text_sha(catalog, card_id),
               "sim_version": common.sim_version(),
               "analysis_version": common.analysis_version()}
    stale = bool(row) and row.get("version") != current
    return {
        "card_id": card_id,
        "name": facts.get("name"),
        "type": facts.get("type"),
        "nation": facts.get("nation"),
        "cost": facts.get("cost"),
        "attack": facts.get("attack"),
        "defense": facts.get("defense"),
        "templates": compile_facts.get("templates") or [],
        "coverage": compile_facts.get("coverage") or "missing",
        "roles": compile_facts.get("roles") or [],
        "depth": row.get("depth", "L0"),
        "probe": ({"ok": probe_facts.get("ok"), "summary": probe_facts.get("summary"),
                   "scenario": probe_facts.get("scenario")} if probe_rev else None),
        "stale": stale,
    }


def analyze(code, mode="standard", goal="", probe_missing=False):
    catalog = common.load_catalog()
    deck = catalog.parse(code)
    total = sum(entry["count"] for entry in deck["cards"])
    validation = _validation_payload(catalog, deck, mode)
    card_ids = [entry["card_id"] for entry in deck["cards"]]
    compiled = _ensure_l1(card_ids, catalog)
    if probe_missing:
        from . import probe as probe_mod
        for card_id in card_ids:
            row = dossier.get(card_id) or {}
            if not _latest_live(row, "probe"):
                probe_mod.probe_card(card_id, catalog)
                probe_mod.record_probe(card_id, catalog)

    curve = {}
    weighted = 0
    known = 0
    roles = {}
    coverage = {"complete": 0, "unmatched": 0, "no_effect": 0, "missing": 0}
    probe_ok = probe_failed = no_probe = 0
    cards = []
    for entry in deck["cards"]:
        view = card_view(entry["card_id"], catalog)
        view["count"] = entry["count"]
        cards.append(view)
        coverage[view["coverage"]] = coverage.get(view["coverage"], 0) + 1
        if view["probe"] and view["probe"].get("ok"):
            probe_ok += 1
        elif view["probe"]:
            probe_failed += 1
        else:
            no_probe += 1
        for role in view["roles"]:
            roles.setdefault(role, []).append(entry["card_id"])
        cost = view.get("cost")
        if type(cost) is int:
            curve[str(cost)] = curve.get(str(cost), 0) + entry["count"]
            weighted += cost * entry["count"]
            known += entry["count"]

    issues = []
    if not validation.get("valid"):
        issues.append({"code": "DECK_INVALID", "message": "构筑校验未通过",
                       "evidence": validation.get("metrics") or validation.get("issues")})
    unmatched = [c["card_id"] for c in cards if c["coverage"] == "unmatched"]
    if unmatched:
        issues.append({"code": "TEMPLATE_UNMATCHED", "count": len(unmatched),
                       "message": "%d 张卡牌文未能编译成模板，只能按卡文说明" % len(unmatched),
                       "evidence": unmatched[:10]})
    if no_probe:
        issues.append({"code": "NOT_SIMULATED", "count": no_probe,
                       "message": "%d 张卡尚未实测（深度<L2），其作用只来自模板/卡文" % no_probe,
                       "evidence": [c["card_id"] for c in cards if not c["probe"]][:10]})

    return {
        "status": "ok",
        "code": catalog.export(deck),
        "mode": mode,
        "goal": goal,
        "version": {"game_version": catalog.profile["game_version"],
                    "sim_version": common.sim_version()},
        "deck": {"main": deck.get("main"), "ally": deck.get("ally"),
                 "hq": deck.get("hq"), "total": total, "distinct": len(deck["cards"])},
        "validation": validation,
        "curve": {"hist": dict(sorted(curve.items(), key=lambda pair: int(pair[0]))),
                  "mean_cost": round(weighted / known, 2) if known else None,
                  "early_le2": sum(count for cost, count in curve.items() if int(cost) <= 2)},
        "roles": {role: sorted(ids) for role, ids in roles.items()},
        "coverage": {**coverage, "probe_ok": probe_ok, "probe_failed": probe_failed,
                     "no_probe": no_probe, "l1_compiled_now": compiled},
        "cards": cards,
        "issues": issues,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 卡组分析服务")
    parser.add_argument("--code", default="", help="卡组代码；空则从 stdin 读 JSON")
    parser.add_argument("--mode", default="standard")
    parser.add_argument("--goal", default="")
    parser.add_argument("--probe", action="store_true", help="对未实测卡补跑探针（慢）")
    args = parser.parse_args(argv)
    if args.code:
        request = {"code": args.code, "mode": args.mode, "goal": args.goal,
                   "probe": args.probe}
    else:
        raw = sys.stdin.read() if not sys.stdin.isatty() else "{}"
        request = json.loads(raw or "{}")
    try:
        result = analyze(request.get("code") or "", request.get("mode") or "standard",
                         request.get("goal") or "", bool(request.get("probe")))
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "error", "error": "%s: %s" % (type(exc).__name__, str(exc)[:300])},
                         ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
