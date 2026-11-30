# 伤害卡 pending 处置账

状态：**explicit_ledger_only；未写回**（2026-12-01）

## 总账

```text
pending：70
  variable_expression：34
  target_ambiguous：14
  other：13
  random_variable：5
  trigger_rate：4
```

对应 `65 conditional + 5 random variable`；另有 9 张 non-damage effect 已从 pending 移出。

## 分类与动作

| 分类 | 数量 | 动作 |
|---|---:|---|
| variable_expression | 34 | 收集“等同于……”的表达式/范围 |
| trigger_rate | 4 | 估触发频率，不先假装单次=整局 |
| target_ambiguous | 14 | 解析目标范围（“造成 X 点伤害”无对象） |
| other | 13 | 人工复核 |
| random_variable | 5 | 收集随机变量范围 |

## 边界

- 这 96 张仍未数值化；
- 全部有显式分类和动作，不是静默遗漏；
- 54 张三值里只有 `yank` 依赖 pending（惩戒变体），其余 53 张已闭合；
- 不写 occupancy。

## 证据

```text
artifacts/card-analysis/damage-pending-ledger-20261201.json
SHA-256：2ebdcbf391081c30097b51f764505b69a9a2ffc04bbab192040c0e21e09aacdf
```
