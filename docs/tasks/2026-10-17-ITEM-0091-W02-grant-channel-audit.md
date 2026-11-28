# ITEM-0091 轮 121（W-02 授予通道 19 张「运行时接线核对」）

日期：2026-10-17
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-02**（授予通道 19 张运行时接线核对，只动执行尺、不碰编译尺工作量）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 口径

19 张＝`artifacts/sim/full-pool-20261016/clause-gap-shapes.json` 排名前 5 的「使…获得：“…”」形状
（5+4+4+3+3）。核对两件事：

1. **编译尺结构性差异**：这 19 张 `compile_effect` 全部返回 None（`strip_granted_abilities` 先剥授句）
   ⇒ 模板永远匹配不到，**不得**把它们算作编译尺工作量；
2. **运行时接线**：逐张走真实入口 `Actions.play_order`，证明授予真的生效（存储＋消费者可观测），
   或如实证明**未接线**且 fail-closed 零状态改动。

## 2. 核对结果（逐张）

**A. 已接线 9 张：运行时逐张用例全部通过**（`tools/sim/test_sim_grant_channel_19.py`）

| 卡 | 通道/planner | 最小用例的可观测结果 |
|---|---|---|
| `ats` | plan_hq_grant（阈值≥3） | 敌方总部累计受 3 伤 ⇒ 能力持有方抽 1 张（log `hq_threshold_fired`） |
| `ride_of_the_valkyries` | plan_hq_grant | 触发后能力持有方 +2 指挥点 |
| `road_to_berlin` | plan_hq_grant | 触发后「友方总部 +3 防御力」抵消本次 3 伤（HQ 回到 20） |
| `rule_the_skies` | plan_hq_grant | 触发后持有方友方空军 +1/+1 |
| `duty_is_a_mountain` | plan_grant（deathrattle_multiplier） | `granted_flags` 写入；`death_multiplier_sources` 返回该实例 |
| `greater_purpose` | plan_grant（deathrattle） | `granted_deathrattles` 写入；被授予单位死亡时抽 1 张 |
| `firewall` | plan_grant（restriction） | `has_restriction` 真；`Combat.attack(face=True)` 被拒「无法攻击敌方总部」 |
| `no_retreat` | plan_grant（restriction） | `has_restriction` 真；`Actions.retreat` 被拒「无法撤退」 |
| `retribution_j` | plan_grant（deathrattle，单体友方） | 被授予单位死亡 ⇒ 复制加入所有者手牌 |

**B. 未接线 10 张：fail-closed 且零状态改动**（逐张断言 play_order 拒绝「尚未接入」、手牌/总部/场上不变）

| 卡 | 缺什么（承接证据目标） |
|---|---|
| `island_hopping` | **本轮发现的空头**：「随机使 1 个友方单位获得 +2+2」被 `self_buff` 半编译且**需要选靶**，而阈值触发没有目标槽 ⇒ 运行时零效果。本轮收紧 `plan_hq_grant` 拒绝（见 §3） |
| `contest_doctrine` | 总部能力「友方坦克部署时，使其获得 +1+1」⇒ 缺 **HQ 能力·部署触发消费者**（`deploy_observers` 只读单位牌文） |
| `feigned_retreat` | 总部能力「友方单位部署时，抽 1 张牌」⇒ 同上 |
| `yank` | 总部能力「每回合友方首次开发时，再开发 1 张『惩戒』」⇒ 缺 **HQ 能力·开发事件消费者** |
| `front_formation` | 总部能力「友方回合开始时，受伤/加入单位/回合结束消灭」⇒ 缺 **HQ 能力·回合开始消费者＋延迟消灭** |
| `defeat_in_detail` | 单位被授予「本单位对敌方总部造成伤害时，获得 +1+1」⇒ 缺 **被授予触发能力·伤害事件消费者** |
| `seek_and_destroy` | 单位被授予「本单位攻击敌方总部后，抽 1 张牌」⇒ 缺 **被授予触发能力·攻击后消费者**（既有 `granted unit_ability` 只接光环/被动，触发型如实拒绝） |
| `frontal_defense` | 单位被授予「友方回合结束时，对所有单位造成 1 点伤害」⇒ 缺 **被授予触发能力·回合结束消费者** |
| `stealth_mission` | 单位被授予「友方回合开始时，移除本单位，获得 6 个指挥点并抽 3 张牌」⇒ 缺 **被授予触发能力·回合开始消费者** |
| `support_column` | 单位被授予「相邻陆军具有 +1 攻击力和 -1 行动花费」⇒ 缺 **相邻光环消费者**（`auras` 未接被授予的近邻光环） |

## 3. 修掉的严格性缺陷（如实、负结果）

`island_hopping` 此前被 `card_rule_channels.recognized` 认账为「已接线（授予）」，但运行时**零效果**——
这是"认账口径 > 实际执行"的假阳性。修法：`plan_hq_grant` 增加守卫——内层 `requires_target`
或属 `SINGLE_TARGET_TEMPLATES` ⇒ **如实拒绝**（阈值触发没有目标槽）。已按纪律记入
`receipt_effect_coverage.STRICTNESS_RECORDS`（`complete_delta: -1`，含原因与证据路径）。

结果：授予认账 **10→9**（与运行时核实一致）、编译 complete **1311→1310**、unmatched **218→219**、
执行尺纳入 **1337→1336**。这是"修对了"的下降，不是退回；恢复条件＝「随机友方增益执行器」接好（承接）。

## 4. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 说明 |
|---|---|---|---|
| 编译 complete | 1311 | **1310** | −1＝island_hopping 空头被如实降级 |
| 编译 partial | 24 | 24 | 不变 |
| 编译 unmatched | 218 | **219** | +1 |
| 执行 纳入 | 1337 | **1336** | −1（同一张不再计入） |
| 执行 打出即结算 | 372 | 372 | 不变 |
| 执行 部署已接线 | 217 | 217 | 不变 |
| 执行 未接线 | 410 | 410 | 不变 |
| **授予认账** | 10 | **9** | 与运行时核实一致（W-02 的核心产出） |

## 5. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile_complete/unmatched | 1311/218 → 1310/219 | island_hopping 空头降级 |
| `final_claims`/`caliber_a` complete_cards（含内联字面量） | 1337 → 1336 | 执行尺纳入 −1 |
| `wording` EXPECTED_COMPILE_GAP + 派生 `BEFORE - 228`→`- 229` | 242/228 → 243/229 | 缺口＝unmatched 219＋partial 24 |
| `test_sim_grant_consumer_audit` 授予认账 | 10 → 9 | 同上 |
| `receipt_effect_coverage.STRICTNESS_RECORDS` | 新增一条 −1 | 变严必须记账（原因/数量/证据） |

## 6. 收尾读数（R5 唯一权威）

- 套件 **247**／用例 **3,139**／零跳过／`passed=true`（轮 120 为 246／3,126）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `a2bc2e7508a049dfa6abe583603b07721714c47b36bd18f7598e1466f9e86d4d`）
- 门禁 **8/8 PASS**、回执 exit=0（纳入 1336／未接线 410／打出即结算 372／部署 217／**授予 9**）
- 全量**首跑 PASS**（本轮为核对轮，无引擎行为改动，pin 一次到位）
- 轮钟：`round 121`（见 `round_clock.py report`）

## 7. 如实记录与承接

- 本轮是**核对轮**：未新增模板、未改引擎行为；两把尺的 −1 是"假阳性被如实降级"，已记账。
- 10 张未接线卡的缺消费者已逐张写明（§2-B），责任方＝本项开发，下一步＝按"被授予触发能力消费者"
  （`event_hooks`/`turn_flow` 读 `grant_aware_text`）与"HQ 能力消费者"两族分批接，证据目标＝每卡一个
  运行时最小用例（同类本套件口径）。`island_hopping` 需先有「随机友方增益执行器」。
- 下一批按派发清单：W-03 溢出伤害族（先建有 overkill 通道）、W-04 支援阵线语义、W-05 观察者 58 张。
