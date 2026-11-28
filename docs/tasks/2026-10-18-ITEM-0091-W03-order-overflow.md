# ITEM-0091 轮 132（W-03 溢出伤害族余量第一批：指令路径溢出 3 张）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-03**（溢出伤害族余量）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 选型：第 1 批「指令路径的溢出伤害」（3 张，含 2 张半执行修复）

| 卡 | 牌文 | 修复前状态 |
|---|---|---|
| `battery` | 对 1 个单位造成 4 点伤害，溢出伤害转移到敌方总部。 | 被 `damage_any_unit` 单句模板吃掉 ⇒ **溢出子句静默丢失**，还被计数成"打出即结算" |
| `arming_the_resistance` | 对 1 个单位造成 5 点伤害。将等同于溢出伤害的“抵抗”加入敌方卡组。 | 同上（只打 5 点伤害，"抵抗"从不进卡组） |
| `firebomb` | 对 1 个单位造成 5 点伤害，若剩余指挥点数不小于 2，随机将溢出的伤害分配至所有敌方目标。 | 含「若」⇒ fail-closed 未接线 |

⇒ 本轮既**实现新语义**，也**修复 2 张假阳性**（"计数为已接线但子句丢了"比未接线更危险）。

## 2. 交付

### 2.1 新层 `tools/sim/effects_order_overflow.py`（3 条整句模板）
`declare_priority`＋`declare_combined`，`requires_target=True`；统一口径：
- **溢出伤害**＝实际伤害 − 目标伤害前**剩余防御力**（`current_stats.defense − damage`，最低 0；按 `damage_unit`
  实际值重算，被免疫/减伤时不会虚增）；
- battery：溢出转**敌方总部**（施放方对手）；溢出 0 时零状态改动；
- arming_the_resistance：按溢出数把“抵抗”（`resistance_b`）加入敌方卡组（复用既有 `named_into_enemy_deck` 口径：
  加入牌库底、不洗切）；
- firebomb：`剩余指挥点数 ≥2` 时把溢出随机分配至所有敌方目标（复用 `random_ops.split_damage_random`，种子化）；
  不足 2 时只打基础伤害。

### 2.2 两处共享文件补齐（各 1 行 + 注释）
- `actions.play_order`：run 前写入 **`self.playing_order_cost = cost`**——扣费发生在 run **之后**，模板内要判
  "剩余指挥点数"必须拿到应付费用（含花费修正/加费/首张翻倍等既有口径）；
- `actions._CONDITION_AWARE_TEMPLATES` 与 `effects_conditional_combined.CONDITION_AWARE`：加入
  `order_damage_overflow_random`（条件在同一 run 内求值，无需 fail-closed；两者必须同步，由既有守卫测试保证）。

### 2.3 receipt 新状态
`溢出伤害已接线`：三张卡从"打出即结算/未接线"改为更具体的溢出通道标签（计数口径同步记录）。

### 2.4 回归 `tools/sim/test_sim_order_overflow.py`（9 项零跳过）
编译 3 模板＋`requires_target`；执行尺状态；`battery` 溢出 3 → 敌方总部 20→17、非致死目标溢出 0 且零改动；
`arming_the_resistance` 溢出 4 → 敌方牌库 +4 张 `resistance_b`；`firebomb` 剩余 CP 26（30−4）触发随机分配、
剩余 CP 1（5−4）不触发且只打基础伤害、同种子两次一致；缺目标被拒且**不扣费**（拒绝路径零改动）。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1337 | 1337 | 不变（3 张本就可编译；`damage_any_unit` 由 72→69，新模板各 1） |
| 编译 partial／unmatched | 24／192 | 24／192 | 不变 |
| 执行 行数 | 1363 | 1363 | 不变（3 张已有行，状态更具体） |
| 执行 "打出即结算" | 372 | **370** | −2（battery／arming 移入溢出桶） |
| 执行 "溢出伤害已接线" | 0 | **3** | 新状态（含 firebomb 由未接线转正） |
| 执行 触发已归类但未接线 | 396 | **395** | −1（firebomb） |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `wording` PLAY_AND_RESOLVE | 372 → **370**，派生 +73 → **+71** | battery／arming 移入更具体的溢出桶（计数不丢，只是换桶） |
| `wording` 其它派生 | 由工具同步 | 缺口/清单未变 |
| `test_sim_order_condition_guard` 条件白名单 | 两处同加 `order_damage_overflow_random` | 条件在 run 内求值；白名单必须两处一致 |
| `effect-lang-baseline.json` | 重写 | 模板集合变化（`by_template` 三新条目），`--compare` 一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **258**／用例 **3,232**／零跳过／`passed=true`（轮 131 为 257／3,223）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `718ba258e63c80e78d0d4307b61a8a38bf32ed8ddbef9d9e52ca14b91832eaac`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1363／打出即结算 370／触发已归类但未接线 395）
- 全量墙钟 **214.4s**（常规区间），**首跑即绿**
- 轮钟：`round 132`（见 `round_clock.py report`）

## 6. 如实记录

- 本轮最重要的产物不是计数，而是**修掉 2 张假阳性**：`battery`／`arming_the_resistance` 此前"已接线"但溢出子句
  从未执行（计数为真、行为缺失）。这验证了"整句模板接管"的必要性。
- `firebomb` 的"剩余指挥点数"必须拿**扣费后**的值，而引擎在 run 之后才扣费 ⇒ 新增 `playing_order_cost` 口径；
  若后续有其它模板需要"剩余资源"，复用该字段（不再各自猜）。
- 未实现的 W-03 余量：`turning_point`／`ura`（本回合计时范围内把"攻击溢出转总部"授予所有友方 T-34／苏联单位，
  需要**临时授予技能＋combat 消费**），已留作下一批。

## 7. 下一步

W-03 余量第二批：`turning_point`／`ura`（turn-scoped 溢出能力授予＋combat 消费）；随后 W-02 授予余量 10 张、
W-05 收尾（"对战词条"集合登记、`ki61ii_tony`）；W-04 待所有者裁定。
