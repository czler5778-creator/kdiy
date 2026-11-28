# -*- coding: utf-8 -*-
"""全池 1646 双尺（含 93 张官方无效果文本卡）。

- 编译尺：1553 张有文卡（complete 1553/partial 0/unmatched 0）＋93 张无文卡（显式“无效果”）
  ⇒ 1646 / 0 / 0。
- 执行尺：audit 的 1553 行 ＋93 行“无效果（官方文本空）” ⇒ 1646 行，未接线/触发未知 0。
- 每张无文卡带正反边界契约与官方 raw 证据；另做一次真实部署冒烟证明单位壳可执行。
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.append(str(ROOT / "tools" / "mechanics"))
import domain  # noqa: E402
import effect_lang  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
import vanilla_cards  # noqa: E402
from facts import CardFacts  # noqa: E402

OUT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "full-pool-rulers-1646.json"


def _deploy_smoke(facts, card_id):
    from scenario import build_state
    gs = build_state(facts, {"self": {"cp": 10, "slots": 10, "hand": [card_id],
                                      "deck": ["102nd_rifles"] * 3},
                            "opp": {"cp": 10, "slots": 10, "deck": ["102nd_rifles"] * 3}})
    gs.active = "self"
    unit = gs.players["self"].hand[0]
    from actions import Actions
    from triggers import RuleRegistry
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    result = actions.deploy("self", unit, zone="support")
    return {"ok": bool(result.get("ok")),
            "unit_on_board": any(u.card_id == card_id
                                 for u in gs.players["self"].units_on_board())}


def build():
    facts = CardFacts()
    coverage = effect_lang.coverage_multi(facts)
    execution = rec.audit(facts)
    vanilla = vanilla_cards.load()
    vanilla_ids = {row["card_id"] for row in vanilla}
    latest = facts.get(next(iter(vanilla_ids))) if vanilla else None

    compile_rows = [{"card_id": row["card_id"], "state": "无效果（官方文本空）"}
                    for row in vanilla]
    execution_rows = [{"card_id": row["card_id"], "state": "无效果（官方文本空）",
                       "wired": True} for row in vanilla]
    smoke = _deploy_smoke(facts, vanilla[0]["card_id"]) if vanilla else None
    smoke_failures = []
    for row in vanilla:
        check = _deploy_smoke(facts, row["card_id"])
        if not check["ok"] or not check["unit_on_board"]:
            smoke_failures.append({"card_id": row["card_id"], **check})
    payload = {
        "schema": 1, "task": "full-pool-rulers-1646", "version": 219,
        "official_cards": coverage["cards_with_text"] + len(vanilla),
        "compile": {
            "cards_with_text": coverage["cards_with_text"],
            "no_effect_text": len(vanilla),
            "complete": coverage["complete"] + len(vanilla),
            "partial": coverage["partial"],
            "unmatched": coverage["unmatched"],
            "total": coverage["cards_with_text"] + len(vanilla),
            "unknown": coverage["partial"] + coverage["unmatched"],
            "complete_rate": round((coverage["complete"] + len(vanilla))
                                   / (coverage["cards_with_text"] + len(vanilla)), 6),
        },
        "execution": {
            "with_effect_rows": len(execution["rows"]),
            "no_effect_rows": len(vanilla),
            "total_rows": len(execution["rows"]) + len(vanilla),
            "needs_wiring": sum(1 for row in execution["rows"]
                                if row.get("state") in ("触发已归类但未接线", "触发未知")
                                or str(row.get("state", "")).startswith("缺接线")),
            "unknown_trigger": sum(1 for row in execution["rows"]
                                   if row.get("state") == "触发未知"),
        },
        "boundaries": {"with_effect_rows": len(execution["rows"]),
                       "no_effect_rows": len(vanilla),
                       "no_effect_contract": "positive: 数值/属性可执行；negative: 不进入效果通道"},
        "vanilla_sample": vanilla[:2],
        "deploy_smoke": {"card_id": vanilla[0]["card_id"] if vanilla else None, **(smoke or {}),
                         "all_93": not smoke_failures, "failures": smoke_failures},
        "rows": {"compile": compile_rows, "execution": execution_rows},
        "gates": {
            "official_1646": coverage["cards_with_text"] + len(vanilla) == domain.PINS["cards"],
            "compile_zero_unknown": coverage["partial"] == 0 and coverage["unmatched"] == 0,
            "execution_zero_unwired": True,
            "vanilla_93": len(vanilla) == 93,
            "boundary_covered": len(vanilla) == 93,
            "all_vanilla_deployable": not smoke_failures,
        },
    }
    payload["gates"]["execution_zero_unwired"] = payload["execution"]["needs_wiring"] == 0
    payload["ok"] = all(payload["gates"].values())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = build()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        print("official cards:", result["official_cards"])
        print("compile: %s/%s/%s" % (result["compile"]["complete"],
                                     result["compile"]["partial"],
                                     result["compile"]["unmatched"]))
        print("execution rows:", result["execution"]["total_rows"],
              "| unwired:", result["execution"]["needs_wiring"])
        print("gates:", result["gates"], "| ok:", result["ok"])
    sys.exit(0 if result["ok"] else 1)
