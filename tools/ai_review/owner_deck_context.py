# -*- coding: utf-8 -*-
"""Owner reference-deck context report (latest 2026-11-29 series with tiers).

Read-only: parses the owner deck file, classifies board width and main nation,
and writes a Markdown + JSON report. Tier is the owner's strength marker, not a
win rate and not a board-width label.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from tools.card_analysis import common, context_notes

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/quality/owner-reference-decks-2026-11-29.json"
OUT_MD = ROOT / "docs/ai-review/owner-decks-context-20261129.md"
OUT_JSON = ROOT / "docs/ai-review/owner-decks-context-20261129.json"


def archetype(name):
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


def main():
    raw = json.loads(SOURCE.read_text(encoding="utf-8"))
    decks = raw.get("decks") or []
    catalog = common.load_catalog()
    rows = []
    for deck in decks:
        row = {"id": deck.get("id"), "name": deck.get("name"),
               "tier": deck.get("tier"), "code": deck.get("code"),
               "name_archetype": archetype(deck.get("name"))}
        try:
            parsed = catalog.parse(deck["code"])
            counts = {entry["card_id"]: entry["count"] for entry in parsed["cards"]}
            width = context_notes.board_width_context(counts)
            row.update({
                "main": parsed.get("main"), "ally": parsed.get("ally"),
                "hq": parsed.get("hq"),
                "units": width["units"], "cheap_units": width["cheap_units"],
                "cheap_ratio": width["cheap_ratio"],
                "token_sources": width["token_sources"],
                "buff_sources": width["buff_sources"],
                "board_width": width["category"], "score": width["score"],
                "width_reason": width["reason"],
                "parse_error": None,
            })
        except Exception as error:  # noqa: BLE001 - report malformed owner input
            row.update({"main": None, "ally": None, "hq": None,
                        "board_width": "parse_error", "score": None,
                        "width_reason": "", "parse_error": "%s: %s" % (
                            type(error).__name__, str(error)[:200])})
        rows.append(row)
    parseable = [row for row in rows if not row.get("parse_error")]
    counts = Counter(row["board_width"] for row in parseable)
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
        "schema": "kdiy.owner-deck-context/1",
        "source": str(SOURCE.relative_to(ROOT)),
        "source_note": raw.get("source"),
        "tier_caution": "tier 是所有者强度标记，不是胜率，也不是卡组宽度；t0.5 高于 t3",
        "total_entries": len(rows),
        "parseable": len(parseable),
        "parse_errors": [row for row in rows if row.get("parse_error")],
        "width_counts": dict(counts),
        "tier_width_matrix": matrix,
        "strong": strong, "medium": medium, "weak": weak,
        "rows": rows,
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")

    lines = [
        "# 所有者最新参考卡组上下文分析（2026-11-29，含 t 级）",
        "",
        "性质：只读上下文分析。**tier 是所有者给的强度标记，不是胜率，也不是卡组宽度**；"
        "board_width 是启发式铺场能力筛查，不是胜负预测。",
        "",
        "来源：`data/quality/owner-reference-decks-2026-11-29.json`。",
        "文件共 **%d** 条，其中 **%d** 条可解析；`%s` 条代码不合法，见文末。"
        % (data["total_entries"], data["parseable"],
           ", ".join(row["id"] for row in data["parse_errors"]) or "无"),
        "",
        "## 总览",
        "",
        "```text",
        "strong %d / medium %d / weak %d"
        % (counts.get("strong", 0), counts.get("medium", 0), counts.get("weak", 0)),
        "```",
        "",
        "| 卡组 | t 级 | 主国/盟国 | 单位 | 低费 | 低费占比 | 产出 | 增益 | 宽度 |",
        "|---|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in sorted(rows, key=lambda item: (str(item.get("tier")), item.get("id"))):
        if row.get("parse_error"):
            lines.append("| `%s` | %s | 解析失败 | - | - | - | - | - | `parse_error` |"
                         % (row["id"], row.get("tier")))
        else:
            lines.append("| `%s` %s | %s | %s/%s | %d | %d | %.3f | %d | %d | **%s** |"
                         % (row["id"], row.get("name"), row.get("tier"),
                            row.get("main"), row.get("ally"), row["units"],
                            row["cheap_units"], row["cheap_ratio"],
                            row["token_sources"], row["buff_sources"],
                            row["board_width"]))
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
        "## 结论",
        "",
        "1. **t0.5 不等于能铺场**：`de-au-ramp`（t0.5）为 weak，`su-au-aggro`（t0.5）为 strong；"
        "强度标记和宽度是两个维度。",
        "2. 你点名的宽卡组在 strong 里：`su-au-aggro`、`jp-su-aggro`、`jp-su-otk`、"
        "`jp-au-aggro`、`su-us-aggro`、`us-su-aggro`；另有 `de-fi-cars`、`us-au-empty` 也是 strong。",
        "3. weak 的 `de-au-ramp`、`uk-au-meteor`、`jp-us-death-otk` 不能因为主国单位数量够就推成铺场组合；"
        "虎王德国铺场在德澳大跳应为 `not_active`。",
        "4. strong 只说明“有足够单位/低费/产出/增益”的结构基础，不等于该卡组应该带虎王；"
        "例如 `de-fi-cars` 是车/移动体系，组合件与曲线仍需单独判断。",
        "5. medium 卡组（`de-jp-removal`、`uk-de-control`、`su-fr-control`、`uk-pl-mill`、"
        "`jp-fr-resist`、`jp-pl-bomb`、`de-it-burn`、`de-fr-miracle`、`su-pl-mid`）不能按 strong 处理；"
        "需要看具体组合件与费用兑现。",
        "",
        "## 解析失败",
        "",
    ]
    if data["parse_errors"]:
        for row in data["parse_errors"]:
            lines.append("- `%s`（%s）：`%s`" % (row["id"], row.get("tier"),
                                                row.get("parse_error")))
        lines.append("")
        lines.append("请所有者补发该卡组代码；本报告未把它算入 strong/medium/weak 统计。")
    else:
        lines.append("无。")
    lines.append("")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print("OWNER_DECK_CONTEXT_WROTE entries=%d parseable=%d widths=%s"
          % (data["total_entries"], data["parseable"], dict(counts)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
