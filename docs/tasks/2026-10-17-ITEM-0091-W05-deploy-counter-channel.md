# ITEM-0091 轮 130（W-05 观察者族第七批：「敌方单位部署时」2 张＋部署反制 11 张认账）

日期：2026-10-17
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-05**（观察者族按触发事件分组）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 选型：第 7 组「敌方单位部署时」（2 张 + 同通道 11 张认账）

| 卡 | 牌文 | 引擎里其实早已实现（本轮补运行时回归） |
|---|---|---|
| `km_prinz_eugen` | 敌方单位部署时，将其返回卡组顶并转换为“生产”。 | `Actions._resolve_post_deploy_counter`：部署单位离场 → 牌库顶插入新“生产”实例 |
| `radar_alert` | 敌方单位部署时，随机将 1 个与其花费相近的英国空军加入战场。 | 同上：`random_ops.effect_rng` 选英国空军加入 |

**共同阻塞点**：`actions.POST_DEPLOY_COUNTER_TEXT` 的 **11 张**部署反制全部在 `_resolve_post_deploy_counter`
里逐张硬编码消费，但两把尺只认了其中 6 张（逐卡标签）、1 张（aerial_reconnaissance）"触发已归类但未接线"、
3 张（stranglehold／radar_alert／km_prinz_eugen）**整张漏计**。

## 2. 交付

### 2.1 消费者证据表（`actions.POST_DEPLOY_COUNTER_EVIDENCE`）
11 张各一条**必须在 actions.py 里仍存在**的分支条件/元组字面量；认账只在证据串存在时成立。

### 2.2 通道认账
- `card_rule_channels` 新增 `deploy_counter` 通道（actions.py 源码读取做模块级缓存）；
- `receipt_execution_coverage`：编译不出分支计入「部署反制已接线」（3 张新行）；编译分支也认该通道，但放在
  "逐卡规则层"之后——已有逐卡标签的 6 张保持原标签、只接无标签的 `aerial_reconnaissance`。
  （实测：11 张最终统一显示更具体的「部署反制已接线」，计数不减少。）

### 2.3 回归 `tools/sim/test_sim_deploy_counter_channel.py`（9 项零跳过）
11 张证据串存活＋通道/执行尺状态；未知牌文不认账；运行时（真实 `Actions.deploy`＋`drain_events`）：
`km_prinz_eugen` 部署单位离场且牌库顶变“生产”、`stranglehold` 指挥点归 0 且单位留在场上、
`radar_alert` 反制方获得英国空军、`from_the_deep` 旧行为回归（部署单位被消灭）、未激活反制不触发、
同种子两次一致。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1332 | **1335** | +3（3 张编译不出走通道；aerial_reconnaissance 本就可编译） |
| 编译 partial | 24 | 24 | 不变 |
| 编译 unmatched | 197 | **194** | −3 |
| 编译 by-channel | grant 9＋attack 5＋hq 4＋move 2＝20 | ＋**deploy_counter 3**＝**23** | +3 |
| 执行 行数 | 1358 | **1361** | +3 |
| 执行 部署反制已接线 | 0 | **11** | +11（标签统一；6 张原"逐卡"标签改为更具体通道标签） |
| 执行 打出即结算／部署 | 372／217 | 不变 | 本轮不碰 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile 三档与 complete_cards | 1332/24/197、1358 → 1335/24/194、1361 | 3 张通道认账＋行数 |
| `caliber_a` ROWS | 1358 → 1361 | 同上 |
| `wording` 派生 | 由工具同步 | 缺口＝194+24 |
| `effect_level_diagnostic` 首句无落点 | 33 → 36 | 3 张部署反制由"无落点"变通道落点 |
| `test_sim_deploy_observers.WIRED` 标签断言 | 单一"逐卡" → 接受两种已接线标签 | 6 张部署反制标签改为更具体的「部署反制已接线」，计数不变 |
| `test_sim_turn_end_observers.DEPLOY_MULTI` 标签断言 | 同上 | airstrike／night_hunters 标签变化 |
| `effect-lang-baseline.json` | 重写 | 通道变化，`--compare` 口径对账一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **256**／用例 **3,213**／零跳过／`passed=true`（轮 129 为 255／3,204）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `a07c96ff0f5d9dc9b8ae67959df259b4114bd7703491e4fd92021faa4ccfddeb`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1361／触发已归类但未接线 403／部署反制 11）
- 全量墙钟 **226.3s**（常规区间），**首跑即绿**
- 轮钟：`round 130`（见 `round_clock.py report`）

## 6. 如实记录

- 本轮仍是**认账＋运行时回归**：三张卡的实现早已在 `_resolve_post_deploy_counter` 里（`km_prinz_eugen`
  的转换甚至处理了"旧实例状态不泄漏进牌库"），缺口是口径。
- `aerial_reconnaissance` 牌文是「敌方**部署单位**时」（词序与其它 10 张不同）仍按同一通道认账——证据串存在
  即认为消费点覆盖（该卡分支在 actions.py 里对"手牌指令减费"）。
- 余下反制族（ORDER 8 张、TURN_END 2 张、FRIENDLY_DEATH 1 张、DRAW 1 张）可复用同一"证据表＋通道"模式，
  但各族的触发/受限条件不同，逐族验证后再接入，不一次性放宽。

## 7. 下一步

W-05 收尾组：`ORDER_COUNTER_TEXT` 8 张（`ultra`／`hms_sceptre` 目前被标"有意拒绝（反制未建模）"，需先核实
session 层是否已实现）、`TURN_END_COUNTER_TEXT` 2 张、`FRIENDLY_DEATH` 的 `rescue_mission`、`DRAW` 的
`lightning_strike`；"对战词条"集合登记；`ki61ii_tony`；W-04 待所有者裁定；W-03／W-02 余量按承接。
