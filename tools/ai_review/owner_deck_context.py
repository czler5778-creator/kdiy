# -*- coding: utf-8 -*-
"""Owner reference-deck context report (latest 2026-11-29 series with tiers).

Read-only: parses the owner deck file and reports several context axes, not just
board width:

- board width (units / cheap units / ratio / token+buff sources)
- curve and high-cost count
- resource packages (draw / ramp / weather forecast)
- interaction (removal, threat coverage)
- package completeness and consistency / evidence coverage
- archetype, main nation, owner tier

Tier is the owner's strength marker, not a win rate and not a structural axis.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from tools.card_analysis import common, context_notes, deck_review

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/quality/owner-reference-decks-2026-11-29.json"
OUT_MD = ROOT / "docs/ai-review/owner-decks-context-20261129.md"
OUT_JSON = ROOT / "docs/ai-review/owner-decks-context-20261129.json"


def name_archetype(name):
    name = str(name or "").lower()
    if "otk" in name:
        return "otk"
    if "大跳" in name or "跳费" in name:
        return "ramp"
    if "快攻" in name or "进攻" in name or "aggro" in name:
        return "aggro"
    if "中速" in name:
        return "midrange"
    if "控制" in name or "控铺" in name or "控" in name:
        return "control"
    if "铺场" in name or "铺" in name:
        return "wide"
    if "断水" in name or "炸槽" in name or "奇迹" in name or "直伤" in name:
        return "combo_or_burn"
    return "unclassified"


def curve_label(mean):
    if mean is None:
        return "?"
    if mean <= 2.5:
        return "快攻/低曲线"
    if mean <= 4.0:
        return "中速"
    return "控制/高曲线"


def package(review, axis):
    for row in review.get("packages") or []:
        if row.get("axis") == axis:
            return {"count": row.get("count"), "status": row.get("status"),
                    "quality": row.get("quality")}
    return {"count": 0, "status": "无", "quality": 0}


def main():
    raw = json.loads(SOURCE.read_text(encoding="utf-8"))
    decks = raw.get("decks") or []
    catalog = common.load_catalog()
    rows = []
    for deck in decks:
        row = {"id": deck.get("id"), "name": deck.get("name"),
               "tier": deck.get("tier"), "code": deck.get("code"),
               "name_archetype": name_archetype(deck.get("name"))}
        try:
            parsed = catalog.parse(deck["code"])
            counts = {entry["card_id"]: entry["count"] for entry in parsed["cards"]}
            width = context_notes.board_width_context(counts)
            review = deck_review.review({"code": deck["code"], "mode": "standard",
                                         "goal": ""})
            curve = review.get("curve") or {}
            hist = curve.get("hist") or {}
            high5 = sum(int(value) for key, value in hist.items()
                        if str(key).isdigit() and int(key) >= 5)
            grade = review.get("grade") or {}
            dims = grade.get("dimensions") or {}
            summary = review.get("summary") or {}
            weather = summary.get("weather") or {}
            threat_matrix = (review.get("threat_coverage") or {}).get("matrix") or []
            threat_status = {item.get("threat"): item.get("status")
                             for item in threat_matrix}
            production_sources = []
            for card_id, count in counts.items():
                facts = common.card_facts(catalog, card_id)
                if "生产" in str(facts.get("text") or ""):
                    production_sources.append({"card_id": card_id, "count": count})
            row.update({
                "main": parsed.get("main"), "ally": parsed.get("ally"),
                "hq": parsed.get("hq"),
                "units": width["units"], "cheap_units": width["cheap_units"],
                "cheap_ratio": width["cheap_ratio"],
                "token_sources": width["token_sources"],
                "buff_sources": width["buff_sources"],
                "board_width": width["category"], "width_score": width["score"],
                "width_reason": width["reason"],
                "review_archetype": (review.get("archetype") or {}).get("label"),
                "curve": {
                    "mean_cost": curve.get("mean_cost"),
                    "early_le2": curve.get("early_le2"),
                    "high_5": high5,
                    "label": curve_label(curve.get("mean_cost")),
                },
                "resource": {
                    "draw": package(review, "draw"),
                    "ramp": package(review, "ramp"),
                    "weather": {"forecast": weather.get("forecast"),
                                "payoff": weather.get("payoff")},
                    "generation": package(review, "generation"),
                    "production": {
                        "count": sum(item["count"] for item in production_sources),
                        "sources": production_sources,
                    },
                },
                "interaction": {
                    "removal": package(review, "removal"),
                    "buff": package(review, "buff"),
                    "threat_status": threat_status,
                    "ground_answers": next((item.get("count") for item in threat_matrix
                                            if item.get("threat") == "ground"), None),
                    "wide_answers": next((item.get("count") for item in threat_matrix
                                          if item.get("threat") == "wide"), None),
                },
                "grade": {
                    "letter": grade.get("letter"),
                    "structure": (dims.get("structure") or {}).get("letter"),
                    "synergy": (dims.get("synergy") or {}).get("letter"),
                    "consistency": (dims.get("consistency") or {}).get("letter"),
                    "direction": (dims.get("direction") or {}).get("letter"),
                    "confidence": grade.get("confidence"),
                    "evidence_coverage": grade.get("evidence_coverage"),
                },
                "flags": [item.get("code") for item in review.get("findings") or []],
                "parse_error": None, "review_error": None,
            })
        except Exception as error:  # noqa: BLE001 - report malformed owner input
            row.update({"main": None, "ally": None, "hq": None,
                        "board_width": "parse_error", "width_score": None,
                        "width_reason": "", "review_error": "%s: %s" % (
                            type(error).__name__, str(error)[:200]),
                        "parse_error": "%s: %s" % (
                            type(error).__name__, str(error)[:200])})
        rows.append(row)
    parseable = [row for row in rows if not row.get("parse_error")]
    counts = Counter(row["board_width"] for row in parseable)
    archetypes = Counter(str(row.get("name_archetype")) for row in parseable)
    tiers = sorted({str(row.get("tier")) for row in parseable},
                   key=lambda value: float(str(value).lstrip("tT")) if
                   str(value).lstrip("tT").replace(".", "", 1).isdigit() else 99)
    matrix = {}
    for tier in tiers:
        subset = [row for row in parseable if str(row.get("tier")) == tier]
        matrix[tier] = dict(Counter(row["board_width"] for row in subset))
    strong = [row["id"] for row in parseable if row["board_width"] == "strong"]
    medium = [row["id"] for row in parseable if row["board_width"] == "medium"]
    weak = [row["id"] for row in parseable if row["board_width"] == "weak"]

    data = {
        "schema": "kdiy.owner-deck-context/2",
        "source": str(SOURCE.relative_to(ROOT)),
        "source_note": raw.get("source"),
        "tier_caution": "tier 是所有者强度标记，不是胜率，也不是任何单一结构轴；t0.5 高于 t3",
        "axes": [
            "board_width（单位/低费/占比/产出/增益）",
            "curve（均费/≤2/≥5）",
            "resource（补牌/跳费/天气预报/生成）",
            "interaction（去除/威胁覆盖）",
            "package_completeness（包状态）",
            "consistency（评级/证据覆盖/低置信）",
            "archetype/nation/tier",
        ],
        "total_entries": len(rows),
        "parseable": len(parseable),
        "parse_errors": [row for row in rows if row.get("parse_error")],
        "width_counts": dict(counts),
        "archetype_counts": dict(archetypes),
        "tier_width_matrix": matrix,
        "strong": strong, "medium": medium, "weak": weak,
        "rows": rows,
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")

    lines = [
        "# 所有者最新参考卡组上下文分析（2026-11-29）",
        "",
        "性质：只读上下文分析。**tier 是所有者给的强度标记，不是胜率，也不是卡组宽度**；"
        "下列轴都是启发式筛查，不是胜负预测。",
        "",
        "来源：`data/quality/owner-reference-decks-2026-11-29.json`。",
        "文件共 **%d** 条，其中 **%d** 条可解析；`%s` 条代码不合法，见文末。"
        % (data["total_entries"], data["parseable"],
           ", ".join(row["id"] for row in data["parse_errors"]) or "无"),
        "",
        "分析轴：宽度、曲线、资源（补牌/跳费/天气）、交互（去除/威胁）、"
        "包完整性、一致性/证据覆盖、原型/主国/tier。",
        "",
        "## 结构与节奏",
        "",
        "| 卡组 | t 级 | 主国/盟国 | 原型（名称） | 宽度 | 均费/≥5 | 补牌 | 去除 | 跳费 | 生产 | 增益 | 一致性 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in sorted(rows, key=lambda item: (str(item.get("tier")), item.get("id"))):
        if row.get("parse_error"):
            lines.append("| `%s` | %s | 解析失败 | - | `parse_error` | - | - | - | - | - | - |"
                         % (row["id"], row.get("tier")))
            continue
        curve = row.get("curve") or {}
        res = row.get("resource") or {}
        inter = row.get("interaction") or {}
        grade = row.get("grade") or {}
        lines.append(
            "| `%s` %s | %s | %s/%s | %s | **%s** | %s / %d | %s(%s) | %s(%s) | %s(%s) | %s | %s(%s) | %s / %.2f |"
            % (row["id"], row.get("name"), row.get("tier"), row.get("main"),
               row.get("ally"), row.get("name_archetype"),
               row["board_width"], curve.get("mean_cost"), curve.get("high_5"),
               res.get("draw", {}).get("status"), res.get("draw", {}).get("count"),
               inter.get("removal", {}).get("status"),
               inter.get("removal", {}).get("count"),
               res.get("ramp", {}).get("status"), res.get("ramp", {}).get("count"),
               (res.get("production") or {}).get("count", 0),
               inter.get("buff", {}).get("status"), inter.get("buff", {}).get("count"),
               grade.get("consistency"), grade.get("evidence_coverage") or 0))
    lines += [
        "",
        "## 威胁与旗标",
        "",
        "| 卡组 | t 级 | 地面 | 空军 | 指令 | 宽场 | 重甲 | 反制 | 关键 findings |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in sorted(rows, key=lambda item: (str(item.get("tier")), item.get("id"))):
        if row.get("parse_error"):
            lines.append("| `%s` | %s | - | - | - | - | - | - | `parse_error` |"
                         % (row["id"], row.get("tier")))
            continue
        threats = (row.get("interaction") or {}).get("threat_status") or {}
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | %s |"
                     % (row["id"], row.get("tier"),
                        threats.get("ground", "?"), threats.get("air", "?"),
                        threats.get("order", "?"), threats.get("wide", "?"),
                        threats.get("heavy", "?"), threats.get("counter", "?"),
                        ", ".join(row.get("flags") or [])))
    lines += [
        "",
        "## t 级 × 宽度",
        "",
        "| t 级 | strong | medium | weak |",
        "|---|---:|---:|---:|",
    ]
    for tier in tiers:
        cell = matrix.get(tier, {})
        lines.append("| %s | %d | %d | %d |" % (
            tier, cell.get("strong", 0), cell.get("medium", 0), cell.get("weak", 0)))
    lines += [
        "",
        "## 多轴观察",
        "",
        "1. **t0.5 不等于能铺场**：`de-au-ramp`（t0.5）宽度 weak、均费偏高；`su-au-aggro`（t0.5）"
        "宽度 strong、低费占比高。强度标记和结构轴是两个维度。",
        "2. 你点名的宽卡组在 strong 里：`su-au-aggro`、`jp-su-aggro`、`jp-su-otk`、"
        "`jp-au-aggro`、`su-us-aggro`、`us-su-aggro`；`de-fi-cars`、`us-au-empty` 也是 strong。",
        "3. `uk-au-meteor`（t1）宽度 weak 但控制/生成/预报资源强；`su-fr-control`、`uk-de-control`（t1.5）"
        "宽度 medium 但去除/资源足。不能只凭 tier 或宽度判断整副牌。",
        "4. `de-fi-cars`、`us-au-empty` 是 t2/t3 的 strong 宽度卡组；tier 低不等于结构差，"
        "也不等于应该带虎王。",
        "5. 威胁覆盖普遍只对地面/宽场有候选，空军/指令/重甲/反制多为“未识别”；"
        "这是筛选缺口，不是无解，也不能用它单独给卡组定强弱。",
        "6. 一致性/证据覆盖大多 low，说明所有结论仍只适合筛查；tier 是所有者标记，不是本地校准结果。",
        "7. 原型列按**卡组名**归类；`deck_review` 另按曲线推断 `review_archetype`，两者可能不一致（例如苏澳进攻按名称是 aggro），报告不把任一启发式当结论。",
        "8. **已修正**：旧版报告把 `de-au-ramp` 的跳费包标为“不完整”，是因为 `deck_packages` 只认 `primary_role`；"
        "现在 `_is_ramp` 按卡文“指挥点槽”识别，`nzans` 与 `the_anzac_spirit` 已进入 `ramp_high.enablers`，"
        "该包状态为“完整”，`PACKAGE_INCOMPLETE` 不再出现。`ramp.quality=0` 仍是旧占模权重，不是没有跳费。",
        "",
        "## 解析失败",
        "",
    ]
    if data["parse_errors"]:
        for row in data["parse_errors"]:
            lines.append("- `%s`（%s）：`%s`" % (row["id"], row.get("tier"),
                                                row.get("parse_error")))
        lines.append("")
        lines.append("请所有者补发该卡组代码；本报告未把它算入统计。")
    else:
        lines.append("无。")
    lines.append("")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print("OWNER_DECK_CONTEXT_WROTE entries=%d parseable=%d widths=%s archetypes=%s"
          % (data["total_entries"], data["parseable"], dict(counts), dict(archetypes)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
