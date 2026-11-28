# ITEM-0091 轮 148（W-01 余量：`p40_kittyhawk` 部署选靶「陆军或总部」）

日期：2026-10-18 · R1–R9 · goal 轮次 28

## 1. 选型与选靶约定

`p40_kittyhawk`「部署：对 1 个敌方陆军或总部造成 2 点伤害。」——W-01 余量：部署效果的**选靶族**
此前没有"单位或总部"混合目标的模板与约定。

本轮确立并实现（assumption 已写入模块）：
- 目标由玩家随 `deploy` 事件传入（`event.data['target']`，模板声明 `player_target=True`）；
- **总部目标沿用引擎既有 `'HQ'` 哨兵**（与 `combat` 的 `target='HQ'` 同口径）→ `damage.damage_hq` 结算；
- 单位目标必须是**敌方陆军**（infantry/tank/artillery；空军不算"陆军"）；
- 未给目标 ⇒ 如实拒绝、零状态改动（不猜选哪个）。

## 2. 交付

- 新层 `effects_damage_ground_or_hq.py`：整句模板 `damage_ground_or_hq`（含 `部署：` 前缀可选）；
- 回归 `test_sim_deploy_ground_or_hq.py` **6 项零跳过**：编译＋`player_target`；HQ 目标 −2；陆军单位 −2；
  空军目标拒绝；无目标拒绝且敌方 HQ/单位零改动；receipt「部署已接线」。

## 3. 两把尺

| 尺 | 轮前 → 轮后 |
|---|---|
| 编译 complete／partial／unmatched | 1351／24／178 → **1352／24／177**（+1 模板） |
| 执行 行数 | 1381 → **1382**；**部署已接线 217→218** |
| deploy 守卫 supported／unsupported／own_blocked | 546／464／413 → **547／463／412**（本卡由不可出场转可出场；守恒 51） |
| 打出即结算／授予 | 371／15 不变 |

## 4. 旧期望同步
`test_sim_deploy_action_adversarial` 三数 546/464/413→**547/463/412**（一次读数实测，守恒 463−412=51）；
`test_sim_machine_move_derivation`／`final_claims` 被类型拒的卡数 181→**182**
（sync_failed_pins 固定点收敛）；baseline 重建。

## 5. 收尾（R5 唯一权威）

- 套件 **272**／用例 **3,324**／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `db029fd30604f91d5f14f66632b52e97e57d76736ce2ae23e84a147e0df0a5de`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1382／打出即结算 371／未接线 395／授予 15／部署 218）
- 全量墙钟 **212.3s**，**首跑即绿**；轮钟 round 148

## 6. 下一步
W-05 仅剩 `ki61ii_tony`（语义待官方依据/所有者裁定）；W-04 待所有者裁定；
其余"单位或总部"混合选靶部署卡可按本模板口径并行接线（需先列清单）；W-01 其余族与清单尾项继续。
