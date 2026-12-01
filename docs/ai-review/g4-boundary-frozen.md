# G4 边界：123 + 93

状态：**frozen；不再写回**（2026-12-02）

## 总账

```text
源卡：216
数值：123
显式未定价：93
  legacy_prior：54
  event_unpriced：39
静默 null：0
```

## 54 张 combined 写回已回滚

2026-12-01 曾把 54 张 preview expected 写进 `combined_value`，导致
`reich_research` 等卡从递归衍生值变成 2.08，`desktop.test_ai_review` 回归失败。

原因：

```text
preview value 是 derivative contribution
不是 combined card value
```

已恢复 `card-occupancy-v0.json` 到写回前：

```text
5a529ca57682b965...
```

写回脚本已改为只写：

```text
derivative_floor
derivative_expected
derivative_ceiling
```

不再写 `combined_value`。

## 为什么仍冻结

- 54 张需要先决定“combined 是否等于 total + derivative”，不能直接写；
- 39 张缺候选池/对手状态；
- G4 标准是“有值或显式未定价”，123 + 93 已满足，0 静默 null。

## 写回边界

```text
occupancy：5a529ca5...
只保留 123 张旧 metadata
54 张三值未写回
total_points / effects_detail 未改
```

## 证据

- `artifacts/card-analysis/derivative-unpriced-ledger-20261201.json`
- `artifacts/card-analysis/backups/card-occupancy-v0-before-three-value-20261201-161853.json`
- `desktop/test_ai_review.py::test_review_deck_recognizes_slot_cards_as_ramp`
