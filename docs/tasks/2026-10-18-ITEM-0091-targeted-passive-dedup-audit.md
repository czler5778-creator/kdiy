# ITEM-0091 轮 150（专项复核：`targeted_passives` "目标存活时二次弃牌"疑点——结论：非缺陷）

日期：2026-10-18 · R1–R9 · goal 轮次 30（会话内计）

## 1. 复核对象（轮 149 登记的疑点）

轮 149 在修正 `test_sim_targeted_passive` 时观察到：目标**存活**时敌方弃牌 +2（预期 +1），怀疑
`targeted_passives` 在攻击路径触发两次（`actions.play_order` 指向 / `combat.attack` 攻击两判定点重复）。

## 2. 复核方法与结论

- 读判定点：`targeted_passives.on_targeted` 只在两处调用——`actions.play_order`（指向）与 `combat.attack`
  （攻击）；每次调用都写 `targeted_passive` 日志，**日志条数即触发次数**；
- 复现场景（`decoy_tactics` 授予 `t34_1942` 伏击+冲击后，敌方 `irish_guards` 攻击该单位）实测：
  - `targeted_passive` 日志**只有 1 条**（`mode='attack'`）⇒ **判定点没有重复派发**；
  - 弃牌 +2 的真实构成＝**被动弃 1 张**（`enemy_discard` 日志：`air_superiority`）＋
    **攻击者被伏击消灭后其单位牌进入弃牌堆**（`irish_guards`）——`decoy_tactics` 同时授予**伏击**，
    伏击取消对战伤害（目标 `damage=0`）并消灭攻击者（本卡 4 防）；
- ⇒ 轮 149 的"+2"是**场景构成解释**，不是二次触发；`targeted_passives` 无需去重改动。

## 3. 交付

- `test_sim_targeted_passive.py` 新增 **1 项专项回归** `test_passive_fires_exactly_once_when_target_survives`：
  断言 `targeted_passive` 日志恰 1 条、目标 `damage==0`（伏击取消）、弃牌 +2 且其中含**被伏击消灭的攻击者**单位牌；
- 同一文件顶部注释把轮 149 的"疑点"改写为**复核结论**（保留历史来龙去脉，不静默删改）。

## 4. 两把尺

| 尺 | 轮前 → 轮后 |
|---|---|
| 编译 complete／partial／unmatched | 1352／24／177 **不变**（本轮只复核＋测试，不动模板/引擎） |
| 执行 行数／打出即结算／部署／授予 | 1382／371／218／15 **均不变** |

## 5. 收尾（R5 唯一权威）

- 套件 **273**／用例 **3,330**（+1 专项）／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `d47017bdb53841a0b833a35755bd6229b95498f682ea665bedd0359ac653ba17`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1382／打出即结算 371／未接线 395／授予 15／部署 218）
- 全量墙钟 **213.0s**，**首跑即绿**；轮钟 round 150

## 6. 下一步
W-05 仅剩 `ki61ii_tony`（语义待官方依据/所有者裁定）；W-04 待所有者裁定；
其余 W-01 族与派发清单尾项（REMOVE-LAYER 等承接）按序推进；"或总部"清单已无剩余（2/2）。
