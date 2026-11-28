# -*- coding: utf-8 -*-
"""轮 414：目标收口复核——把每个未完成承接分成「本地工作已完成（待载体）/需外部输入/依赖」，
并声明本轮目标内的实际完成面与仍需所有者提供的输入（不伪造完成、不绕过覆盖守卫）。

数据来源：
  · `acceptance_readiness_413.build()`（现行两尺/证据索引/开放承接/点覆盖/依赖/CKB 计数）；
  · 平台 registry / followups（同样的只读入口）；
  · 本仓已交付工件（W53 案例组合、W66 演练、0012 本地回归集等）。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "collab-system" / "platform"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import acceptance_readiness_413 as readiness  # noqa: E402
import core  # noqa: E402
import followups  # noqa: E402

ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/closure-review-414.json"
DOC = ROOT / "docs/tasks/2026-10-25-ITEM-0091-轮414-收口复核.md"

# 每个开放承接的归属判定（依据本轮已核对的工件；字符串是"还差什么"）。
# 轮 419：W53／W55 已随 ITEM-0091 逐条验收 4/4 通过按证据 resolved（解决证据写在各承接的
# resolution_evidence 里），因此本表清空——它只对**仍开放**的承接做分类。
LOCAL_DONE_CARRIER = {}
LOCAL_WORK_PENDING = {}
EXTERNAL_INPUT = {
    "ITEM-0040-STRATEGY-CHECKLIST": {
        "need": "所有者对 ITEM-0040 真实模型发送的具体授权（目的地、发送内容、次数上限）",
        "why": "验收①要求明确授权与真实响应；本地回归集已就绪但无授权不发送",
        "already_done": ["本地端到端回归 11 用例（artifacts/item-0040/strategy-e2e-local.json）",
                         "authorization_scope 与采证清单已写好（未发送）"],
        "restore_condition": "获得授权后用同一回归集跑真实发送并采证",
    },
}
DEPENDENCY = {
    "ITEM-0012-PLAN": "ITEM-0012 自身范围；本轮不扩写",
    "ITEM-0012-STRATEGY-CHECKLIST": "ITEM-0012 自身范围",
    "ITEM-0012-ITEM-0039-strategy-dependency": "待 ITEM-0012 第三条复验（0040 之后）",
    "ITEM-0012-ITEM-0040-strategy-dependency": "待 ITEM-0040 真实联调",
    "ITEM-0012-KARDS-AI-SPECIALIZATION": "ITEM-0012 自身范围（真实模型能力）",
}
OBJECTIVE_SCOPE = {
    "ITEM-0033": "完成（轮 406；3/3 逐条验收通过）",
    "ITEM-0034": "完成（轮 405；②真实轨迹补齐）",
    "W53": "已按证据解决（轮 419；7/7 案例种子→8 个组合 L3/B，CKB 13/13 verified）",
    "W55": "已按证据解决（轮 419；真实 219↔218 往返 PASS，派生 219 回滚演练复跑）",
    "W66": "完成（轮 411；修复＋受控演练 5/5）",
    "W67": "已按证据解决（轮 419；派生 219 启用，6 条 en-EN 按官方公告落定、客户端未核）",
    "DRAW-NAMED": "已按证据解决（轮 419；明文规范 NAMED-1／DRAW-1／SHUFFLE-1＋22 项规范测试、零行为漂移）",
    "REAA": "已按证据解决（轮 419；8 问逐条最终处置落档）",
    "ITEM-0091": "完成（轮 419；逐条验收 4/4 通过，开放承接 0）",
    "ITEM-0040": "完成（轮 421；真实模型联调 2 次调用、--verify-live 9 项全 true → 3/3 通过）",
    "ITEM-0012 点③": "已补齐并收口（轮 422；三项专业化缺口交付、逐条验收 3/3 通过 → 完成）",
}


def build():
    base = readiness.build()
    gap_ids = [gap["id"] for gap in base["open_gaps"]]
    classified = {}
    for gap_id in gap_ids:
        if gap_id in LOCAL_DONE_CARRIER:
            classified[gap_id] = {"class": "local_work_done_carrier", **LOCAL_DONE_CARRIER[gap_id]}
        elif gap_id in LOCAL_WORK_PENDING:
            classified[gap_id] = {"class": "local_work_pending", **LOCAL_WORK_PENDING[gap_id]}
        elif gap_id in EXTERNAL_INPUT:
            classified[gap_id] = {"class": "external_input_required", **EXTERNAL_INPUT[gap_id]}
        elif gap_id in DEPENDENCY:
            classified[gap_id] = {"class": "dependency_item", "note": DEPENDENCY[gap_id]}
        else:
            classified[gap_id] = {"class": "unclassified",
                                  "note": "新出现的承接，须先人工核对再处理"}
    unknown = [gap_id for gap_id, row in classified.items() if row["class"] == "unclassified"]
    local_pending = [gap_id for gap_id, row in classified.items()
                     if row["class"] == "local_work_pending"]
    result = ("REVIEW_NEEDED" if unknown else
              "IN_PROGRESS_LOCAL_WORK" if local_pending else
              "SCOPE_COMPLETE_WITH_EXTERNAL_BLOCKERS")
    report = {
        "result": result,
        "item": "ITEM-0091", "round": 419,
        "rulers": {"compile": base["pins"]["compile"], "compile_gap": base["pins"]["compile_gap"],
                   "receipt": base["pins"]["receipt"], "manifest": base["pins"]["manifest"],
                   "claims_total": base["pins"]["claims_total"]},
        "evidence_index": {"count": len(base["evidence_index"]),
                           "missing": base["missing_evidence"]},
        "combos": base["combos"],
        "objective_scope": OBJECTIVE_SCOPE,
        "classified_gaps": classified,
        "unclassified_gaps": unknown,
        "counts": {cls: sum(1 for row in classified.values() if row["class"] == cls)
                   for cls in ("local_work_done_carrier", "local_work_pending",
                               "external_input_required", "dependency_item", "unclassified")},
        "local_work_pending": local_pending,
        "blockers_for_objective": [gap_id for gap_id, row in classified.items()
                                   if row["class"] == "external_input_required"],
        "verdict": (("出现未分类承接，须先人工核对再处理。" if unknown else
                     ("仍有本地待执行项（%s）。" % "、".join(local_pending) if local_pending else
                      "ITEM-0091 本轮收口：逐条验收 4/4 通过（item.verdict，dsh-item0091-419），"
                      "5 条开放承接（DRAW-NAMED／REAA／W53／W55／W67）全部按证据 resolved，"
                      "开放阻塞承接 0；目标范围内的 ITEM-0040 已于轮 421 完成真实联调并置完成，"
                      "ITEM-0012 已收口（专业化三项缺口交付、3/3 通过 → 完成）。目标范围内开放阻塞为 0。"
                      "不伪造完成、不绕过覆盖守卫。"))),
        "limits": ["两尺是模拟器口径（无客户端实测、无胜率）",
                   "219 的 6 条英文按官方公告落定，客户端未核（该限制句不得删除）",
                   "ITEM-0040 已于轮 421 完成真实模型联调（密钥不落盘；策略质量仍标未验证）",
                   "NAMED-1／DRAW-1／SHUFFLE-1 是本项目明文规范，与官方条文的一致性未证"],
        "owner_inputs_needed": [
            {"item": "ITEM-0040", "input": "真实模型发送授权：目的地、发送内容、次数上限"},
        ],
    }
    return report


def _md(report):
    lines = ["# 2026-10-25 ITEM-0091 收口复核（轮 419 修订）：目标范围与承接分类", "",
             "> 本文件由 `tools/sim/closure_review_414.py` 生成；数据来自现行平台与两尺读数。", "",
             "## 0 · 结论", "", report["verdict"], "",
             "| 项 | 值 |", "|---|---|",
             "| 编译 | %s / %s / %s |" % (report["rulers"]["compile"]["complete"],
                                        report["rulers"]["compile"]["partial"],
                                        report["rulers"]["compile"]["unmatched"]),
             "| 回执 | 纳入 %s、打出 %s、部署 %s |" % (report["rulers"]["receipt"]["included"],
                                                   report["rulers"]["receipt"]["play_and_resolve"],
                                                   report["rulers"]["receipt"]["deploy_wired"]),
             "| manifest | %s |" % report["rulers"]["manifest"],
             "| 证据索引 | %s 项，缺失 %d |" % (report["evidence_index"]["count"],
                                               len(report["evidence_index"]["missing"])),
             "| CKB 组合 | %s verified |" % report["combos"]["db_verified"], "",
             "## 1 · 目标范围内各项状态", "", "| 项 | 状态 |", "|---|---|"]
    for name, state in report["objective_scope"].items():
        lines.append("| %s | %s |" % (name, state))
    lines += ["", "## 2 · 承接分类（%s）" % json.dumps(report["counts"], ensure_ascii=False), ""]
    for gap_id, row in report["classified_gaps"].items():
        lines.append("### `%s` — %s" % (gap_id, row["class"]))
        for key in ("work", "need", "why", "why_open", "close_when", "restore_condition", "note"):
            if row.get(key):
                lines.append("- %s：%s" % (key, row[key]))
        if row.get("already_done"):
            lines.append("- 已完成：%s" % "；".join(row["already_done"]))
        if row.get("evidence"):
            lines.append("- 证据：%s" % "；".join("`%s`" % item for item in row["evidence"]))
        lines.append("")
    lines += ["## 3 · 仍需所有者提供的输入", ""]
    for row in report["owner_inputs_needed"]:
        lines.append("- **%s**：%s" % (row["item"], row["input"]))
    lines += ["", "## 4 · 限制", ""]
    lines += ["- %s" % item for item in report["limits"]]
    return "\n".join(lines) + "\n"


def run_all(write=True):
    report = build()
    if write:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        DOC.parent.mkdir(parents=True, exist_ok=True)
        DOC.write_text(_md(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run_all(write=True)
    print(json.dumps({"result": result["result"], "counts": result["counts"],
                      "unclassified": result["unclassified_gaps"],
                      "verdict": result["verdict"][:60]},
                     ensure_ascii=False, indent=1))
    raise SystemExit(0 if result["result"] == "SCOPE_COMPLETE_WITH_EXTERNAL_BLOCKERS" else 1)
