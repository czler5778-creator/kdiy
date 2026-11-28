# ITEM-0091 轮 151（W-01：`75mm_field_artillery` 攻击时相邻敌人——半执行纠正）

日期：2026-10-18 · R1–R9 · goal 轮次 31（会话内计，上限节点）

## 1. 审计发现（轮 150 登记的"半执行审计口径"首个命中）

按"整句被子句模板认领而 receipt 记已接线/打出即结算"的审计口径扫描（子句模板 `adjacent_damage`
命中但文本并不以其自然句首开始），得到 1 张候选：

`75mm_field_artillery`「本单位攻击时，对相邻敌方目标造成 1 点伤害。」

- 官方 EN 原文：**「Enemies adjacent to target attacked by 75MM FIELD ARTILLERY are dealt 1 damage.」**
  ⇒ 结算对象是**被攻击目标的同阵线相邻敌人**（中文卡面省略了"被攻击目标的"）；
- 实测旧行为：`event_hooks.on_unit_attacks` 把整卡编译成 `adjacent_damage` 后以**无 target** 调用 ⇒
  `{'ok': False, 'reason': '该效果需要指定目标'}`，**运行时零效果**，而 receipt 仍记「攻击时已接线」
  （**认账偏乐观**，与轮 149 的 `aerosani` 同一族缺陷）。

## 2. 交付

- 新层 `effects_attack_adjacent_to_target.py`：`plan()`（整句锚定、官方 EN 原文入 `SOURCE`）＋
  `apply(actions, attacker, target)`——对被攻击目标的同阵线左右相邻敌人各造成 N；攻击总部时无"目标相邻"⇒不结算；
- `combat.attack` 攻击时结算点：新增专用派发（结果写入 `attack_adjacent_to_target`）；
- `event_hooks.on_unit_attacks`：该形状**让位**给专用派发（不再记无目标拒绝，避免双路噪音）；
- 回归 `test_sim_attack_adjacent_to_target.py` **6 项零跳过**：计划与 EN 原文、目标左右相邻各受 1、
  **攻击者相邻友军不受影响**、攻击总部不结算、无相邻敌人零改动、通用攻击时执行器让位（无拒绝日志）。

## 3. 两把尺

| 尺 | 轮前 → 轮后 |
|---|---|
| 编译 complete／partial／unmatched | 1352／24／177 **不变**（该卡仍算 complete；`by_template` 由 `adjacent_damage` 1→0、新专用层计入） |
| 执行 行数／打出即结算／部署／授予 | 1382／371／218／15 **均不变**（修的是同一张卡的执行正确性，非认账行数） |

## 4. 收尾（R5 唯一权威）

- 套件 **274**／用例 **3,336**／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `03072a40afff85232aac658755fe05df7bfe594a8d827e3905c1b37098ce9fef`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1382／打出即结算 371／未接线 395／授予 15／部署 218）
- 全量墙钟 **212.3s**，**首跑即绿**；轮钟 round 151

## 5. 下一步（审计口径延续）
继续按同一"半执行/认账偏乐观"口径扩面：候选判据＝编译模板为**子句型**（adjacent_damage／damage_hq／draw 等）
而文本以其自然句首之外的成分开头、或通用执行器无 target 槽却声明 `requires_target`。先出清单、逐卡给正反例。
W-05 仅剩 `ki61ii_tony`（语义待官方依据/所有者裁定）；W-04 待所有者裁定。
