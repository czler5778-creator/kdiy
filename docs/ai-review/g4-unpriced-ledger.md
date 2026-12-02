# G4 未定价 50 张处置账

状态：**explicit_ledger_complete**（2026-12-02）

## 总账

```text
源卡：216
已写 combined_value：166
未定价：50
  legacy_prior_held：11
  event_unpriced：39
静默 null：0
```

## 11 张 legacy

```text
7  partial_theory_prior（理论模板缺，card_value=None）
3  negative_effect（拆解后 event_value 为负）
1  yank（recurring_engine）
```

不写 combined；yank 用 0 / 7.424 / 30。

## 39 张 event_unpriced

```text
candidate_partial_theory_prior：16
unresolved_state_required：10
candidate_opposing_or_hand_state_required：10
ambiguous / missing / delivery：3
```

## 证据

```text
artifacts/card-analysis/derivative-unpriced-ledger-20261201.json
SHA-256：c782b7317d32342553109caf1509245bfd76cb93332d90858d411e08f7210bd2
```
