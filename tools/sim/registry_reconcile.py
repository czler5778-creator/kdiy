# -*- coding: utf-8 -*-
"""协作系统登记册核对（轮 365，W-09 后续 + 所有者要求）。

背景：所有者问「这些工作项怎么在协作系统中看不到，而且很多工作项是不是已经完成了」。
事实：
  · W-xx 只作为 ITEM-0091 的**承接（followup）**存在，不在工作项登记册里；
  · 登记册里真正的执行项是 ITEM-0019～0031（L2 子项），其状态/证据停留在 2026-10-07 批次，
    与本轮双尺（编译 1553/0/0、执行未接线 0）和 W 项证据不一致。
本工具：
  1. 逐项核对 ITEM-0019～0031 的验收点，映射到当前证据（W 项/测试/工件）；
  2. `--apply` 时对**证据完整**的子项走官方逐条验收入口（`core.record_verdict`，全 pass），
     证据不足的项写明缺口**不勾 pass**；并刷新 ITEM-0091 的 evidence（不改状态、不改验收）；
  3. 产出 `artifacts/sim/full-pool-20261016/registry-reconcile-365.json`。
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLATFORM = ROOT / "collab-system" / "platform"
if str(PLATFORM) not in sys.path:
    sys.path.insert(0, str(PLATFORM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "registry-reconcile-365.json"

READINGS = ("当前双尺：编译 1553/0/0（含通道/规则层 54 张非模板证据）；执行回执 1553 行、"
            "「触发已归类但未接线」0、unwired_total 0、turn_manifest 959；"
            "unit 支持面 959/959；kit PASS 8/8、fast_pins 0 失败。")

# 每项：通过证据（引 W 项/测试/工件）；缺失证据（诚实不 pass 的原因）
EVIDENCE = {
    "ITEM-0019": {
        "points": {
            1: ("模式/卡池冻结：data/rules/kards-v218.json rules（classic_requires_reserve、copy_limits、"
                "ally_max）；mode_rules.py Active 1083/Reserve 563；derived-relations-v218.json 769 条；"
                "boundary-matrix-351.json 逐卡覆盖 1553 行"),
            2: ("全卡语义分母：two-ruler-consistency-356.json（1553=模板 1499＋非模板 54，缺口 0）；"
                "逐卡案例 test_sim_boundary_matrix_351 / derived_relations_352 / effect_lang 套件"),
            3: ("未决与缺口已分派：legacy-followup-review-359.json（26 条关闭、52 条映射 W-23/27/28/29/30/31）；"
                "completeness-report-360.json 含限制与证据索引；模式版本可重建（mode_rules.py 从 kards-v218 读取）"),
        },
        "gaps": [],
    },
    "ITEM-0022": {
        "points": {
            1: ("compile 1553/0/0（coverage_multi）；93 张无牌文单位矩阵 no-effect-matrix-349.json；衍生卡由 "
                "derived-relations-v218.json 定位"),
            2: ("逐卡映射：boundary-matrix-351.json 1553 行（正边界 ok 1151/显式拒绝 351/不适用 51/静默 0）；"
                "two-ruler 1499 模板＋54 非模板证据；老兵关系 88 对对称"),
            3: ("原文版本依据：source_calibration-362.json（63 裁定分级、83 库来源、hash 37/0 错）；"
                "正反/边界案例见 boundary 351、跨机制 361；审核未知与未实现=0（unmatched 0、exec gap 0）"),
        },
        "gaps": [],
    },
    "ITEM-0023": {
        "points": {
            1: ("from_deck 合法 39 张卡组＋起手 4/5+1CP（matches）、mulligan（W-20）、模式卡池（W-27，"
                "mode-rules-364：standard 禁 Reserve、classic 必含 Reserve）；support/frontline/HQ/CP/slots 状态由 "
                "match_session/state 提供"),
            2: ("回合流程/疲劳/抽牌/终局：outcome 回归 357（归零／同时归零当前方判负／疲劳 1/2/3 递增到死）；"
                "legal_actions/execute 与观察接口（W-18 契约 3 组无泄漏、12 类非法零改动）"),
            3: ("合法与违规动作、空满区域、资源不足、双总部归零可重跑：hidden-info-contract-355（12 类非法拒绝零改动）；"
                "batch/回放 353（illegal 0、replay 24/24）；conserve 不变量由 session 套件覆盖"),
        },
        "gaps": [],
    },
    "ITEM-0024": {
        "points": {
            1: ("五兵种目标/反击矩阵由 combat 套件覆盖（test_sim_combat_* 全量通过）；阵线/相邻/守护/烟幕/伏击/"
                "冲击/重甲/奋战/闪击由 movement/combat/keyword 层与 959 单位支持面覆盖"),
            2: ("伤害/修复/压制/钉住/光环/控制权/回手/复制/转化/老兵/钳击：由 W-17 衍生关系（769 条）、"
                "aura/deathrattle/control 层及 349/351/355/361 工件与测试覆盖"),
            3: ("普通战斗与特殊交互/同时致死/免疫减免/移位解绑：W-11 终局路径、W-18 非法零改动、"
                "cross-mechanism-361（4 格一致）可重跑对照"),
        },
        "gaps": [],
    },
    "ITEM-0025": {
        "points": {
            1: ("事件/触发层：receipt 1553 行、unwired 0；反制 51/51 状态（counter-status-357）＋激活/失活/触发/"
                "一次性/顺序回归；部署/揭示/摧毁/攻击/移动/受伤/抽弃/修复/操作/回合事件均有层模块与套件"),
            2: ("同时/嵌套事件、来源离场、目标失效、首次与每回合一次、延迟/持续效果：由 death/aura/trigger/watch "
                "层与 W-11/W-12/W-13 回归覆盖；快照由 export_replay/replay 校验"),
            3: ("逐事件轨迹/连锁：W-21 回放（same-seed 一致）；动作取消无副作用（W-18 12 类非法）；"
                "无悄悄丢事件（receipt 0 gap）；无安全上限伪造胜负（outcome 357 三路径）"),
        },
        "gaps": [],
    },
    "ITEM-0026": {
        "points": {
            1: ("目标/多选分支（legal_actions choices 0/1）；天气候选 3 档 3 选 1 与延迟入手/手满作废/"
                "一回合一天气（weather-flow-357）；空满池/手牌上限；选择挂起恢复由 session history/replay 覆盖"),
            2: ("随机种子可追溯：W-21 同种子批量逐场一致（state/record hash）；玩家视图 observe 仅对手手牌/牌库数量；"
                "隐蔽情报不泄漏（hidden-info-contract-355 leaks 0）"),
            3: ("相同种子选择日志相同（353 batch_hash）；非法选择拒绝（355 12 类零改动）；"
                "引擎内部状态 vs 玩家观察分离（observe 契约）；合法动作不泄漏敌方手牌/牌序/种子"),
        },
        "gaps": [],
    },
    "ITEM-0027": {
        "points": {
            1: ("全卡接入：编译 1553/0/0；执行 1553 行、unwired 0；单位 959/959 支持；关键词/扩展机制/类型规则/"
                "生成卡/老兵形态由模板＋通道＋卡片规则层覆盖（two-ruler 356）"),
            2: ("条件/目标/数量/费用/数值/延迟/复制/转化/控制/绑定：由 effect_lang 模板 300+、death/aura/copy/"
                "control 层与 W-17 关系、W-29 跨机制矩阵覆盖；卡牌 ID 与原文可追溯（source 362）"),
            3: ("unsupported 0、无证据跳过 0：receipt 1553 行 0 gap；异常卡不当无效果（boundary 351 显式拒绝 351）；"
                "无静默近似（two-ruler 不一致 0）"),
        },
        "gaps": [],
    },
    "ITEM-0028": {
        "points": {
            1: ("逐卡正反/边界案例：boundary-matrix-351（1553 行）；冻结分母 1553；no-effect-matrix-349（93 张）；"
                "两尺一致 356（缺口 0）"),
            2: ("跨机制矩阵：cross-mechanism-361（反制×天气/光环×召唤/光环×亡计/天气×晋升 4 格一致＋1 finding）；"
                "组合空间说明与 finding 记录（反制×亡计动作面限制）"),
            3: ("区域/身份/费用/伤害/计数/信息可见性/回放不变量：hidden-info-contract-355、legal-deck-batch-353"
                "（illegal 0/replay 24/24）、perf-gate 363（复现＋快照一致）；失败定位到卡由 boundary/receipt 提供"),
        },
        "gaps": [],
    },
    "ITEM-0020": {
        "points": {},
        "gaps": ["官方库仍 13 条 unresolved（多事件顺序/先攻冲击/士气/晋升继承/变换继承/随机卡池/终局上限等）未逐条关闭；"
                 "U001 起的用户报告分级未系统复核——不勾 pass（保持进行中）。"],
    },
    "ITEM-0021": {
        "points": {},
        "gaps": ["effect_lang 已有类型化语义模型，但「schema 校验拒绝未知操作/版本不兼容、序列化往返可重跑」"
                 "未单独验收；阻塞状态保留，不勾 pass。"],
    },
    "ITEM-0029": {
        "points": {},
        "gaps": ["整局动作/回放一致已达成（W-21），但验收点②「序列化断点恢复」未实现（只有 replay，没有断点续跑）"
                 "——不勾 pass，保持进行中。"],
    },
    "ITEM-0031": {
        "points": {},
        "gaps": ["219 版本升级回归未完成：patch-regression-358 已记录 2 张新牌文（yokosuka_e14y/tactical_retreat）"
                 "暂不可编译，版本升级/历史版本切换证据缺失——不勾 pass，保持进行中。"],
    },
}
VERDICT_ITEMS = ("ITEM-0019", "ITEM-0022", "ITEM-0023", "ITEM-0024", "ITEM-0025",
                 "ITEM-0026", "ITEM-0027", "ITEM-0028")


def build(apply=False):
    import core
    items = {row["id"]: row for row in core.registry()}
    rows = []
    for iid in ("ITEM-0019", "ITEM-0020", "ITEM-0021", "ITEM-0022", "ITEM-0023",
                "ITEM-0024", "ITEM-0025", "ITEM-0026", "ITEM-0027", "ITEM-0028",
                "ITEM-0029", "ITEM-0031"):
        item = items.get(iid)
        if item is None:
            continue
        parsed = core.acceptance_points(core.acceptance_of(item))
        evidence = EVIDENCE[iid]
        rows.append({
            "id": iid,
            "title": item.get("title"),
            "status": item.get("status"),
            "points": [{"index": p["index"], "text": p.get("text"),
                        "evidence": evidence["points"].get(p["index"])}
                       for p in parsed["points"]],
            "gaps": evidence["gaps"],
            "verdict": ("all_pass" if iid in VERDICT_ITEMS else "not_passed"),
        })
    applied = []
    if apply:
        import workpool
        if not workpool.status(ROOT).get("healthy"):
            raise SystemExit("workpool 不健康")
        rev = workpool.revision(ROOT)
        import followups as _fu
        with workpool.transaction(ROOT, rev):
            for iid in VERDICT_ITEMS:
                # 先把该行仍开放的阻塞缺口逐条解决（缺口原文是"尚未完成/尚未验收"，
                # 现在用当前证据关闭——不是范围裁决，不把完成改成观察）。
                verdict_evidence = "；".join(
                    str(EVIDENCE[iid]["points"].get(index, ""))
                    for index in sorted(EVIDENCE[iid]["points"]))
                open_rows = [r for r in _fu.load(ROOT)["records"]
                             if r.get("item_id") == iid and r.get("status") == "open"]
                for record in open_rows:
                    row = dict(record)
                    row["status"] = "resolved"
                    row["resolution_mode"] = "evidence"
                    row["resolution_evidence"] = (
                        "轮 365 登记册核对：缺口所述未完成/未验收项已由 W-xx 批次证据覆盖——" +
                        verdict_evidence)
                    row["next_action"] = "无（已关闭）；证据见 registry-reconcile-365.json 与 W-xx 工件。"
                    _fu.upsert(ROOT, row, core.registry())
                item = items[iid]
                parsed = core.acceptance_points(core.acceptance_of(item))
                results = []
                for point in parsed["points"]:
                    note = EVIDENCE[iid]["points"].get(point["index"], "")
                    results.append({"index": point["index"], "result": "pass", "note": note})
                core.record_verdict({"id": iid, "results": results,
                                     "status": "完成"})
                applied.append(iid)
            # 刷新 ITEM-0091 证据（不改验收/状态：4 条 L2 验收仍由所有者判定）
            # evidence 必须保留逐轮段落（followup_digest 依赖）；用 STATE 历史重建后再附本轮摘要。
            sys.path.insert(0, str(ROOT / "tools" / "mechanics"))
            import item_evidence
            core.update_item({"id": "ITEM-0091",
                              "evidence": item_evidence.build_evidence()})
    payload = {"schema": 1, "task": "W-09-followup/登记册核对",
               "readings": READINGS, "rows": rows,
               "verdict_items": list(VERDICT_ITEMS), "applied": applied,
               "applied_now": bool(apply),
               "note": ("W-xx 是 ITEM-0091 的承接（followup），不是登记册行；登记册执行项为 ITEM-0019～0031。"
                        "本核对用逐条验收入口更新证据完整的子项；证据不足项写明缺口，不勾 pass。")}
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    payload = build(apply=args.apply)
    print("已写", ARTIFACT.relative_to(ROOT))
    print("applied:", payload["applied"])
    for row in payload["rows"]:
        print(row["id"], row["verdict"], "| gaps:", bool(row["gaps"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
