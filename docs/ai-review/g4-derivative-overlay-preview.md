# G4 衍生估值 overlay 预览

状态：**applied_safe_subset_metadata_123_of_216；54 张未写回**（2026-12-01）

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

## 已执行的安全写回

```text
applied_cards：123 / 216
before：1cc0a07e96209dbc...
after：5a529ca57682b965...
backup：artifacts/card-analysis/backups/card-occupancy-v0-before-safe-writeback-20261201-021032.json
report：artifacts/card-analysis/derivative-writeback-report-20261201.json
report SHA-256：7ccafc6da7ace1a84247c3cf42655e8db657356481bba573ec2b4c038b24b727
```

只写 `derivative_contribution` / `combined_value`，**不改 `total_points` 和 effects_detail**。原因：第一次尝试改 `total_points` 后 `THEORY_CONSISTENCY` 出现 238 errors，已回滚；metadata-only 才能同时保持理论账一致。

写后验证：

```text
safe diff changed = 0
remaining diff changed = 54（全部 combined_value 为空）
THEORY_CONSISTENCY PASS errors=0
REVIEW_READINESS_OK
DERIVED_CARDS_PASS
```

```text
102nd_rifles_vet
total_points=13.1（未改）
derivative_contribution=3.0
combined_value=14.6
```

`source_value` 优先读取已写入的 `combined_value`，不会二次叠加。

## 写回 diff 预览（历史）

```text
changed_cards：177 / 216
combined_value 非空：123（可安全替换 total_points）
combined_value 为空：54（只有 derivative_contribution，其中含负值）
writeback：false
diff SHA-256：4e93e5193e08cd0983904822f38faa1176faa810293bbc3e43726e62171ed875
```

**安全子集**：

```text
123 张 combined_value 非空
safe_only=true
SHA-256：ea9984a422b396875b8e8ae44755ef0002ebdcbcc0d320b23baa1243e65022eb
```

建议只写这 123 张；54 张 combined_value 为空的只保留 ledger，不改 total_points。否则会把 `derivative_contribution` 当成可加总的值，产生双算或负值污染。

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
安全子集：`artifacts/card-analysis/derivative-overlay-safe-writeback-preview-20261201.json`
