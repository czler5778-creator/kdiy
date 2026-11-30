# G4 54 张 legacy prior 拆解预览

状态：**preview_only；不建议写回**（2026-12-01）

## 结果

```text
cards：54
算术平衡：51
负 effect：3
算术不平衡：0
明显异常（新总分 > 3×旧总分 或 >10）：15
writeback：false
```

## 为什么“算术平衡”不等于可写回

样例：

```text
advanced_soviet_research
total 1.0 → 46.5
effect 1.0 → 46.5

expanded_soviet_research
total 1.0 → 39.0

us_military_research
total 1.0 → 35.21
```

这些是研发递归链。事件值本身叠加了后续研发分支，直接替换会把链条重复计入，产生 1 费 46.5 分的卡。

3 张负 effect：

```text
108_panzergrenadier  [-10.5] → new_effect -9.0
15th_wolves_regiment [-10.0] → new_effect -6.0
jagdpanzer_iv        [-6.2]  → new_effect -5.7
```

也不能直接写。

## 结论

51 张只是**算术上**能配平，语义上是递归双算/负 effect，不可安全写回。

正确做法不是拆 generation prior 后直接替换，而是：

1. 研发链去重（同一分支只计一次）；
2. 递归深度/价值上限；
3. 负 effect 的来源单独建模（transform 损失不应写成负 effect_points）。

在这些完成前，54 张继续保留显式未定价 ledger。

## 证据

```text
artifacts/card-analysis/derivative-prior-decomposition-preview-20261201.json
SHA-256：23bd7bd20aeea66a37071244f7daf49f4464ddec3fc278984100e1bd9fc270e3
```

重跑：

```text
python -B -X utf8 -m tools.card_analysis.derivative_prior_decomposition
```

产物不修改 occupancy。
