# ITEM-0091 轮 139（W-05：对战词条部署计数自增益 —— 132nd_omsk 接通）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-05** 余量。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。goal 轮次 19。

## 1. 选型

`132nd_omsk`（步兵 1/2）「部署：每有 1 个对战词条数不小于 2 的友方单位，获得一次 +1+1。」
—— 官方「对战词条」集合已在轮 136 登记；本卡是**自己的部署效果**，按"词条数 ≥2 的友方单位数"叠加 +K/+K。

**阻塞点**：整句编译不出（`deploy_effects.DeployEffectRule` 只跑能编译的「部署：」效果），
且 receipt/`machine_turn_support` 因此把它判为**不可出场**（supported=False）。

## 2. 交付

- `effects_combat_keywords.py` 新增**第四种部署计划** `plan_deploy_buff_by_keyword_count_units()` 与执行器
  `apply_deploy_buff_by_keyword_count_units()`：按**当前友方场上**"词条数 ≥N"的单位数给自身叠加 +K/+K
  （写 Mutation、记 `deploy_buff_by_keyword_units` 日志，含被计数的实例清单）；
- `deploy_effects.DeployEffectRule.apply`：在互斥让位检查之后、条件槽之前派发该计划（并列第五种执行计划）；
- `receipt_execution_coverage`：非模板通道新增 **「部署计数自增益已接线」** 状态（整卡 compile 不出但运行时
  有消费点），于是 `machine_turn_support.turn_card_verdict` 由"不可出场"变为**可出场**；
- `test_sim_combat_keywords.py` 新增 `Omsk132Tests` **4 项**：计划形状、按达标单位数叠加（2 个达标 ⇒ +2/+2、
  0 词条单位不计）、单独部署时自身计 1、receipt 状态。全文件 **16 项零跳过**。

## 3. 两把尺

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete／partial／unmatched | 1344／24／185 | 1344／24／185 | 不变（非模板通道） |
| 执行 行数 | 1372 | **1373** | +1（「部署计数自增益已接线」新状态） |
| 执行 打出即结算／部署／授予 | 371／217／13 | 371／217／13 | 不变 |
| deploy 守卫 supported／unsupported／own_blocked | 544／466／415 | **545／465／414** | 本卡转为可出场（读数确认，守恒 51 不变） |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `test_sim_deploy_action_adversarial` 三数 | 544/466/415 → **545/465/414** | 本卡转为 supported；先推算后由套件读数确认（证据 JSON `guard_scan`） |
| `test_sim_machine_move_derivation`／`final_claims` | 363 → **364** | 同上（`sync_failed_pins.py --apply --verify` 两轮固定点收敛，证据 `sync-pins-b139.json`） |
| `effect-lang-baseline.json` | 重写 | 无模板变化，`--compare` 一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **262**／用例 **3,273**／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `85b750d64d5e0a1e301af26b13df40ee6666256d3aa100962337d1603e2b9bb0`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1373／打出即结算 371／未接线 395／授予 13／部署 217）
- 全量墙钟 **252.1s**，**首跑即绿**；轮钟 `round 139`

## 6. 如实记录

- 计数口径（assumption）：按**当前友方场上**实数、**含本次部署入场的自身**；若所有者裁定"不含自身/按快照"，
  改 `apply_deploy_buff_by_keyword_count_units` 一处。
- 本轮同时修掉一处"判定偏差"：本卡此前因整卡不可编译而被 `machine_turn_support` 判为不可出场（supported=False），
  接线后转为可出场——这不是放宽判据，而是**同一判据在新事实下的正确结果**（receipt 有消费点 ⇒ 可出场）。
- `ki61ii_tony`（"花费友方剩余的 7 个指挥点加入战场"）语义仍未核实，继续登记未接线（本轮未动）。

## 7. 下一步

W-05 余量仅剩 `ki61ii_tony`（语义未核实，需官方依据/所有者裁定）；W-02 第三批（HQ 能力消费者
`contest_doctrine`／`feigned_retreat`／`yank`、`front_formation`、`support_column` 近邻光环、`island_hopping`
随机友方增益执行器）；W-04 待所有者裁定；观察者/静态规则余量、W-01 `p40_kittyhawk`。
