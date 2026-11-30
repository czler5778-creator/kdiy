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

覆盖 54 张 legacy prior 卡，全部有结果：

```text
cards：54
ok：54
unpriced：0
writeback：false
```

## 关键样本

| 卡 | legacy | floor | expected | ceiling |
|---|---:|---:|---:|---:|
| advanced_soviet_research | 1.0 | 13.475 | 13.475 | 13.475 |
| advanced_us_research | 1.0 | 24.0 | 24.0 | 24.0 |
| production_order | 1.0 | 31.385 | 31.385 | 31.385 |
| yank | 0.0 | 0.0 | 28.12 | 28.12 |
| c47_skytrain | 3.55 | 7.15 | 9.127 | 14.55 |
| 108_panzergrenadier | 12.1 | 1.6 | 1.6 | 12.1 |

对比旧单值：

- advanced_soviet 从 46.5 降到 **13.475**；
- 研发链不再把子卡整条链重复加进来；
- transform 不再写成负总分，而是 floor=expected=损失、ceiling=保留原卡。

## 仍需你确认的高值样本

```text
production_order  31.385
yank              28.12
advanced_us       24.0
```

这些可能是真的强（一张牌给两个高费单位/多个单位），也可能是即时产物估值仍偏高。请你判断“合理 / 太高 / 太低”。

## 边界

- depth 1 不计算子卡的后续链；这是保守模型，不是完整递归；
- choice 用 max 是“玩家会选最优”的近似，不是期望 max；
- add_all 的 0.85 折扣是组合竞争参数，尚未校准；
- 写回前仍需抽查和全量验证；
- `writeback=false`，occupancy 未修改。

## 证据

```text
artifacts/card-analysis/derivative-three-value-preview-20261201.json
SHA-256：564a6f573eb1d8b59757bd7abd557883d1a096425fca148c87cc0dd7c88fb775
```

重跑：

```text
python -B -X utf8 -m tools.card_analysis.derivative_three_value_preview
```
