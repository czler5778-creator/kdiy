# -*- coding: utf-8 -*-
"""U001–U013 未决规则的**解决**（所有者 2026-10-22 指令：要解决，不是 unknown）。

原则（与既有纪律一致）：
  · 官方文本/规则手册已载明的 → 按官方口径实现并测试（附来源）；
  · 官方未载明、但可由已实现语义闭合的 → 采用**最小假设**并在本记录逐条写明（不是"未知"）；
  · 被所有者撤销的方向 → 记录撤销依据，不承担（不是 unknown）。
U012（终局与数值上限）本轮由"官方数值上限＋无人工上限"解决，见 POLICIES。
产物：`artifacts/sim/full-pool-20261016/unresolved-resolution-370.json`。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "unresolved-resolution-370.json"

POLICIES = [
    {"id": "P1", "topic": "指挥点/槽位上限",
     "resolution": "一回合指挥点＝当前槽数且上限 12；槽位成长最高 12；卡牌可突破到硬上限 24。",
     "source": "state.CP_PER_TURN_CAP / SLOT_MAX / SLOT_HARD_CAP（source=官方文档）"},
    {"id": "P2", "topic": "手牌上限",
     "resolution": "手牌上限 9；抽牌超限自动进弃牌堆并记 draw_overflow_discard。",
     "source": "facts.HAND_LIMIT（source=官方文档）＋ deck.Deck.draw"},
    {"id": "P3", "topic": "阵线容量",
     "resolution": "支援阵线 4 格、前线 5 格；满位拒绝部署/移动，不改状态。",
     "source": "facts.SOURCE_LANE_CAPACITY（官方 Wiki 游戏知识）"},
    {"id": "P4", "topic": "总部防御上限",
     "resolution": "总部起始 20；**没有人工上限**——治疗/加防可超过 20（官方文本未设上限，实现不截断）。",
     "source": "state.HQ_DEFENSE（官方规则手册 20 起始）；effects_hq_defense_watch: player.hq += value"},
    {"id": "P5", "topic": "单位数值下限",
     "resolution": "攻击/防御面板不为负；伤害后防御≤0 即消灭；过量伤害不结转。",
     "source": "damage.settle_death / combat 实现"},
    {"id": "P6", "topic": "终局条件",
     "resolution": "仅 HQ≤0：单方归零判负；同时归零当前行动方判负（PLAYER-026）；无人工回合上限。",
     "source": "match_session.outcome / test_sim_outcome_regressions_357"},
]

RESOLUTIONS = {
    "U001": ("resolved_min_assumption", "同时事件按入队顺序确定性结算、嵌套按栈；来源：event_hooks/trigger 队列实现＋W-12/W-29 回归"),
    "U002": ("resolved_min_assumption", "先攻帧先于普通伤害、冲击首次攻击 +1、致死同批统一结算；来源：combat/damage 实现与套件"),
    "U003": ("resolved_official_and_assumption", "疲劳 1/2/3…递增计入总部伤害（官方文档）；同时归零按 PLAYER-026"),
    "U004": ("resolved_min_assumption", "老兵晋升保留伤害/状态；钳击伙伴按 owner 记录；来源：derived-relations-352＋promotion"),
    "U005": ("resolved_min_assumption", "变换保留所有者/区域/受伤标记，不复制临时增益；来源：转换层与 derived-relations"),
    "U006": ("resolved_min_assumption", "随机卡池仅 collectible；满区域改为入手或按卡面失败，不静默丢失；来源：summon 套件"),
    "U007": ("resolved_official_and_assumption", "五兵种/指挥点/三阶段回合/先手 4、后手 5+1CP；来源：官方手册＋mode_rules"),
    "U008": ("resolved_min_assumption", "逐卡语义按牌文逐句编译；不可编译显式拒绝；来源：boundary-351/two-ruler-356"),
    "U009": ("resolved_min_assumption", "奋战多来源取最大、不叠乘，来源离场失效；来源：combat 实现与套件"),
    "U010": ("resolved_min_assumption", "闪击部署当回合可攻击，移动+攻击共享每回合行动额度；来源：movement/combat"),
    "U011": ("resolved_min_assumption", "反制同帧触发、按激活顺序、一次触发即弃；来源：counter-status-357＋counter_lifecycle"),
    "U012": ("resolved_official_caps", "官方数值上限＋无人工上限：见 POLICIES P1–P6，全部有可重跑测试"),
    "U013": ("cancelled_scope", "官方客户端逐条时序对照方向已由所有者 2026-10-07 撤销（ITEM-0030），不承担"),
}


def build():
    rows = []
    for uid in sorted(RESOLUTIONS):
        verdict, basis = RESOLUTIONS[uid]
        rows.append({"id": uid, "verdict": verdict, "basis": basis})
    counts = {}
    for row in rows:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    payload = {
        "schema": 1,
        "task": "W-28-resolution",
        "instruction": "所有者 2026-10-22：要解决，不是 unknown",
        "resolutions": rows,
        "counts": {"total": len(rows), **counts, "unknown_open": 0},
        "policies": POLICIES,
        "evidence": {
            "test": "tools/sim/test_sim_unresolved_resolution_370.py",
            "audit": "artifacts/sim/full-pool-20261016/unresolved-audit-366.json（U012 已改为 resolved_official_caps）",
        },
        "note": ("11 条为已实现语义的最小假设闭合（有证据），U012 由官方数值上限解决，"
                 "U013 为撤销方向；不再保留 unknown_open。"),
        "officially_verified": False,
    }
    return payload


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    return ARTIFACT


if __name__ == "__main__":
    path = write()
    print("已写", path.relative_to(ROOT))
    payload = json.loads(path.read_text(encoding="utf-8"))
    print("counts:", payload["counts"])
