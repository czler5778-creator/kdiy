# 全伤害卡统一模型 Phase 1

状态：**preview_only；未写回**（2026-12-01）

## 覆盖

```text
伤害文本卡：306
已建模：159
按触发/条件给单次值：27
  per_trigger：23
  conditional_value：4
待补：
  random variable：5
  conditional/variable/target：45
  not a damage instance：70
```

固定范围：

```text
single_unit 47
single_target 40
all_units 8
all_targets 14
hq 58
```

## 模型

```text
单位 HP 分布：442 个副本
单位价值：6.3
单位伤害价值：1.0/点
期望单位数：3.25
最大单位数：9
总部权重：>10 0.7 / 6-10 1.0 / ≤5 2.5
总部血量分布：20/15/10/5/1 = .25/.30/.25/.15/.05
随机分配：总伤害按 1+3.25 个目标均分（期望），floor 0，ceiling 全打总部
```

## 样例

| 卡 | 范围 | 伤害 | floor | expected | ceiling |
|---|---|---:|---:|---:|---:|
| 曼哈顿计划 | all_targets | 6 | 4.2 | 27.085 | 71.590 |
| 战略重心 | all_type_choice | 5 | 0 | 15.825 | 43.824 |
| 地毯式轰炸 | all_units | 3 | 0 | 16.568 | 45.882 |
| 交叉火力 | all_units | 1 | 0 | 6.563 | 18.173 |
| 斯大林管风琴 | random_all_targets | 8 | 0 | 10.905 | 17.0 |
| 空中闪击 | hq | 3 | 2.1 | 3.155 | 7.5 |
| KM 俾斯麦号 | hq | 8 | 5.6 | 8.85 | 17.0 |

## 一致性问题已消除一部分

- 曼哈顿、地毯式轰炸、交叉火力现在都用同一套 HP/目标数/总部权重；
- 战略重心按“陆军 78.5% / 空军 21.5%”取较多的一侧，expected 15.825；
- 扩展了“对 1 个敌方空军/陆军/坦克/阵线单位”和“对前线所有单位”等直接范围；
- 触发/条件卡现在给出**单次触发值**，不假设触发频率：
  - `fw_190_f9`：条件满足时 4 总部伤害 → 4.165
  - `air_defense`：单位攻击时 3 伤害 → 5.098
  - `125th_rifle`：敌方抽牌触发总部 1 伤害 → 1.135
- 定向补丁：A6M2 部署 1 伤害、气动雪橇双目标 2 伤害、新发田总部 1 点按触发值；
- 伤害修正/自伤/触发效果共 70 张已排除出独立伤害实例；
- 目标不明确的 8 张已按全单位/相邻双目标建模：炮击、海军行动、大混战、兵临城下、战略轰炸、苏拉日之门、步履薄冰、枪林弹雨；
- 54 张预览的 pending 依赖只剩 `yank`（本身因重复开发未定价），其余 53 张的伤害依赖已闭合。
- 随机变量伤害（信浓、终焉之行等）仍显式 pending；
- 46 张是伤害修正/自伤，不是独立伤害实例，已单独分类。

## 合并变量情景

```text
variable_scenario：31
conditional_pending：14
random_pending：5
```

合并后总账：

```text
modeled 159 + per_trigger 23 + conditional 4 + variable 31
+ pending 14 + random 5 + non-damage 70 = 306
```

54 张预览的 damage lookup 已扩到 116 张 order 卡。

## 下一步

1. `all_type_choice`：陆军/空军筛选；
2. 条件伤害语法：`若…`、`等同于…`、`双倍`、`攻击时`；
3. 重算 54 张三值，接入统一 damage lookup；
4. 只读验证后再谈写回。

## 证据

```text
artifacts/card-analysis/damage-card-model-merged-20261201.json
SHA-256：a5dd684a431a67f183a50d63a2e251c925aaef660a5868154b0285e6f5985cf6
```
