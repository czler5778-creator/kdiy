# ITEM-0091 轮 125（W-05 观察者族第二批：「移至前线时」从句通道 2 张）

日期：2026-10-17
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-05**（观察者族按触发事件分组）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 选型：第 2 组「移至前线时」（2 张）

两张卡的**整卡 `compile_effect` 都是 None**（触发头「移至前线时，」被 `mask_trigger_clauses` 掩成 〇，
整句模板匹配不到），但**从句**本身可执行：

| 卡 | 牌文 | 从句可执行通道 |
|---|---|---|
| `m3_lee` | 移至前线时，使卡组中的所有单位获得 +1 攻击力。 | 从句模板 `zone_modifier_batch`（手牌/卡组区修正） |
| `panther_a` | 移至前线时，下个敌方回合开始时，敌方无法抽牌。 | `timed_restriction`（no_draw，时限限制账本） |

**共同阻塞点**：生产入口 `event_hooks.on_unit_moved` 只认「整卡编译成功」的卡；`move_observer._self_trigger`
本来就有从句执行路径，但**普通移动**（`Movement.move` → `event_hooks.on_unit_moved`）从不经过它
⇒ 两张卡运行时零效果（`panther_a` 的 `timed_restriction` 登记也从未发生）。

## 2. 交付

### 2.1 `event_hooks.on_unit_moved` 从句 fallback（1 处，Lead 改共享热文件）
整卡编译不出时，转交 `move_observer._self_trigger`（时限限制层优先、否则从句单独编译）；已有整卡模板的
移动触发卡**继续走原路径**（不会重复派发），fallback 记录 `handler='move_observer'` 到
`gs.move_clause_triggers`。

### 2.2 `turn_flow.begin` 补「无法抽牌」执行侧缺口（1 处）
`timed_restriction` 的 docstring 承诺执行侧由 draw／grant_cp_slot 消费，但**回合开始的常规抽牌**此前漏检
⇒ `panther_a` 的登记"看起来生效"却不挡抽。本轮在 ④ 段抽牌前判 `active(gs, side, 'no_draw')`，命中则跳过
抽牌并记 `timed_restriction_blocked_draw`（窗口口径不变：登记回合之后的那一个目标方回合）。

### 2.3 通道认账（编译尺/执行尺同一派生源）
- `card_rule_channels.recognized` 追加 `move_observer` 通道：整卡编译不出但
  `pure_move_trigger` ＋ 从句（`timed_restriction.plan` 或 `compile_effect(clause)`）可执行 ⇒ 认账；
- `receipt_execution_coverage` 在「编译不出」分支识别该通道 ⇒ `移至前线已接线`（与授予通道同一处理）。

### 2.4 回归 `tools/sim/test_sim_move_trigger_fallback.py`（9 项零跳过）
通道认账（两卡 move_observer／编译尺 `channel_matched` 含 move_observer=2／执行尺状态）；运行时走真实入口
`Movement.move`：`m3_lee` 卡组两张单位永久 +1 攻击且只派发一次（handler=move_observer/body_template）；
`panther_a` 登记 no_draw、下个敌方回合开始抽牌被阻、目标方回合结束到期清除；已有整卡模板的
`342_fsiliers` 不被 fallback 重复派发；普通单位移动无记录；两次同构一致。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1316 | **1318** | +2（通道认账，模板集合不变） |
| 编译 partial | 24 | 24 | 不变 |
| 编译 unmatched | 213 | **211** | −2 |
| 编译 by-channel | grant 9 | grant 9 ＋ **move_observer 2** | +2 |
| 执行 纳入 | 1342 | **1344** | +2 |
| 执行 移至前线已接线 | 14 | **16** | +2 |
| 执行 打出即结算／部署／未接线 | 372／217／410 | 不变 | 本轮不碰 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile 三档、complete_cards | 1316/24/213、1342 → 1318/24/211、1344 | 两卡通道接线 |
| `caliber_a` ROWS | 1342 → 1344 | 同上 |
| `final_claims`/`wording` turn_manifest 与派生 | 535、+117 → 537、+119 | 两张进入引擎支持清单 |
| move 系列（final_claims/machine_move） | 357/178 → 359/178 | 两张均可移动（W-12 工具固定点一轮收敛） |
| `wording` compile_gap 与派生 | 237/−235 → 235/−237 | 缺口＝211+24 |
| `effect_level_diagnostic` 首句无落点 | 21 → 23 | 两张由"首句无落点"变从句落点（+2） |
| `deploy_action_adversarial` supported/unsupported/own_blocked | 535/475/424 → 537/473/422 | 一次读数实测（473−422=51=反制牌守恒） |
| `effect-lang-baseline.json` | 重写 | 通道变化，`--compare` 口径对账一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **251**／用例 **3,171**／零跳过／`passed=true`（轮 124 为 250／3,162）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `51f7f0743df65fde8e2b14f70a053159f3a8e0e085303bc68e89c67345e0e243`）
- 门禁 **8/8 PASS**、回执 exit=0（纳入 1344／移至前线 16）
- 全量**首跑 PASS**
- 轮钟：`round 125`（见 `round_clock.py report`）

## 6. 如实记录

- `panther_a` 的「无法抽牌」在**回合开始常规抽牌**上此前**没有消费者**（只挡模板抽牌）——本轮不是"接线"，
  而是**补执行侧缺口**；若不补，通道认账就是空头（与轮 121 `island_hopping` 同类教训）。
- `m3_lee` 从句由 `zone_modifier_batch` 执行，作用于**己方牌库实例**；其"卡组中所有单位"的筛选口径沿用该模板
  既有 assumption（不新造筛选）。
- W-05 剩余组（按事件）：本单位攻击时 3／敌方单位攻击时 3／友方单位部署时 2／敌方单位部署时 2／
  敌方回合结束时 2／友方总部受伤时 2／其它小簇。责任方＝本项开发，证据目标＝每组同本批口径。

## 7. 下一步

W-05 下一组「本单位攻击时」3 张（`3_7_inch_mountain_howitzer`／`katyusha`／`panther_d`，消费者
`event_hooks.on_unit_attacked` 已存在）；W-04 待所有者裁定。
