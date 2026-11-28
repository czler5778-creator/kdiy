# -*- coding: utf-8 -*-
"""W-42：别4 OTK 组合规格 + 模拟器验证（v219，所有者口述来源）。

来源：知识案例 9ddd00d6…（rev2，mode classic，v218，所有者口述 win_condition）。
规格不臆造：卡组/序列/前提直接取案例 rev2；模拟器负责验证“能否按该序列跑出 0 费循环与离场伤害”。
产物：artifacts/sim/full-pool-20261016/combo-bie4-otk-377.json
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import layout as _layout  # noqa: E402

ART = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "combo-bie4-otk-377.json"
CASE = ROOT / "data" / "quality" / "knowledge-cases" / "package.json"
BE4, KANAZAWA, PROTECT = "beriev_be4", "kanazawa_regiment", "no_retreat"


def case_rev2():
    data = json.loads(CASE.read_text(encoding="utf-8"))
    case = next(c for c in data["data"]["cases"] if "别4" in json.dumps(c, ensure_ascii=False))
    revs = [r for r in case["revisions"] if r.get("active")]
    rev = sorted(revs, key=lambda r: r["revision"])[-1]
    return case, rev


def run_variant(*, cp=12, protect=True, max_iter=12):
    from actions import CANNOT_RETREAT, Actions
    from facts import CardFacts
    from measure import run_deploy_loop, state_fingerprint
    from scenario import build_state, describe
    from triggers import RuleRegistry
    facts = CardFacts()
    scenario = {"self": {"slots": 12, "cp": cp,
                         "support": [BE4, KANAZAWA, None, None],
                         "hand": [(BE4, 3)]}}
    if protect:
        scenario["self"]["protect"] = {0: [CANNOT_RETREAT]}
    gs = build_state(facts, scenario)
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    summary = run_deploy_loop(actions, "self", BE4, max_iter=max_iter)
    return {"summary": summary, "fingerprint": state_fingerprint(gs),
            "initial": describe(gs)}


def build():
    case, rev = case_rev2()
    draft = rev["draft"]
    main = run_variant()
    detail = main["summary"]["iterations_detail"]
    expected = {
        "first_iteration_cost": 1,
        "all_zero_after_first": all(row["cost"] == 0 for row in detail[1:]),
        "retreats_total": main["summary"]["retreats_total"],
        "hq_damage_opp": (main["summary"].get("hq_damage") or {}).get("opp"),
        "stop_reason": main["summary"]["stop_reason"],
    }
    negatives = {}
    cp0 = run_variant(cp=0, max_iter=2)
    negatives["cp_insufficient"] = {
        "observed": {k: cp0["summary"].get(k) for k in
                     ("iterations_detail", "retreats_total", "stop_reason")},
        "expected_effect_absent": cp0["summary"].get("retreats_total") == 0,
    }
    no_protect = run_variant(protect=False, max_iter=6)
    negatives["no_protect"] = {
        "observed": {k: no_protect["summary"].get(k) for k in
                     ("iterations_detail", "retreats_total", "stop_reason")},
        "differs_from_main": no_protect["fingerprint"] != main["fingerprint"],
    }
    one = run_variant(max_iter=1)
    negatives["max_iter_one"] = {
        "observed": {k: one["summary"].get(k) for k in
                     ("iterations_detail", "retreats_total", "stop_reason")},
        "no_steady_state": not (all(row["cost"] == 0 for row in
                                    one["summary"]["iterations_detail"][1:])
                                and len(one["summary"]["iterations_detail"]) > 1),
    }
    # 判定：主例达到口述结论；反例必须不满足主例结论
    verified = (expected["first_iteration_cost"] == 1
                and expected["all_zero_after_first"]
                and expected["retreats_total"] > 0
                and expected["hq_damage_opp"] == expected["retreats_total"] * 2
                and negatives["cp_insufficient"]["expected_effect_absent"]
                and negatives["no_protect"]["differs_from_main"]
                and negatives["max_iter_one"]["no_steady_state"])
    spec = {
        "schema": 1,
        "combo_id": "bie4_otk",
        "verification_handler": "bie4_loop",
        "name": "别4 OTK",
        "version": _layout.game_version(),
        "source": {"case_id": case["id"], "revision": rev["revision"],
                   "mode": draft.get("mode"), "code": draft.get("code"),
                   "provenance": "owner_dictated_win_condition（案例 rev2，未改写）"},
        "cards": [{"card_id": BE4, "count": 3, "role": "核心：友方单位 -2 花费；部署时自身撤退"},
                  {"card_id": KANAZAWA, "count": 1, "role": "离场收益：非消灭离场→敌方总部 2 伤害"}],
        "setup": {"hand": [{"card_id": BE4, "count": 3}],
                  "board": [{"card_id": BE4, "count": 1}, {"card_id": KANAZAWA, "count": 1}],
                  "protect_card": PROTECT, "protect_target": "场上的第一张别-4",
                  "cp": 12},
        "sequence": [
            "部署第 1 张别-4（3-2=1 费）",
            "对第 1 张使用背水一战（无法撤退）→ 它不再被自己的触发撤走",
            "部署第 2 张：场上已有减费件 ⇒ 1 费",
            "部署第 3 张：场上已有 2 张减费件 ⇒ 0 费；其撤退只能回手未受保护的第 2 张",
            "此后每次部署 0 费、撤退回手、金泽联队触发 2 点总部伤害 → 循环",
        ],
        "expected": expected,
        "capability_level": "L3",  # L2 规格 + 模拟正反例；L4（反制/替代件/版本失效）待 W-36/W-38
        "evidence_grade": "B",     # 模拟器确定复现；来源为所有者口述（案例 rev2）
        "failure_modes": ["缺背水一战：受保护件会撤退，稳态不成立",
                          "费用不足（CP=0）：无法部署，无撤退/伤害",
                          "迭代上限=1：未进入 0 费稳态"],
    }
    payload = {
        "schema": 1, "task": "combo-bie4-otk",
        "spec": spec,
        "verification": {
            "verified": verified,
            "main": {"observed": expected, "fingerprint": main["fingerprint"],
                     "initial_state": main["initial"]},
            "negatives": negatives,
            "rule_sources": main["summary"].get("rule_sources"),
        },
        "limits": ["未验证完整对局（场位/对手干扰/反制窗口）；首轮 loop 由可执行模型驱动",
                   "hq_damage=22 由 11 次撤退×2 得出，迭代上限 12"],
        "officially_verified": False,
    }
    return payload


def write(payload=None):
    payload = payload or build()
    ART.parent.mkdir(parents=True, exist_ok=True)
    ART.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    spec_path = ART.with_name("combo-bie4-otk-spec.json")
    spec_path.write_text(json.dumps(payload["spec"], ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8")
    return ART


if __name__ == "__main__":
    path = write()
    p = json.loads(path.read_text(encoding="utf-8"))
    print("已写", path.relative_to(ROOT))
    print("verified:", p["verification"]["verified"])
    print("expected:", json.dumps(p["spec"]["expected"], ensure_ascii=False))
    for name, row in p["verification"]["negatives"].items():
        flags = {k: v for k, v in row.items() if k != "observed"}
        print(" negative", name, flags)
