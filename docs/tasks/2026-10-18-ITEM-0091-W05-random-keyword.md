# ITEM-0091 轮 138（W-05：「对战词条」随机授予 —— 77th_guards 接通）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-05** 余量。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。goal 轮次 18。

## 1. 选型

`77th_guards`（步兵）「其他友方单位部署或加入时，使其获得 1 个随机对战词条。」
—— 官方「对战词条」＝7 个 Combat Keywords（轮 136 已按官方新闻逐条登记），本卡是**随机授予**：
需要"随机词条执行器"，此前只有"指定词条授予"（`grant_keyword`）。

## 2. 交付

- `effects_combat_keywords.py` 新增**第三种部署计划** `plan_deploy_random_keyword()` 与执行器
  `apply_deploy_random_keyword()`：只对**其他友方**部署生效；随机源＝引擎种子化 RNG
  （`random_ops.effect_rng(...).choose`，与既有随机族同口径，可复现）；从官方 7 词条**均匀独立**抽取，
  重复抽到已具有的词条记 `duplicates` 且不改状态（assumption 已写明"牌文未限制未具有"）；
- `deploy_observers.DeployObserverProgramRule` 的 `serves/matches/apply` 并列支持第三种计划；
- `test_sim_combat_keywords.py` 新增 `Guards77Tests` **3 项**：计划形状、规则 serves＋运行时（友方部署得
  1 个官方词条且计数 +1、**敌方部署不触发**）、receipt 逐卡状态。全文件 **12 项零跳过**。

## 3. 两把尺

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete／partial／unmatched | 1344／24／185 | 1344／24／185 | 不变（本卡走逐卡规则） |
| 执行 行数 | 1371 | **1372** | +1（77th_guards 逐卡接线行） |
| 执行 打出即结算／部署／授予 | 371／217／13 | 371／217／13 | 不变 |
| deploy 守卫 supported／unsupported／own_blocked | 543／467／416 | **544／466／415** | 本卡纳入受支持清单（命中预测值，读数见证据） |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `test_sim_card_rule_wiring` EXPECTED_CLAIMS | +`77th_guards` | 主张现有行为证明（3 项运行时用例） |
| `test_sim_deploy_action_adversarial` 三数 | 543/467/416 → **544/466/415** | 本卡进入受支持清单；守恒 466−415=51 不变；本轮按同口径**先推算后由套件读数确认**（证据 JSON `guard_scan`） |
| `test_sim_machine_move_derivation`／`final_claims` | 362 → **363** | 同上（`sync_failed_pins.py --apply --verify` 固定点收敛，证据 `sync-pins-b138.json`） |
| `effect-lang-baseline.json` | 重写 | 无模板变化，`--compare` 一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **262**／用例 **3,269**／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `63a60de2911523c9435bc70debabf13b93e4e19c1afcf87b4509fc9718b82851`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1372／打出即结算 371／未接线 395／授予 13／部署 217）
- 全量墙钟 **237.1s**，**首跑即绿**；轮钟 `round 138`

## 6. 如实记录

- 随机口径：官方只写"1 个随机对战词条"，未写"未具有"；本实现**允许重复抽取**（重复记 duplicate、不改状态），
  这是必要解释并写进 assumption；若所有者裁定"只从未具有的词条中抽"，改 `apply_deploy_random_keyword` 一处。
- 「加入」与「部署」共用既有 deploy 事件派发点（模块既有口径）；是否有独立 joined 事件未核实，已写 assumption。
- 本轮 deploy 守卫三数为**先按同口径推算、再以套件读数确认**（544/466/415 与证据 `guard_scan` 一致），
  未发生"猜 pin"式假绿。

## 7. 下一步

W-05 剩余：`132nd_omsk`（"每有 1 个对战词条数不小于 2 的友方单位…"部署缩放）、`ki61ii_tony`（语义未核实）；
W-02 第三批（HQ 能力消费者 3 张、`front_formation`、`support_column` 近邻光环、`island_hopping` 随机增益）；
W-04 待所有者裁定。
