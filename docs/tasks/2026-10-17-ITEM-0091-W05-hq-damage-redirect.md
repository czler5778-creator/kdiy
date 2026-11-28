# ITEM-0091 轮 128（W-05 观察者族第五批：「友方总部受伤时」转移 1 张＋总部受伤反制 5 张认账）

日期：2026-10-17
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-05**（观察者族按触发事件分组）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 选型：第 5 组「友方总部受伤时」（1 接 1 认账＋5 张既有反制认账）

| 卡 | 牌文 | 处置 |
|---|---|---|
| `royal_ulster_rifles` | 友方总部受到伤害时，改为由本单位承受。 | **本轮新接**：`damage_hq` 入口转移给场上单位 |
| `sisu` | 友方总部受到伤害时，改为由敌方总部承受。 | 引擎**早已实现**（反制，`damage_hq` 硬编码），本轮**认账** |
| `retaliation`／`hms_talbot`／`heartland_defense` | 总部受伤后报复／致命时 +6／加入游击队员 | 同上（既有实现）→ 认账 |
| `national_fire_service` | 本回合，每次友方总部受到的伤害至多为 1。 | 消费者已接线但触发分类器未知 ⇒ 只进编译尺通道；执行尺仍按"多触发未接线"（口径差已登记） |

**共同阻塞点（此前拒接理由）**：`effects_damage_mods_batch` 注释写"友方**总部**受伤没有事件"——实际总部伤害有
唯一入口 `damage.damage_hq`，与 5 张总部受伤反制同一消费点；只是没有"逐卡事件派发"。

## 2. 交付

### 2.1 `tools/sim/hq_damage_redirect.py`（消费层）
`transfer_to_unit(actions, side, amount, source)`：找到该方场上"代总部承受"的单位（按实例序最早）→
`damage_unit` 全额转移 → 总部不记账本/不触发"受伤后"反制 → 返回 `returned=0`（与 `sisu` 同一返回口径）。
assumption：全额转移、多承受者取实例序最早、被抑制不转移（`effective_text` 为空）、致死剩余伤害不溢出、
**单位转移优先于总部受伤反制**。

### 2.2 `tools/sim/damage.py`（`damage_hq` 入口 1 处）
在既有 caps/floor 之后、总部受伤反制清单之前调用转移；无可承受者时行为完全不变（异常也 fail-open 记日志）。

### 2.3 `tools/sim/effects_hq_damage_redirect.py`（编译认账）
整句锚定、掩码形态兼容（**〇 恰好 9 个**——宽形态会抢走 `gladiator_escort` 的掩码形态，本轮被
mask 不变式守卫当场抓到并修正）、`passive` 标记。

### 2.4 通道认账（编译尺/执行尺）
- `card_rule_channels` 新增 `hq_damage_counter` 通道：牌文命中 `HQ_DAMAGE_COUNTER_TEXT` 且消费点在
  `damage.damage_hq` ⇒ 认账（4 张）；
- `receipt_execution_coverage` 在"编译不出"分支计入「总部受伤反制已接线」、编译分支计入
  「总部受伤转移已接线」。

### 2.5 回归 `tools/sim/test_sim_hq_damage_redirect.py`（9 项零跳过）
编译/认账（royal_ulster 模板、4 反制通道、两尺状态）；运行时 `damage_hq`：转移后单位吃 5、总部 20、返回 0；
致死 999 单位阵亡且总部仍 20；被抑制不转移（总部 15）；无承受者行为不变；`sisu` 反制仍转敌方总部（旧行为
回归）；**单位转移优先于反制**（反制未消费）；两次同构一致。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1322 | **1327** | +5（royal_ulster 模板＋4 反制通道；national_fire_service 原已 complete） |
| 编译 partial | 24 | 24 | 不变 |
| 编译 unmatched | 207 | **202** | −5 |
| 编译 by-channel | grant 9＋move 2 | ＋**hq_damage_counter 4** | 通道合计 15 |
| 执行 纳入 | 1348 | **1353** | +5 |
| 执行 总部受伤反制/转移已接线 | 0 | **4／1** | 新状态 |
| 执行 打出即结算／部署／未接线 | 372／217／410 | 不变 | 本轮不碰 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile 三档、complete_cards | 1322/24/207、1348 → 1327/24/202、1353 | 5 张纳入两尺 |
| `caliber_a` ROWS | 1348 → 1353 | 同上 |
| `final_claims`/`wording` turn_manifest 与派生 | 541、+123 → 542、+124 | royal_ulster 进入引擎支持清单 |
| move 系列（final_claims/machine_move） | 360/181 → 361/181 | royal_ulster 可移动（W-12 工具固定点一轮） |
| `wording` compile_gap 与派生 | 231/−241 → 226/−246 | 缺口＝202+24 |
| `effect_level_diagnostic` 首句无落点 | 24 → 28 | royal_ulster＋4 反制由"首句无落点"变落点（+4） |
| `multi_trigger_coverage` 移出集合 | 5 → 6 | `national_fire_service` 进"多触发未接线"：消费者已接线但**触发分类器**未知（两尺口径差，已登记） |
| `damage_mods_batch` 掩码不变式 | 新模板 | 模板避开 `gladiator_escort` 掩码形态（见 §2.3） |
| `deploy_action_adversarial` supported/unsupported/own_blocked | 541/469/418 → 542/468/417 | 一次读数实测（468−417=51=反制牌守恒） |
| `effect-lang-baseline.json` | 重写 | 模板集合变化，`--compare` 口径对账一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **254**／用例 **3,195**／零跳过／`passed=true`（轮 127 为 253／3,186）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `0a2f5a24116f215431987aa6cbe9cf0012a5ba52883b5da8890f286058518a8d`）
- 门禁 **8/8 PASS**、回执 exit=0（纳入 1353／未接线 409）
- 全量墙钟 **209.3s**（常规区间），**首跑即绿**
- 轮钟：`round 128`（见 `round_clock.py report`）

## 6. 如实记录

- `national_fire_service` 的**两尺口径差**：消费者已接线（编译尺通道认账），但执行尺的"多触发"判据按触发
  分类器把该牌文归为未知触发 ⇒ 执行尺仍移出。已在 `test_sim_multi_trigger_coverage` 钉住并写明理由；
  责任方＝本项开发；下一步＝若所有者要求执行尺也计入，需要给"计数器无触发头"的牌定义触发归类口径；
  证据目标＝两尺读数并列不变。
- 转移优先级（单位 > 反制）与"不记总部伤害账本"是**assumption**（官方无逐条口径），已写进模块与测试。

## 7. 下一步

W-05 剩余组：敌方单位攻击时 3 反制（`cold_trap`／`friendly_fire`／`sniped`）、敌方单位部署时 2 反制、
"对战词条"集合登记（`coastal_battalion_7` 等）、`ki61ii_tony`；W-04 待所有者裁定；W-03／W-02 余量按承接。
