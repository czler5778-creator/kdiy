# ITEM-0091 轮 147（W-05 静态余量：`savoia_cavalleria`「也算作是坦克。」）

日期：2026-10-18 · R1–R9 · goal 轮次 27

## 1. 选型与口径

`savoia_cavalleria`（意大利步兵 1 费）「也算作是坦克。」——静态类型改写，此前无任何消费者。
实现为**实例级**类型改写（原始兵种仍是步兵）：

- 新层 `static_type_rewrite.py`：`EXTRA_TYPES` 表（savoia → ('tank',)）、`effective_type()`、`matches_type()`；
- 已接线消费者（均有测试）：`effect_lang._filter_ok`（消灭/压制等筛选词）、
  `effect_lang._damage_typed`（"对 1 个敌方坦克造成伤害"）、`auras._matches`（"友方坦克"光环兵种过滤）；
- **未覆盖（limitation，如实固化进测试）**：按**卡池记录**（`catalog.cards[type]`）做的池级筛选
  （开发/搜索/洗入等）不识别该改写——那些入口没有实例；若所有者要求池级也生效，需另设卡级覆盖表并逐入口接。

## 2. 实现中发现并修掉的两处口径问题

1. `receipt` 的**多触发降级扫描**会把"静态声明句"（无触发面）误降级为「缺接线（多触发）」——
   已显式豁免 `静态类型改写已接线` 行（豁免只允许静态声明句，不得放触发句）；
2. `test_sim_multi_trigger_adversarial` 的独立复算与"不得漏判"断言必须同口径：复算排除该状态、
   漏判名单显式登记 `{'savoia_cavalleria'}`（注释写明只允许静态声明句）。

## 3. 两把尺

| 尺 | 轮前 → 轮后 |
|---|---|
| 编译 complete／partial／unmatched | 1351／24／178 **不变**（静态规则不走模板） |
| 执行 行数 | 1380 → **1381**（「静态类型改写已接线」） |
| deploy 守卫 supported／unsupported／own_blocked | 545／465／414 → **546／464／413**（本卡由"不可出场"转可出场；守恒 51 不变） |
| 打出即结算／部署／授予 | 371／217／15 不变 |

## 4. 旧期望同步
`test_sim_deploy_action_adversarial` 三数 545/465/414→**546/464/413**（一次读数实测，守恒 51）；
`test_sim_machine_move_derivation`／`final_claims` 移动可出牌数 364→**365**（sync_failed_pins 固定点收敛）；
`test_sim_multi_trigger_adversarial` 复算与漏判名单同口径修正（见 §2）；新套件
`test_sim_static_type_rewrite.py` **5 项零跳过**（类型映射、光环 `_matches`、定向伤害按坦克、池级 limitation 固化、
receipt 状态）；baseline 重建。

## 5. 收尾（R5 唯一权威）

- 套件 **271**／用例 **3,318**／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `9ffab12ee45deed6780792cea4540237d6574df2ce321306f339a5658c12df49`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1381／打出即结算 371／未接线 395／授予 15／部署 217）
- 全量墙钟 **212.5s**；轮钟 round 147
- **如实记录首跑失败**：第一遍全量唯一失败 `deploy_action_adversarial` supported 546 != 545＝旧 pin（本卡转可出场的
  必然结果）；核对守恒（464−413=51）后同步，第二遍为权威读数；两次全量之间无引擎改动。

## 6. 下一步
W-05 仅剩 `ki61ii_tony`（语义待官方依据/所有者裁定）；W-04 待所有者裁定；
其余静态改写（若有第二张"也算作"）按同一实例级口径扩展；W-01 `p40_kittyhawk` 与派发清单尾项。
