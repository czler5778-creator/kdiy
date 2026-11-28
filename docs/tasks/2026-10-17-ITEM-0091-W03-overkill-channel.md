# ITEM-0091 轮 122（W-03 溢出伤害族：overkill 通道）

日期：2026-10-17
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-03**（溢出伤害族）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 前置确认（W-03 要求"先确认/新建 overkill 通道"）

核查 `damage.damage_unit` 与 `combat.attack`：**没有** overkill 账本——`damage_unit` 只返回实际伤害，
`combat.attack` 也没有"攻击并消灭后"的溢出派发点。因此本族第一批先建**共用通道**。

本批覆盖 W-03 点名的 2 张（牌文逐字相同）：
- `756th_regiment`（步兵 7/7）
- `shturmovik_il2m`（轰炸机 4/3）

## 2. 交付

### 2.1 `tools/sim/overkill_rule.py`（新通道，唯一派发点）
- `has_overkill(facts, inst)`：按**有效牌文**判定（被抑制 ⇒ 无，`effective_text` 已处理）；
- `on_attack_kill(actions, attacker, defender, dealt, defense_before, side)`：
  **目标已离场到弃牌**时，溢出量＝实际伤害 − 受击前防御力，打到**目标所属方的总部**（＝攻击者的敌方总部）；
  记录 `overkill_to_hq` 日志与可核对读数（dealt／defense_before／excess／hq_damage）。
- 口径（写进 assumption）：溢出按**实际伤害**（已扣重甲/被动减伤）算，不用面板攻击力；只在"攻击并消灭"
  路径触发；**友军误伤（misfire）不触发**（语义不清，不猜）；攻击者被反击打死也照样结算（属必要解释）。

### 2.2 `tools/sim/effects_overkill_face.py`（编译认账）
整句锚定模板 `attack_kill_overkill_to_hq`（`declare_combined`，**接受掩码形态**——触发头会被掩成等长 〇，
必须兼容；本项目在此踩过多次坑），声明 `passive` 与消费者。

### 2.3 `tools/sim/combat.py`（1 处派发点）
"攻击并消灭"分支（`event_hooks.on_unit_killed` 同点）后调用 `overkill_rule.on_attack_kill`；
只有规则成立时才往 `result` 写 `overkill` 键（非溢出攻击的结果结构完全不变，避免影响批量回放契约）。

### 2.4 回归 `tools/sim/test_sim_overkill_rule.py`（10 项零跳过）
编译（模板名/整句/passive/不 partial）、`has_overkill` 仅两张/被抑制失效；
真实入口 `Combat.attack`：击杀溢出 6 点打总部（20→14）、`shturmovik` 溢出 3 点、恰好打死溢出 0、
无能力攻击者零溢出、被抑制零溢出、重甲目标按**实际伤害**算溢出、两次同构一致。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1310 | **1312** | +2（两张由 unmatched → 整句模板） |
| 编译 partial | 24 | 24 | 不变 |
| 编译 unmatched | 219 | **217** | −2 |
| 执行 纳入 | 1336 | **1338** | +2 |
| 执行 击杀触发已接线 | 9 | **11** | +2（与 `on_unit_killed` 同派发点派生） |
| 执行 打出即结算／部署／未接线 | 372／217／410 | 不变 | 本轮不碰 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile_complete/unmatched | 1310/219 → 1312/217 | 两张编译成功 |
| `final_claims`/`caliber_a` complete_cards | 1336 → 1338 | 执行尺纳入 +2 |
| `final_claims`/`wording` turn_manifest | 529 → 531 | 两张进入引擎支持清单 |
| `final_claims`/`caliber_a` move 系列 | 354/175 → 355/176 | 清单 +2：一可移动、一被类型拒（两份 pin 由 W-12 工具固定点收敛） |
| `wording` compile_gap 与派生 | 243/−229 → 241/−231 | 缺口＝217+24 |
| `deploy_action_adversarial` supported/unsupported/own_blocked | 529/481/430 → 531/479/428 | 一次读数实测（479−428=51=反制牌守恒） |
| `effect-lang-baseline.json` | 重写 | 模板集合变化，逐卡快照重建；`--compare` 口径对账一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **248**／用例 **3,149**／零跳过／`passed=true`（轮 121 为 247／3,139）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `d6314a1dfac1c968f9a0e4c1391a9f8c48fd0b85911dc20b671c0a3f85bc22c6`）
- 门禁 **8/8 PASS**、回执 exit=0（纳入 1338／击杀触发 11／授予 9）
- 全量**首跑 PASS**
- 轮钟：`round 122`（见 `round_clock.py report`）

## 6. 如实记录

- 旧口径 `receipt_effect_coverage.py --write` 的自检仍报 `complete_decomposes_by_source=false`
  （公式未含轮 104 引入的 `trigger_by_channel`）与 `guard_only_drops_trigger_hits=false`（历史模板）。
  这是**轮 104 之前的旧口径自检债务**，不在现行 `round_kit` 回执链（现行＝`receipt_execution_coverage`）；
  本轮按协议重生成 `artifacts/sim/effect-coverage.json`，但不改旧口径代码（避免顺手修改口径）。
- 溢出族**余量**（承接）：`battery`（指令 4 伤+溢出到总部，当前被 `damage_any_unit` 半编译）、
  `arming_the_resistance`（溢出→敌方卡组）、`firebomb`（条件随机分配溢出）、`turning_point`／`ura`
  （本回合给友方 T-34／苏联单位授予溢出能力）——都需要"溢出量回传"与指令/授予路径的结合；
  `7th_scottish_borderers` 是「情报溢出」另一机制。责任方＝本项开发，下一步＝按"指令路径的溢出回传"
  与"以回合为期的溢出能力授予"两批接，证据目标＝每卡正反例＋同种子回放（本套件口径）。

## 7. 下一步

W-04 支援阵线语义（先查官方依据）；W-05 观察者 58 张按触发分组；W-03 余量按 §6 承接继续。
