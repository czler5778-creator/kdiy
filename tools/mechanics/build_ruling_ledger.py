# -*- coding: utf-8 -*-
"""生成统一裁定台账 `data/rules/rulings-unified.json`。

合并两个来源（编号曾经冲突，是重复提问的根因之一）：
  ① 机读库 `artifacts/sim/owner-rulings-20261008/rulings.json`（R1…R44，2026-10-08 及以前）；
  ② 2026-10-18 以后的文档裁定 R40–R67（哨兵 id 用 `DOC-R{n}`，保留 aliases=["R{n}"]）。
另登记两条未入编号的 2026-10-22 答复（panzer 取基础版、被收缴 1/1 击杀口径）。
"""
import hashlib
import json
import pathlib

ROOT = pathlib.Path(r"D:\项目\kards DIY")
SRC_LEDGER = ROOT / "artifacts/sim/owner-rulings-20261008/rulings.json"
OUT = ROOT / "data/rules/rulings-unified.json"


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def slug(text):
    return "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in text).strip("-")[:24]


# ── ② 文档裁定（2026-10-18 … 2026-10-22，R44+；R40–R43 已由①覆盖）──────────
DOC_RULINGS = [
    dict(n=44, topic="收缴（Seize）",
         quote="能力 · 收缴：友方回合，收缴卡牌消灭敌方单位时，将被消灭单位的 1/1 复制加入手牌，其至多花费 3 点指挥点。",
         effect="触发面＝友方回合内带「收缴」的卡牌消灭敌方单位；效果＝把被消灭单位的 1/1 复制加入我方手牌，该复制至多花费 3 点。",
         scope="收缴族（11 张含该词条）", source="docs/tasks/2026-10-08-ITEM-0091-待所有者裁定清单.md",
         keywords=["收缴", "seize", "1/1 复制", "至多花费 3"]),
    dict(n=45, topic="研发＝凭空造牌",
         quote="你看研发的描述，就是凭空造牌",
         effect="「研发」类效果从卡池凭空创建指定牌加入手牌/牌组，不受卡组是否含该牌限制（必须是卡池内存在的卡；找不到即空操作）。",
         scope="研发相关（含 spy_ring）", source="docs/tasks/2026-10-08-ITEM-0091-待所有者裁定清单.md",
         keywords=["研发", "凭空造", "造牌"]),
    dict(n=46, topic="构筑之外",
         quote="给39张牌打个标记，除了这39张牌以外的都是构筑之外",
         effect="以本局初始卡组（39 张）为构筑内并打标记；不在该 39 张内的一律算构筑之外（含随机生成/加入）。",
         scope="构筑之外族（7 张）", source="docs/tasks/2026-10-08-ITEM-0091-待所有者裁定清单.md",
         keywords=["构筑之外", "39 张", "卡组外"]),
    dict(n=47, topic="明牌查看与失效",
         quote="随时可以看对方的明牌，对方牌放回牌堆顶则不再明牌",
         effect="明牌对另一方始终可见；该牌被放回牌堆顶后立即失去明牌状态。",
         scope="明牌/牌堆顶交互", source="docs/tasks/2026-10-08-ITEM-0091-待所有者裁定清单.md",
         keywords=["明牌", "揭示", "牌堆顶"]),
    dict(n=48, topic="弃牌归属与随机/选择",
         quote="没有额外描述下是我方手牌弃掉，随机还是选择是需要额外描述的。",
         effect="「弃 1 张牌」无额外描述时＝该牌控制者从自己手牌弃 1 张；只有牌文显式写「随机」或「选择」才按随机/选择建模。",
         scope="弃牌族默认口径", source="docs/tasks/2026-10-08-ITEM-0091-待所有者裁定清单.md",
         keywords=["弃牌", "弃掉", "随机弃", "选择弃"]),
    dict(n=49, topic="转化＝换成目标卡原始数据",
         quote="转化是把a变成b卡（b卡最原本的数据），不继承任何东西。",
         effect="转化后实例变成目标卡的印刷数据（攻防/费用/属性），不继承伤害、加成、关键词、行动花费修正等。",
         scope="转化族", source="docs/tasks/2026-10-08-ITEM-0091-待所有者裁定清单.md",
         keywords=["转化", "转换为", "不继承"]),
    dict(n=50, topic="反制激活窗口",
         quote="使用反制后视为激活，直到下一个友方回合开始时，若还在手上，取消激活",
         effect="反制使用/部署后视为已激活；激活持续到下一个友方回合开始，此时仍在手上则取消激活。",
         scope="反制族", source="docs/tasks/2026-10-08-ITEM-0091-待所有者裁定清单.md",
         keywords=["反制", "激活", "取消激活"]),
    dict(n=51, topic="对抗条件修正",
         quote="攻/守双向，不打总部，（但其他额外的特效伤害也会加成），当前值",
         effect="对抗某兵种/词条的条件加成：攻守双向、对总部不生效、效果伤害同样加成、按当前值（含光环/buff）比较。",
         scope="对抗条件族", source="docs/tasks/2026-10-08-ITEM-0091-待所有者裁定清单.md",
         keywords=["对抗", "条件加成", "当前值"]),
    dict(n=52, topic="随机策略＝种子化 RNG",
         quote="都可以",
         effect="随机选择一律走引擎种子化 RNG（同种子可复现），不新增真随机路径。",
         scope="全部随机效果", source="docs/tasks/2026-10-08-ITEM-0091-待所有者裁定清单.md",
         keywords=["随机", "种子", "RNG", "可复现"]),
    dict(n=53, topic="预报／天气 27 张",
         quote=("预报 → 选大方向（蓝天/迷雾/狂风）→ 每个费用档（2k/4k/6k）从 3 个变体里随机展示 1 个（共 3 张）"
                "→ 玩家 3 选 1 → 下个友方回合开始时（抽牌后）加入手牌；一方一回合只能使用一个天气，可以预报多次。"),
         effect="R53 完整实现 27 张天气族（3 方向 × 2/4/6 费 × 3 变体）；多次预报各自独立；未选 2 张弃置；预报无费用；天气属构筑之外；展示对对手不可见。",
         scope="天气族 27 张 + 预报入口", source="docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md",
         keywords=["预报", "天气", "蓝天", "迷雾", "狂风", "27 张"]),
    dict(n=54, topic="随机敌方目标＝单位+总部",
         quote="会，目标是单位+总部。",
         effect="随机目标池＝敌方单位 ∪ 敌方总部；抽到总部只造成伤害、不压制。",
         scope="全部随机目标效果", source="docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md",
         keywords=["随机目标", "总部", "随机分配", "压制"]),
    dict(n=55, topic="构筑之外＝卡号不在初始 39 张",
         quote="B（卡号不在初始 39 张即算，含手牌/场上）",
         effect="构筑之外以卡号为判据：不在本局初始 39 张卡号内的牌（含手牌/场上）都算构筑之外。",
         scope="构筑之外判定", source="docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md",
         keywords=["构筑之外", "39 张", "卡号"]),
    dict(n=56, topic="唯一最高/最低＝并列不满足",
         quote="B（并列 ⇒ 不满足\"唯一\"）",
         effect="「唯一最高/最低」在出现并列时不满足条件。",
         scope="唯一类效果", source="docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md",
         keywords=["唯一", "最高", "最低", "并列"]),
    dict(n=57, topic="复制落点",
         quote="凭空造算卡组外；加入战场/手牌/牌库需要具体描述",
         effect="复制默认凭空造（算卡组外）；复制品加入战场/手牌/牌库必须有牌文具体描述。",
         scope="复制族", source="docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md",
         keywords=["复制", "加入手牌", "加入战场", "牌库"]),
    dict(n=58, topic="算作/归属改写＝只加判据",
         quote="只添加判据，若步兵有'也算作坦克'，可以即既是步兵也是坦克。",
         effect="改写兵种只加判据：原兵种 ∪ 改写兵种（并集），卡面字段与身份不变。",
         scope="算作类（R58）", source="docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md",
         keywords=["算作", "也算作", "兵种", "并集"]),
    dict(n=59, topic="转换为 1 个单位",
         quote="需要具体的描述，如转化为溃军，或友方单位部署时，转化为那个单位，等等。",
         effect="「转换为 1 个单位」在部署时指向场上任意单位（可含敌方），再按 R49 转换为该单位卡号实例。",
         scope="转换为 1 个单位", source="docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md",
         keywords=["转换", "转换为 1 个单位", "5th_wilno"]),
    dict(n=60, topic="回指／递归与继承",
         quote=("123s 可以递归；crossfire 无限重复直到无单位；kokuras_sword 可以无限继承；"
                "工程护栏每事件最多 200 次递归。"),
         effect="「此效果」回指＝该句触发效果本身；可递归/无限继承，运行时加每事件 200 次护栏（只防死循环，不改语义）。",
         scope="123s／crossfire／kokuras_sword", source="docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md",
         keywords=["递归", "继承", "无限", "crossfire", "123s", "kokuras", "200 次"]),
    dict(n=61, topic="多触发段顺序",
         quote="A（从左到右、逐段按上一段结算后的场面求值）",
         effect="多段牌文按从左到右逐段结算，每段按上一段结算后的场面求值。",
         scope="多段牌文", source="docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md",
         keywords=["多段", "顺序", "逐段", "从左到右"]),
    dict(n=62, topic="揭示／隐蔽",
         quote="隐蔽只能被：敌方单位攻击指向、己方主动攻击、或牌文明确写「揭示/可对隐蔽造成影响」的牌 揭示；其它方式不能影响。",
         effect="隐蔽只能被攻击指向/主动攻击/明确揭示类牌揭示；部署、指令、反制不能指定隐蔽单位。",
         scope="隐蔽族", source="docs/rules/ITEM-0091-所有者裁定-R62-R64-20261021.md",
         keywords=["隐蔽", "揭示", "covert"]),
    dict(n=63, topic="天气全部做完",
         quote="天气全部做完（按 R53 口径完整实现 27 张族，不做子集、不做豁免）。",
         effect="27 张天气族完整实现，不做子集/豁免。",
         scope="天气族 27 张", source="docs/rules/ITEM-0091-所有者裁定-R62-R64-20261021.md",
         keywords=["天气", "27 张", "全部"]),
    dict(n=64, topic="四个小口径",
         quote=("18e_rgiment 触发后永久生效；加入总部相邻处＝支援阵线中总部右侧；g4m1_betty 支援阵线满则不加入进弃牌；"
                "second_front 单位与复制均最原始版本加入支援阵线最右。"),
         effect="四条小口径：18e 永久生效；总部相邻＝支援阵线最右；betty 阵线满则不加入进弃牌；second_front 原始版本。",
         scope="18e／g4m1_betty／second_front", source="docs/rules/ITEM-0091-所有者裁定-R62-R64-20261021.md",
         keywords=["18e", "总部相邻", "betty", "second_front"]),
    dict(n=65, topic="随机分配＝逐点独立、目标含总部",
         quote="每一点独立随机，\"目标\"任何时候都是\"单位\"+\"总部\"",
         effect="「随机分配至所有敌方目标」＝每个 1 点独立随机取「敌方单位＋敌方总部」（可重复命中）；抽到总部只伤害 1 点、不压制。",
         scope="随机分配族 6 张", source="docs/rules/ITEM-0091-所有者裁定-R65-R67-20261022.md",
         keywords=["随机分配", "逐点", "独立随机", "总部"]),
    dict(n=66, topic="动员（mobilize）",
         quote="动员单位回合开始时获得 +1+1，受到伤害后会失去动员。",
         effect="动员单位在其所有者回合开始时获得 +1/+1（永久累积）；受到伤害后失去动员。",
         scope="动员族 8 张", source="docs/rules/ITEM-0091-所有者裁定-R65-R67-20261022.md",
         keywords=["动员", "mobilize", "+1+1", "失去动员"]),
    dict(n=67, topic="空地基线与 c6n",
         quote=("陆军一直可以攻击空军（不考虑烟幕时）；c6n 的支援阵线限制只有本卡；"
                "双方反制无法触发是本单位持续特效（特效存在期间双方反制均无法触发）。"),
         effect="陆军可攻击空军（烟幕照旧）；c6n 支援阵线限制仅本卡；c6n 在场时双方反制无法触发，离场/被转化/抑制/死亡即恢复。",
         scope="空战规则＋c6n_saiun", source="docs/rules/ITEM-0091-所有者裁定-R65-R67-20261022.md",
         keywords=["空军", "陆军", "c6n", "反制无法触发", "支援阵线"]),
]

SPECIAL = [
    dict(id="SP-20261022-panzer-vet-base", topic="panzer_ib_vet 同名取基础版",
         quote="取panzer_ib",
         effect="`panzer_ib_vet`「升为老兵时，将 1 张“一号坦克 B 型”加入手牌」中的卡名解析为基础版 `panzer_ib`。",
         scope="panzer_ib_vet／panzer_ib", source="docs/tasks/2026-10-22-ITEM-0091-任务顺序表.md",
         keywords=["panzer", "一号坦克", "取基础版", "同名两版"]),
    dict(id="SP-20261022-infantry-regiment-2", topic="被收缴 1/1 复制单位可消灭其伤害过的单位",
         quote="友方的被收缴的单位（1-1 的复制的那个被收缴）可以消灭受到该单位伤害的单位",
         effect="友方被收缴的 1/1 复制单位造成伤害后，可消灭\"受到该单位伤害的单位\"。",
         scope="infantry_regiment_2", source="docs/tasks/2026-10-22-ITEM-0091-任务顺序表.md",
         keywords=["infantry_regiment_2", "被收缴", "1/1", "消灭"]),
]


# 机读库（R1–R44）的中文检索词：原库只有英文 id 后缀，问答时容易漏检。
MACHINE_KEYWORDS = {
    "R1": ["依据入账", "官方依据"],
    "R2": ["随机", "随机策略"],
    "R3": ["群体", "群体范围"],
    "R4": ["未指定范围", "范围"],
    "R5": ["移除条件", "移除"],
    "R6": ["选择模型", "选择"],
    "R7": ["授予能力", "获得能力"],
    "R8": ["引用卡名", "卡名"],
    "R9": ["条件槽", "条件"],
    "R10": ["修复", "完全修复"],
    "R11": ["相邻", "相邻关系"],
    "R12": ["触发顺序", "顺序"],
    "R13": ["抽牌主体", "抽牌"],
    "R14": ["洗牌", "牌库"],
    "R15": ["老兵", "晋升"],
    "R16": ["疲劳", "疲劳伤害"],
    "R17": ["分配算法", "逐点随机"],
    "R18": ["重甲", "重甲范围"],
    "R19": ["裸对象", "未指定目标"],
    "R20": ["裸防御", "防御力"],
    "R21": ["精英", "稀有度"],
    "R22": ["海军", "海军前缀"],
    "R23": ["流亡", "流亡牌"],
    "R24": ["主国", "国家"],
    "R25": ["特殊单位", "待定"],
    "R26": ["特殊单位清单"],
    "R27": ["返回时机", "移除返回"],
    "R28": ["返回单位", "新实例"],
    "R29": ["最后一项", "最后一张"],
    "R30": ["支援阵线满", "阵线满"],
    "R39": ["R39"],
    "R40": ["德国坦克", "轻型坦克", "重量"],
    "R41": ["被动触发", "选靶"],
    "R42": ["天气", "明牌", "奋战", "狂热"],
    "R43": ["ki61ii", "tony", "桥接"],
    "R44": ["情报", "明牌", "叠加", "情报叠加"],
}


def main():
    ledger = json.loads(SRC_LEDGER.read_text(encoding="utf-8"))
    rows = []
    for r in ledger["rulings"]:
        rows.append({
            "id": r["id"],
            "aliases": [r["id"].split("-")[0]],
            "scheme": "machine-ledger-20261008",
            "date": "2026-10-08",
            "topic": r.get("topic") or r["id"].split("-", 1)[-1].replace("-", " "),
            "quote": r.get("owner_answer_verbatim", ""),
            "effect": r.get("effect", ""),
            "scope": r.get("applies_to", ""),
            "status": "answered",
            "source": "artifacts/sim/owner-rulings-20261008/rulings.json",
            "keywords": ([w for w in r["id"].split("-")[1:] if len(w) > 1]
                         + MACHINE_KEYWORDS.get(r["id"].split("-")[0], [])),
        })
    for d in DOC_RULINGS:
        rows.append({
            "id": "DOC-R%d-%s" % (d["n"], slug(d["topic"])[:20]),
            "aliases": ["R%d" % d["n"], "R%d-%s" % (d["n"], slug(d["topic"])[:16])],
            "scheme": "doc-rulings-20261018+",
            "date": "2026-10-20" if d["n"] <= 61 else ("2026-10-21" if d["n"] <= 64 else "2026-10-22"),
            "topic": d["topic"],
            "quote": d["quote"],
            "effect": d["effect"],
            "scope": d["scope"],
            "status": "answered",
            "source": d["source"],
            "keywords": d["keywords"],
        })
    for s in SPECIAL:
        rows.append({
            "id": s["id"], "aliases": [], "scheme": "owner-answers-20261022",
            "date": "2026-10-22", "topic": s["topic"], "quote": s["quote"],
            "effect": s["effect"], "scope": s["scope"], "status": "answered",
            "source": s["source"], "keywords": s["keywords"],
        })
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)), "裁定 id 重复"
    payload = {
        "schema": 1,
        "item": "ITEM-0091",
        "note": ("统一裁定台账：机读库（R1–R44）＋文档裁定（R44–R67，哨兵 id DOC-R{n}）＋ 2026-10-22 未编号答复。"
                 "两套编号曾冲突（机读库 R44=情报，文档 R44=收缴）——本文件用 aliases 与 scheme 区分，"
                 "提问前必须先查本台账。"),
        "pending": [],
        "source_hashes": {str(SRC_LEDGER.relative_to(ROOT)): sha(SRC_LEDGER)},
        "rulings": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("已写", OUT.relative_to(ROOT), "| 裁定数:", len(rows),
          "| pending:", len(payload["pending"]))


if __name__ == "__main__":
    main()
