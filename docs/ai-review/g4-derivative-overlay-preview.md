# G4 衍生估值 overlay 预览

状态：**writeback_preview_ready；未写回**（2026-12-01）

## 结果

```text
源卡：216
事件：248
静默 null：0
base：platform/local/card-occupancy-v0.json
base_sha256：1cc0a07e96209dbc...
预览文件 sha256：5d854bb04b7161b07f582a7accf6c8db09d403cb48cc2232ffda602a3cbbc489
writeback：false
```

样例：

```text
102nd_rifles_vet
legacy_included_points = 13.1
derivative_contribution = 3.0
combined_value = 14.6
priced_events = 1
applied = false
```

## 写回 diff 预览

```text
changed_cards：177 / 216
before：derivative_contribution=null, combined_value=null, total_points=旧值
after：derivative_contribution/combined_value=overlay 值；total_points=combined_value
writeback：false
diff SHA-256：4951c360a846914d41ba5f12be00704960b3af616675c2a0e24c7a5bc6117a28
```

样例：

```text
102nd_rifles_vet
before: derivative_contribution=null, combined_value=null, total_points=13.1
after:  derivative_contribution=3.0, combined_value=14.6, total_points=14.6
changed: true, applied: false
```

## 边界

- 这是**预览**：不修改 `card-occupancy-v0.json`；
- 每一项都有 `value` 或显式 `unpriced_reason`，没有静默 null；
- 递归研发等估算仍是未校准理论值；
- 真正写回需要所有者批准与单独的写回任务，G4 不能仅凭预览标通过。

## 重跑

```text
python -B -X utf8 -m tools.card_analysis.derivative_overlay
python -B -X utf8 -m unittest tools.card_analysis.test_derivative_overlay
```

产物：`artifacts/card-analysis/derivative-overlay-preview-20261201.json`  
写回 diff：`artifacts/card-analysis/derivative-overlay-writeback-preview-20261201.json`
