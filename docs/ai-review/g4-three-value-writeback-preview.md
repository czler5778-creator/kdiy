# G4 三值写回预览（54 张）

状态：**applied_metadata_only**（2026-12-01）

## 已执行

```text
before：5a529ca57682b965...
after：7e7ee8cb993b8928...
cards：54
total_points_changed：false
backup：artifacts/card-analysis/backups/card-occupancy-v0-before-three-value-20261201-161853.json
```

写后：

```text
G4：177 数值 + 39 显式未定价
THEORY_CONSISTENCY PASS
REVIEW_READINESS_OK
DERIVED_CARDS_PASS
v33：571 套件 / 5473 测试 / gates 11/11 PASS
```

## Diff

```text
cards：54
changed：54
total_points_changed：false
writeback：false
base：5a529ca57682b965...
preview SHA-256：d864a02a8620f3393db07f39b0d9faee41aa87424d585ff0d4ba2e6ee0afa058
```

只写：

```text
combined_value
derivative_floor
derivative_expected
derivative_ceiling
```

不改：

```text
total_points
effects_detail
meta_points
```

## 样例

| 卡 | total（不变） | 旧 combined | 新 expected |
|---|---:|---:|---:|
| 108_panzergrenadier | 12.1 | null | 1.6 |
| a_bridge_too_far | 1.26 | null | 10.62 |
| advanced_imperial_rd | 1.0 | null | 1.9 |
| advanced_reich_rd | 1.0 | null | 4.06 |
| advanced_soviet_research | 1.0 | null | 13.429 |
| yank | 0.0 | null | 7.424 |

## 写回后预期

```text
G4：123 + 54 = 177 张数值
剩余：39 张 event_unpriced（显式未定价）
216 源卡全部有值或显式原因
```

## 边界

- 这是 metadata-only，不改变理论账；
- 54 张里的 yank/随机/变量是情景假设值；
- 写回前需要所有者批准；
- 写回后必须重跑 theory consistency、readiness、derived cards、全量回归。

## 证据

```text
artifacts/card-analysis/derivative-three-value-writeback-preview-20261201.json
```
