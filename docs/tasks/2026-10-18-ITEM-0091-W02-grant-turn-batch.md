# ITEM-0091 轮 135（W-02 余量第二批：回合时序授予 2 张接通）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-02**（授予通道余量）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 选型：第 2 批「回合时序授予」（2 张）

| 卡 | 授予内层 | 触发面 |
|---|---|---|
| `frontal_defense` | 友方回合结束时，对所有单位造成 1 点伤害。 | `TurnFlow.end`（**本轮新增 ④-b 段**：授予片段逐片派发） |
| `stealth_mission` | 友方回合开始时，移除本单位，获得 6 个指挥点并抽 3 张牌。 | `TurnFlow.begin` ⑤ 段（既有逐片）＋**本层整句模板** |

**阻塞点**：① `plan_grant` 对这两个触发头如实拒绝；② `TurnFlow.end` 只读**印刷文本**，授予片段永不触发；
③ `stealth_mission` 的内层单独编译只会命中 `grant_cp` ⇒ **静默丢失**"移除本单位／抽 3 张"。

## 2. 交付

### 2.1 `turn_flow`（3 处）
- 新增 `_re_end_head`；`end` 新增 **④-b 段**：逐单位、逐授予片段匹配 `（友方|敌方）回合结束时，`，
  按片段自身触发侧判定后编译**片段**并执行（`self_instance`/`target_required` 传实例）；
- `begin` ⑤ 段的 `self_ref` 正则增加 `移除本单位`——让授予来的「移除本单位…」拿到本单位实例。

### 2.2 新层 `tools/sim/effects_turn_grant_abilities.py`
`turn_start_remove_self_gain_cp_draw` 整句模板（掩码形态**〇 恰好 7 个**——句首「友方回合开始时，」被掩成等长 〇，
不认掩码形态会被文档模板 `grant_cp` 抢走并半执行）：移除本单位（离场到 `removed` 区，非消灭）、+6 指挥点、
抽 3 张（走既有 `deck.draw`）。

### 2.3 授予计划与审计
- `TRIGGER_GRANT_CONSUMERS` 增加 `友方回合开始时`／`友方回合结束时`（消费者写明 begin ⑤／end ④-b）；
- `grant_consumer_audit`：新增 `unit_ability_turn_start`／`unit_ability_turn_end` 两条 AST 契约；
  `check_plan` 改为按**触发头**逐条要求对应契约（`TRIGGER_HEAD_REQUIREMENTS`），防止"只做一半"。

### 2.4 回归 `tools/sim/test_sim_grant_turn_batch.py`（8 项零跳过）
计划受理（2 张）＋其余 6 张拒绝；按触发头的 AST 消费者契约；两尺状态与通道 11→13；
运行时：`frontal_defense` 回合结束双方单位各受 1 点（`aoe_damage_all` 授予行 `granted=True`）；
`stealth_mission` 回合开始单位离场到 `removed`、指挥点＝槽位+6、手牌 +4（正常抽 1 ＋ 授予抽 3）、
日志含 `turn_start_gain_cp_draw`；未逐片化的 `support_column` 拒绝且不扣费。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1341 | **1343** | +2（grant 通道 13） |
| 编译 partial／unmatched | 24／188 | 24／**186** | −2 |
| 执行 行数 | 1367 | **1369** | +2 |
| 执行 卡片规则已接线（授予） | 11 | **13** | +2（与运行时核实一致） |
| 执行 打出即结算／部署 | 370／217 | 不变 | 本轮不碰 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile 三档与 complete_cards | 1341/24/188、1367 → 1343/24/186、1369 | 两卡授予通道认账 |
| `caliber_a` ROWS | 1367 → 1369 | 同上 |
| `wording` compile_gap 与派生 | 由工具同步 | 缺口＝186+24 |
| `test_sim_grant_channel_19` WIRED/UNWIRED | 11/8 → **13/6** | 两张运行时核实接通 |
| `test_sim_granted_unit_ability` 触发型断言 | 再解禁两张（回合开始/结束） | 消费者已逐片化 |
| `test_sim_grant_consumer_audit` 授予数 | 11 → **13** | 两条新 AST 契约（按触发头） |
| `test_sim_grant_trigger_batch` 的 REFUSED／通道数 | 去 frontal_defense/stealth_mission；11→13 | 同上（轮 134 文件随口径更新） |
| `effect-lang-baseline.json` | 重写 | 新增模板，`--compare` 一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **261**／用例 **3,257**／零跳过／`passed=true`（轮 134 为 260／3,249）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `0c7feaed80a2dd6bbaff32c04cb6d1c1f6bcacc363c0bc04724404297dd27547`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1369／打出即结算 370／未接线 395／授予 13）
- 全量墙钟 **256.0s**（常规区间），**首跑即绿**
- 轮钟：`round 135`（见 `round_clock.py report`）

## 6. 如实记录

- `stealth_mission` 的"移除本单位"口径：离场到 `removed` 区（不是消灭、不进弃牌堆），+6 指挥点不设上限，
  抽 3 张走既有 `deck.draw`（含疲劳/手牌上限）——均写进模板 assumption。
- 掩码坑再次出现：整句模板必须同时接受「友方回合开始时」与 **〇×7** 掩码形态，否则会被 `grant_cp` 半执行
  （本轮实测先得到 `grant_cp` 行、`zone` 仍是 frontline，修正后才有 `turn_start_remove_self_gain_cp_draw`）。
- 剩余 W-02 未接线 6 张：`support_column`（被授予近邻光环）、`contest_doctrine`／`feigned_retreat`
  （HQ 部署触发消费者）、`yank`（开发事件消费者）、`front_formation`（HQ 回合开始＋延迟消灭）、
  `island_hopping`（随机友方增益执行器）。

## 7. 下一步

W-02 第三批：HQ 能力类 3 张（部署事件/开发事件读 `hq_abilities` 的新消费者）；`support_column` 近邻光环；
`island_hopping` 随机增益执行器。W-05 收尾（"对战词条"集合登记、`ki61ii_tony`）；W-04 待所有者裁定。
