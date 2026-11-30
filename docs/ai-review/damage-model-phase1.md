# 全伤害卡统一模型 Phase 1

状态：**preview_only；未写回**（2026-12-01）

## 覆盖

```text
伤害文本卡：306
已建模：135
  fixed scopes：128
  all_type_choice：1
  random_all_targets（固定伤害）：6
待补：
  random variable：5（造成等同于……）
  conditional/variable/trigger：120
  not a damage instance（伤害修正/自伤）：46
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
- 随机变量伤害（信浓、终焉之行等）仍显式 pending；
- 46 张是伤害修正/自伤，不是独立伤害实例，已单独分类。

## 下一步

1. `all_type_choice`：陆军/空军筛选；
2. 条件伤害语法：`若…`、`等同于…`、`双倍`、`攻击时`；
3. 重算 54 张三值，接入统一 damage lookup；
4. 只读验证后再谈写回。

## 证据

```text
artifacts/card-analysis/damage-card-model-20261201.json
SHA-256：10b5d6c8ce1b29480bb5bdf90228bd1137f6c00a1c2c01e81e3b61c00a80f367
```
