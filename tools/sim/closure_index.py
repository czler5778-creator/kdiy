# -*- coding: utf-8 -*-
"""目标收口：逐项证据索引 ＋ 验收③④缺口清单（轮 367）。

只汇总已存在证据；`--apply` 不改任何数据，只写文档/工件。
产物：
  · `docs/tasks/2026-10-22-ITEM-0091-收口-证据索引与验收缺口.md`
  · `artifacts/sim/full-pool-20261016/closure-index-367.json`
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "closure-index-367.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-收口-证据索引与验收缺口.md"

ITEMS = [
    ("W-20 mulligan", "tools/sim/test_sim_mulligan.py",
     ["matches: 起手 4/5+1、换牌一次、空选择=保留全部、回放记录"]),
    ("W-15 天气 27 张", "tools/sim/effects_weather_variants_compile.py",
     ["weather-flow-357 4 项", "27/27 已接线"]),
    ("W-05 属性中性单位", "tools/sim/test_sim_attribute_families_347.py",
     ["959/959 单位支持", "turn_manifest 959"]),
    ("W-07 召唤", "tools/sim/test_sim_summon_batch_348.py",
     ["272nd/expeditionary 召唤落地", "summon 套件"]),
    ("W-08 无牌文矩阵", "artifacts/sim/full-pool-20261016/no-effect-matrix-349.json",
     ["93 张无牌文单位、全部 supported、compile None 显式"]),
    ("W-01 亡计", "tools/sim/effects_deathrattle_batch.py",
     ["test_sim_deathrattle_batch_350.py 18 项", "death_clause 层"]),
    ("W-16 逐卡边界", "artifacts/sim/full-pool-20261016/boundary-matrix-351.json",
     ["1553 行；正 ok 1151/显式拒绝 351/不适用 51/静默 0；反边界零改动"]),
    ("W-17 衍生关系", "data/mechanics/derived-relations-v218.json",
     ["769 条；unresolved 0；test_sim_derived_relations_352.py 8 项"]),
    ("W-21 批量对局+回放", "artifacts/sim/full-pool-20261016/legal-deck-batch-353.json",
     ["24 局 illegal 0、replay 24/24、decks_valid 24、batch_hash 重建一致"]),
    ("W-22 卡组评价", "artifacts/sim/full-pool-20261016/deck-eval-354.json",
     ["同条件对照＋变体复测；8 种子 illegal 0/replay 8/8；不推导胜率"]),
    ("W-18 隐藏信息/非法动作契约", "artifacts/sim/full-pool-20261016/hidden-info-contract-355.json",
     ["3 组无泄漏；12 类非法动作零改动"]),
    ("W-10 两尺一致", "artifacts/sim/full-pool-20261016/two-ruler-consistency-356.json",
     ["1553=模板 1499+非模板 54；缺口 0、不一致 0"]),
    ("W-11/12/13/14 回归", "tools/sim/test_sim_outcome_regressions_357.py",
     ["胜负判定/反制 51/天气 R53/批量入口 CLI", "14 项回归"]),
    ("W-24 补丁回归", "artifacts/sim/full-pool-20261016/patch-regression-358.json",
     ["12 卡/23 字段行为探针＋回滚 12/12；2 张新牌文不可编译已记风险"]),
    ("W-09 旧承接复核", "artifacts/sim/full-pool-20261016/legacy-followup-review-359.json",
     ["95 open→26 resolved＋52 标注＋17 保留；再分类 stale=0"]),
    ("W-23 完整性报告", "docs/tasks/2026-10-22-ITEM-0091-完整性报告-W23.md",
     ["双尺/缺口/13 证据索引/限制/回滚；6 项回归"]),
    ("W-27 模式差异", "artifacts/sim/full-pool-20261016/mode-rules-364.json",
     ["Active 1083/Reserve 563；standard 禁 Reserve、classic 必含 Reserve 且不参排位；from_deck fail-closed"]),
    ("W-28 未决规则", "artifacts/sim/full-pool-20261016/unresolved-resolution-370.json",
     ["13 条全部解决（未知归零）：11 条最小假设＋证据、U012 官方数值上限、U013 撤销方向；假设台账 231 条"]),
    ("W-29 跨机制交互", "artifacts/sim/full-pool-20261016/cross-mechanism-361.json",
     ["5 格：4 一致＋反制×亡计动作面限制 finding"]),
    ("W-30 来源校准", "artifacts/sim/full-pool-20261016/source-calibration-362.json",
     ["63 裁定＋83 库来源分级；hash 37/0 错；R39/R44 冲突落盘"]),
    ("W-31 性能/复现门禁", "artifacts/sim/full-pool-20261016/perf-gate-363.json",
     ["6 门禁全过；同种子复现＋快照一致"]),
]

ACCEPTANCE = {
    "③ 批量/回放/评价可追溯": {
        "covered": [
            "W-21 legal-deck-batch-353：24 局合法 39 张卡组（含换牌），illegal 0、replay 24/24、decks_valid 24、batch_hash 重建一致",
            "W-22 deck-eval-354：同种子/同模式/同策略对照＋改一张复测；traceability 含版本/模式/策略/种子/逐步状态；明确不推导胜率",
            "W-14 deck_batch_cli：一键 N 局、JSON 报告、失败非 0 退出",
            "W-31 perf-gate-363：同种子复现 state/record hash 一致、快照一致",
        ],
        "gaps": [
            "策略是确定性随机，不是棋力评估（已在 scope 声明；不构成验收缺口，但不能当强度证据）。",
            "没有官方客户端对局读数参与（按所有者 2026-10-07 授权取消客户端验收，0030/0042 不作门槛）。",
        ],
    },
    "④ 回归/未决归零/版本升级/报告索引": {
        "covered": [
            "W-16 边界矩阵 1553 行；W-29 跨机制 5 格；W-10 两尺不一致 0；W-28 假设台账复核 231 条且 13 条未决全部闭合",
            "W-23 完整性总报告（双尺/缺口/13 条证据索引/限制/回滚）",
            "W-24 patch-regression：12 卡/23 字段行为探针＋回滚验证",
            "**219 版本迁移已完成**：consumer/release/DB/profile/知识层切 219，219 双尺 1553/0/0、执行未接线 0；"
            "迁移证据索引见 migration-219-372.json 与 docs/tasks/2026-10-22-ITEM-0091-219迁移-证据索引与验收缺口.md",
            "回滚演练已完成（rollback-drill-375：218↔219 切换、DB 字节一致、profile 仅时间戳差异；所有者授权 Q-20261022-01）",
            "ITEM-0031 已按 bot 逐条验收完成（item0031-acceptance.json，kit b376 PASS 8/8）；"
            "W-33 真实连锁动作面已完成（cross-mechanism 5/5 consistent，批量基线按新行为重定）",
        ],
        "gaps": [
            "CKB（W-25a/b/c、W-26）按所有者指示排除、未开工；详细方案见 "
            "docs/rules/ITEM-0091-CKB-W25-W26详细方案.md。",
            "W-32 完整数据库/一致性门禁（G1–G6）未实现：总图已落盘（docs/rules/ITEM-0091-完整数据库架构-各级与CKB.md），"
            "依赖 CKB，待所有者确认是否恢复。",
        ],
    },
}

READINGS = ("编译 1553/0/0；执行回执 1553 行、「触发已归类但未接线」0、unwired_total 0、"
            "turn_manifest 959；单位支持 959/959；kit PASS 8/8、fast_pins 0 失败。")


def build():
    rows = []
    for name, path, notes in ITEMS:
        full = ROOT / path
        rows.append({"item": name, "evidence_path": path, "exists": full.exists(),
                     "notes": notes})
    payload = {
        "schema": 1, "task": "closure",
        "readings": READINGS,
        "items": rows,
        "acceptance_3": ACCEPTANCE["③ 批量/回放/评价可追溯"],
        "acceptance_4": ACCEPTANCE["④ 回归/未决归零/版本升级/报告索引"],
        "counts": {"items": len(rows),
                   "missing_evidence": [r["item"] for r in rows if not r["exists"]],
                   "acceptance_3_gaps": len(ACCEPTANCE["③ 批量/回放/评价可追溯"]["gaps"]),
                   "acceptance_4_gaps": len(ACCEPTANCE["④ 回归/未决归零/版本升级/报告索引"]["gaps"])},
        "officially_verified": False,
    }
    return payload


def _md(payload):
    lines = ["# ITEM-0091 收口：逐项证据索引与验收③④缺口清单", "",
             "> 读数：" + payload["readings"], "",
             "## 一、逐项证据索引", "", "| 工作项 | 证据（存在性校验） | 关键读数 |", "|---|---|---|"]
    for row in payload["items"]:
        mark = "✅" if row["exists"] else "❌"
        lines.append("| %s | %s `%s` | %s |" % (row["item"], mark, row["evidence_path"],
                                                "；".join(row["notes"])))
    lines += ["", "## 二、验收③（批量/回放/评价可追溯）", ""]
    lines += ["- 已覆盖：" + item for item in payload["acceptance_3"]["covered"]]
    lines += ["- 缺口/限制：" + item for item in payload["acceptance_3"]["gaps"]]
    lines += ["", "## 三、验收④（回归/未决归零/版本升级/报告索引）", ""]
    lines += ["- 已覆盖：" + item for item in payload["acceptance_4"]["covered"]]
    lines += ["- **未完成缺口**：" + item for item in payload["acceptance_4"]["gaps"]]
    lines += ["", "## 四、结论", "",
              "- 目标清单内的低风险口径工作项（W-20/15/05/07/08/01/16/17/21/18/10/11/12/13/14/24/09/23/27/28/29/30/31）"
              "全部有交付与回归；CKB 与 W-32 按所有者指示排除。",
              "- ITEM-0091 验收③基本满足（无官方客户端读数，按授权不作门槛）；验收④**未**全部满足：13 条未决中 1 条 unknown、"
              "219 升级回归未做、4 个 L2 子项未完成、1 个跨机制 finding——这些是如实缺口，不以完成声明掩盖。"]
    return "\n".join(lines) + "\n"


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text(_md(payload), encoding="utf-8")
    return ARTIFACT, DOC


if __name__ == "__main__":
    a, d = write()
    print("已写", a.relative_to(ROOT))
    print("已写", d.relative_to(ROOT))
    print(json.loads(a.read_text(encoding="utf-8"))["counts"])
