# G4 未定价 93 张处置账

状态：**explicit_ledger_complete**（2026-12-01）

## 总账

```text
源卡：216
已写 combined_value：123
未定价：93
  legacy_prior_not_decomposed：54
  event_unpriced：39
静默 null：0
```

93 张没有强行填数；每张都有显式分类、原因和下一步动作。

## 54 张：旧 generation prior 未拆解

```text
reason = legacy_generation_prior_not_decomposed
action = decompose_generation_prior
```

这些事件本身多数已定价，但旧 `effects_detail` 的 summon/generation 先验无法安全拆分；直接把 `derivative_contribution` 加到旧总分或替换 `total_points` 都会双算或破坏理论账。

例：

```text
108_panzergrenadier  derivative_contribution=-10.5  combined=null
15th_wolves_regiment derivative_contribution=-10.0  combined=null
a_bridge_too_far    derivative_contribution=10.4   combined=null
```

处理方式：保留 ledger，不改 occupancy；等拆解 generation prior 后，再走同一条安全写回。

## 39 张：事件本身未定价

```text
candidate_partial_theory_prior：16
candidate_opposing_or_hand_state_required：10
unresolved_state_required：10
unresolved_ambiguous_refused：2
unresolved_delivery_conflict：1
unresolved_missing：1
```

典型：

- `random_add` / `develop_catalog`：候选池只有部分理论值；
- `state_dependent_copy_or_develop`：需要敌方明牌/手牌状态；
- `advanced_royal_research → 主动声纳`：显式 missing；
- `pams`：delivery conflict。

处理方式：补场景/状态后才能定价；现在明确写“未定价”，不编造数值。

## 证据

```text
artifacts/card-analysis/derivative-unpriced-ledger-20261201.json
SHA-256：d763867e3235feec7bd25bbcdbf96a6aec1f53c8e25afc97f4634c6a0bb833c4
```

重跑：

```text
python -B -X utf8 -m tools.card_analysis.derivative_unpriced_ledger
python -B -X utf8 -m unittest tools.card_analysis.test_derivative_unpriced_ledger
```

## 结论

G4 的“无静默 null”已经满足：216 张全部有数值或显式未定价原因。  
但不能说“216 张全部有数值”；准确说法是：

```text
123 张数值写回 + 93 张显式未定价
```

G6 仍不能发布。
