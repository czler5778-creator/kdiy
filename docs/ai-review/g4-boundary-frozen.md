# G4 边界：166 + 50

状态：**decomposed_metadata；未继续写回**（2026-12-02）

## 总账

```text
源卡：216
数值：166
显式未定价：50
  legacy_prior_held：11
  event_unpriced：39
静默 null：0
```

## 已写：43 张 prior 拆解

使用 `derivative_prior_decomposition` 的 balanced 行，且必须先通过：

```text
context_value.card_value(card) == new_total ±0.001
```

才写：

```text
combined_value = total_points - generation_prior + Σ event_value
```

写回：

```text
before：5a529ca5
after：333d50a7
backup：platform/local/card-occupancy-v0-before-prior-20261202.json
total_points_changed=false
```

## 仍保留 11 张 legacy

```text
7  partial_theory_prior（card_value=None，无法预检）
3  negative_effect（event_value 为负）
1  yank（recurring_engine，用 7.424，不写 combined）
```

## 39 张 event_unpriced

```text
16 candidate_partial_theory_prior
10 unresolved_state_required
10 candidate_opposing_or_hand_state_required
 3 ambiguous/missing/delivery
```

## 边界

- 166 是 combined_value 数值，不是胜率；
- 11 + 39 全部有显式原因；
- 不再用 preview expected 当 combined。

## 证据

- `artifacts/card-analysis/derivative-prior-decomposition-preview-20261201.json`
- `artifacts/card-analysis/derivative-prior-writeback-report-20261202.json`
- `artifacts/card-analysis/derivative-unpriced-ledger-20261201.json`
