# ITEM-0091 轮 124（W-05 观察者族第一批：条件型「友方回合结束时」4 张）

日期：2026-10-17
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-05**（观察者族按触发事件分组）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 选型（按触发事件分组的第 1 组）

对当前全池 `compile_effect is None` 的牌文按句首触发头聚类：**74 张**观察者型未接线（worklist 旧读数 58，
口径略差）。先选**共同阻塞点最清晰、消费者已存在**的一组：**「友方回合结束时，若<盘面/历史谓词>，…」4 张**。

**共同阻塞点**：`turn_flow.end` 的 ④ 段（模板声明式回合结束执行器）对任何含「若/如果/否则」的牌文
**一律 fail-closed**（`trigger_skipped_unmodeled`）；⑤ 段（`event_program.plan_turn_end`）的 `plan_body`
也不认"若…"从句 ⇒ 4 张都不接线。

| 卡 | 牌文 | 条件（结算时刻可无歧义求值） |
|---|---|---|
| `24th_uan` | 友方回合结束时，若本回合没有单位被消灭，对本单位造成 1 点伤害。 | `gs.dead_by_turn[刚结束回合]` 为空（双方） |
| `cannone_da_47` | …若友方单位数不大于敌方单位，对本单位造成 1 点伤害。 | 双方场上单位数比较 |
| `macchi_c_202` | …若友方总部防御力小于敌方总部，对本单位造成 2 点伤害。 | 双方总部防御比较 |
| `43_infantry_regiment` | …若卡组顶是偶数花费的牌，将其抽取。 | 牌库顶卡花费奇偶（空库/花费非数值 ⇒ 不猜） |

## 2. 交付

### 2.1 新层 `tools/sim/effects_turn_end_condition_batch.py`
4 条整句锚定模板（`declare_combined`），声明 `needs_turn_end_hook=True`、`trigger_side='self'`、
`condition_modeled=True`（自伤三条另声明 `self_instance=True`，由 ④ 段传入本单位）。
**掩码纪律**：句首「友方回合结束时，」会被 `mask_trigger_clauses` 掩成等长 〇（实测 7 个），
模板必须同时接受原文与掩码形态（否则被掩码守卫丢弃——本轮实测踩到并修正）。

### 2.2 `tools/sim/turn_flow.py`（2 处，Lead 改共享热文件）
- ④ 段放行条件已建模模板：`and not compiled.get('condition_modeled')`（与 `deploy_effects` 轮 120 同一先例）；
- 推进前记录 `gs.turn_ended = gs.turn`：④ 段在 `advance()` **之后**执行，而"本回合"=刚结束的那回合；
  该值成为条件模板的**唯一读取口径**（避免各模板自己猜 `turn - 1`）。

### 2.3 回归 `tools/sim/test_sim_turn_end_condition_batch.py`（8 项零跳过）
编译（4 模板名/`needs_turn_end_hook`/`trigger_side`/`condition_modeled`/不 partial）；真实入口
`TurnFlow.end('self')`：无死亡⇒自伤 1、本回合有死亡⇒零改动；单位数 1 对 2⇒伤 1、1 对 0⇒不动；
总部 20<22⇒伤 2、20 对 20⇒不动；牌库顶偶数⇒抽 1、奇数⇒不抽；`trigger_side='self'` 不得在敌方回合结束触发；
两次同构运行一致。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1312 | **1316** | +4（四张由 unmatched → 整句模板） |
| 编译 partial | 24 | 24 | 不变 |
| 编译 unmatched | 217 | **213** | −4 |
| 执行 纳入 | 1338 | **1342** | +4 |
| 执行 回合结束已接线 | 5 | **9** | +4（与 ④/⑤ 同一回合结束派发点派生） |
| 执行 打出即结算／部署／未接线 | 372／217／410 | 不变 | 本轮不碰 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile 三档、complete_cards | 1312/24/217、1338 → 1316/24/213、1342 | 四张编译成功并纳入执行尺 |
| `caliber_a` ROWS | 1338 → 1342 | 同上 |
| `final_claims`/`wording` turn_manifest 与派生 | 531、+113 → 535、+117 | 四张进入引擎支持清单 |
| move 系列（final_claims/machine_move） | 355/176 → 357/178 | 清单 +4：2 可移动、2 被类型拒（W-12 工具固定点两轮收敛） |
| `wording` compile_gap 与派生 | 241/−231 → 237/−235 | 缺口＝213+24 |
| `effect_level_diagnostic` 首句无落点 | 17 → 21 | 四张由"首句无落点"变为整句落点（+4，实测） |
| `deploy_action_adversarial` supported/unsupported/own_blocked | 531/479/428 → 535/475/424 | 一次读数实测（475−424=51=反制牌守恒） |

## 5. 收尾读数（R5 唯一权威）

- 套件 **250**／用例 **3,162**／零跳过／`passed=true`（轮 123 为 249／3,154）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `9fdc5d91e5c3a603dae31f136715c3a79c909d4830df1b099e1975910c53b374`）
- 门禁 **8/8 PASS**、回执 exit=0（纳入 1342／回合结束 9）
- 全量**首跑 PASS**
- 轮钟：`round 124`（见 `round_clock.py report`）

## 6. 如实记录

- 本轮踩到**掩码坑**：整句模板只写原文形态 ⇒ `_matches` 掩码检查把命中丢弃；修正为"原文或 〇"双形态
  （本轮已在层内注释固化）。
- **时点口径**：`turn_flow.end` ③ 段先 `advance()` 再跑 ④ 段，"本回合"必须读推进前的回合号 ⇒ 新增
  `gs.turn_ended` 作为唯一口径（否则"本回合没有单位被消灭"永远读空）。
- W-05 剩余观察者组（按事件）：本单位攻击时 3／敌方单位攻击时 3／友方单位部署时 2／敌方单位部署时 2／
  移至前线时 2／敌方回合结束时 2／友方总部受伤时 2／其它小簇——逐组按"消费者是否已存在＋条件是否可判"
  分批接，责任方＝本项开发，证据目标＝每组同本批口径（正反例＋同种子）。

## 7. 下一步

W-05 继续按组推进（下一组优先「本单位攻击时」3 张，消费者 `event_hooks.on_unit_attacked` 已存在）；
W-04 待所有者裁定。
