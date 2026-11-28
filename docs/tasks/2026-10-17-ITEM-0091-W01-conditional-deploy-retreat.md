# ITEM-0091 轮 120（W-01 部署/打出选靶族：带盘面条件的部署选靶撤退）

日期：2026-10-17
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-01**（部署/打出「选靶」族继续）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 本轮选型（W-01 族里"同形状、已有机制可复用"的两张）

W-01 点名的 `p40_kittyhawk`「部署：对 1 个敌方陆军或总部造成 2 点伤害」需要先定 **HQ 选靶口径**
（当前 `target` 通道只传单位实例，总部伤害走 `damage_hq(side)`；见 `effects_scaling_batch2` 的边界记录），
属设计口径、不宜在未核实前动引擎。W-01 另写明"unmatched-worklist 中同形状者"，故本轮先接
**盘面条件 + 部署选靶撤退** 这一同族形状（两张真实卡，条件都是可在结算时刻无歧义求值的盘面谓词）：

| 卡 | 牌文（library-v218 zh-Hans 逐字） | 缺什么 |
|---|---|---|
| `hummel` | 部署：若有友方坦克，使 1 个敌方单位撤退。 | `condition_slot.CONSEQUENT_SHAPES` 无「使…撤退」⇒ 部署执行器 fail-closed（拒绝但正确） |
| `list_regiment` | 部署：若友方占领了前线，使 1 个敌方单位撤退。 | 同上 |

## 2. 交付

### 2.1 新层 `tools/sim/effects_conditional_deploy_retreat.py`

- 两条**整句锚定**模板（`declare_combined`）：`if_friendly_tank_retreat_enemy`／`if_frontline_retreat_enemy`；
- 条件**逐字**锚定（「若有友方坦克」／「若友方占领了前线」），避免把「若有友方坦克和步兵」这类
  未建模条件误接（单测有反例）；
- 声明 `requires_target=True` + `player_target=True`（复用轮 116/117 打通的部署选靶透传）与
  `condition_modeled=True`；
- 运行时求值：己方场上是否有 `type == 'tank'` 的单位／`state.frontline_occupied_by`；条件为假 ⇒
  **跳过从句、零状态改动**；目标必须是敌方场上单位，撤退走 `Actions.retreat` 唯一写点。

### 2.2 `tools/sim/deploy_effects.py`（1 处放行，Lead 改共享热文件）

部署执行器原来对任何含「若/如果/否则」的牌文一律 fail-closed。本轮按 `actions._CONDITION_AWARE_TEMPLATES`
的既有先例加一条**条件已建模**放行：`and not (compiled or {}).get('condition_modeled')`——只有模板自己
声明并求值过的条件才放行，未声明的一律继续 fail-closed（`17_pounder` 的目标依赖型条件仍在拒绝清单）。

### 2.3 回归 `tools/sim/test_sim_conditional_deploy_retreat.py`（16 项零跳过）

编译（模板名/两个 flag/`condition_modeled`/不 partial）、不被 `retreat_target_filtered` 抢、
不抢别的模板、合成反例拒绝；真实入口 `Actions.deploy(target=…)` + `drain_events`：
条件真 ⇒ 敌方目标真的撤退（支援→手牌、前线→支援）、条件假 ⇒ 零改动、不给目标 ⇒ 如实拒绝、
友方目标 ⇒ 拒绝且零改动、两次同构运行一致。

### 2.4 W-12 pin 工具的**生产首用**＋发现并修掉一个真缺陷

本轮 pin 漂移 4 处，第一次跑 W-12 工具时 `--verify` 仍失败：原因是 **unittest 一个测试方法在第一条
失败断言处就中止**，一串相关 pin 只会在一次报告里暴露最靠前那条。修法：`--verify` 改为**固定点循环**
（`--max-passes`，默认 3：复跑仍失败就解析新报告继续改，直到全绿或无 pin 可改），并补 2 项单测
（两轮收敛／一轮收敛）。修复后生产重跑一次收敛：

```
[改] final_claims  EXPECTED['move_other'] 174 → 175
[改] machine_move  EXPECTED_MOVE_REJECTED 174 → 175
复跑 2 个受影响套件：全绿（第 1 轮固定点收敛）
```

证据 `artifacts/sim/full-pool-20261016/sync-pins-b120.json`（本轮第二阶段改动；第一阶段 MOVE_OK/move_capable
的 2 处在前一次运行输出里，两段合起来即 4 处 pin 一次命令收敛）。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1309 | **1311** | +2（两张卡由 unmatched → 整句模板） |
| 编译 partial | 24 | 24 | 不变 |
| 编译 unmatched | 220 | **218** | −2 |
| 执行 纳入 | 1335 | **1337** | +2 |
| 执行 部署已接线 | 215 | **217** | +2 |
| 执行 打出即结算 | 372 | 372 | 不变（两张是部署卡） |
| 执行 未接线 | 410 | 410 | 不变（如实：本批不碰未接线桶） |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile_complete/partial/unmatched | 1309/24/220 → 1311/24/218 | 两张卡编译成功 |
| `final_claims` turn_manifest | 527 → 529 | 清单新增两个可部署单位 |
| `final_claims` complete_cards（含内联字面量） | 1335 → 1337 | 执行尺纳入 +2 |
| `caliber_a` EXPECTED_UNWIRED/ROWS/SPLIT | 434/1335/(410,5,19) → 434/1337/(410,5,19) | 同上（未接线桶不变） |
| `wording` EXPECTED_COMPILE_GAP + 派生 `BEFORE - 228`→`- 230` | 244/228 → 242/230 | 缺口＝unmatched+partial 242 |
| `wording` EXPECTED_TURN_MANIFEST + 派生 `BEFORE + 109`→`+ 111` | 527/109 → 529/111 | 清单 +2 |
| `wording` EXPECTED_CLAIMS 及差值 | 55/25 不变 | 规则层未变 |
| `deploy_action_adversarial` EXPECTED_SUPPORTED_UNITS | 527 → 529 | 重活预检实测（`N != M`） |
| `machine_move` EXPECTED_MOVE_OK / MOVE_REJECTED | 353/174 → 354/175 | 清单里的两张单位一可移动、一被类型拒 |
| `final_claims` move_capable / move_other | 353/174 → 354/175 | 同上 |
| `test_sim_condition_slot_adversarial` FAIL_CLOSED_CARDS | 去掉 `hummel` | 它已不属 fail-closed（由新层接管） |
| `test_sim_condition_slot` 范围外循环 | 去掉 `hummel` | 同上；保留 `17_pounder` 的目标依赖型证据 |
| `test_sim_trigger_timing_batch` REFUSED | 去掉 `hummel`／`list_regiment` | 已接线，不再"拒绝" |

## 5. 收尾读数（R5 唯一权威）

- 套件 **246**／用例 **3,126**／零跳过／`passed=true`（轮 119 为 245／3,108）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `dc84ffa1db6ce1fc81a0fb7ed2c39cbb39f00213e8cbb4ce644458b3c8d6bc49`）
- 门禁 **8/8 PASS**、回执 exit=0（纳入 1337／未接线 410／打出即结算 372／部署 217／授予 10）
- 全量跑 **2 次**：首跑因重活套件 `supported`/`unsupported` 连带 pin 漂移红；**一次读数**（单跑该套件取全部
  guard 读数：supported 529／unsupported 481／own_blocked 430）同步后第二次 PASS（**唯一权威**）
- 轮钟：`round 120`（见 `round_clock.py report`；close 时记录）

## 6. 如实记录

- W-01 只完成**同族两张**：`p40_kittyhawk` 的 **HQ 选靶口径**仍未定（未核实前不动引擎），
  `kyoto_regiment` 属轮 29 已接线的复核项（本轮未改）；W-01 仍在承接 `next_action` 里。
- 首次跑 pin 工具 `--verify` 失败是**工具能力缺陷**（非引擎缺陷），已修成固定点循环并补测试；
  这是 W-12 工具的第一次生产使用，暴露得及时。
- 编译尺与执行尺分开报；本轮 +2 是"真实卡正反例＋同种子一致"支撑的，不是口径放宽。
