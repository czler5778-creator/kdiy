# ITEM-0091 轮 137（W-05：「对战词条」部署观察者计数 —— coastal_battalion_7 接通）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-05** 余量。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。本 goal 轮次 17（上限已由所有者提升至 28）。

## 1. 选型

`coastal_battalion_7`（步兵 3/5）「友方单位部署时，其每具有 1 个对战词条，使其获得一次 +1+1。」
—— 上一轮已按官方登记「对战词条＝7 个 Combat Keywords」，本轮把它接成**部署观察者**：
被部署的**友方**单位按自身词条数 N 获得 **+N/+N**。

**阻塞点**：`deploy_observers` 只认 `event_program.plan_deploy` 的句式；"按词条数加成"没有任何计划来源，
于是该卡此前只有"规则主张"（receiver 计为「卡片规则已接线（逐卡）」）而**运行时零效果**——又一处
"认账口径 > 实际执行"的假阳性，本轮同时修掉。

## 2. 交付

- `effects_combat_keywords.py` 新增**第二种部署计划**：`plan_deploy_keyword_count_buff()`（整句锚定）
  与执行器 `apply_deploy_keyword_count_buff()`——只对**友方**部署生效，按 `combat_keywords.count` 给
  被部署单位 `attack_delta/defense_delta += N`（写 Mutation、记 `deploy_keyword_count_buff` 日志）；
- `deploy_observers.DeployObserverProgramRule` 的 `serves/matches/apply` 三处并列支持这两种计划
  （`plan_deploy` 优先，其次词条计数计划）；
- `test_sim_combat_keywords.py` 新增 `CoastalBattalionTests` **4 项**：计划只匹配精确句式；
  规则 `serves` 认领；运行时（2 词条单位 +2/+2、0 词条不加、**敌方部署不触发**）；receipt 状态为逐卡接线。
  全文件 **9 项零跳过**。

## 3. 两把尺

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete／partial／unmatched | 1344／24／185 | 1344／24／185 | 不变（本卡无整句模板，走逐卡规则） |
| 执行 行数 | 1370 | **1371** | +1（coastal_battalion_7 从"无行"变为逐卡接线行） |
| 执行 打出即结算／部署／授予 | 371／217／13 | 371／217／13 | 不变 |
| deploy 守卫 supported | 542 | **543** | +1（本卡纳入受支持单位清单） |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `test_sim_card_rule_wiring` EXPECTED_CLAIMS | +`coastal_battalion_7` | 主张现已**行为证明**（4 项运行时用例），不再只是规则方声称 |
| `test_sim_deploy_action_adversarial` supported／unsupported／own_blocked | 542/468/417 → **543/467/416** | 本卡进入受支持清单；守恒 467−416=51 不变 |
| `test_sim_machine_move_derivation` EXPECTED_MOVE_OK／`final_claims` 移动可出牌数 | 361 → **362** | 同上（`sync_failed_pins.py --apply --verify` 固定点收敛，证据 `sync-pins-b137.json`） |
| `effect-lang-baseline.json` | 重写 | 无模板变化，`--compare` 一致（守卫） |

## 5. 收尾读数（R5 唯一权威）

- 套件 **262**／用例 **3,266**／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `9571ae05c430aed46ac15974af3280006777b3eb804e3b80714dfd3d351ad581`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1371／打出即结算 371／未接线 395／授予 13／部署 217）
- 全量墙钟 **258.2s**；轮钟 `round 137`
- **如实记录首跑失败**：第一遍全量唯一失败 `test_sim_deploy_action_adversarial.test_guard_blocks_only_self_unsupported_plus_two_foreign_cases`
  （supported 543 != 542）——是**旧 pin 未同步**（本轮新接卡的必然结果），按纪律用一次读数核对守恒后同步 pin，
  第二遍全量方为权威读数；两次全量之间无引擎改动（本次修订只改期望值与本文件）。

## 6. 下一步

W-05 剩余：`132nd_omsk`（每有 1 个"对战词条数≥2"的友方单位…群体缩放）、`77th_guards`（随机获得 1 个对战词条
⇒ 需要随机词条执行器）、`ki61ii_tony`（语义未核实）；W-02 第三批（HQ 能力消费者 3 张、`front_formation`、
`support_column` 近邻光环、`island_hopping` 随机增益）；W-04 待所有者裁定。
