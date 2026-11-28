# DeckReview P0（卡组评审增强）

分支：`deck/deck-review-v1`  
基线：`ebcea15`（Codex 单卡评审未完成版本）  
提交：`ce21bf3`

## 目标

在不改单卡 `CardReview` 语义的前提下，提升卡组评审的：

- 数据完整性提示；
- 置信度；
- 角色去重；
- 可执行修改建议；
- 卡组结构评级。

## 新增输出

### 未知卡

```json
{
  "code": "OUT_OF_SNAPSHOT",
  "severity": "warn",
  "message": "有 N 张卡未收录于当前占模..."
}
```

`cards[]` 增加：

```json
{"unknown": true, "confidence": "unknown", "band": "未收录"}
```

### 置信度

```json
"confidence": {
  "level": "high|medium|low",
  "label": "高|中|低",
  "evidence_coverage": 0.62,
  "known": 39,
  "unknown": 0,
  "low_confidence": 12
}
```

### 角色去重

同时保留旧字段，新增：

```json
"role_primary_counts": {"removal": 7, "draw": 12},
"role_primary_unique": {"removal": 4, "draw": 5},
"role_unique": {"removal": 4, "draw": 5}
```

`packages[]` 增加：

```json
{"count": 7, "unique": 4, "raw_count": 14, "raw_unique": 4, "quality": 6.2}
```

- `count/unique`：主角色；
- `raw_count/raw_unique`：全部角色（旧口径）。

### 五维评级

```json
"grade": {
  "letter": "A-",
  "score": 78,
  "dimensions": {
    "legality": {"score": 100, "letter": "通过"},
    "structure": {"score": 92, "letter": "S"},
    "synergy": {"score": 70, "letter": "B+"},
    "consistency": {"score": 64, "letter": "B"},
    "direction": {"score": 55, "letter": "B-"}
  },
  "confidence": "medium",
  "note": "结构评级，不是胜率"
}
```

### 优先修改

```json
"top_changes": [
  {"priority": 72, "action": "按目标调整曲线", "reason": "目标控制/慢速，当前快攻/节奏", "severity": "warn"}
]
```

### 新 findings

- `OUT_OF_SNAPSHOT`
- `DIRECTION_MISMATCH`
- `EVIDENCE_GAP`
- `WEATHER_INCOMPLETE`

## UI

右栏新增：

- 结构评级徽章 + 置信度 + 证据覆盖；
- 五维评级条；
- 未收录卡提示；
- 优先修改；
- 轴/包显示“主角色 / 全角色 / 唯一 / 状态”。

## 测试

```powershell
python -m unittest tools.card_analysis.test_deck_review_p0
python desktop/app.py --selftest
node scripts/verify_kdiy_ui.mjs --base http://127.0.0.1:8899/
```

结果：

```text
DeckReview P0 tests: 4/4
Codex theory tests + P0: 25/25
SELFTEST OK (54 checks)
UI probe: 18/18
```

## 兼容性

- 旧字段 `role_counts`、`packages[].count` 保留；
- `packages[].count` 改为**主角色**，旧消费者如需全角色请读 `raw_count`；
- `deck_optimizer` 仍使用 `summary` / `findings`，未改接口；
- 不修改 `card-occupancy-v0.json` schema。

## 后续（P1）

- 按原型/目标分化角色阈值；
- package enabler/payoff；
- 威胁-答案矩阵；
- 起手/曲线概率；
- 多目标优化。

## 注意

当前分支基于 Codex 未完成的单卡评审；合并前需要：

1. 等 Codex 单卡数据定稿；
2. 重跑卡组 fixture；
3. 确认 `card-occupancy-v0.json` 语义；
4. 再合并/发布。
