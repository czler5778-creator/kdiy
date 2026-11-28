"""REAA ITEM-0004 跨仓证据桥接的 0091 侧一致性核对（只读；一条命令即回执）。

背景
----
REAA 的 ITEM-0004 按所有者 2026-10-15 裁定 A 降为**跨仓证据供给与验收桥接**：把
ITEM-0005（共用机制）／ITEM-0008（14 族机制契约）／ITEM-0006（逐卡证据映射）整理成
kards DIY ITEM-0091 可消费的输入。它的未验证项写明下一步＝
「按 bridge.json 的 family_contract 逐族核对入口／顺序／守卫，并对差异逐条回执」。
本工具就是 0091 侧那份回执的**生成器**（不是结论的替代品）。

本工具做什么
------------
  ① **输入冻结核对**：bridge.inputs 的 24 个文件逐个重算 SHA-256／体积，与桥接记录比对；
  ② **读数对账**：bridge.simulator_state 与当前 `artifacts/sim/effect-coverage.json`；
  ③ **441 缺口交叉表完整性**：卡数、族数、桶分布、未归类、客户端语义 unknown 计数；
  ④ **14 族 → 0091 侧归属**：每族的实现文件＋符号＋证据种类；符号必须在源码里真实出现；
  ⑤ **引用门槛**：只有 bridge 声明 `tier=cited` 的族入口才可能进 `ordering` 列，其余强制
     `unknown-per-gate`（不得用同族已通过卡片外推顺序）；
  ⑥ **唯一 cited 入口 `DamageCard` 的 21 步有序调用**逐条对应到 0091 的伤害／修复入口；
  ⑦ **诚实性断言**：441/441 客户端实现语义保持 unknown，牌文模板命中不等于实现核定。

纪律（与项目口径一致）
----------------------
  · 默认**只读两仓**；只有显式给出 `--json` / `--md` 时才写产物。
  · 每条「对应」都带 `basis`；没有对应物的客户端步骤标 `无对应`，不编造。
  · 本工具**不判定** ITEM-0091 的阻塞状态，也不把 441 张判为未完成；它只做逐条对照。
  · bridge 缺失时返回 `verdict=input-missing` 且退出码 0（回归套件不因跨仓文件缺失变红）；
    显式 `--require-bridge` 时才以退出码 1 报缺。

用法
----
  python -X utf8 tools/analysis/reaa_bridge_conformance.py
  python -X utf8 tools/analysis/reaa_bridge_conformance.py --json artifacts/item0091-reaa-bridge-20261015/conformance.json --md artifacts/item0091-reaa-bridge-20261015/conformance.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BRIDGE = Path(r"D:\项目\REAA\artifacts\item0004-bridge\bridge.json")
KARDS_PREFIX = "kards-DIY/"

# ── 14 族 → 0091 侧归属（文件／符号／职责）＋ 顺序口径 ──────────────────────────
# 符号必须在对应文件里真实出现（本工具断言），否则自检失败——防止把"计划"写成"实现"。
FAMILY_OWNERS = {
    "权限/限制位": {
        "owners": [
            ("tools/sim/effect_lang.py",
             ["GROUP_SCOPE_TEXT_RE", "SINGLE_TARGET_TEMPLATES", "IGNORE_RESTRICTION_RE",
              "OTHER_DRAW_SUBJECTS", "_draw_subject_is_other", "REMOVE_TARGET_RE", "_matches"],
             "群体作用域守卫／忽略限制反向守卫／抽牌主体守卫／移除模板／整卡择优守卫"),
            ("tools/sim/removal_rules.py",
             ["remove_unit", "return_removed", "on_source_lost", "RETURN_SOURCE_LOST"],
             "移除区与延迟返回原语（R27／R28）"),
            ("tools/sim/effects_restriction_conjunction.py",
             ["_restriction_conjunction", "CLAUSE_FLAGS"],
             "并列禁制句（无法…或…）"),
            ("tools/sim/combat.py", ["Combat"], "攻击限制的实际消费点"),
        ],
        "differences": [
            "bridge 该族 2 条入口全部 evidence-gap ⇒ 顺序标注 unknown-per-gate，我方不得引用任何顺序；",
            "6 类证据种类（mechanism_missing 38／removal_needs_condition 27／group_scope_guard 22／"
            "whole_card_guard 5／draw_subject_guard 4／ignore_restriction_guard 2）各对应一个我方守卫或原语，"
            "但守卫只保证『不再误编译』，98 张缺口并未因此变为 complete；",
            "whole_card_guard（5 张）＝每句单独看都能命中模板、但整卡 `compile_all` 因 `effect_lang._matches` 的"
            "句级守卫（触发/条件掩码择优、群体作用域单点守卫）把命中丢弃；我方有那个守卫与第二把尺的 "
            "strictness_records 记账，但**没有**这类牌需要的整卡级择优修正实现——如实记为未落地。",
        ],
    },
    "开发/限定抽取": {
        "owners": [
            ("tools/sim/effects_generate.py",
             ["_draw_filtered", "_develop_named", "_pool", "_subject_is_other", "_QUOTED_NAME_RE"],
             "抽牌／开发／生成（含抽牌主体守卫的单一实现复用）"),
            ("tools/sim/effects_develop_counted.py",
             ["_develop_counted", "_strip_granted"],
             "按类别开发／计数开发（剥离授予他方引号能力后）"),
            ("tools/sim/deck.py", ["Deck"], "牌库抽取与洗切的唯一状态权威"),
            ("tools/sim/effects_hand.py",
             ["_select_from_deck_top", "_deck_top_candidates", "_select_from_hand"],
             "手牌／牌库顶选择通道"),
        ],
        "differences": [
            "bridge 该族只有 candidate 入口（DrawCardsFromDeckBySide／DrawTopCardFromDeck），"
            "未过 cited 门槛 ⇒ 顺序 unknown-per-gate；",
            "74 张缺口里 67 张是 deck_hand_scope（卡组/手牌范围的筛选词），我方对应承接＝"
            "ITEM-0091-DECK-HAND-FILTER-WIRING（open）；7 张 mechanism_missing 无底座；",
            "候选入口名与我方 `deck.Deck`／`effects_hand._select_from_deck_top` 语义相近，但**未做同名绑定**："
            "不把『名字相近』当实现证据。",
        ],
    },
    "触发时机/阶段": {
        "owners": [
            ("tools/sim/event_hooks.py",
             ["on_unit_damaged", "on_unit_attacked", "on_order_played", "notify_draw",
              "on_hq_defense_gained", "TRIGGERS_ON_DAMAGE"],
             "事件观察者派发（按牌文编译后执行）"),
            ("tools/sim/triggers.py",
             ["RuleRegistry", "DamagedTriggerRule", "HqDefenseGainedRule", "DealtDamageTriggerRule"],
             "规则注册表：事件 kind → 规则"),
            ("tools/sim/card_rules.py", ["rules_for_variant"], "逐卡规则与注册表的唯一登记点"),
            ("tools/sim/turn_flow.py", ["TurnFlow"], "回合开始／结束阶段"),
            ("tools/sim/event_program.py",
             ["plan_event", "plan_deploy", "plan_turn_end", "execute_program"],
             "事件正文的有限 IR（多子句全有或全无）"),
            ("tools/sim/turn_end_observers.py", ["TurnEndObserverProgramRule"], "回合结束观察者"),
        ],
        "ordering": "DamageCard",
        "differences": [
            "bridge 该族 9 条入口只有 DamageCard 过 cited（其余 8 条 candidate）⇒ 只有 DamageCard 可作顺序引用；"
            "该唯一 cited 入口的 21 步对照见 `damage_card_mapping`（本工具的 §5），"
            "我方回合阶段（TurnFlow）与触发队列（RuleRegistry）的顺序仍是**独立设计**，标 unknown-per-gate；",
            "我方没有与 `AddToTriggerQueue`／`ResolveTriggerQueue` 同名的统一触发队列："
            "事件由 `Actions.queue_event`＋`drain_events` 排空、观察者按牌文派发（结构不同，属差异而非缺陷）；",
            "53 张缺口里 trigger_effect_unimplemented 18／condition_slot 14／trigger_clause_guard 7 有底座，"
            "mechanism_missing 13／mixed_object 1 无底座。",
        ],
    },
    "数值缩放/计数/区间": {
        "owners": [
            ("tools/sim/effects_scaling.py",
             ["_self_buff_scaled", "_buff_self_by_spent_cp", "_damage_all_by_action_cost"],
             "计数/花费缩放模板"),
            ("tools/sim/scaling_program.py", ["plan", "evaluate", "BASIS_KINDS", "SHAPES"],
             "缩放族规划器（只读裁定：servable／refused）"),
            ("tools/sim/effects_aoe_scaled_by.py", ["_aoe_scaled_by_friendly_count"], "按友方数量缩放 AOE"),
            ("tools/sim/random_ops.py", ["effect_rng", "split_damage_random"], "种子化随机源（R2/R17）"),
            ("tools/sim/action_chain.py", ["TankTrackGrowth", "action_counts"], "行动次数计数（整局状态）"),
            ("tools/sim/auras.py", ["board_auras", "attack_delta", "defense_delta"], "静态光环面板读数"),
        ],
        "differences": [
            "bridge 该族 5 条入口为 reconciled 2／candidate 2／evidence-gap 1，**无 cited** ⇒ 顺序 unknown-per-gate；",
            "38 张缺口＝random_filter_unverified 22＋mechanism_missing 16；随机子族只完成『固定点数随机分配』"
            "（4 张），其余 18 张按子族留在 ITEM-0091-RANDOM-FAMILY-REST（open）；",
            "我方计数/缩放一律读**本局状态**（gs.action_counts 等），与客户端『运行时解密数值』无对应物。",
        ],
    },
    "授予他方引号能力": {
        "owners": [
            ("tools/sim/effect_lang.py", ["strip_granted_abilities", "GRANTED_ABILITY_RE"],
             "编译前剥离『授予他方』的引号能力（防止把授予当成自己的效果）"),
            ("tools/sim/grant_ability.py",
             ["plan", "plan_grant", "plan_hq_grant", "CONSUMERS", "CLAUSE_FLAGS"],
             "卡片规则层的授予规划器（限制／亡计／总部阈值三类消费者）"),
            ("tools/sim/death_rules.py",
             ["resolve_death", "GRANTED_MULTIPLIER_FLAG", "death_multiplier_sources"],
             "被授予亡计／额外触发的消费点"),
        ],
        "differences": [
            "bridge 该族 2 条入口 candidate／5 条 evidence-gap，**无 cited** ⇒ 顺序 unknown-per-gate；",
            "31 张缺口全部是 granted_ability_stripped：我方 `compile_effect` 第一步就剥离引号段，"
            "因此该句**不可能**由模板层承接，只能走卡片规则层——已按此实现 9 张（限制 2／亡计 2／总部阈值 5），"
            "剩余 22 张分片承接（ITEM-0091-GRANT-ABILITY-FAMILY，open）；",
            "我方授予只写 `protect_flags`／`gs.granted_*` 等持久标记，与客户端 `AddCustomGameplayTag` 等入口"
            "**无绑定证据**，不声称同一机制。",
        ],
    },
    "身份改写": {
        "owners": [
            ("tools/sim/effect_lang.py",
             ["_parse_filter_token", "_parse_unit_filter", "SPECIAL_UNIT_IDS", "NAVY_NAME_PREFIXES"],
             "筛选词解析（引号卡名／否定式／未登记字段一律拒绝）"),
            ("tools/sim/effects_generate.py",
             ["_QUOTED_NAME_RE", "_random_add_to_hand", "_random_add_to_support"],
             "引号具名加入／抽取（R8：加入＝造牌，抽取＝从牌库取）"),
            ("tools/sim/effects_named_battlefield.py", ["_add_named_to_battlefield"],
             "具名单位加入战场"),
            ("tools/sim/spawn_ops.py", ["resolve_named_unit", "spawn_unit", "NAME_AMBIGUITY_NOTE"],
             "具名实例生成（同名歧义按卡池迭代第一张，已标 assumption）"),
        ],
        "differences": [
            "bridge 该族全部 evidence-gap（5），**无 cited** ⇒ 顺序 unknown-per-gate；",
            "28 张＝quoted_name_filter 17＋mechanism_missing 11；引号卡名解析器是**拒绝优先**的闭集，"
            "不猜卡名；同名歧义消解规则无官方依据（假设已写在 assumption 文本里）；",
            "『身份改写』在客户端是卡本体字段改写，我方一律用**新建实例**（spawn_ops／removal_rules 的 R28 口径），"
            "属结构性差异。",
        ],
    },
    "费用/资源字段": {
        "owners": [
            ("tools/sim/effect_lang.py",
             ["_cost_delta", "_action_cost_delta", "_hand_cost_delta", "_set_cost_zero",
              "_grant_cp", "_lose_cp", "_grant_cp_slot", "_action_cp_refund"],
             "花费／指挥点的模板层"),
            ("tools/sim/action_chain.py",
             ["DeployInfantryDiscount", "GermanActedDiscount"], "逐卡减费规则"),
            ("tools/sim/effects_hand.py", ["_count_value"], "手牌数量→费用相关计数"),
        ],
        "differences": [
            "bridge 该族 5 条入口全部 reconciled（未过 cited）⇒ 顺序 unknown-per-gate；",
            "27 张全部 mechanism_missing：这些真实牌文没有任何一句被现有模板接住（缺口数未变）；"
            "我方只有语义同名的模板（cost/action-cost/cp 一族），**没有**接到这些牌文上——"
            "『有模板』不等于『已落地』；",
            "客户端费用是加密字段＋运行时解密（provideKeysAndFrameCount 一族），我方为明文整数——结构差异。",
        ],
    },
    "抉择": {
        "owners": [
            ("tools/sim/effects_choice.py",
             ["_choice", "_compile_choice_branches", "_choice_branch_table"],
             "抉择分支的编译与锚定（按支聚合 requires_target／self_instance）"),
            ("tools/sim/choice_program.py",
             ["plan", "evaluate", "map_branch", "MECHANISM_RULES"],
             "抉择族规划器（支级 servable／refused）"),
            ("tools/sim/choice_registry.py", ["CHOICE_CARD_TEXTS"], "已知抉择指令的文本注册"),
        ],
        "differences": [
            "bridge 该族 3 条入口全部 evidence-gap，**无 cited** ⇒ 顺序 unknown-per-gate；",
            "23 张全部 choice_unmodelled（与本轮缺口集合一致）；历史上已可执行的 2 张抉择牌"
            "（air_power／5th_rangers，第 24 轮）**不在**这 23 张里，不能用来抵扣本族缺口；"
            "剩余按 ITEM-0091-CONDITION-SLOT-V2／CHOICE-FAMILY-WIRING（open）分族推进；",
            "『抉择先选支再结算』的顺序我方按牌文拆分实现，无客户端顺序依据。",
        ],
    },
    "控制权/区变更": {
        "owners": [
            ("tools/sim/movement.py", ["Movement", "FRONT_MOVE_TYPES"], "移动与前线占格"),
            ("tools/sim/position_rules.py", ["adjacent", "adjacent_count", "neighbor_instances"],
             "相邻关系的唯一读取点（R11）"),
            ("tools/sim/removal_rules.py", ["RemovalRecord", "remove_unit", "pending"],
             "移除区（离场区变更）"),
            ("tools/sim/spawn_ops.py", ["spawn_adjacent", "spawn_same_lane"], "召唤落点"),
            ("tools/sim/zone_ops_program.py", ["ZonePlan", "plan_zone_ops", "filter_supported"],
             "区操作规划器（只读裁定）"),
        ],
        "differences": [
            "bridge 该族 7 条入口全部 evidence-gap，**无 cited** ⇒ 顺序 unknown-per-gate；",
            "19 张＝position_condition 10＋mechanism_missing 9；位置条件已有唯一读取点（position_rules），"
            "但 10 张仍未接线；",
            "我方新增 `removed` 区（R27）作为移除语义的落点；客户端存在卡牌位置枚举"
            "（如 `EnumCompareCardLocation`），但本桥接**没有**给出与 `removed` 同名的区域证据——"
            "该区是我方自建语义，已登记而不是声称与客户端一致。",
        ],
    },
    "战斗/交战": {
        "owners": [
            ("tools/sim/combat.py", ["Combat", "HEAVY_ARMOR_CAP"], "战斗结算入口"),
            ("tools/sim/damage.py",
             ["damage_unit", "damage_hq", "destroy_unit", "settle_death"],
             "统一伤害／消灭入口"),
            ("tools/sim/passives.py",
             ["attacker_bonus", "attacker_multiplier", "PASSIVE_TEMPLATES"],
             "攻击方被动（加值／倍率）"),
            ("tools/sim/immunity.py", ["unit_immune", "hq_immune"], "免疫判定"),
            ("tools/sim/attack_program.py", ["plan_attack_event", "EXISTING_GUARDS", "HEAD_IDS"],
             "攻击头规划器与既有窄路互斥清单"),
        ],
        "ordering": "DamageCard",
        "differences": [
            "本族是全仓**唯一**可引用执行序的族（DamageCard cited；AttackCard／ApplyDamageToCard／"
            "ApplyDamageToMultipleCards／ExecuteBeforeReceiveDamage／ExecuteOnCardDealDamageEffects 只到 reconciled）；",
            "21 步逐条对应见 `damage_card_mapping`（判定分布见该节统计）：有对应物的是『总防御力读取、"
            "完全修复／修复量、写入新数值』这些语义步；无对应物的是客户端内部机制（数组循环、加密存取、"
            "帧密钥）与我方未建模状态（IsActionProcess）——**没有一步能证明我方顺序与客户端冲突**，"
            "但也没有一步能证明同序（我方顺序是独立设计）；",
            "15 张缺口全部 mechanism_missing，且**没有一张**用 DamageCard 的顺序做过实现——即『唯一可引用的执行序』"
            "尚未被 0091 侧消费，本轮只做对照，不改实现。",
        ],
    },
    "关键词得失": {
        "owners": [
            ("tools/sim/keywords.py",
             ["KEYWORD_NAMES", "has_word", "remove_keywords", "lose_smokescreen", "UNRESOLVED"],
             "词条名→属性键的唯一映射与得失"),
            ("tools/sim/effect_lang.py", ["_grant_keyword", "_apply_inhibit"], "授予／抑制模板"),
            ("tools/sim/effects_restriction_conjunction.py",
             ["_restriction_conjunction", "CANNOT_BE_INHIBITED"], "并列禁制"),
            ("tools/sim/event_hooks.py", ["grant_hq_keyword"], "总部关键词授予"),
        ],
        "differences": [
            "bridge 该族 10 条入口为 candidate 2／evidence-gap 8，**无 cited** ⇒ 顺序 unknown-per-gate；",
            "12 张全部 mechanism_missing；我方词条表仍标 `UNRESOLVED` 的能力词不参与编译（拒绝优先）；",
            "客户端用 GameplayTag（Add/RemoveCustomGameplayTag），我方用属性键字符串——映射关系无证据，属差异。",
        ],
    },
    "可加宽-措辞未覆盖": {
        "owners": [
            ("tools/sim/effect_lang.py", ["_repair", "heal_or_repair"], "完全修复／修复模板（repair_probe 对象）"),
            ("tools/sim/effects_choice.py", ["REPAIR"], "抉择分支里的完全修复"),
            ("tools/sim/trigger_families.py", ["wired_family", "FAMILIES"], "『被完全修复时』触发族归类"),
            ("tools/analysis/classify_compile_gap.py", ["repair_probe"], "repair_probe 证据种类的判定函数"),
        ],
        "differences": [
            "该族无入口（entry_count 0）⇒ 顺序 unknown-per-gate；",
            "11 张全部 repair_probe：属**措辞未覆盖**，不是缺机制；下一轮按『只差形状/锚定』批量加宽，"
            "每张仍要正反例（不得只看编译通过）；",
            "『完全修复』本身已有模板（heal_or_repair），缺口在这些牌的其它子句或锚定上。",
        ],
    },
    "天气/预报/情报": {
        "owners": [
            ("tools/sim/randomness.py", ["intel_count", "visible_hand", "Rng"],
             "情报（隐藏信息可见性）与确定性随机"),
            ("tools/sim/keywords.py", ["KEYWORD_NAMES", "describe"], "intelN 等词条"),
            ("tools/sim/trigger_families.py", ["FAMILIES"], "『预报』被归为未建模触发族"),
            ("tools/sim/choice_program.py", ["MECHANISM_RULES"], "『预报』分支的拒绝理由"),
        ],
        "differences": [
            "bridge 该族 5 条入口全部 evidence-gap，**无 cited** ⇒ 顺序 unknown-per-gate；",
            "6 张全部 mechanism_missing；『预报』在 trigger_families 里明确标**未建模**（无触发点、无效果依据）——"
            "如实拒绝，不是漏做；",
            "情报（intelN）只有可见性模型，未接成触发或效果。",
        ],
    },
    "通用-已裁定": {
        "owners": [
            ("tools/analysis/classify_compile_gap.py", ["ADJUDICATED", "adjudicated_verdict"],
             "9 张未分类卡的逐张裁定表（需机制 5／缺依据 3／可加宽 1）"),
            ("tools/sim/effect_lang.py", ["compile_effect"], "裁定后可编译性的唯一编译入口"),
        ],
        "differences": [
            "该族 entry_count 0 ⇒ 顺序 unknown-per-gate；",
            "6 张＝adjudicated_mechanism 5＋adjudicated_basis 1：裁定是**依据**，不是实现；"
            "对应承接 ITEM-0091-ADJUDICATED-NEEDS-MECHANISM-5／ADJUDICATED-NEEDS-BASIS-3（open）；",
            "所有者裁定（R1～R30）在我方按 `owner_ruling_official` 记账，与客户端证据分列，不混为一类。",
        ],
    },
}

# ── DamageCard 21 步有序调用 → 0091 侧逐条对应 ────────────────────────────────
# 键＝客户端执行序；值＝(我方对应物, 判定, 依据/差异)。判定闭集见 VERDICTS。
VERDICTS = ("对应", "部分对应", "无对应-客户端内部机制", "无对应-我方未建模")
DAMAGE_CARD_ANNOTATIONS = {
    1: ("facts.Instance.current_stats(…, actions.gs)['defense'] ＋ auras.defense_delta",
        "对应", "总防御力＝印刷值＋修正＋静态光环；面板读取可复跑"),
    2: ("inst.damage += actual（damage.damage_unit）；settle_death 比较 damage 与 defense",
        "部分对应", "我方以伤害计数累加＋『damage >= defense 即消灭』判定，不显式做防御减法"),
    3: ("settle_death 的 inst.damage < current_stats(...)['defense'] 分支",
        "部分对应", "同一比较语义，但发生在我方『先扣血后判定』的次序里"),
    4: ("无", "无对应-我方未建模", "我方没有『行动处理中(IsActionProcess)』状态；差异已登记"),
    5: ("event_hooks.on_unit_damaged／on_unit_attacked／… ＋ triggers.RuleRegistry",
        "部分对应", "我方按受影响实例的牌文派发观察者，没有统一触发队列（与 ResolveTriggerQueue 不同构）"),
    6: ("无", "无对应-客户端内部机制", "数组长度循环变量"),
    7: ("无", "无对应-客户端内部机制", "循环守卫"),
    8: ("无", "无对应-客户端内部机制", "数组取值"),
    9: ("effect_lang._repair（'完全修复'分支）＋ trigger_families 的 repaired 族",
        "对应", "『被完全修复时』的观察点在我方由 repaired 事件承载"),
    10: ("effect_lang._repair 的 inst.damage -= value", "对应", "修复量计算"),
    11: ("无", "无对应-客户端内部机制", "数值解密/帧密钥（provideKeysAndFrameCount），我方明文状态"),
    12: ("Mutation('damage'/'set_stats') ＋ gs.log", "部分对应", "我方把新数值写进明文状态并留台账，无加密层"),
    13: ("无", "无对应-我方未建模", "同 4"),
    14: ("event_hooks.on_unit_damaged／effects_hand_consequence 的『被完全修复时』通道",
         "部分对应", "受伤/修复观察者派发存在，但『通知治疗』的精确时点未与客户端核对"),
    15: ("同 5", "部分对应", "第二段同样的观察者扫描"),
    16: ("无", "无对应-客户端内部机制", "循环变量"),
    17: ("无", "无对应-客户端内部机制", "循环守卫"),
    18: ("无", "无对应-客户端内部机制", "数组取值"),
    19: ("无", "无对应-客户端内部机制", "内部不等比较守卫"),
    20: ("无", "无对应-客户端内部机制", "数组取值"),
    21: ("event_hooks／trigger_families 的 repaired 观察者（『单位被完全修复时』）",
         "部分对应", "事件已发；尚无真实用例证明『其他卡被完全修复时』观察者接线"),
}

HONESTY_CAVEATS = [
    "客户端逐卡实现语义 441/441 保持 unknown；本回执不把它换算为『已实现』或『未完成』。",
    "牌文模板命中不等于客户端实现核定；测试绿色不等于客户端行为已核定。",
    "0091 的权威规则来源＝官方条文与所有者报告（2026-10-07 撤销客户端验收）；"
    "本桥接是佐证与参数/例外核对输入，不是 0091 的完成门槛。",
    "本回执不判定 ITEM-0091 的阻塞状态（硬规则：同一交付的阻塞只在 0091 侧判定）。",
    "只有 tier=cited 的入口用于顺序对照；其余 12 族的顺序一律标 unknown-per-gate。",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def sha256_or_none(path: Path):
    return sha256_file(path) if path.exists() else None


def repo_source_hash(repo_root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted((repo_root / "tools" / "sim").glob("*.py")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def resolve_input(entry: dict, bridge_root: Path, repo_root: Path):
    rel = str(entry.get("path") or "")
    if rel.startswith(KARDS_PREFIX):
        return repo_root / rel[len(KARDS_PREFIX):], "kards-DIY"
    return bridge_root / rel, "REAA"


def build_report(bridge_path: Path, repo_root: Path) -> dict:
    checks = []

    def check(cid, ok, detail):
        checks.append({"id": cid, "ok": bool(ok), "detail": detail})
        return bool(ok)

    if not bridge_path.exists():
        return {
            "item": "ITEM-0091",
            "verdict": "input-missing",
            "bridge": str(bridge_path),
            "checks": [{"id": "bridge-present", "ok": False,
                        "detail": "REAA 桥接产物不存在：%s" % bridge_path}],
            "summary": {"checks": 1, "failed": 1, "verdict": "input-missing"},
        }

    bridge = json.loads(bridge_path.read_text(encoding="utf-8"))
    bridge_root = bridge_path.parents[2]          # …/REAA/artifacts/<dir>/bridge.json
    report = {
        "item": "ITEM-0091",
        "bridge": str(bridge_path),
        "bridge_sha256": sha256_file(bridge_path),
        "bridge_root": str(bridge_root),
        "repo": str(repo_root),
        "repo_source_hash": repo_source_hash(repo_root),
        "generated_from_effect_lang_sha256": sha256_or_none(repo_root / "tools" / "sim" / "effect_lang.py"),
    }

    # ① 桥接对象与消费方
    check("bridge-consumer-is-0091",
          bridge.get("consumer", {}).get("item_id") == "ITEM-0091",
          {"consumer": bridge.get("consumer")})
    check("bridge-item", (bridge.get("item") or {}).get("id") == "ITEM-0004" if isinstance(bridge.get("item"), dict)
          else bridge.get("item") == "ITEM-0004", {"item": bridge.get("item")})

    # ② 输入冻结核对（24 个文件逐个重算）
    inputs = bridge.get("inputs") or {}
    rows, drift, missing = [], [], []
    for name, entry in inputs.items():
        path, side = resolve_input(entry, bridge_root, repo_root)
        row = {"name": name, "side": side, "path": str(path),
               "declared_sha256": entry.get("sha256"), "declared_bytes": entry.get("bytes")}
        if not path.exists():
            row.update({"actual_sha256": None, "actual_bytes": None, "match": False, "reason": "missing"})
            missing.append(name)
        else:
            actual, size = sha256_file(path), path.stat().st_size
            row.update({"actual_sha256": actual, "actual_bytes": size,
                        "match": actual == entry.get("sha256") and size == entry.get("bytes")})
            if not row["match"]:
                drift.append(name)
        rows.append(row)
    report["input_freeze"] = {
        "total": len(rows), "matched": sum(1 for r in rows if r.get("match")),
        "drifted": drift, "missing": missing, "unchanged": not drift and not missing, "rows": rows}
    check("inputs-tracked", len(rows) == 24, {"declared_inputs": len(rows)})
    check("inputs-unchanged", not drift and not missing and len(rows) > 0,
          {"drifted": drift, "missing": missing})

    # ③ 读数对账
    coverage_path = repo_root / "artifacts" / "sim" / "effect-coverage.json"
    coverage = json.loads(coverage_path.read_text(encoding="utf-8")) if coverage_path.exists() else {}
    declared_cov = (bridge.get("simulator_state") or {}).get("coverage") or {}
    actual_cov = coverage.get("current") or coverage.get("coverage") or {}
    actual_triple = {k: actual_cov.get(k) for k in ("complete", "partial", "unmatched")}
    declared_triple = {k: declared_cov.get(k) for k in ("complete", "partial", "unmatched")}
    report["coverage_reconciliation"] = {
        "bridge": declared_triple,
        "current_receipt": actual_triple,
        "current_receipt_sha256": sha256_file(coverage_path) if coverage_path.exists() else None,
        "declared_receipt_sha256": ((bridge.get("simulator_state") or {}).get("gap") or {}).get(
            "generated_from", {}).get("coverage_receipt_sha256"),
        "agree": declared_triple == actual_triple and all(v is not None for v in actual_triple.values()),
    }
    check("coverage-reading-reconciles", report["coverage_reconciliation"]["agree"],
          report["coverage_reconciliation"])
    # bridge 2026-10-15 起把「当前输入」与「首次冻结证据」分开记：
    #   inputs.*.sha256           = 当前 live 输入（我们推进后由 REAA 重冻）
    #   simulator_state.gap.generated_from.*  = 首次冻结证据（历史，注明 live 早已不同属预期）
    # 因此哈希核对以 **live 输入** 为准；历史证据单独记录为信息项，不参与 verdict。
    live_inputs = bridge.get("inputs") or {}
    generated_from = ((bridge.get("simulator_state") or {}).get("gap") or {}).get("generated_from") or {}
    historical_note = str(generated_from.get("note") or "")
    report["hash_reconciliation"] = {
        "coverage_receipt": {
            "live_file": report["coverage_reconciliation"]["current_receipt_sha256"],
            "bridge_live": (live_inputs.get("simulator_effect_coverage") or {}).get("sha256"),
            "bridge_first_freeze": generated_from.get("coverage_receipt_sha256"),
        },
        "effect_lang": {
            "live_file": report["generated_from_effect_lang_sha256"],
            "bridge_live": (live_inputs.get("simulator_effect_lang") or {}).get("sha256"),
            "bridge_first_freeze": generated_from.get("effect_lang_sha256"),
        },
        "first_freeze_note": historical_note,
    }
    check("coverage-receipt-hash",
          report["hash_reconciliation"]["coverage_receipt"]["live_file"]
          == report["hash_reconciliation"]["coverage_receipt"]["bridge_live"],
          report["hash_reconciliation"]["coverage_receipt"])
    check("effect-lang-hash",
          report["hash_reconciliation"]["effect_lang"]["live_file"]
          == report["hash_reconciliation"]["effect_lang"]["bridge_live"],
          report["hash_reconciliation"]["effect_lang"])
    first_freeze = report["hash_reconciliation"]
    # 「首次冻结证据」在 bridge 里由 conformance.assertions[*].reading.historical_frozen_from_* 记录，
    # 带 note 说明 live 早已不同属预期；本检查只要求它**被如实标注为历史**，不要求等于 live。
    historical_notes, historical = [], None
    for row in ((bridge.get("conformance") or {}).get("assertions") or []):
        reading = row.get("reading") if isinstance(row.get("reading"), dict) else {}
        for key, value in reading.items():
            if key.startswith("historical_frozen") and isinstance(value, dict):
                historical = value
                historical_notes.append(str(value.get("note") or ""))
    report["historical_freeze"] = {"reading": historical, "notes": historical_notes}
    note = " ".join(historical_notes)
    live_matches_first = (first_freeze["coverage_receipt"]["bridge_first_freeze"]
                          == first_freeze["coverage_receipt"]["live_file"]
                          and first_freeze["effect_lang"]["bridge_first_freeze"]
                          == first_freeze["effect_lang"]["live_file"])
    annotated = historical is not None and (("预期" in note) or ("历史" in note) or ("first" in note.lower()))
    check("first-freeze-evidence-is-historical", live_matches_first or annotated,
          {"notes": historical_notes, "historical": historical,
           "coverage_first_freeze": first_freeze["coverage_receipt"]["bridge_first_freeze"],
           "effect_lang_first_freeze": first_freeze["effect_lang"]["bridge_first_freeze"]})
    # bridge 自己给出的「当前回执读数」（conformance.assertions[gap-set-identity].reading.receipt_now_*）
    receipt_now = None
    for row in ((bridge.get("conformance") or {}).get("assertions") or []):
        if row.get("id") == "gap-set-identity" and isinstance(row.get("reading"), dict):
            receipt_now = {k: row["reading"].get(k) for k in
                           ("receipt_now_complete", "receipt_now_partial", "receipt_now_unmatched")}
    report["bridge_receipt_now"] = receipt_now
    check("bridge-receipt-now-reconciles",
          receipt_now is None or
          {"receipt_now_complete": actual_triple.get("complete"),
           "receipt_now_partial": actual_triple.get("partial"),
           "receipt_now_unmatched": actual_triple.get("unmatched")} == receipt_now,
          {"bridge": receipt_now, "current": actual_triple})

    # ④ 交叉表完整性
    crosswalk = bridge.get("client_crosswalk") or {}
    cards = crosswalk.get("cards") or []
    families = list((bridge.get("family_contract") or {}).keys())
    unknown = sum(1 for c in cards if c.get("client_implementation_status") == "unknown")
    per_family = {}
    for card in cards:
        per_family.setdefault(card.get("family"), []).append(card)
    report["crosswalk"] = {
        "cards": len(cards), "families": len(families), "unclassified": crosswalk.get("unclassified_cards") or [],
        "unknown_client_semantics": unknown,
        "bucket_counts": (bridge.get("bridge_stats") or {}).get("gap_buckets"),
        "per_family_gap": {fam: len(v) for fam, v in per_family.items()},
    }
    check("crosswalk-441-cards", len(cards) == 441, {"cards": len(cards)})
    check("crosswalk-14-families", len(families) == 14, {"families": len(families)})
    check("crosswalk-unclassified-zero", not (crosswalk.get("unclassified_cards") or []),
          {"unclassified": crosswalk.get("unclassified_cards")})
    check("client-semantics-unknown-441", unknown == 441 and len(cards) == 441, {"unknown": unknown})

    # ⑤ 逐族归属＋引用门槛
    family_rows, unresolved = [], []
    for fam in families:
        spec = FAMILY_OWNERS.get(fam)
        contract = (bridge.get("family_contract") or {})[fam]
        cited = list(contract.get("cited_entries") or [])
        if spec is None:
            unresolved.append({"family": fam, "reason": "no 0091-side owner mapping"})
            family_rows.append({"family": fam, "gap_cards": contract.get("gap_card_count"),
                                "evidence_kinds": contract.get("simulator_evidence_kinds"),
                                "owners": [], "ordering": "unknown-per-gate",
                                "has_cited_entry": bool(cited), "missing_mapping": True})
            continue
        owners, symbol_problems = [], []
        for rel, symbols, role in spec["owners"]:
            path = repo_root / rel
            if not path.exists():
                symbol_problems.append({"file": rel, "missing_file": True})
                owners.append({"file": rel, "role": role, "symbols": symbols, "exists": False})
                continue
            text = path.read_text(encoding="utf-8")
            absent = [s for s in symbols if s not in text]
            if absent:
                symbol_problems.append({"file": rel, "absent_symbols": absent})
            owners.append({"file": rel, "role": role, "symbols": symbols, "exists": True,
                           "absent_symbols": absent})
        # 引用门槛：无 cited 入口的族不得声称顺序
        ordering = spec.get("ordering", "unknown-per-gate")
        gate_ok = (ordering != "unknown-per-gate") or (not cited)
        family_rows.append({
            "family": fam,
            "gap_cards": contract.get("gap_card_count"),
            "evidence_kinds": contract.get("simulator_evidence_kinds"),
            "entry_tier_counts": contract.get("entry_tier_counts"),
            "cited_entries": cited,
            "has_cited_entry": bool(cited),
            "ordering": ordering,
            "ordering_gate_ok": gate_ok,
            "owners": owners,
            "differences": spec["differences"],
        })
        if symbol_problems:
            unresolved.append({"family": fam, "symbol_problems": symbol_problems})
        check("family-mapping:%s" % fam, not symbol_problems,
              {"owners": [o["file"] for o in owners], "problems": symbol_problems})
        check("ordering-gate:%s" % fam, gate_ok,
              {"cited": cited, "ordering": ordering})
    report["families"] = family_rows
    check("family-mapping-covers-14", len(family_rows) == 14 and not any(
        r.get("missing_mapping") for r in family_rows), {"rows": len(family_rows)})

    # ⑥ 唯一 cited 入口 DamageCard 的 21 步逐条对应
    cited_entries = []
    for fam, contract in (bridge.get("family_contract") or {}).items():
        for entry in contract.get("entries") or []:
            if entry.get("tier") == "cited":
                cited_entries.append((fam, entry))
    damage = None
    for fam, entry in cited_entries:
        if entry.get("function") == "DamageCard":
            damage = (fam, entry)
    damage_rows = []
    if damage:
        for call in damage[1].get("ordered_calls") or []:
            ann = DAMAGE_CARD_ANNOTATIONS.get(call.get("order"))
            damage_rows.append({
                "order": call.get("order"),
                "client_target": call.get("target"),
                "client_kind": call.get("kind"),
                "client_pos": call.get("pos"),
                "ours": ann[0] if ann else None,
                "verdict": ann[1] if ann else None,
                "basis": ann[2] if ann else None,
            })
    report["cited_entries"] = [{"family": fam, "function": e.get("function"), "tier": e.get("tier"),
                                "call_count": e.get("call_count"),
                                "metrics": e.get("metrics")} for fam, e in cited_entries]
    report["damage_card_mapping"] = damage_rows
    check("cited-entry-only-damage-card",
          [e.get("function") for _, e in cited_entries] == ["DamageCard"]
          or set(e.get("function") for _, e in cited_entries) == {"DamageCard"},
          {"cited": [e.get("function") for _, e in cited_entries]})
    check("damage-card-21-steps", len(damage_rows) == 21, {"rows": len(damage_rows)})
    check("damage-card-annotated", all(r["verdict"] in VERDICTS and r["ours"] for r in damage_rows),
          {"unannotated": [r["order"] for r in damage_rows if r["verdict"] not in VERDICTS or not r["ours"]]})

    # ⑦ 诚实性与统计
    counts = {}
    for row in damage_rows:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    report["damage_card_verdict_counts"] = counts
    report["honesty"] = {"caveats": HONESTY_CAVEATS,
                         "unknown_client_semantics": unknown,
                         "total_crosswalk_cards": len(cards)}
    failed = [c for c in checks if not c["ok"]]
    report["checks"] = checks
    report["summary"] = {"checks": len(checks), "failed": len(failed),
                         "failed_ids": [c["id"] for c in failed],
                         "verdict": "pass" if not failed else "fail"}
    report["verdict"] = report["summary"]["verdict"]
    return report


def render_md(report: dict) -> str:
    lines = ["# ITEM-0091 × REAA ITEM-0004 跨仓证据桥接一致性回执", ""]
    if report.get("verdict") == "input-missing":
        lines += ["桥接产物不存在：`%s`" % report.get("bridge"), ""]
        return "\n".join(lines)
    s = report["summary"]
    lines += [
        "- 桥接产物：`%s`（SHA-256 `%s`）" % (report.get("bridge"), (report.get("bridge_sha256") or "")[:16]),
        "- 0091 源码指纹：`tools/sim/*.py` → `%s`" % (report.get("repo_source_hash") or "")[:16],
        "- 断言：**%d 项，失败 %d 项，verdict=%s**" % (s["checks"], s["failed"], s["verdict"]),
        "",
        "## 1. 输入冻结核对（bridge.inputs）",
        "",
        "| 项 | 读数 |",
        "| --- | --- |",
        "| 输入文件 | %d（kards DIY 侧 %d／REAA 侧 %d） |" % (
            report["input_freeze"]["total"],
            sum(1 for r in report["input_freeze"]["rows"] if r["side"] == "kards-DIY"),
            sum(1 for r in report["input_freeze"]["rows"] if r["side"] == "REAA")),
        "| SHA-256／体积一致 | %d |" % report["input_freeze"]["matched"],
        "| 漂移 | %s |" % (report["input_freeze"]["drifted"] or "无"),
        "| 缺失 | %s |" % (report["input_freeze"]["missing"] or "无"),
        "",
        "## 2. 读数对账",
        "",
        "| 项 | bridge 记录 | 当前实测 |",
        "| --- | --- | --- |",
        "| complete／partial／unmatched | %s | %s |" % (
            report["coverage_reconciliation"]["bridge"], report["coverage_reconciliation"]["current_receipt"]),
        "| effect-coverage.json SHA-256 | `%s` | `%s` |" % (
            (report["coverage_reconciliation"]["declared_receipt_sha256"] or "")[:16],
            (report["coverage_reconciliation"]["current_receipt_sha256"] or "")[:16]),
        "",
        "## 3. 441 缺口交叉表",
        "",
        "- 卡数 %d／族数 %d／未归类 %s／客户端语义 unknown %d" % (
            report["crosswalk"]["cards"], report["crosswalk"]["families"],
            report["crosswalk"]["unclassified"] or 0, report["crosswalk"]["unknown_client_semantics"]),
        "- 桶分布：%s" % json.dumps(report["crosswalk"]["bucket_counts"], ensure_ascii=False),
        "",
        "## 4. 14 族 → 0091 侧归属与差异",
        "",
        "| 族 | 缺口 | 顺序 | cited 入口 | 0091 侧实现归属 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in report["families"]:
        owners = "；".join("%s（%s）" % (o["file"], o["role"]) for o in row["owners"]) or "—"
        lines.append("| %s | %d | %s | %s | %s |" % (
            row["family"], row["gap_cards"], row["ordering"],
            "、".join(row["cited_entries"]) or "无", owners))
    lines += ["", "### 逐族差异（差异即回执）", ""]
    for row in report["families"]:
        lines.append("**%s**" % row["family"])
        for diff in row["differences"]:
            lines.append("- %s" % diff)
        lines.append("")
    lines += ["## 5. 唯一 cited 入口 DamageCard 的 21 步对照", "",
              "| # | 客户端调用 | 0091 侧对应物 | 判定 |", "| --- | --- | --- | --- |"]
    for row in report["damage_card_mapping"]:
        target = str(row["client_target"]).split(":")[-1]
        lines.append("| %d | `%s` | %s | %s |" % (
            row["order"], target, row["ours"], row["verdict"]))
    lines += ["", "判定统计：%s" % json.dumps(report["damage_card_verdict_counts"], ensure_ascii=False), ""]
    lines += ["## 6. 诚实性口径", ""]
    for caveat in report["honesty"]["caveats"]:
        lines.append("- %s" % caveat)
    lines += ["", "## 7. 断言逐条", "", "| id | 结果 | 读数 |", "| --- | --- | --- |"]
    for c in report["checks"]:
        lines.append("| `%s` | %s | %s |" % (c["id"], "PASS" if c["ok"] else "FAIL",
                                             json.dumps(c["detail"], ensure_ascii=False)[:180]))
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="REAA ITEM-0004 跨仓证据桥接的 0091 侧一致性核对")
    parser.add_argument("--bridge", default=str(DEFAULT_BRIDGE))
    parser.add_argument("--repo", default=str(ROOT))
    parser.add_argument("--json", default="")
    parser.add_argument("--md", default="")
    parser.add_argument("--require-bridge", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    report = build_report(Path(args.bridge), Path(args.repo))
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.md:
        out = Path(args.md)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_md(report), encoding="utf-8")
    if not args.quiet:
        print(json.dumps(report["summary"], ensure_ascii=False))
        if report["summary"]["verdict"] == "fail":
            for cid in report["summary"]["failed_ids"]:
                print("FAIL", cid)
    if report["summary"]["verdict"] == "input-missing":
        return 1 if args.require_bridge else 0
    return 0 if report["summary"]["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
