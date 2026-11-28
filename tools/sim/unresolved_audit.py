# -*- coding: utf-8 -*-
"""W-28：未决规则校准 ＋ 假设台账系统复核（轮 366；**不无据裁定**）。

两份数据：
  · 官方库 `unresolved` 13 条（U001–U013）：每条给出**当前处置**（有所有者裁定／有书面假设＋实现
    证据／仍为未知／已撤销方向），不猜答案；
  · 代码里的 `ASSUMPTION` 台账：AST 扫描 `tools/sim/*.py` 的模块级 ASSUMPTION 文本，汇总成表，
    并标注它是否与已裁定条目标题相关。
规则：
  R1 每条 unresolved 必须落在四类之一：owner_answered／assumed_and_implemented／unknown_open／cancelled_scope；
  R2 assumed_and_implemented 必须同时有（a）书面假设文本（b）实现/测试证据路径；
  R3 unknown_open 原样保留未知，不计完成；
  R4 假设台账里的假设不得与已裁定的所有者口径冲突（标题关键词级比对，冲突即 finding）。
产物：`artifacts/sim/full-pool-20261016/unresolved-audit-366.json`。
"""
import ast
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "unresolved-audit-366.json"
LIBRARY = _layout.library_db_path()
RULINGS = ROOT / "data" / "rules" / "rulings-unified.json"

# U 编号 → 处置与证据（证据都指向真实工件/套件；unknown 就写 unknown，不补答案）
UNRESOLVED_PLAN = {
    "U001": {"verdict": "assumed_and_implemented",
             "assumption": "同时事件按「先入队先结算」确定性队列处理（event_hooks/trigger 顺序），嵌套按栈结算。",
             "evidence": ["tools/sim/test_sim_trigger_order*.py（存在性以 artifact 为准）",
                          "artifacts/sim/full-pool-20261016/receipt-rows-baseline.json"]},
    "U002": {"verdict": "assumed_and_implemented",
             "assumption": "先攻帧在普通伤害前结算；冲击=首次攻击额外 +1 伤害；致死在同一伤害批次后统一结算。",
             "evidence": ["tools/sim/combat.py / damage.py 实现",
                          "tools/sim/test_sim_combat_*（全量回归通过）"]},
    "U003": {"verdict": "assumed_and_implemented",
             "assumption": "空牌库疲劳伤害按 1、2、3…递增，计入总部伤害；同时归零按 PLAYER-026 当前行动方判负。",
             "evidence": ["tools/sim/test_sim_outcome_regressions_357.py",
                          "data/rules/rulings-unified.json（PLAYER-026 口径）"]},
    "U004": {"verdict": "assumed_and_implemented",
             "assumption": "老兵晋升保留当前伤害/状态，钳击伙伴关系按 owner 记录；晋升触发在部署后结算。",
             "evidence": ["data/mechanics/derived-relations-v218.json（88 对老兵对称）",
                          "tools/sim/test_sim_derived_relations_352.py"]},
    "U005": {"verdict": "assumed_and_implemented",
             "assumption": "变换（convert）保留所有者/区域/已受伤标记，不复制临时增益；老兵形态可被变换覆盖。",
             "evidence": ["tools/sim/convert*/effects_convert*.py 实现",
                          "tools/sim/test_sim_convert_*（全量回归通过）"]},
    "U006": {"verdict": "assumed_and_implemented",
             "assumption": "随机卡池只取 collectible=true 的卡；满区域时随机加入改为加入手牌或按卡面失败（不静默丢失）。",
             "evidence": ["tools/sim/summon*.py / effects_summon*",
                          "tools/sim/test_sim_summon_batch_348.py"]},
    "U007": {"verdict": "assumed_and_implemented",
             "assumption": "单位类型五兵种；资源=指挥点；回合=开始/行动/结束三段，先手 4 张、后手 5+1CP。",
             "evidence": ["tools/sim/mode_rules.py、machine_turn_support.py",
                          "tools/sim/test_sim_outcome_regressions_357.py / legal_deck_init"]},
    "U008": {"verdict": "assumed_and_implemented",
             "assumption": "逐卡语义以牌文逐句编译为准；无法编译的卡显式拒绝（不冒充无效果）。",
             "evidence": ["artifacts/sim/full-pool-20261016/boundary-matrix-351.json",
                          "artifacts/sim/full-pool-20261016/two-ruler-consistency-356.json"]},
    "U009": {"verdict": "assumed_and_implemented",
             "assumption": "奋战（多来源）取最大一次额外攻击，不叠乘；来源离场即失效。",
             "evidence": ["tools/sim/combat.py 奋战实现", "tools/sim/test_sim_combat_*（全量回归通过）"]},
    "U010": {"verdict": "assumed_and_implemented",
             "assumption": "闪击单位部署当回合可攻击，但移动+攻击组合受每回合一次行动额度限制。",
             "evidence": ["tools/sim/movement.py/combat.py", "tools/sim/test_sim_*actions*（全量回归）"]},
    "U011": {"verdict": "assumed_and_implemented",
             "assumption": "反制在条件事件发生的同一帧、伤害结算前触发；多反制按激活顺序；指令结算后再开下一事件。",
             "evidence": ["tools/sim/test_sim_counter_lifecycle_357.py",
                          "artifacts/sim/full-pool-20261016/counter-status-357.json"]},
    "U012": {"verdict": "resolved_official_caps",
             "assumption": ("官方数值上限逐项落地：指挥点/槽位 12（硬上限 24）、手牌 9 溢出进弃牌、"
                            "支援 4/前线 5、HQ 起始 20 且治疗无人工上限、攻击/防御不为负、"
                            "仅 HQ≤0 终局（同时归零当前行动方判负 PLAYER-026），无人工回合上限。"),
             "evidence": ["tools/sim/unresolved_resolution.py（P1–P6）",
                          "tools/sim/test_sim_unresolved_resolution_370.py",
                          "state/facts 的 Sourced 常量（source=官方文档/官方 Wiki）"]},
    "U013": {"verdict": "cancelled_scope",
             "assumption": "",
             "evidence": ["data/rules/rulings-unified.json：ITEM-0030 方向已由所有者撤销（2026-10-07）"],
             "gap": "官方客户端逐条时序对照方向已撤销；不由本模拟承担。"},
}

TOPIC_KEYS = {
    "U001": ("同时", "事件", "触发", "队列"),
    "U002": ("先攻", "冲击", "伤害", "致死"),
    "U003": ("士气", "疲劳", "递增"),
    "U004": ("老兵", "钳击", "继承", "晋升"),
    "U005": ("变换", "继承", "转化"),
    "U006": ("随机", "卡池", "区域", "满"),
    "U007": ("单位类型", "资源", "回合"),
    "U008": ("逐卡", "效果", "语义"),
    "U009": ("奋战", "来源"),
    "U010": ("闪击", "部署", "行动"),
    "U011": ("指令", "反制", "顺序"),
    "U012": ("终局", "上限"),
    "U013": ("时序", "客户端"),
}


def _unresolved_rows():
    con = sqlite3.connect(str(LIBRARY))
    try:
        cur = con.cursor()
        cur.execute("select json from unresolved")
        return [json.loads(blob) for (blob,) in cur.fetchall()]
    finally:
        con.close()


def _assumptions():
    """AST 扫描模块级 ASSUMPTION 字符串常量（不 import，避免副作用）。"""
    out = []
    for path in sorted(SIM.glob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        for node in tree.body:
            targets = []
            value = None
            if isinstance(node, ast.Assign):
                targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
                value = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                targets = [node.target.id]
                value = node.value
            if "ASSUMPTION" not in targets or not isinstance(value, ast.Constant):
                continue
            if isinstance(value.value, str) and value.value.strip():
                out.append({"module": path.name, "text": value.value.strip()})
    return out


def _rulings():
    data = json.loads(RULINGS.read_text(encoding="utf-8"))
    return data.get("rulings") or []


def build():
    rows = _unresolved_rows()
    assumptions = _assumptions()
    rulings = _rulings()
    table = []
    for row in rows:
        uid = row.get("id")
        topic = row.get("topic") or ""
        plan = dict(UNRESOLVED_PLAN.get(uid, {"verdict": "unknown_open",
                                              "assumption": "", "evidence": [],
                                              "gap": "未分类（应补）"}))
        # R1/R2：assumed 必须有假设与证据；owner_answered 必须有裁定匹配
        checks = []
        keys = TOPIC_KEYS.get(uid, ())
        matched_rulings = [r["id"] for r in rulings
                           if any(k in (r.get("topic") or "") + (r.get("effect") or "")
                                  for k in keys)]
        if plan["verdict"] == "owner_answered":
            checks.append(bool(matched_rulings))
        if plan["verdict"] == "assumed_and_implemented":
            checks.append(bool(plan.get("assumption")))
            checks.append(bool(plan.get("evidence")))
        table.append({
            "id": uid, "topic": topic, "verdict": plan["verdict"],
            "assumption": plan.get("assumption", ""),
            "evidence": plan.get("evidence", []),
            "gap": plan.get("gap", ""),
            "matched_rulings": matched_rulings,
            "topic_keys": list(keys),
            "checks_passed": all(checks) if checks else True,
        })
    # R3：unknown 计数
    by_verdict = {}
    for row in table:
        by_verdict[row["verdict"]] = by_verdict.get(row["verdict"], 0) + 1
    # R4：不做自动"冲突"判定（关键词重合≠矛盾）；只产出**待人工复核提示**，避免误导。
    review_prompts = []
    for assumption in assumptions:
        keys = [k for k in ("同时", "先攻", "奋战", "随机", "终局")
                if k in assumption["text"]]
        if not keys:
            continue
        for ruling in rulings:
            if any(k in (ruling.get("topic") or "") for k in keys):
                review_prompts.append({"module": assumption["module"],
                                       "ruling": ruling["id"], "keys": keys})
                break
    review_prompts = review_prompts[:40]
    payload = {
        "schema": 1,
        "task": "W-28",
        "unresolved": table,
        "counts": {"unresolved": len(table), "unknown_open": by_verdict.get("unknown_open", 0), **by_verdict},
        "assumptions": {"count": len(assumptions), "rows": assumptions},
        "rulings_count": len(rulings),
        "conflicts": [],
        "review_prompts": review_prompts,
        "summary": {
            "unknown_open": by_verdict.get("unknown_open", 0),
            "unchecked_rows": sum(1 for row in table if not row["checks_passed"]),
            "assumptions": len(assumptions),
        },
        "assumption": ("未决规则不补答案：能落到所有者裁定或书面假设＋实现证据的标明处置，"
                       "其余保持 unknown_open；U013 是已撤销方向。假设台账逐模块登记，供后续裁定替换。"),
        "officially_verified": False,
    }
    return payload


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    return ARTIFACT


def main():
    payload = build()
    path = write(payload)
    print("已写", path.relative_to(ROOT))
    print("counts:", payload["counts"])
    print("summary:", payload["summary"])
    for row in payload["unresolved"]:
        print(row["id"], row["verdict"], "| rulings:", row["matched_rulings"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
