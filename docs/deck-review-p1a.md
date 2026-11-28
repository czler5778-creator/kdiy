# DeckReview P1a（起手概率 + 原型目标区间）

分支：`deck/deck-review-v1`  
前置：P0 `ce21bf3`

## 新增

### 起手/曲线概率

`tools/card_analysis/deck_probability.py`

```json
"opening_probability": {
  "assumptions": {"deck": 39, "hand": 4, "mulligan": "未计换牌"},
  "by_turn": [
    {"turn": 1, "draws": 4, "playable_cards": 23, "p_playable": 94.1},
    {"turn": 2, "draws": 5, "playable_cards": 27, "p_playable": 99.2}
  ],
  "p_no_early": 2.2,
  "p_high_clump": 0.0,
  "role_access": {
    "removal": {"cards": 7, "p_opening": 55.0, "p_turn4": 78.0}
  }
}
```

口径：

- 无放回超几何；
- 默认 4 张起手；
- 第 N 回合累计抽 `hand + N - 1`；
- 未计换牌、先后手、对手互动；
- 不是胜率。

### 原型/目标区间

`tools/card_analysis/deck_archetype.py`

```json
"archetype": {
  "key": "control",
  "label": "控制",
  "source": "目标关键词",
  "early": 23,
  "early_status": "达标",
  "checks": [
    {"axis": "removal", "count": 7, "target": [6, 12], "status": "区间内"},
    {"axis": "draw", "count": 12, "target": [8, 15], "status": "区间内"},
    {"axis": "ramp", "count": 12, "target": [3, 10], "status": "高于目标"}
  ]
}
```

原型：

```text
aggro / midrange / control / combo / package
```

判定优先级：

```text
目标关键词 → 曲线 → 平均费 → 默认中速
```

目标区间是启发式，标为“不是胜率；环境变化后需校准”。

### 新 findings

```text
OPENING_RISK
HIGH_COST_CLUMP
ARCHETYPE_GAP
ARCHETYPE_EARLY_GAP
```

## UI

右栏新增两段：

```text
起手概率
  无≤2费起手 2.2%
  ≥3张6费+ 0%
  T1 94.1% · T2 99.2% · ...

原型 / 目标区间
  控制 · 目标关键词 · 前期 23 张（目标 ≥3，达标）
  轴        当前  目标   状态
  解场/去除  7     6–12   区间内
```

## 测试

```text
P0/P1a tests: 6/6
P0 + Codex theory: 27/27
SELFTEST OK (54 checks)
UI probe: 18/18
```

## 仍等 Codex

这些依赖 `meta_effects` 最终语义，暂不做：

- package enabler/payoff；
- 威胁-答案矩阵；
- 多目标优化器权重校准；
- 对局日志/胜率校准。

## 合并注意

P1a 只读 `card-occupancy-v0`，不改 schema；合并后仍需重跑固定卡组 fixture。
