# ITEM-0091 轮 143（W-02 余量：总部开发触发能力 —— yank 接通）

日期：2026-10-18 · R1–R9 · goal 轮次 23

## 1. 选型
`yank`「使友方总部获得：“每回合，友方首次开发时，再开发 1 张“惩戒”。”」——缺口：总部**开发触发**能力没有计划；
开发成功后也没有消费者派发。本轮补齐。

## 2. 交付
- `grant_ability.plan_hq_develop_grant`：**贪婪**引号正则（内层嵌套“惩戒”）解析该形状 → `hq_develop_ability`；
- `actions.play_order`：新分支把能力存 `gs.hq_abilities`（trigger=friendly_develop、once_per_turn、card_name），
  并在每次成功结算后调用 `effects_develop_event.after_resolve`；
- 新层 `effects_develop_event.py`：开发判定＝结果含 `developed` 或模板属 `develop_*` 族（**收紧**：随机加入手牌
  等不算开发）；该方**每回合首次**成功开发后把指定卡加入手牌；同名多版本取**基础 id**（`retribution` 而非
  `retribution_b…`；仍不唯一则拒绝并记 `hq_develop_ambiguous_card`）；手牌满 10 张如实拒绝；
- `turn_flow.begin`：`friendly_develop` 条目每回合重置 `fired_this_turn`；
- `card_rule_channels` 授予通道纳入新 planner；`receipt` 新增「总部开发能力已接线」并经 `check_plan`
  （缺消费者会显示"空头"）；`grant_consumer_audit` 新增契约 `hq_develop_ability`；
- 回归 `test_sim_hq_develop_ability.py` **5 项零跳过**：计划/审计、首次开发 +1 惩戒、同回合第二次不触发、
  下回合重置后再触发、两尺（通道 17）。

## 3. 两把尺
| 尺 | 轮前 → 轮后 |
|---|---|
| 编译 complete／unmatched | 1347／182 → **1348／181**（授予通道 16→17、合计 33） |
| 执行 行数 | 1376 → **1377**（「总部开发能力已接线」）；打出即结算 371／部署 217／授予 15 不变 |

## 4. 旧期望同步
final_claims（1377）、wording（PLAY_AND_RESOLVE 计数 206）、effect_level 39→**40**、
`grant_channel_19` 16/3→**17/2**、`granted_unit_ability` 解禁 yank（plan_grant 列表不含 HQ 计划，yank 由新测试覆盖）、
五个测试通道 16→17、consumer audit 保持 15/15（yank 记「总部开发能力」桶而非「授予」桶）、two batch tests
fail-closed 样本改 `front_formation`、baseline 重建。

## 5. 收尾（R5 唯一权威）
套件 **266**／用例 **3,295**／零跳过／`passed=true`；`source_unchanged=true`
（`0691a78db0eec5ae4543dbeeb7962a80daf5e920c03683d0f298e52ceee25fce`）；门禁 **8/8**；回执 exit=0
（行数 1377／打出即结算 371／未接线 395／授予 15／部署 217）；墙钟 **247.0s**；轮钟 round 143。

## 6. 口径与限制
假设：每回合首次**成功开发**触发一次；开发池沿用既有 develop 族＝卡池随机（非卡组）；同名多版本取基础 id；
非 play_order 路径（如部署触发内）的开发**未覆盖**（limitation 已写在模块 docstring）。

## 7. 下一步
W-02 余量：`front_formation`（HQ 回合开始＋加入单位＋延迟消灭）、`contest_doctrine`（卡池无 weight 字段，
需官方权重来源）；W-05 仅剩 `ki61ii_tony`；W-04 待所有者裁定。
