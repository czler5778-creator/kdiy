# -*- coding: utf-8 -*-
"""KARDS 专用「搜索式候选 + 独立批评者」（ITEM-0012-KARDS-AI-SPECIALIZATION 缺口①）。

为什么需要：此前从零构筑是**单点生成**（seed → 模型提案 → 校验），没有多候选比较，也没有一个
**与生成器分离**的结构批评者。本模块补这一层，并且**不推导胜率**：

  · 候选来源（确定性、可复现，不联网）：
    1. `local_seeds`：`build.construct` 在 aggro／balanced／control 三种风格各生成 1 副合法种子；
    2. `model_proposal`：若 `artifacts/item-0040/live-send.json` 有真实模型通过的方案，用其
       `deck_code` 还原成候选（真实模型样本，不是本轮生成）；
    3. `mutations`：对分高的候选做**逐格替换**（把一张非锁定卡换成候选池里费用最接近的另一张），
       每轮评估后取 top-k 进 beam（宽度 3、轮数 2）。全部确定性排序，不消耗随机数。
  · 批评者 `critic()`：只看**可核对的结构量**——合法性/核心保全、轴的双端完整度、费用曲线与风格目标、
    早期可执行单位、审查提示数量；每项给理由，最后给加权分。
    **它不是策略预言机**：`strategy_quality` 恒为「未验证」，`measured_win_rate` 恒为 `null`。

产物：`artifacts/item-0012/ai-search.json`（候选表、逐项分数与理由、beam 轨迹、最优方案与代码往返）。
跑：`python -X utf8 tools/mvp/ai_search.py`
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import build  # noqa: E402
import engine  # noqa: E402
from deck_methods import review as method_review  # noqa: E402

ARTIFACT = ROOT / "artifacts/item-0012/ai-search.json"
LIVE_SEND = ROOT / "artifacts/item-0040/live-send.json"
BASE = {"main": "Germany", "ally": None, "mode": "standard",
        "goal": "老兵晋升与资源续航", "constraints": {}}
STYLES = ("aggro", "balanced", "control")
STYLE_COST_TARGET = {"aggro": 2.0, "balanced": 4.0, "control": 6.0}
WEIGHTS = {"legality": 0.30, "axis_endpoints": 0.25, "curve_fit": 0.15,
           "early_game": 0.15, "review_clean": 0.15}
BEAM_WIDTH = 3
ROUNDS = 2


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     default=str).encode()).hexdigest()


def _counts(deck):
    counts = {}
    for row in deck["cards"]:
        counts[row["card_id"]] = counts.get(row["card_id"], 0) + row["count"]
    return counts


def _deck_from_counts(deck, counts):
    return {"main": deck["main"], "ally": deck.get("ally"), "hq": deck["hq"],
            "cards": [{"card_id": cid, "count": n} for cid, n in sorted(counts.items()) if n > 0]}


def _core_counts(seed):
    counts = {}
    for row in seed.get("core") or []:
        counts[row["card_id"]] = counts.get(row["card_id"], 0) + row["count"]
    return counts


def critic(catalog, deck, goal, style, core_counts, allowed_ids):
    """独立结构批评者：只算可核对的结构量，每项给理由；不声称策略质量或胜率。"""
    reasons = []
    counts = _counts(deck)
    validation = engine.validate({"game_version": catalog.profile["game_version"],
                                  "mode": "standard", "deck": deck,
                                  "constraints": BASE["constraints"]}, catalog.profile)
    legal = bool(validation.get("valid"))
    reasons.append({"check": "legality", "ok": legal,
                    "detail": "规则/预算校验" + ("通过" if legal else "未通过"),
                    "codes": [issue.get("code") for issue in (validation.get("issues") or [])][:6]})
    core_ok = all(counts.get(cid, 0) >= n for cid, n in core_counts.items())
    reasons.append({"check": "core_kept", "ok": core_ok,
                    "detail": "核心最低副本" + ("保全" if core_ok else "被削减")})
    outside = sorted(set(counts) - set(allowed_ids))
    reasons.append({"check": "candidates_only", "ok": not outside,
                    "detail": "只用受控候选" if not outside else "越界卡：" + "、".join(outside[:5])})

    review = method_review(catalog, deck, goal, style)
    axes = review.get("axes") or []
    complete_axes = [axis for axis in axes
                     if axis.get("sources") and axis.get("payoffs")
                     and (axis.get("source_copies") or 0) >= 2 and (axis.get("payoff_copies") or 0) >= 2]
    axis_score = min(1.0, len(complete_axes) / 3.0)
    reasons.append({"check": "axis_endpoints", "ok": bool(complete_axes),
                    "detail": "双端齐备且各 ≥2 张的轴 %d 条（其余轴仍是候选假设）" % len(complete_axes),
                    "axes": [axis.get("id") for axis in complete_axes][:6]})

    costs = []
    for row in deck["cards"]:
        card = catalog.cards.get(row["card_id"]) or {}
        cost = card.get("cost")
        if type(cost) is int:
            costs.extend([cost] * row["count"])
    mean_cost = round(sum(costs) / len(costs), 2) if costs else None
    target = STYLE_COST_TARGET.get(style, 4.0)
    curve_score = max(0.0, 1.0 - abs((mean_cost or target) - target) / 8.0)
    reasons.append({"check": "curve_fit", "ok": curve_score >= 0.5,
                    "detail": "平均部署费 %s，风格目标 %s" % (mean_cost, target)})

    early = sum(row["count"] for row in deck["cards"]
                if (catalog.cards.get(row["card_id"]) or {}).get("cost") is not None
                and (catalog.cards.get(row["card_id"]) or {}).get("cost") <= 2
                and (catalog.cards.get(row["card_id"]) or {}).get("type") in
                ("infantry", "tank", "artillery", "fighter", "bomber"))
    early_score = min(1.0, early / 6.0)
    reasons.append({"check": "early_game", "ok": early >= 4,
                    "detail": "部署费 ≤2 的可部署单位 %d 张" % early})

    issues = review.get("issues") or []
    clean_score = max(0.0, 1.0 - 0.25 * len(issues))
    reasons.append({"check": "review_clean", "ok": not issues,
                    "detail": "结构审查提示 %d 条" % len(issues),
                    "codes": [issue.get("code") for issue in issues][:6]})

    sub = {"legality": 1.0 if (legal and core_ok and not outside) else 0.0,
           "axis_endpoints": round(axis_score, 4),
           "curve_fit": round(curve_score, 4),
           "early_game": round(early_score, 4),
           "review_clean": round(clean_score, 4)}
    score = round(sum(WEIGHTS[key] * sub[key] for key in WEIGHTS), 4)
    return {"score": score, "sub": sub, "reasons": reasons,
            "hard_ok": sub["legality"] == 1.0,
            "verdicts": review.get("verdicts"),
            "axes_total": len(axes),
            "strategy_quality": "未验证", "measured_win_rate": None}


def _candidate(catalog, candidate_id, source, deck, goal, style, core_counts, allowed_ids):
    critic_row = critic(catalog, deck, goal, style, core_counts, allowed_ids)
    try:
        code = catalog.export(deck)
        roundtrip = catalog.export(catalog.parse(code))
    except Exception as error:                                   # noqa: BLE001
        code, roundtrip = "", ""
        critic_row["reasons"].append({"check": "code_roundtrip", "ok": False,
                                      "detail": "%s: %s" % (type(error).__name__, error)})
    return {"id": candidate_id, "source": source, "style": style,
            "deck": deck, "code": code, "code_roundtrip": roundtrip == code and bool(code),
            "deck_sha256": _digest(deck), "critic": critic_row}


def local_seeds(catalog, core_counts, allowed_ids):
    rows = []
    for style in STYLES:
        payload = {**BASE, "style": style}
        seed = build.construct(catalog, payload)
        if seed.get("status") != "proposed":
            continue
        rows.append(_candidate(catalog, "seed_%s" % style, "local_seed", seed["deck"],
                               payload["goal"], style, core_counts, allowed_ids))
    return rows


def model_candidate(catalog, core_counts, allowed_ids):
    """真实模型样本（若存在）：从 live-send 的 deck_code 还原，标 source=model_proposal。"""
    try:
        receipt = json.loads(LIVE_SEND.read_text(encoding="utf-8"))
    except Exception:                                            # noqa: BLE001
        return None
    if not (receipt.get("sent") and receipt.get("status") == "proposed"):
        return None
    code = receipt.get("deck_code") or ""
    try:
        parsed = catalog.parse(code)
    except Exception:                                            # noqa: BLE001
        return None
    deck = {"main": parsed["main"], "ally": parsed.get("ally"), "hq": parsed["hq"],
            "cards": parsed["cards"]}
    return _candidate(catalog, "model_live_sample", "model_proposal", deck, BASE["goal"],
                      "balanced", core_counts, allowed_ids)


def mutations(catalog, best, all_decks, core_counts, allowed_ids, limit=6):
    """确定性逐格替换：移除一张非锁定卡 → 换成费用最接近且不在牌组的候选。"""
    counts = _counts(best["deck"])
    removable = sorted(cid for cid in counts
                       if counts[cid] > core_counts.get(cid, 0))[:2]
    in_deck = set(counts)
    pool = []
    for cid in removable:
        base_card = catalog.cards.get(cid) or {}
        options = sorted((card for card in catalog.cards.values()
                          if card["card_id"] not in in_deck
                          and card.get("cost") is not None and base_card.get("cost") is not None
                          and card["card_id"] in allowed_ids),
                         key=lambda card: (abs((card.get("cost") or 0) - (base_card.get("cost") or 0)),
                                           card["card_id"]))
        for option in options[:3]:
            next_counts = dict(counts)
            next_counts[cid] -= 1
            next_counts[option["card_id"]] = next_counts.get(option["card_id"], 0) + 1
            deck = _deck_from_counts(best["deck"], next_counts)
            signature = _digest(sorted(next_counts.items()))
            if any(row["deck_sha256"] == signature for row in all_decks):
                continue
            rows = _candidate(catalog, "mut_%s_to_%s" % (cid, option["card_id"]), "mutation",
                              deck, BASE["goal"], best["style"], core_counts, allowed_ids)
            pool.append(rows)
            if len(pool) >= limit:
                return pool
    return pool


def run(write=True):
    catalog = engine.Catalog()
    payload = dict(BASE)
    seed = build.construct(catalog, payload)
    if seed.get("status") != "proposed":
        raise SystemExit("本地种子不合法，无法搜索：%s" % seed.get("message"))
    core_counts = _core_counts(seed)
    allowed_ids = {card["card_id"] for card in catalog.candidates(seed["deck"], "standard", {})}

    evaluated = local_seeds(catalog, core_counts, allowed_ids)
    sample = model_candidate(catalog, core_counts, allowed_ids)
    if sample:
        evaluated.append(sample)
    trace = []
    for round_no in range(1, ROUNDS + 1):
        legal = sorted((row for row in evaluated if row["critic"]["hard_ok"]),
                       key=lambda row: (-row["critic"]["score"], row["id"]))
        frontier = legal[:BEAM_WIDTH]
        if not frontier:
            break
        trace.append({"round": round_no, "frontier": [
            {"id": row["id"], "score": row["critic"]["score"]} for row in frontier]})
        fresh = []
        for row in frontier:
            fresh.extend(mutations(catalog, row, evaluated + fresh, core_counts,
                                   allowed_ids, limit=6))
        evaluated.extend(fresh)
        if not fresh:
            break

    ranked = sorted(evaluated, key=lambda row: (not row["critic"]["hard_ok"],
                                                -row["critic"]["score"], row["id"]))
    best = ranked[0] if ranked else None
    checks = {
        "has_candidates": len(evaluated) >= 4,
        "multi_source": len({row["source"] for row in evaluated}) >= 2,
        "beam_ran": len(trace) >= 1,
        "best_is_legal": bool(best and best["critic"]["hard_ok"]),
        "best_code_roundtrip": bool(best and best["code_roundtrip"]),
        "critic_is_structural_only": all(row["critic"]["measured_win_rate"] is None
                                         and row["critic"]["strategy_quality"] == "未验证"
                                         for row in evaluated),
    }
    report = {
        "task": "ITEM-0012-ai-search", "round": 422,
        "result": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "critic_spec": {"weights": WEIGHTS, "style_cost_target": STYLE_COST_TARGET,
                        "scope": "只算可核对的结构量（合法性/核心保全/候选边界/轴双端/费用曲线/早期单位/审查提示）；"
                                 "不推断策略质量与胜率"},
        "search": {"beam_width": BEAM_WIDTH, "rounds": ROUNDS,
                   "rounds_run": len(trace), "trace": trace,
                   "candidates_evaluated": len(evaluated)},
        "by_source": {source: sum(1 for row in evaluated if row["source"] == source)
                      for source in sorted({row["source"] for row in evaluated})},
        "candidates": [{"id": row["id"], "source": row["source"], "style": row["style"],
                        "score": row["critic"]["score"], "hard_ok": row["critic"]["hard_ok"],
                        "sub": row["critic"]["sub"], "deck_sha256": row["deck_sha256"],
                        "code_roundtrip": row["code_roundtrip"],
                        "reasons": row["critic"]["reasons"]}
                       for row in ranked],
        "best": None if best is None else {
            "id": best["id"], "source": best["source"], "style": best["style"],
            "score": best["critic"]["score"], "sub": best["critic"]["sub"],
            "deck": best["deck"], "code": best["code"],
            "code_roundtrip": best["code_roundtrip"],
            "critic": best["critic"],
            "construction_review": best["critic"]["verdicts"],
        },
        "limits": ["批评者是结构启发式，不是策略预言机；一次评分不证明强度或实战",
                   "随机性为零：同输入同顺序 ⇒ 同结果（可复现）",
                   "候选池只含受控候选；模型样本仅当 live-send 有真实通过方案时纳入",
                   "不推导胜率；strategy_quality 恒为未验证"],
    }
    if write:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    return report


if __name__ == "__main__":
    report = run(write=True)
    print(json.dumps({"result": report["result"], "checks": report["checks"],
                      "search": {key: report["search"][key] for key in
                                 ("beam_width", "rounds", "rounds_run", "candidates_evaluated")},
                      "by_source": report["by_source"],
                      "best": None if report["best"] is None else
                      {"id": report["best"]["id"], "score": report["best"]["score"],
                       "sub": report["best"]["sub"]}},
                     ensure_ascii=False, indent=1))
    raise SystemExit(0 if report["result"] == "PASS" else 1)
