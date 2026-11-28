# ITEM-0091 轮 144（W-02 收官：总部回合开始能力 —— front_formation 接通）

日期：2026-10-18 · R1–R9 · goal 轮次 24

## 1. 选型
`front_formation`「使友方总部获得：“友方回合开始时，受到 1 点伤害，将 1 个‘T-34 1942’加入支援阵线。
回合结束时，将其消灭。”」——W-02 19 张核对清单的**最后一张未接线卡**（除 contest_doctrine 数据缺口外）。

## 2. 交付
- 新层 `effects_hq_turn_start.py`：`plan_inner` 解析；`apply_turn_start`（HQ 受 N 点伤害＋按名加入支援阵线，
  空位不足如实记录不生效）；`destroy_created`（回合结束只消灭本回合由该能力加入的那张）；
- `grant_ability.plan_hq_turn_start_grant`；`actions.play_order` 新分支存 `gs.hq_abilities`
  （trigger=friendly_turn_start，created 列表）；
- `turn_flow.begin` 派发回合开始效果；`turn_flow.end` 派发延迟消灭（异常均记日志不中断）；
- `effects_develop_event.resolve_named_card` **抽取共享解析器**（基础 id 规则），供本层与开发事件共用；
- 授予通道纳入 planner；receipt 新增**「总部回合开始能力已接线」**（经 `check_plan`）；
  `grant_consumer_audit` 新增契约 `hq_turn_start_ability`；
- 回归 `test_sim_hq_turn_start_ability.py` **5 项零跳过**：计划/审计、回合开始 HQ −1＋基础版 T-34 加入支援、
  回合结束只消灭它自己（不误伤同名/其它单位）、下回合再次加入、两尺（通道 18）。

## 3. 两把尺
| 尺 | 轮前 → 轮后 |
|---|---|
| 编译 complete／unmatched | 1348／181 → **1349／180**（授予通道 17→18、合计 34） |
| 执行 行数 | 1377 → **1378**；打出即结算 371／部署 217／授予 15 不变 |

## 4. 旧期望同步
final_claims 1378、wording 派生、effect_level 40→**41**、`grant_channel_19` 17/2→**18/1**、
六个测试通道 17→18、two batch fail-closed 样本改 `contest_doctrine`、baseline 重建。

## 5. 收尾（R5 唯一权威）
套件 **267**／用例 **3,300**／零跳过／`passed=true`；`source_unchanged=true`
（`39728392d8134c98ad20f2c2305cce7884ef9ea9e7ea0e988c89e4de72d21447`）；门禁 **8/8**；回执 exit=0
（行数 1378／打出即结算 371／未接线 395／授予 15／部署 217）；墙钟 **241.7s**；round 144。

## 6. 口径与限制
假设：同名多版本取基础 id（共享解析器）；「受到 1 点伤害」作用于能力持有方 HQ；加入支援阵线需空位，
无空位本次不生效（如实记录）；回合结束只消灭该能力加入的那张。限制：只覆盖 play_order 授予路径。

## 7. W-02 现状
19 张核对清单：**18 张接线**（9 原接线 + 轮 134/135/139/140/141/142/143/144 共 9 张），
仅 `contest_doctrine` 未接（主句需"阵营＋兵种＋重量"复合筛选，而卡池数据无 weight 字段，需官方权重来源
或所有者裁定）；`island_hopping` 已恢复。下一步：W-05 `ki61ii_tony`、W-04 所有者裁定、观察者/静态规则余量。
