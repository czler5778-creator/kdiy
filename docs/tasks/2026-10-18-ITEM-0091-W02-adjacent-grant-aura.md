# ITEM-0091 轮 142（W-02 余量：被授予的相邻光环 —— support_column 接通）

日期：2026-10-18 · 轮次协议 R1–R9 · goal 轮次 22

## 1. 选型
`support_column`「使 1 个单位获得：“相邻陆军具有 +1 攻击力和 -1 行动花费。”」——轮 34 曾把 `auras`
切到 grant-aware 以图看见被授予光环但**回退**，轮 121 登记为"缺相邻光环消费者"。本层补消费者。

## 2. 交付
- 新层 `effects_adjacent_grant.py`：`plan_inner` 识别该形状；`grants(gs, inst)`＝目标实例**相邻来源**
  （同阵线 index ±1、来源为陆军 tank/infantry/artillery、且持有该授予片段）的计划列表；
  `attack_bonus`／`op_cost_bonus` 读取时累加；
- `auras.attack_delta`／`op_cost_delta`：加 `_adjacent_granted`（失败安全，异常返回 0；`op_cost_delta`
  同时把来源实例补进 `sources` 供核对）；
- `grant_ability`：新增任意单位单目标形式 `GRANT_ANY_UNIT_RE`（「使 1 个单位获得：…」，目标由调用方显式给出）
  ＋ `plan_grant` 对相邻光环返回 `shape='adjacent_aura'`；
- `grant_consumer_audit`：新增 AST 契约 `unit_ability_adjacent_aura`（读 `_plan_for` 的 `granted_ability_text`）
  ＋按 shape 校验；
- 回归 `test_sim_adjacent_grant_aura.py` **5 项零跳过**：计划与审计、内层形状、相邻单位 +1 攻击/-1 行动费、
  不作用于来源自身、非相邻不受影响、两尺（授予状态＋通道 16）。

## 3. 两把尺
| 尺 | 轮前 → 轮后 |
|---|---|
| 编译 complete／unmatched | 1346／183 → **1347／182**（授予通道 15→16、合计 32） |
| 执行 行数 | 1375 → **1376**；打出即结算 371／部署 217 不变；授予 14→**15** |

## 4. 旧期望同步
final_claims/caliber_a（1347/24/182、1376）、wording 派生、`grant_channel_19` 15/4→**16/3**、
`granted_unit_ability` 解禁 support_column、`grant_trigger_batch`／`grant_turn_batch` 通道 15→16 且
REFUSED 移出 support_column（fail-closed 样本改用 yank）、两个 hq 测试通道 15→16、`grant_consumer_audit`
14→15、baseline 重建。

## 5. 收尾（R5 唯一权威）
套件 **265**／用例 **3,290**／零跳过／`passed=true`；`source_unchanged=true`
（`9147112dcbeaa2762422005d26ef304e86de138688d1d3027a5fb85aef58be8b`）；门禁 **8/8**；回执 exit=0
（行数 1376／打出即结算 371／未接线 395／授予 15／部署 217）；墙钟 **246.0s**；轮钟 round 142。
**如实记录首跑失败**：第一次全量两个套件红（REFUSED 样本仍含 support_column＝旧 pin），核对后同步，
第二遍为权威读数；两次全量之间无引擎改动。

## 6. 口径（assumption）
相邻＝同一阵线紧邻格（index ±1，与既有 adjacent 计数同口径）；陆军＝tank/infantry/artillery；
光环不作用于来源自身；双方单位均可作来源（牌文"相邻陆军"无限定，未核实）。

## 7. 下一步
W-02 余量：`yank`（开发事件消费者）、`front_formation`（HQ 回合开始＋延迟消灭）、`contest_doctrine`
（卡池无 weight 字段，需官方权重来源）；W-05 仅剩 `ki61ii_tony`；W-04 待所有者裁定。
