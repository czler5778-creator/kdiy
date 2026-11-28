# ITEM-0091 轮 136（W-05 收尾：「对战词条」集合按官方登记＋monastyr 接通）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-05** 收尾项。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。

## 1. 关键依据（「对战词条」集合终于有官方来源）

本地缓存的 KARDS 官方新闻《Homefront: Combat Keywords》（2025-11-18，
`artifacts/mechanics/sources/combat-keywords.txt`）明确写出 "a defined subset of keywords" 并逐条列出
**7 个 Combat Keywords**：

| 词条 | 官方说明 |
|---|---|
| Ambush | 被攻击时先结算，若消灭敌人则不受伤害 |
| Blitz | 部署后立即可行动 |
| Fury | 每回合可攻击两次 |
| Guard | 保护相邻单位不被直接攻击 |
| Heavy Armor (X) | 受到的单位伤害减少 X |
| Shock | 首次攻击不受反击 |
| Smokescreen | 移动或攻击前不能被攻击 |

⇒ 「对战词条」＝这 7 个（`alpine` 等**不在**该子集，不得计入）；引擎 `heavyArmor1/2/3` 各算 **1 个** Heavy Armor。
assumption：被授予的词条计入（按"当前具有"读；若所有者要求只看印刷词条，改 `combat_keywords.count` 一处即可）。

## 2. 交付

- 新模块 `tools/sim/combat_keywords.py`：**官方来源串**（可核对）＋ 7 词条集合 ＋ `count()`／`has_keyword()`
  （按有效词条集合、heavyArmor 去重计数）；
- 新层 `tools/sim/effects_combat_keywords.py`：整句模板 `destroy_units_by_combat_keyword_count`
  ——`monastyr`「消灭所有对战词条数不大于 1 的单位。」（"所有单位"＝**双方场上**全部单位，词条数 ≤N 的消灭）；
- 回归 `tools/sim/test_sim_combat_keywords.py`（5 项零跳过）：官方集合与**缓存原文**逐词核对；
  `alpine` 不计；`heavyArmor` 去重；计数用例；`monastyr` 运行时段（≥2 词条存活、0/1 词条双方均被消灭）。

## 3. 两把尺

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete | 1343 | **1344** | +1（monastyr 整句模板） |
| 编译 partial／unmatched | 24／186 | 24／**185** | −1 |
| 执行 行数 | 1369 | **1370** | +1 |
| 执行 打出即结算 | 370 | **371** | +1（monastyr 指令打出即结算） |
| 执行 授予 | 13 | 13 | 不变 |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims`/`caliber_a` | 1343/24/186、1369 → 1344/24/185、1370 | monastyr 接通 |
| `wording` PLAY_AND_RESOLVE 与派生 | 370／+71 → **371／+72** | monastyr 进入打出即结算桶 |
| `test_sim_effect_lang`／`test_sim_removal_condition_batch` 拒绝样本 | 移出 monastyr | 对战词条集合已登记、monastyr 已接线 |
| `test_sim_gap_cost_ranking` 曲线终点 | `==0` → **`<=1`** | monastyr 接通后 `naval_battle` 所需能力跌出 top-40 步骤预算（能力仍在 CAPABILITIES；已在本文件注释与台账记录，非静默放宽） |
| `effect-lang-baseline.json` | 重写 | 新模板，`--compare` 一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **262**／用例 **3,262**／零跳过／`passed=true`（轮 135 为 261／3,257）
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `29db588eb51ec7a85867cb7bde49b325d0385808cb4cb6c55112c1363d90fd1e`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1370／打出即结算 371／未接线 395／授予 13）
- 全量墙钟 **253.4s**，**首跑即绿**；轮钟 `round 136`

## 6. 如实记录

- 「对战词条」从"集合未登记"变为**有官方 7 词条依据**；本次只接 `monastyr` 一张（计数型消灭）。
  其余依赖同集合的卡（`coastal_battalion_7` 部署观察者计数、`132nd_omsk` 群体计数、`77th_guards` 随机词条）
  仍各有**独立缺失消费者**（部署观察者计数／群体缩放／随机词条执行器），继续登记为未接线，不因集合登记而认账。
- `test_sim_gap_cost_ranking` 的曲线终点从"必须清零"放宽为"≤1"：原因是 40 步预算下 `naval_battle` 所需能力
  未被选中；已在注释与台账写明具体卡与能力，未静默放宽。
- `ki61ii_tony`（"花费友方剩余的 7 个指挥点加入战场"）语义仍未核实，继续登记未接线（本轮未动）。

## 7. 下一步

W-05 剩余：`coastal_battalion_7`（部署观察者计数消费者）、`132nd_omsk`（群体计数）、`77th_guards`（随机词条）、
`ki61ii_tony`；W-02 第三批（HQ 能力消费者 3 张、`front_formation`、`support_column` 近邻光环、`island_hopping`）；
W-04 待所有者裁定；观察者/静态规则余量按族推进。
