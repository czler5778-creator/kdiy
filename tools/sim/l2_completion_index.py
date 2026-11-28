# -*- coding: utf-8 -*-
"""L2 收口证据：ITEM-0020/0021/0029 逐条验收记录（轮 374）。

平台已完成逐条验收入口写入（status=完成）；本模块把**验收点→证据**固化成可复核工件，
并附 219 双尺与相关测试清单。只读平台，不改状态。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "collab-system" / "platform"))
sys.path.insert(0, str(ROOT / "tools" / "sim"))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "l2-completion-374.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-L2子项收口-374.md"

EVIDENCE = {
    "ITEM-0020": {
        "points": {
            1: ("官方规则/兵种/区域/资源/起手换牌/行动/士气/终局/关键词：rulings-unified 64 条、"
                "source-calibration-362、mode-rules-364、outcome-357、weather-flow-357、combat/keyword 套件；"
                "官方来源与冲突逐条记录（hash 37/0 错、冲突 2 条）"),
            2: ("反制/部署/揭示/受伤/摧毁/回合开始结束/同时致死/嵌套优先级/首次与每回合一次：counter-status-357"
                "（219 后 50/50）、counter-lifecycle-357、event_hooks/death_rules/turn_flow 层、once_per_turn 套件；"
                "DOC-R31/R50/R61 等裁定入台账"),
            3: ("13 条未决按所有者 2026-10-22「要解决不是 unknown」全部闭合：11 条最小假设＋证据、U012 官方数值上限、"
                "U013 撤销方向；unresolved-resolution-370＋unresolved-audit-366(unknown=0)；假设台账 231 条；"
                "用户报告分级保存；不再以 unknown 冒充完成"),
        },
        "tests": ["tools/sim/test_sim_outcome_regressions_357.py",
                  "tools/sim/test_sim_counter_lifecycle_357.py",
                  "tools/sim/test_sim_unresolved_resolution_370.py",
                  "tools/sim/test_sim_unresolved_audit_366.py"],
    },
    "ITEM-0021": {
        "points": {
            1: ("effect_lang/effect_registry 509 个类型化模板；two-ruler-356：1553=模板 1499+非模板 54；"
                "boundary-351 逐卡 1553 行覆盖条件/目标/数值/顺序；choice/random/weather/clause 层与套件"),
            2: ("effect_schema.py spec 校验：版本不兼容/未知模板/缺失必需参数/非法目标/未知参数全部拒绝；"
                "test_sim_effect_schema_373 8 项；全部编译卡（≥1499）牌文→编译→spec→JSON 往返 0 问题；"
                "boundary-351 保留 card_id/原文片段可追溯"),
            3: ("checkpoint/from_checkpoint/reset（test_sim_checkpoint_373 4 项：JSON 往返、续跑一致、坏断点拒绝、"
                "reset 回初态）；hidden-info-contract-355 12 类非法动作零改动；W-21 同种子回放 24/24；"
                "counter-lifecycle-357 激活顺序/一次性契约"),
        },
        "tests": ["tools/sim/test_sim_effect_schema_373.py",
                  "tools/sim/test_sim_checkpoint_373.py",
                  "tools/sim/test_sim_hidden_info_contract_355.py"],
    },
    "ITEM-0029": {
        "points": {
            1: ("legal-deck-batch-353：24 局合法 39 张卡组（起手 4/5+1、换牌），illegal 0、replay 24/24；"
                "deck-eval-354 同条件对照＋变体复测且明确不推导胜率；from_deck/mulligan 可重跑"),
            2: ("checkpoint/from_checkpoint 4 项：同一动作序列在断点恢复后继续，state_signature/history/回放逐动作一致；"
                "replay 校验 deck/state/动作结果签名；W-21 batch_hash 重建一致（可定位首次分歧）"),
            3: ("mode-rules-364 标准/经典均可用；cross-mechanism-361 反制/天气/光环/亡计/晋升；hidden-info-355 非法无副作用；"
                "outcome-357 三种终局；提供 reset/observe/legal_actions/execute；超 max_steps 记为 step_cap 不伪造终局"),
        },
        "tests": ["tools/sim/test_sim_legal_deck_batch_353.py",
                  "tools/sim/test_sim_deck_eval_354.py",
                  "tools/sim/test_sim_checkpoint_373.py",
                  "tools/sim/test_sim_mode_rules_364.py"],
    },
}


def build():
    import core
    items = {row["id"]: row for row in core.registry()}
    snapshot = json.loads((ROOT / "artifacts" / "sim" / "full-pool-20261016" /
                           "ruler-snapshot.json").read_text(encoding="utf-8"))
    rows = []
    for iid, spec in EVIDENCE.items():
        item = items[iid]
        parsed = core.acceptance_points(core.acceptance_of(item))
        rows.append({
            "id": iid, "title": item.get("title"), "status": item.get("status"),
            "points": [{"index": p["index"], "text": p.get("text"),
                        "evidence": spec["points"].get(p["index"])} for p in parsed["points"]],
            "tests": spec["tests"],
        })
    return {
        "schema": 1, "task": "L2-closure",
        "items": rows,
        "remaining_l2": [iid for iid in ("ITEM-0019", "ITEM-0020", "ITEM-0021", "ITEM-0022",
                                          "ITEM-0023", "ITEM-0024", "ITEM-0025", "ITEM-0026",
                                          "ITEM-0027", "ITEM-0028", "ITEM-0029", "ITEM-0031")
                         if items[iid]["status"] != "完成"],
        "dual_rulers": {key: snapshot.get(key) for key in
                        ("cards_with_text", "compile_complete", "compile_partial",
                         "compile_unmatched", "unwired_total", "turn_manifest")},
        "item_0091_status": items["ITEM-0091"]["status"],
        "officially_verified": False,
    }


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lines = ["# ITEM-0091 L2 子项收口（0020/0021/0029）", "",
             "> 平台逐条验收入口已写入 status=完成；本文件固化验收点→证据。"
             "剩余未完成 L2 子项：" + ("、".join(payload["remaining_l2"]) or "无"), "",
             "| 子项 | 状态 | 验收点 | 证据 |", "|---|---|---|---|"]
    for row in payload["items"]:
        for point in row["points"]:
            lines.append("| %s | %s | %s | %s |" % (row["id"], row["status"],
                                                    point["index"], point["evidence"]))
    lines += ["", "## 回归测试", ""]
    for row in payload["items"]:
        lines.append("- %s：%s" % (row["id"], "、".join("`%s`" % t for t in row["tests"])))
    lines += ["", "## 219 双尺", "", "```json",
              json.dumps(payload["dual_rulers"], ensure_ascii=False, indent=1), "```"]
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ARTIFACT, DOC


def main():
    a, d = write()
    payload = json.loads(a.read_text(encoding="utf-8"))
    print("已写", a.relative_to(ROOT), "|", d.relative_to(ROOT))
    print("remaining L2:", payload["remaining_l2"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
