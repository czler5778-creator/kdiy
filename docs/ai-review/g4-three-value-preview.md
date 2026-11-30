# G4 三值递归估值预览

状态：**preview_only；未写回**（2026-12-01）

## 模型

```text
depth = 1（只算即时产物 + 子卡基础值，不递归子卡的子卡）
choice = max
random = mean
add_all = sum × 0.85^rank（手牌/打出资源竞争折扣）
transform = floor 0，expected 保留非正损失
floor / expected / ceiling 三值分开
```

覆盖 54 张 legacy prior 卡：

```text
cards：54
ok：53
unpriced：1（yank：每回合重复开发，缺回合数）
writeback：false
```

## 分数含义

```text
floor    最差合法情景：choice 取最小分支，random 取最小，transform 取损失
expected 典型情景：choice 取最大（玩家会选最优），random 取均值
ceiling  最好合法情景：choice/random 取最大
```

`expected` 不是“抽到即赚”的单点；它是把即时产物、选择/随机、手牌竞争折扣合并后的中间值。`floor` 和 `ceiling` 用来表达稳定性与上限。

## 关键样本

| 卡 | legacy | floor | expected | ceiling | 含义 |
|---|---:|---:|---:|---:|---|
| production_order | 1.0 | 15.1 | 19.4 | 19.4 | 1 费抉择：B-24D（18.4）或 B-24J（14.1），取较优 18.4 + 基础 1 |
| yank | 0.0 | — | — | — | 每回合首次开发再开发 1 张惩戒；缺持续回合数，显式未定价 |
| advanced_us_research | 1.0 | 13.8 | 25.0 | 25.0 | 9 费抉择：青霉素 12.8 或 2×曼哈顿 24；取 24 + 基础 1 |
| c47_skytrain | 3.55 | 7.15 | 9.127 | 14.55 | 0/4 身材 3.55 + 随机 1 费美国步兵均值 5.58；池内最低 3.6 / 最高 11 |
| 108_panzergrenadier | 12.1 | 1.6 | 1.6 | 12.1 | 可选转换：损失时 1.6，保留原卡上限 12.1 |

对比旧单值：

- production_order 从 31.385 降到 **19.4**：旧模型把“或”的两张 B-24 都加了，实际只能选一张；
- advanced_us 从 24.0 修正为 **25.0**：青霉素 12.8 或 2×曼哈顿 24，取 24 + 基础 1；
- yank 不再给 28.12：旧值是 12 个“惩戒”变体求和；它是每回合重复开发引擎，缺回合数，显式未定价；
- advanced_soviet 34.6：3×斯大林管风琴 33.6 + 基础 1，是“或”分支中较优的一项，不是全链 46.5。

## 仍需你确认的高值样本

```text
advanced_soviet  34.6
advanced_us      25.0
production_order 19.4
```

判断“合理 / 太高 / 太低”。c47 的 9.127 已按随机池均值计算。

## 边界

- depth 1 不计算子卡的后续链；这是保守模型，不是完整递归；
- choice 用 max 是“玩家会选最优”的近似，不是期望 max；
- add_all 的 0.85 折扣是组合竞争参数，尚未校准；
- 写回前仍需抽查和全量验证；
- `writeback=false`，occupancy 未修改。

## 证据

```text
artifacts/card-analysis/derivative-three-value-preview-20261201.json
SHA-256：ad74953da0e5ad5bc593114943ca2721663ca158d2c0150c1399fc018e083508
```

重跑：

```text
python -B -X utf8 -m tools.card_analysis.derivative_three_value_preview
```
