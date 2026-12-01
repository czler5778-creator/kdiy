# G4 未定价 93 张处置账

状态：**explicit_ledger_complete**（2026-12-02）

## 总账

```text
源卡：216
已写 combined_value：123
未定价：93
  legacy_prior_not_decomposed：54
  event_unpriced：39
静默 null：0
```

## 54 张：旧 generation prior 未拆解

`combined_value=null`，因为旧效果先验已包含生成物，直接加事件贡献会双算。
三值 preview 有 54 行，但它是 derivative contribution，不是 combined value；
写入 `combined_value` 会把递归衍生卡压低（`reich_research` 2.08），已回滚。

处理方式：先决定 combined 公式（total + derivative − generation prior），再写；当前不写。

## 39 张：事件本身未定价

```text
candidate_partial_theory_prior：16
unresolved_state_required：10
candidate_opposing_or_hand_state_required：10
ambiguous / missing / delivery：3
```

处理方式：保留显式未定价，不编造数值。

## 证据

```text
artifacts/card-analysis/derivative-unpriced-ledger-20261201.json
SHA-256：d763867e3235feec7bd25bbcdbf96a6aec1f53c8e25afc97f4634c6a0bb833c4
```
