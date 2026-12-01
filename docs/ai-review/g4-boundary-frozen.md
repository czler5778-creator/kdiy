# G4 边界冻结：177 + 39

状态：**frozen；不再写回**（2026-12-01）

## 总账

```text
源卡：216
数值：177
显式未定价：39
静默 null：0
```

## 39 张未定价原因

```text
candidate_partial_theory_prior：16
unresolved_state_required：10
candidate_opposing_or_hand_state_required：10
unresolved_ambiguous_refused：2
unresolved_missing：1
unresolved_delivery_conflict：1
```

这些缺的是候选池理论值或对手手牌/明牌状态。  
强行补期望值会把“不知道”变成“知道”，所以冻结为显式未定价。

## 为什么不继续

- G4 标准是“有值或显式未定价”，已满足；
- 39 张不是伤害卡 pending，不阻塞伤害模型；
- 继续补需要额外的候选池/状态数据，属于新数据任务，不是本轮精度修复。

## 写回边界

```text
occupancy：7e7ee8cb...
只写过 123 + 54 的 metadata
39 张未写
不改 total_points / effects_detail
```

## 证据

- `artifacts/card-analysis/derivative-unpriced-ledger-20261201.json`
- `artifacts/card-analysis/derivative-three-value-preview-20261201.json`
- `artifacts/sim/round-kit-ai-review-v34.json`

后续若处理 39 张，必须作为新任务重新预览、备份、验证，不直接改本边界。
