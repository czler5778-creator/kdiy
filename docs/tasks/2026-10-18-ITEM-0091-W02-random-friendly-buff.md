# ITEM-0091 轮 141（W-02 余量：随机友方增益执行器 —— island_hopping 恢复接线）

日期：2026-10-18
派发依据：`docs/tasks/2026-10-17-ITEM-0091-续作派发清单.md` 阶段 A 的 **W-02** 余量。
轮次协议：`docs/rules/ITEM-0091-轮次施工协议.md`（R1–R9）。goal 轮次 21。

## 1. 选型与依据

`island_hopping`「使敌方总部获得：“每回合，累计受到的伤害不小于 3 时，随机使 1 个友方单位获得 +2+2。”」
—— 轮 121 因"阈值触发没有目标槽、内层需要选靶"把它**如实降级**为未接线，并把恢复条件写成
"随机友方增益执行器接好"。本轮的正是补这个执行器（**恢复**，不是新认账）。

## 2. 交付

- 新层 `effects_random_friendly_buff.py`：`plan_inner()` 识别「随机使 N 个友方单位获得 +A+A」（只接 N=1 实测形状）；
  `apply()` 从**持有该能力一方**场上友方单位中均匀随机选 1 个，+A/+A（引擎种子化 RNG，同种子可复现）；
  空场 ⇒ 零改动 `applied=0` 并记日志；
- `grant_ability.plan_hq_grant`：阈值内层若是该形状 ⇒ 返回 `body_plan`（不再整体拒绝）；
- `damage.damage_hq` 阈值触发：有 `body_plan` 时交执行器结算（不再依赖"内层可编译成自足模板"）；
- `actions.play_order` 的 `hq_damage_threshold` 存储保留 `body_plan`；
- `receipt_effect_coverage.STRICTNESS_RECORDS` 新增**归还记录**（`complete_delta: +1`，写明恢复条件与证据）；
- 回归 `tools/sim/test_sim_hq_random_buff.py` **5 项零跳过**：计划形状（多目标仍拒绝）、阈值计划带 body_plan、
  运行时未达阈值不触发 / 达 3 触发 +2/+2、空场零改动、两尺（授予状态＋授予通道 15）。

## 3. 两把尺

| 尺 | 轮前 | 轮后 | 变化 |
|---|---|---|---|
| 编译 complete／partial／unmatched | 1345／24／184 | **1346／24／183** | +1／−1（授予通道 14→15，通道合计 31） |
| 执行 行数 | 1374 | **1375** | +1（island_hopping 恢复「卡片规则已接线（授予）」） |
| 执行 打出即结算／部署／授予 | 371／217／13 | 371／217／**14** | 授予 +1（与运行时核实一致） |

## 4. 旧期望同步（逐条理由）

| 位置 | 旧 → 新 | 理由 |
|---|---|---|
| `final_claims`／`caliber_a` | 1345/24/184、1374 → 1346/24/183、1375 | 恢复认账＋新行 |
| `wording` compile_gap 与派生 | 由工具同步 | 缺口＝183+24 |
| `test_sim_grant_channel_19` WIRED/UNWIRED | 14/5 → **15/4** | island_hopping 运行时核实恢复 |
| 三个 grant 测试的授予通道数 | 14 → **15** | 同上 |
| `test_sim_grant_consumer_audit` 授予数 | 13 → **14** | 同上（AST 契约通过） |
| `test_sim_grant_channel_19::test_hq_grant_refuses_target_requiring_inner` | 断言 island 拒绝 → **改为合成"需玩家选靶"内层仍拒绝＋island 现在带 body_plan** | 恢复后旧断言失效；fail-closed 守卫改用合成样本继续守 |
| `effect-lang-baseline.json` | 重写 | 无模板集合变化，`--compare` 一致 |

## 5. 收尾读数（R5 唯一权威）

- 套件 **264**／用例 **3,285**／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `ef309f73ce25c0d3ce2b3ee20f9f44f896608b821a5f088910b2aeaa2ccb84d4`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1375／打出即结算 371／未接线 395／授予 14／部署 217）
- 全量墙钟 **241.2s**，**首跑即绿**；轮钟 `round 141`

## 6. 如实记录

- 本卡是**恢复**而非新接线：轮 121 的严格化记录仍在（`-1`），本轮新增对应归还记录（`+1`），两笔并存可追溯。
- 随机口径（assumption）：从持有方场上友方单位**均匀随机**选 1（同种子可复现）；空场零改动；多目标形状不猜。
- `contest_doctrine` 仍未接：其主句「开发 1 张德国中型或重型坦克」需要"阵营＋兵种＋重量"复合筛选原语——经查
  卡池数据**没有 weight 字段**（`facts`/`raw` 均无），无法忠实实现重量筛选，保留未接线并登记。

## 7. 下一步

W-02 余量：`yank`（开发事件消费者）、`front_formation`（HQ 回合开始＋延迟消灭）、`support_column`
（被授予近邻光环）、`contest_doctrine`（需卡池 weight 数据的官方来源，否则留缺口）；W-05 仅剩 `ki61ii_tony`；
W-04 待所有者裁定。
