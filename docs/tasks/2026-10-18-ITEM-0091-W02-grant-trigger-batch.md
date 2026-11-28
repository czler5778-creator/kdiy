# ITEM-0091 轮 134（W-02 余量第一批：触发型授予 2 张接通）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-02**（授予通道余量）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 选型：第 1 批「触发型授予」（2 张）

| 卡 | 牌文 | 内层触发 |
|---|---|---|
| `defeat_in_detail` | 使所有友方单位获得：“本单位对敌方总部造成伤害时，获得 +1+1。” | HQ 伤害事件 |
| `seek_and_destroy` | 使所有友方单位获得：“本单位攻击敌方总部后，抽 1 张牌。” | 攻击后（打总部） |

**阻塞点**：`plan_grant` 对触发型内层**如实拒绝**（W-02 核对时"消费者入口未打通"）；即使强行挂进
`granted_ability_text`，`event_hooks` 的两个消费者也只读**印刷/拼接文本**，授予片段永远轮不到。

## 2. 交付

### 2.1 消费者逐片化（`event_hooks`，2 处）
- `_dispatch_hq_damage_clause`：候选文本＝印刷文本 ＋ **每条授予片段**（逐片尝试），并编译**命中的那条**
  （原先 `_compiled` 取"首个可编译"，有印刷牌文的单位会派发到印刷模板——本轮一并修正）；
- `on_unit_attacked`（攻击后）：同样按"印刷（钳击门控）＋ 授予片段（不参与钳击门控）"逐片匹配，
  编译命中文本后派发。

### 2.2 授予计划（`grant_ability`）
新增 `TRIGGER_GRANT_CONSUMERS` 白名单：只接**消费者已逐片化**的两种触发头
（`本单位攻击敌方总部后`／`本单位对敌方总部造成伤害时`）；其余触发头（回合开始/结束、开发事件等）
继续**如实拒绝**（不做死挂载）。计划形状：`kind='unit_ability', shape='trigger', trigger_head, template, consumers`。

### 2.3 消费者审计（`grant_consumer_audit`）
新增两条 AST 契约：`unit_ability_hq_damage`（`_dispatch_hq_damage_clause` 读 `granted_ability_text`）、
`unit_ability_attack_after`（`on_unit_attacked` 读 `granted_ability_text`）；`check_plan` 对
`shape='trigger'` **两条都必须存在**——防止"写进去了但永不派发"的空头。

### 2.4 回归 `tools/sim/test_sim_grant_trigger_batch.py`（9 项零跳过）
计划受理（2 张）／其余 8 张继续拒绝；两条消费者契约 ok；两尺状态与编译通道（grant 9→11）；
运行时：`defeat_in_detail` 打总部后单位 5/5→6/6、`seek_and_destroy` 打总部后手牌 +1、
**打单位不触发**（限定打总部）；未接的 `frontal_defense` 拒绝且不扣费。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1339 | **1341** | +2（grant 通道 9→11） |
| 编译 partial／unmatched | 24／190 | 24／**188** | −2 |
| 执行 行数 | 1365 | **1367** | +2 |
| 执行 卡片规则已接线（授予） | 9 | **11** | +2（与运行时核实一致） |
| 执行 打出即结算／部署 | 370／217 | 不变 | 本轮不碰 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile 三档与 complete_cards | 1339/24/190、1365 → 1341/24/188、1367 | 两卡授予通道认账 |
| `caliber_a` ROWS | 1365 → 1367 | 同上 |
| `wording` compile_gap 与派生 | 由工具同步 | 缺口＝188+24 |
| `effect_level_diagnostic` 首句无落点 | 38 → 39 | 一张由"首句无落点"变授予通道落点 |
| `test_sim_grant_channel_19` WIRED/UNWIRED | 9/10 → **11/8** | 两张运行时核实接通 |
| `test_sim_granted_unit_ability` 触发型拒绝断言 | 全拒 → **只拒未逐片化的触发头** | 消费者已逐片化的两张解禁 |
| `test_sim_grant_consumer_audit` 授予数 | 9 → **11** | 两条 AST 契约新增后与运行时一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **260**／用例 **3,249**／零跳过／`passed=true`（轮 133 为 259／3,240）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `5410487598b94cd17b4fdce11f11608da0bed733be7dc1b1d8ff2d559b9672dc`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1367／打出即结算 370／未接线 395／授予 11）
- 全量墙钟 **245.0s**（常规区间），**首跑即绿**
- 轮钟：`round 134`（见 `round_clock.py report`）

## 6. 如实记录

- 本轮是"**消费者先逐片化、再放行授予**"的顺序：先让 `event_hooks` 的两个入口能按授予片段派发，再加计划白名单，
  最后用 9 项运行时用例证明"触发真的发生"；未逐片化的触发头继续拒绝（8 张仍在 W-02 未接线清单）。
- `_compiled` 的"首个可编译"在逐片场景会派发到印刷模板——本轮在 `_dispatch_hq_damage_clause` 与
  `on_unit_attacked` 改为**编译命中的那条文本**，并有用例覆盖（有印刷牌文的单位也正确）。
- 剩余 W-02 未接线 8 张：`contest_doctrine`／`feigned_retreat`（HQ 部署触发消费者）、`yank`（开发事件）、
  `front_formation`（HQ 回合开始+延迟消灭）、`frontal_defense`（回合结束群体伤害，需 turn_flow 逐片化）、
  `stealth_mission`（回合开始+移除+指挥点，需 turn_flow 逐片化）、`support_column`（相邻光环）、
  `island_hopping`（随机友方增益执行器）。

## 7. 下一步

W-02 第二批：`frontal_defense`／`stealth_mission` 需要 `turn_flow` 回合开始/结束执行器也**逐片化**
（与 event_hooks 同形，1 处循环改造）；HQ 能力类 3 张需要新消费者（部署/开发事件读 `hq_abilities`）；
`support_column` 需要被授予近邻光环；`island_hopping` 需要随机友方增益执行器。
W-05 收尾（"对战词条"集合登记、`ki61ii_tony`）；W-04 待所有者裁定。
