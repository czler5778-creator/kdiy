# ITEM-0091 轮 140（W-02 余量：总部部署触发能力 —— feigned_retreat 接通）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-02** 余量。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。goal 轮次 20。

## 1. 选型

`feigned_retreat`「弃掉全部手牌。使友方总部获得：“友方单位部署时，抽 1 张牌。”」
—— 三处缺口：① 主句「弃掉全部手牌」无模板（既有只有复合句
`discard_all_hand_then_add_named_per_card`）；② 总部**部署触发**能力没有计划（`plan_hq_grant`
只做阈值）；③ 消费者未读 `gs.hq_abilities` 的 `friendly_deploy` 条目。

## 2. 交付

- 新层 `effects_discard_hand.py`：整句模板 `discard_all_hand`（全部手牌进 `discard` 区；
  **排除正在结算的这张指令**——`play_order` 在模板 run 之后才移除本人，不排除会把它一并弃掉导致
  `ValueError`，本轮实测两次）；
- `grant_ability.plan_hq_deploy_grant()`：解析「[主句。]使（友方|敌方）总部获得：“友方(坦克)单位部署时，…”」，
  支持 `使其获得 +N/+M`（记 filter=tank）与 `抽 N 张牌`；**主句逐句可编译才成立**（否则整条拒绝，
  避免编译尺把运行时拒绝的卡认账——`contest_doctrine` 即此形状，本轮如实保持未接线）；
- `actions.play_order` 新增 `hq_deploy_ability` 分支：先逐句执行主句（任一失败即零状态改动），
  再把能力条目写进 `gs.hq_abilities[side]`；
- `deploy_observers` 新增 `_hq_deploy_entries`／`_apply_hq_deploy_entry`：部署事件时对**持有者一方的友方**
  部署结算（filter 不符则 skip；draw 走既有 `deck.draw`），并在 `matches` 中纳入；
- `card_rule_channels` 授予通道纳入新 planner（编译尺认账）；`receipt` 非模板通道新增
  **「总部部署能力已接线」**；
- 回归 `tools/sim/test_sim_hq_deploy_ability.py` **7 项零跳过**：feigned 计划形状、contest 因主句不可编译而拒绝、
  yank 仍拒绝；运行时（主句弃光手牌＋能力入库、友方部署抽 1／敌方部署不触发、contest 拒绝零状态改动）；
  两尺（receipt 状态＋授予通道 14）。

## 3. 两把尺

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete／partial／unmatched | 1344／24／185 | **1345／24／184** | +1／−1（授予通道 13→14，通道合计 30） |
| 执行 行数 | 1373 | **1374** | +1（「总部部署能力已接线」） |
| 执行 打出即结算／部署／授予 | 371／217／13 | 371／217／13 | 不变 |
| 新模板 | — | `discard_all_hand` | 主句原语 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims`／`caliber_a` | 1344/24/185、1373 → 1345/24/184、1374 | 通道认账＋新行 |
| `wording` compile_gap 与派生 | 由工具同步 | 缺口＝184+24 |
| `test_sim_grant_channel_19` WIRED/UNWIRED | 13/6 → **14/5** | feigned_retreat 运行时核实接通 |
| `test_sim_grant_turn_batch`／`test_sim_grant_trigger_batch` 授予通道数 | 13 → **14** | 同上 |
| `effect-lang-baseline.json` | 重写 | 新模板 `discard_all_hand`，`--compare` 一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **263**／用例 **3,280**／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `1e10e0d24712a450fe4964d96c0e98053d57cd1610e2161155b1a20dd3c07331`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1374／打出即结算 371／未接线 395／授予 13／部署 217）
- 全量墙钟 **244.6s**，**首跑即绿**；轮钟 `round 140`

## 6. 如实记录

- `contest_doctrine` **未接**：其主句「开发 1 张德国中型或重型坦克」需要"阵营＋兵种＋重量"复合筛选原语，
  本轮没有；计划按"主句必须可编译"**整体拒绝**（fail-closed、零状态改动），并保留未接线登记。
  下一步承接＝复合开发筛选原语（下一步清单）。
- 「弃掉全部手牌」排除口径沿用既有 `_hand_range` 的取舍：与本次命中牌文逐字相同的手牌实例全部排除
  （同卡多份取舍未核实，已写 assumption）。
- 总部部署能力只对**持有者一方的友方**部署生效；敌方部署不触发（有用例）。

## 7. 下一步

W-02 余量：`contest_doctrine`（复合开发筛选原语＋坦克部署 +1/+1）、`yank`（开发事件消费者）、
`front_formation`（HQ 回合开始＋延迟消灭）、`support_column`（被授予近邻光环）、`island_hopping`（随机增益）；
W-05 仅剩 `ki61ii_tony`；W-04 待所有者裁定。
