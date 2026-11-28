# ITEM-0091 轮 145（W-02 收官 + 所有者裁定 R31：contest_doctrine；W-05 观察者余量：admiral_yamamoto）

日期：2026-10-18 · R1–R9 · goal 轮次 25

## 0. 所有者裁定 R31（本轮依据，原文照录）

> 「德国轻型坦克是花费1-3k的坦克，中或重型是4k及以上」

⇒ 重量**按费用判定**：轻型＝费用 1–3；中型/重型＝费用 ≥4。此前 `contest_doctrine` 因"卡池数据集无 weight
字段"保持未接线；该裁定给出用费用替代的官方口径，缺口解除。

## 1. contest_doctrine（W-02 最后一张 → 19/19 接线）

`contest_doctrine`「开发 1 张德国中型或重型坦克。使友方总部获得：“友方坦克部署时，使其获得 +1+1。”」
- 新层 `effects_develop_weight.py`：整句模板 `develop_weight_filtered`（阵营＋兵种＋费用区间；随机展示 3 张、
  必须显式 choice，与既有 develop 族同口径；裁定未覆盖的「轻型或中型」等组合**整体拒绝**）；
- `actions.play_order`：pwh 主句编译路径成功后，**也会挂总部能力授予句**（新增通用 `_apply_hq_grant_tail`；
  与整卡编译不出路径的三个分支共用 `gs.hq_abilities` 存储，不双挂）；
- receipt：编译路径识别"主句可编译＋总部能力授予句" ⇒ 「总部部署能力已接线」；
- 回归 `test_sim_contest_doctrine.py` **6 项零跳过**（裁定费用映射、解析、主句编译＋计划、运行时开发池全部为
  德国坦克且费用 ≥4、坦克部署 +1/+1／步兵不受影响、两尺通道 19）。

## 2. admiral_yamamoto（W-05 观察者/静态余量）

`admiral_yamamoto`「本回合，所有友方空军具有 +1 攻击力和闪击。」
- 新层 `effects_turn_friendly_air.py`：空军＝引擎 `fighter`/`bomber`（修正了初版误写 `aircraft` 的零命中）；
  +N 走**实例临时账** `temporary_buffs`（回合结束 `expire_temporary_buffs` 回收）；
  闪击写 `granted_keywords` 并登记 `gs.turn_granted_keywords`，`turn_flow.end` 移除（印刷已有闪击者不登记）；
- 回归 `test_sim_turn_friendly_air.py` **4 项零跳过**（编译＋receipt、空军 +1 攻击＋闪击、回合结束归还/移除、
  无空军零改动）。

## 3. 两把尺

| 尺 | 轮前 → 轮后 |
|---|---|
| 编译 complete／unmatched | 1349／180 → **1351／178**（+2：两张各一模板；授予通道 18→**19**、合计 35） |
| 执行 行数 | 1378 → **1380**（两张各一状态行）；打出即结算 371／部署 217／授予 15 不变 |

## 4. 旧期望同步
final_claims 1380、wording 派生、`grant_channel_19` 18/1→**19/0**、七个测试通道 18→19、
`test_sim_hq_deploy_ability` 的"contest 因主句不可编译而拒绝"改为"已由 R31 接受"（旧断言失效，如实替换）、
effect_level 保持 41（contest 走编译路径、首句有落点，本档实测不增）、baseline 重建。

## 5. 收尾（R5 唯一权威）
套件 **269**／用例 **3,310**／零跳过／`passed=true`；`source_unchanged=true`
（`f67d94ff0d94d42ef9c74f574e6b9992cf24f37aedf36c1443d72669d0b05d14`）；门禁 **8/8**；回执 exit=0
（行数 1380／打出即结算 371／未接线 395／授予 15／部署 217）；墙钟 **236.6s**；round 145。

## 6. 状态与下一步
**W-02 19 张核对清单全部接线（19/19）**。剩余：W-05 `ki61ii_tony`（语义待官方依据/所有者裁定）；
W-04 待所有者裁定；观察者/静态规则余量（`savoia_cavalleria`「也算作是坦克」等静态规则改写点）、
W-01 `p40_kittyhawk`。**裁定登记**：R31 原文已写入本文件并落到实现 assumption；下一步建议由 ITEM-0017
裁定库入口（`artifacts/sim/owner-rulings-*/rulings.json` + current_rules 视图）机读登记 R31，避免只在
任务文档里存在（已列入 next_action）。
