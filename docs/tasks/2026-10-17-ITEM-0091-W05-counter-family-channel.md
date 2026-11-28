# ITEM-0091 轮 131（W-05 观察者族第八批：剩余反制族统一认账 15 张）

日期：2026-10-17
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-05**（观察者族按触发事件分组）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 选型：第 8 组「剩余反制族」（15 张认账）

四族在引擎里早已逐张实现，此前两把尺口径没有覆盖（甚至把 2 张已实现的误标为"有意拒绝"）：

| 族 | 张数 | 引擎消费点 |
|---|---|---|
| `ORDER_COUNTER_TEXT`（指令反制） | 8 | `Actions.play_order` 反制链（ultra／hms_sceptre／foiled_plans／dowding_system／lure／close_call／interception／secret_operatives） |
| `TURN_END_COUNTER_TEXT` | 2 | `TurnFlow.end` 反制循环（first_responders／a_bridge_too_far） |
| `FRIENDLY_DEATH_COUNTER_TEXT` | 4 | `Actions.resolve_friendly_death_counters` |
| `DRAW_COUNTER_TEXT` | 1 | `Actions.resolve_extra_draw_counters`（lightning_strike） |

**关键校正**：`ultra`／`hms_sceptre` 此前被 receipt 的"使用指令反制＝反制未建模"旧分支标成
**有意拒绝**，但 `play_order` 反制链里两张都有真实分支 ⇒ 旧标签是**误标**（本轮以证据串存活检查纠正）。

## 2. 交付

### 2.1 消费者证据表（三处，就近消费者文件）
- `actions.ORDER_COUNTER_EVIDENCE`（8 张：分支条件/元组字面量）
- `actions.FRIENDLY_DEATH_COUNTER_EVIDENCE`（4 张）／`actions.DRAW_COUNTER_EVIDENCE`（1 张）
- `turn_flow.TURN_END_COUNTER_EVIDENCE`（2 张；`a_bridge_too_far` 证据串＝"反制:遥远的桥"日志来源）

### 2.2 通道认账
- `card_rule_channels` 新增 `counter_family` 通道（一次覆盖四族，读 actions.py／turn_flow.py 源码缓存，
  逐卡校验证据串存活）；返回带 `family` 与目标状态标签；
- `receipt_execution_coverage`：编译不出分支按族计入「使用指令/回合结束/友方死亡/抽牌反制已接线」；
  编译分支把该分支放在旧 `is_order_counter`（"反制未建模"）之前 ⇒ 纠正 8 张指令反制与 2 张回合结束反制的标签。

### 2.3 回归 `tools/sim/test_sim_counter_family_channel.py`（10 项零跳过）
15 张证据串存活＋通道/族/执行尺状态；编译尺 `counter_family` 通道＝2（rescue_mission／lightning_strike；
其余 13 张本就可编译）；未知牌文不认账；运行时（真实入口）：
`ultra` 反制指令且反制方抽 1、`dowding_system` 花费 <4 不反制／≥4 反制、`foiled_plans` 按指令花费伤敌方总部、
`rescue_mission` 死亡时复制 2 张入手、`first_responders` 敌方回合结束加入第 5 步兵旅、未激活反制不触发。
`a_bridge_too_far` 带「否则」第二段 ⇒ 执行尺**仍按"多触发未接线"**（诚实口径，不硬算已接线）。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1335 | **1337** | +2（rescue_mission／lightning_strike 走通道；其余 13 张本就可编译） |
| 编译 partial | 24 | 24 | 不变 |
| 编译 unmatched | 194 | **192** | −2 |
| 编译 by-channel | 23 | ＋**counter_family 2**＝**25** | +2 |
| 执行 行数 | 1361 | **1363** | +2（2 张新行；其余 13 张已有行、状态转正） |
| 执行 指令反制/回合结束/友方死亡/抽牌反制已接线 | 0 | **8／1／4／1** | +14（含 2 张误标"有意拒绝"被纠正） |
| 执行 打出即结算／部署 | 372／217 | 不变 | 本轮不碰 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile 三档与 complete_cards | 1335/24/194、1361 → 1337/24/192、1363 | 2 张通道认账＋行数 |
| `caliber_a` ROWS | 1361 → 1363 | 同上 |
| `wording` 派生 | 由工具同步 | 缺口＝192+24 |
| `effect_level_diagnostic` 首句无落点 | 36 → 38 | rescue_mission／lightning_strike 由"无落点"变通道落点 |
| `effect_level_diagnostic` 需裁定档 | 17 → 18 | `a_bridge_too_far` 带「否则」阻断词进档（诊断保守读数） |
| `multi_trigger_coverage` 移出集合 | 6 → 7 | `a_bridge_too_far`：第一段已实现、第二段未接线 ⇒ 仍属多触发未接线 |
| `effect-lang-baseline.json` | 重写 | 通道变化，`--compare` 口径对账一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **257**／用例 **3,223**／零跳过／`passed=true`（轮 130 为 256／3,213）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `a1f73f29ebb91c3ce9e9cbceb3ef9a6c913c8b2f3200ae7259df702fa078fe4f`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1363／触发已归类但未接线 396／"有意拒绝（反制未建模）"清零）
- 全量墙钟 **231.5s**（常规区间），**首跑即绿**
- 轮钟：`round 131`（见 `round_clock.py report`）

## 6. 如实记录

- 本轮是**认账＋误标纠正＋运行时回归**：四族实现早已存在（`ultra`／`hms_sceptre` 的"反制未建模"标签
  与代码事实矛盾，按证据串纠正）。这再次说明"两把尺"的价值：缺的是口径，不是实现。
- `a_bridge_too_far` 的「若可能…否则…」是**带分支的复合句式**：第一段（加入三号坦克 J 型）已实现，
  第二段（否则消灭前线所有单位）未接线 ⇒ 执行尺不把它算作完全接线（移出到多触发未接线档），
  本轮**不实现**第二段（需要"加入失败→消灭前线"的分支语义，留作承接）。
- 至此 W-05 的反制子族（攻击时 14／部署 11／指令 8／回合结束 2／友方死亡 4／抽牌 1／总部受伤 5）已全部
  在两把尺中可达；剩余 W-05 项只有"对战词条"集合登记与 `ki61ii_tony`。

## 7. 下一步

W-05 收尾：**"对战词条"集合登记**（`coastal_battalion_7`／`132nd_omsk`／`monastyr` 共同前置，需官方依据
或登记为未核实）；`ki61ii_tony`（花费剩余指挥点加入战场的语义）；然后回到 W-03 溢出族余量与 W-02 授予余量；
W-04 待所有者裁定 `ITEM-0091-AIR-GROUND-BASELINE`。
