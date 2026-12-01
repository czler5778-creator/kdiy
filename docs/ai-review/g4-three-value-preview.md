# G4 三值递归估值预览

状态：**preview_only；53 张 metadata 已回滚**（2026-12-01）

## 回滚记录

53 张三值 metadata 曾写入 `b9f8c4a3…`，随后发现群解模型只覆盖曼哈顿/空中闪击/俾斯麦，战略重心/地毯式轰炸/交叉火力等仍是旧口径，已回滚到 `5a529ca5…`。

回滚报告：`artifacts/card-analysis/derivative-three-value-rollback-report-20261201.json`。  
下一步先做全伤害卡统一模型，再重新写回。

## 模型

```text
depth = 1（只算即时产物 + 子卡基础值，不递归子卡的子卡）
choice = max
random = mean
add_all = sum × 0.85^rank（手牌/打出资源竞争折扣）
transform = 可选：floor=expected=损失，ceiling=保留原卡
加入手牌：扣 output_play_cost × 1.0，再 × 0.6 访问折扣
直接部署：× 0.9
伤害卡：曼哈顿 27.085 / 空中闪击 3.155 / 俾斯麦 8.85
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
| production_order | 1.0 | 5.26 | 7.84 | 7.84 | 1 费抉择：B-24D 18.4 或 B-24J 14.1；扣 7 费打出成本 ×0.6，取较优 6.84 + 基础 1 |
| yank | 0.0 | 0.0 | 7.424 | 30.0 | 每回合首次开发再开发 1 张惩戒；5.5 回合 × 0.6 触发 × 0.8 存活 |
| advanced_us_research | 1.0 | 8.68 | 26.302 | 26.302 | 9 费抉择：青霉素 12.8 或 2×曼哈顿；曼哈顿 hand 12.651×2=25.302 + 基础 1 |
| advanced_soviet_research | 1.0 | 1.9 | 13.429 | 13.429 | 3×斯大林管风琴：随机分配模型后每张 hand 价值 ×0.6 |
| c47_skytrain | 3.55 | 6.79 | 8.569 | 13.45 | 0/4 身材 3.55 + 随机 1 费美国步兵部署 ×0.9 |
| 108_panzergrenadier | 12.1 | 1.6 | 1.6 | 12.1 | 可选转换：损失时 1.6，保留原卡上限 12.1 |

对比上一版（无访问折扣）：

- production_order 从 19.4 降到 **7.84**：加入手牌还要付 7 费；
- advanced_us 从 25.0 变为 **26.302**：曼哈顿按 HP 模型 27.085，但 hand 折扣后每张 12.651；
- advanced_soviet 从 34.6 降到 **13.429**：3 张斯大林管风琴走随机分配模型；
- yank 保持未定价：每回合重复开发，缺回合数。

## 统一 damage lookup

三值预览不再只硬编码曼哈顿/空中闪击/俾斯麦；现在读取 merged damage model 中 116 张 order 伤害卡的 expected（含 31 张变量情景值）：

```text
曼哈顿、战略重心、地毯式轰炸、交叉火力、斯大林管风琴等
```

单位伤害卡暂不替换本体 total，避免与身材分重复。  
54 张现在全部有数值；写回后由 occupancy 的三值字段直接读取（method=written_metadata）。`yank` 为 0 / 7.424 / 30。  
54 张的伤害依赖审计为 0 pending。

## 仍需你确认的高值样本

```text
advanced_us      26.302
advanced_soviet  13.96
production_order 7.84
```

判断“合理 / 太高 / 太低”。重点仍是 advanced_us：25.302 来自“2 张曼哈顿”，虽然扣了 hand 成本，仍接近 9 费卡的上限。

## 边界

- depth 1 不计算子卡的后续链；这是保守模型，不是完整递归；
- choice 用 max 是“玩家会选最优”的近似，不是期望 max；
- add_all 的 0.85 折扣、hand 0.6 / board 0.9 / CP 1.0 都是待校准参数；
- 写回前仍需抽查和全量验证；
- `writeback=false`，occupancy 未修改。

## 证据

```text
artifacts/card-analysis/derivative-three-value-preview-20261201.json
SHA-256：e1392b040a4ca473bbc2b6687613ca1e2486f7762fb188c38f3c87bf1754c278
```

重跑：

```text
python -B -X utf8 -m tools.card_analysis.derivative_three_value_preview
```
