# ITEM-0091 轮 133（W-03 溢出伤害族余量第二批：turn-scoped 溢出能力授予 2 张）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-03**（溢出伤害族余量）。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 选型：第 2 批「本回合授予」（2 张）

| 卡 | 牌文 | 语义 |
|---|---|---|
| `turning_point` | 本回合，使所有友方 T-34 的行动花费为 0，其攻击造成的溢出伤害转移到敌方总部。 | 群体行动费归零＋溢出能力授予（直到回合结束） |
| `ura` | 本回合，使所有友方苏联单位具有 +3 攻击力，溢出的伤害会转移到敌方总部。 | 群体 +3 攻击＋溢出能力授予（直到回合结束） |

**阻塞点**：`overkill_rule.has_overkill` 只认**印刷牌文**（`attack_kill_overkill_to_hq`），没有"临时授予"通道；
两张指令因此停在"触发已归类但未接线"。

## 2. 交付

### 2.1 `overkill_rule` 扩展（临时授予通道）
- `grant_overflow(gs, inst)`：写入 `gs.turn_overflow_to_hq`（**按回合号自键**，回合号一变即失效，不需清零）；
- `granted_overflow(gs, inst)`：读取当前回合是否被授予；
- `has_overkill(facts, inst, gs=None)`：印刷牌文 **或** 当回合授予 ⇒ True；
- `on_attack_kill` 传 `gs`（唯一派发点不变，仍由 `combat.attack` 调用）。

### 2.2 新层 `tools/sim/effects_turn_overflow_grant.py`（2 条整句模板）
- `turning_point`：「所有友方 T-34」＝**名称以 `T-34` 开头**的己方场上单位（含 `T-34-76 PL`、不含 `OT-34`）；
  逐个 `action_cost_auras.mark_action_cost_zero`（回合号自键）＋`overkill_rule.grant_overflow`；
- `ura`：「所有友方苏联单位」＝`faction == 'Soviet'` 的己方场上单位；逐个 `attack_delta += 3`＋
  临时增益账本（回合结束由 `expire_temporary_buffs` 归还）＋`grant_overflow`。

### 2.3 receipt 新状态
`溢出授予已接线`（`turning_point`／`ura`）。

### 2.4 回归 `tools/sim/test_sim_turn_overflow_grant.py`（8 项零跳过）
编译 2 模板（无目标）；执行尺状态；`turning_point`：只有 T-34 行动费归零＋获溢出、非 T-34 两者皆无、
攻击消灭溢出 4 → 敌方总部 20→16、回合结束两者都到期；`ura`：苏联单位 +3（T-34 5→8、 infantry 1→4）＋获溢出、
非苏联单位不变、回合结束攻击与溢出都到期；无匹配单位时为零改动空操作。

## 3. 两把尺（分开报）

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1337 | **1339** | +2（两模板） |
| 编译 partial | 24 | 24 | 不变 |
| 编译 unmatched | 192 | **190** | −2 |
| 编译 by-channel | 25 | 25 | 不变（本轮走模板，不走通道） |
| 执行 行数 | 1363 | **1365** | +2 |
| 执行 溢出授予已接线 | 0 | **2** | 新状态 |
| 执行 触发已归类但未接线 | 395 | 395 | 不变（两卡原行不在该桶，实测以回执为准） |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims` compile 三档与 complete_cards | 1337/24/192、1363 → 1339/24/190、1365 | 两卡编译并纳入执行尺 |
| `caliber_a` ROWS | 1363 → 1365 | 同上 |
| `wording` compile_gap 与派生 | 由工具同步 | 缺口＝190+24 |
| `test_sim_gap_cost_ranking` 可降级缺口数 | 15 → **13** | `turning_point`／`ura` 接通后不再是"有意拒绝-需依据"缺口 |
| `effect-lang-baseline.json` | 重写 | 两新模板，`--compare` 一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **259**／用例 **3,240**／零跳过／`passed=true`（轮 132 为 258／3,232）
- `source_unchanged=true`（最终树 `tools/sim/*.py` 源码哈希 `9c3631ed4b2719476d8cbf27e20b1e48af6170f0cd98653b21623ac9eb929643`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1365／打出即结算 370／未接线 395／溢出授予 2）
- 全量墙钟 **208.5s**（常规区间），**首跑即绿**
- 轮钟：`round 133`（见 `round_clock.py report`）

## 6. 如实记录

- 「所有友方 T-34」的口径用**名称前缀**（含 `T-34-76 PL`、不含 `OT-34`）——牌文只写 T-34，这是必要解释，
  已写进模板 assumption；若所有者给出其它口径（如只认苏联籍 T-34），改 `_t34` 一处即可。
- 授予通道用`gs.turn_overflow_to_hq` 按回合自键，**不依赖清理函数**（回合号变化即失效）；测试显式验证回合
  结束到期（费用归零、攻击加成、溢出能力三者同时到期）。
- 本轮 `test_sim_turn_overflow_grant` 首次运行踩到**循环导入**（先 import `action_cost_auras` 会与其层模块
  `effects_action_cost_aura` 互引）——已在测试里改为先 import `effect_lang` 并注明原因。

## 7. 下一步

W-03 已完成（含此前 2 张攻击溢出、3 张指令溢出、2 张授予）；后续：W-02 授予余量 10 张、W-05 收尾
（"对战词条"集合登记、`ki61ii_tony`）；W-04 待所有者裁定 `ITEM-0091-AIR-GROUND-BASELINE`。
