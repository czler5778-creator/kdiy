# -*- coding: utf-8 -*-
"""ITEM-0033：主国固定时，比较「纯主国」与合法盟国，自动选择盟国与核心轴组合。

口径（对应验收 ①②③）：
  ① 主国固定，官方候选逐个来自 `Catalog.candidates`（主国全员＋盟国非精英，模式卡池过滤）；
     每个候选展示**轴的证据**（sources/payoffs 与副本数、条件）与最终牌组。
  ② 比较维度只用现有结构化读数：轴完整度、目标职责覆盖、解场（防守）、低费（发力时段）、
     资源（补牌/生成），并记录取舍（其余候选在哪些维度更高）；指定盟国是**硬限制**，不比较也不换。
  ③ 最终国家与完整牌组走**同一个** `build.construct`＋官方 `validate`（规则/模式/收藏预算/核心）；
     不可行与拒绝路径逐个记录理由，结果确定性可重跑（input/result 哈希）。

边界：这些是结构与资源证据，**不是**胜率或策略强度；不调用模型/账号接口；不自动合成卡牌。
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
import build as builder  # noqa: E402
from deck_methods import selection_priorities  # noqa: E402

STYLE_LIST = ("aggro", "balanced", "control")
# 每档风格比较维度的优先顺序（文档化，固定）：
PRIORITIES = {
    "aggro": ("tempo", "goal_roles", "axis_complete", "resource", "defense"),
    "control": ("defense", "resource", "goal_roles", "axis_complete", "tempo"),
    "balanced": ("axis_complete", "goal_roles", "resource", "defense", "tempo"),
}
DIMENSION_NAMES = {
    "axis_complete": "轴完整度（来源与收益都在场的轴数）",
    "goal_roles": "目标职责覆盖（目标/风格点名的职责里有牌的种数）",
    "resource": "资源（补牌＋生成副本数）",
    "defense": "防守（解场/压制副本数）",
    "tempo": "发力时段（部署费≤2 的副本数）",
    "axis_pairs": "轴配对数（结构化关系条数）",
}
ARTIFACT = ROOT / "artifacts/deck-methods/ally-selection-406.json"


def _canon(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     default=str).encode()).hexdigest()


def official_candidates(catalog, main, ally, mode, constraints):
    """该组合的官方候选（不读玩家牌组）；纯主国＝ally None。"""
    seed = {"main": main, "ally": ally, "hq": None, "cards": []}
    pool = catalog.candidates(seed, mode, constraints)
    if ally is None:
        return pool, []
    ally_pool = [card for card in pool
                 if ally in ({card.get("faction"), card.get("exile")} - {None})
                 and main not in ({card.get("faction"), card.get("exile")} - {None})]
    return pool, ally_pool


def _deck_metrics(catalog, deck, review_report, goal, style, ally):
    roles = review_report["roles"]
    def copies(*names):
        return sum(entry["count"] for name in names for entry in roles.get(name) or [])
    cards = [{**catalog.official_details(entry["card_id"]), "count": entry["count"]}
             for entry in deck["cards"]]
    early = sum(card["count"] for card in cards
                if type(card["cost"]) is int and card["cost"] <= 2)
    total_cost = sum((card["cost"] or 0) * card["count"] for card in cards if type(card["cost"]) is int)
    axes = review_report["axes"]
    complete = [axis for axis in axes if axis["source_copies"] > 0 and axis["payoff_copies"] > 0]
    priorities = selection_priorities(goal, style)
    covered = [name for name in priorities if copies(name) > 0]
    ally_cards = [card for card in cards
                  if ally is not None and ally in ({card.get("faction"), card.get("exile")} - {None})
                  and card.get("faction") != deck["main"]]
    return {
        "axis_complete": len(complete),
        "axis_pairs": sum(len(axis["relations"]) for axis in axes),
        "goal_roles": len(covered),
        "resource": copies("draw", "generation"),
        "defense": copies("removal", "denial"),
        "tempo": early,
        "buff": copies("buff"),
        "ally_copies": sum(card["count"] for card in ally_cards),
        "avg_cost": round(total_cost / max(1, sum(card["count"] for card in cards)), 2),
        "goal_role_names": covered,
    }


def _axis_evidence(review_report):
    return [{"id": axis["id"], "name": axis["name"],
             "sources": axis["sources"], "payoffs": axis["payoffs"],
             "source_copies": axis["source_copies"], "payoff_copies": axis["payoff_copies"],
             "conditions": axis["conditions"]}
            for axis in review_report["axes"]]


def _build_option(catalog, payload, ally, fixed):
    main, mode, style = payload["main"], payload["mode"], payload["style"]
    goal, constraints, core = payload.get("goal", ""), payload.get("constraints") or {}, payload.get("core") or []
    label = ally or "纯主国"
    pool, ally_pool = official_candidates(catalog, main, ally, mode, constraints)
    option = {"ally": ally, "label": label, "fixed": fixed,
              "official_candidate_count": len(pool),
              "ally_candidate_count": len(ally_pool)}
    if ally is not None and not ally_pool:
        option.update({"status": "rejected", "reason_code": "NO_AVAILABLE_ALLY_CARDS",
                       "reason": "该盟国在模式/收藏约束下没有可用的非精英候选，不能成为合法盟国"})
        return option
    result = builder.construct(catalog, {"main": main, "ally": ally, "mode": mode,
                                         "style": style, "goal": goal, "core": core,
                                         "constraints": constraints})
    option["build_status"] = result.get("status")
    if result.get("status") != "proposed":
        option.update({"status": "rejected",
                       "reason_code": "BUILD_" + str(result.get("status") or "UNKNOWN").upper(),
                       "reason": result.get("message") or "从零构筑未产出合法完整牌组"})
        return option
    validation = result["validation"]
    if not validation.get("valid"):
        option.update({"status": "rejected", "reason_code": "VALIDATION_FAILED",
                       "reason": "完整牌组未通过官方规则/模式/收藏/核心校验",
                       "validation": validation})
        return option
    review = result["construction_review"]
    metrics = _deck_metrics(catalog, result["deck"], review, goal, style, ally)
    option.update({
        "status": "valid",
        "code": result["code"],
        "deck": result["deck"],
        "deck_size": sum(entry["count"] for entry in result["deck"]["cards"]),
        "validation": {"valid": True,
                       "metrics": validation.get("metrics"),
                       "checked": validation.get("checked") or []},
        "metrics": metrics,
        "axes": _axis_evidence(review),
        "ally_card_ids": [card["card_id"] for card in result["deck_cards"]
                          if ally is not None and ally in ({card.get("faction"), card.get("exile")} - {None})
                          and card.get("faction") != main],
        "method_decisions": result.get("method_decisions") or [],
    })
    return option


def _score(option, style):
    return tuple(option["metrics"][name] for name in PRIORITIES[style])


def _tradeoffs(selected, options, style):
    rows = []
    for option in options:
        if option is selected or option["status"] != "valid":
            continue
        better = {}
        for name in PRIORITIES[style]:
            mine, theirs = selected["metrics"][name], option["metrics"][name]
            if theirs > mine:
                better[name] = {"alt": theirs, "chosen": mine}
        if better:
            rows.append({"ally": option["ally"], "better_in": better,
                         "note": "仅列出该候选高于已选方案的维度；不构成优势结论"})
    return rows


def select_ally(catalog, payload, write_artifact=False):
    """主国固定：比较纯主国与合法盟国并选择；指定盟国为硬限制。"""
    allowed = {"main", "ally", "mode", "style", "goal", "core", "constraints"}
    if set(payload) - allowed:
        raise engine.InputError("盟国比较存在未支持字段：%s" % sorted(set(payload) - allowed))
    main = payload.get("main")
    mode = payload.get("mode") or "standard"
    style = payload.get("style") or "balanced"
    goal = payload.get("goal") or ""
    if not isinstance(main, str) or main not in catalog.profile["nations"]:
        raise engine.InputError("主国必须是官方国家名称")
    if catalog.profile["nations"][main].get("ally_only"):
        raise engine.InputError("该国家只能作为盟国，不能作为主国")
    if mode not in ("standard", "classic"):
        raise engine.InputError("模式必须是 standard 或 classic")
    if style not in STYLE_LIST:
        raise engine.InputError("风格为 aggro / balanced / control")
    if not isinstance(goal, str) or len(goal) > 2000:
        raise engine.InputError("构筑目标必须为最多2000字符的文字")
    constraints = payload.get("constraints") or {}
    if not isinstance(constraints, dict):
        raise engine.InputError("收藏条件必须是对象")
    core = payload.get("core") or []
    if not isinstance(core, list):
        raise engine.InputError("core 必须是最多39条的 card_id/count 数组")
    ally = payload.get("ally", "auto")
    fixed = ally not in (None, "auto")
    if fixed and (not isinstance(ally, str) or ally not in catalog.profile["nations"]):
        return {"status": "rejected", "reason_code": "UNKNOWN_ALLY",
                "message": "指定盟国不是官方国家名称", "ally": ally,
                "main": main, "mode": mode, "style": style}
    if fixed and ally == main:
        return {"status": "rejected", "reason_code": "ALLY_EQUALS_MAIN",
                "message": "盟国不能与主国相同；指定盟国是硬限制，未自动替换",
                "ally": ally, "main": main, "mode": mode, "style": style}
    base = {"main": main, "mode": mode, "style": style, "goal": goal,
            "core": core, "constraints": constraints}
    if fixed:
        options = [_build_option(catalog, base, ally, True)]
    else:
        options = [_build_option(catalog, base, None, False)]
        for nation in sorted(catalog.profile["nations"]):
            if nation == main:
                continue
            options.append(_build_option(catalog, base, nation, False))
    valid = [option for option in options if option["status"] == "valid"]
    rejected = [{"ally": option["ally"], "label": option.get("label"),
                 "reason_code": option.get("reason_code") or "NOT_SELECTED",
                 "reason": option.get("reason") or "未进入比较"}
                for option in options if option["status"] != "valid"]
    comparison = {"priorities": list(PRIORITIES[style]),
                  "dimension_names": DIMENSION_NAMES,
                  "options": [{key: option[key] for key in
                               ("ally", "label", "status", "official_candidate_count", "ally_candidate_count")}
                              | ({"reason_code": option["reason_code"]} if option.get("reason_code") else {})
                              | ({"metrics": option["metrics"]} if option.get("metrics") else {})
                              for option in options],
                  "rejected": rejected}
    if not valid:
        result = {"status": "rejected", "main": main, "mode": mode, "style": style, "goal": goal,
                  "fixed_ally": fixed, "options": options, "comparison": comparison,
                  "rejected": rejected,
                  "message": "没有候选通过完整规则/收藏/核心校验；拒绝路径已逐个记录",
                  "scope": "结构与资源比较，不是胜率；拒绝路径可重跑"}
    else:
        ranked = sorted(valid, key=lambda option: (
            tuple(-value for value in _score(option, style)),
            0 if option["ally"] is None else 1,
            option["ally"] or ""))
        chosen = ranked[0]
        result = {"status": "selected", "main": main, "mode": mode, "style": style, "goal": goal,
                  "fixed_ally": fixed,
                  "option_count": len(options),
                  "selected": {"ally": chosen["ally"], "label": chosen["label"],
                               "code": chosen["code"], "deck": chosen["deck"],
                               "validation": chosen["validation"], "metrics": chosen["metrics"],
                               "axes": chosen["axes"], "ally_card_ids": chosen["ally_card_ids"],
                               "decision_basis": ("指定盟国（硬限制）：未比较其他盟国" if fixed else
                                                  "按 %s 的维度优先顺序逐项比较" % list(PRIORITIES[style]))},
                  "options": options, "comparison": comparison,
                  "tradeoffs": _tradeoffs(chosen, options, style),
                  "rejected": rejected,
                  "method": "build.construct（同一套规则/收藏/核心校验）＋deck_methods 结构审查",
                  "scope": "主国固定下的盟国与核心轴结构比较；不推导胜率或策略强度"}
    result["determinism"] = {
        "input_hash": _canon({"main": main, "mode": mode, "style": style, "goal": goal,
                              "core": core, "constraints": constraints, "ally": ally}),
        "result_hash": _canon({key: result.get(key) for key in
                               ("status", "main", "mode", "style", "selected", "comparison", "rejected")}),
    }
    if write_artifact:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


# ── 具名反例与回归运行 ────────────────────────────────────────
# 主国填充 A：7 张标准德国牌（标准模式非预备）×4＝28 张容量，迫使牌组必须从盟国补 11–12 张。
GERMAN_FILL = ("102_grenadier", "18_infantry_regiment", "1_infantry_regiment",
               "30_infantry_regiment", "432_infantry_regiment", "atlantic_command", "blackout")
# 主国填充 B：10 张标准德国牌 ×4＝40 张容量，纯主国即可成组（用于拒绝路径）。
GERMAN_FULL = GERMAN_FILL + ("careless_talk", "combined_arms", "10_5_cm_lefh")
# 两种盟国的「收益」互换：苏联＝解场/断水（防守维度），日本＝1 费单位（发力时段维度）。
SOVIET_CONTROL = ("from_the_people", "the_hammer", "lesser_of_two_evils", "extended_barrage")
JAPAN_TEMPO = ("20th_infantry_regiment", "34th_infantry_regiment",
               "58th_infantry_regiment", "78th_yongsan")


def counterexample_inventory(catalog, ally):
    """同一主国填充＋一个盟国的职责牌：用于「收益互换 → 选择依据变化」。"""
    limits = catalog.profile["rules"]["copy_limits"]
    inventory = {}
    for ident in GERMAN_FILL:
        inventory[ident] = limits[catalog.cards[ident]["rarity"]]
    pool = SOVIET_CONTROL if ally == "Soviet" else JAPAN_TEMPO
    for ident in pool:
        inventory[ident] = limits[catalog.cards[ident]["rarity"]]
    return inventory


def counterexample(catalog, ally, goal, style):
    inventory = counterexample_inventory(catalog, ally)
    return select_ally(catalog, {"main": "Germany", "ally": "auto", "mode": "standard",
                                 "style": style, "goal": goal, "core": [],
                                 "constraints": {"inventory_policy": "owned_only",
                                                 "inventory_complete": True,
                                                 "inventory": inventory}})


def run_all(write=True):
    catalog = engine.Catalog()
    auto = select_ally(catalog, {"main": "Germany", "ally": "auto", "mode": "standard",
                                 "style": "balanced", "goal": "老兵晋升与资源续航", "core": [],
                                 "constraints": {}})
    fixed = select_ally(catalog, {"main": "Germany", "ally": "Soviet", "mode": "standard",
                                  "style": "control", "goal": "解场防守", "core": [],
                                  "constraints": {}})
    swap_a = counterexample(catalog, "Soviet", "解场防守与补牌", "control")
    swap_b = counterexample(catalog, "Japan", "低费快攻与增益", "aggro")
    unknown = select_ally(catalog, {"main": "Germany", "ally": "Atlantis", "mode": "standard"})
    same = select_ally(catalog, {"main": "Germany", "ally": "Germany", "mode": "standard"})
    restricted = select_ally(catalog, {"main": "Germany", "ally": "auto", "mode": "standard",
                                       "style": "balanced", "goal": "",
                                       "constraints": {"inventory_policy": "owned_only",
                                                       "inventory_complete": True,
                                                       "inventory": {ident: 4 for ident in GERMAN_FULL}}})
    checks = {
        "auto_compare_selected": auto["status"] == "selected" and auto["selected"]["validation"]["valid"],
        "auto_options_many": len([option for option in auto["options"] if option["status"] == "valid"]) >= 3,
        "fixed_ally_is_hard": fixed["status"] == "selected" and fixed["fixed_ally"] is True
        and len(fixed["options"]) == 1 and fixed["selected"]["ally"] == "Soviet",
        "tradeoffs_recorded": isinstance(auto.get("tradeoffs"), list),
        "swap_selection_changes_basis": (swap_a["status"] == "selected" and swap_b["status"] == "selected"
                                        and swap_a["selected"]["ally"] == "Soviet"
                                        and swap_b["selected"]["ally"] == "Japan"),
        "swap_basis_defense_vs_tempo": (swap_a["selected"]["metrics"]["defense"]
                                        > swap_b["selected"]["metrics"]["defense"]
                                        and swap_b["selected"]["metrics"]["tempo"]
                                        > swap_a["selected"]["metrics"]["tempo"]),
        "unknown_ally_rejected": unknown["status"] == "rejected" and unknown["reason_code"] == "UNKNOWN_ALLY",
        "same_as_main_rejected": same["status"] == "rejected" and same["reason_code"] == "ALLY_EQUALS_MAIN",
        "restricted_aliases_rejected": (restricted["status"] == "selected"
                                        and restricted["selected"]["ally"] is None
                                        and restricted["rejected"]),
    }
    result = {"result": "PASS" if all(checks.values()) else "FAIL",
              "item": "ITEM-0033", "round": 406, "game_version": catalog.profile["game_version"],
              "checks": checks,
              "auto": auto, "fixed": fixed,
              "swap": {"soviet_control": swap_a, "japan_aggro": swap_b},
              "rejected_cases": {"unknown_ally": unknown, "same_as_main": same,
                                 "restricted_inventory": restricted},
              "priorities": PRIORITIES,
              "limits": ["结构/资源比较与官方校验，不推导胜率或策略强度",
                         "对手与环境不在本口径内；不调用模型或账号接口",
                         "指定盟国为硬限制，不会为了分数自动替换"]}
    if write:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run_all(write=True)
    print(json.dumps({"result": report["result"], "checks": report["checks"]},
                     ensure_ascii=False, indent=1))
    raise SystemExit(0 if report["result"] == "PASS" else 1)
