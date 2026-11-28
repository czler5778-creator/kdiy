# DeckReview P1b（包 enabler / payoff）

分支：`lead/card-review-v2`  
前置：已合并 P0 + P1a

## 目标

把“轴/包有多少张”升级为“这个包有没有开牌 + 收益”。

当前是启发式，不依赖 Codex 的模板内部字段；只读 DeckReview 已输出的：

```text
primary_role
effect
cost
deck_value
access_tax
chain_role
```

## 新增输出

```json
"package_graph": [
  {
    "axis": "weather",
    "label": "天气/预报",
    "status": "完整|不完整|缺失",
    "enablers": [{"name": "天气预报", "count": 2}],
    "payoffs": [{"name": "风暴", "count": 1}],
    "note": "预报牌需要天气收益牌兑现"
  }
]
```

包：

```text
weather      天气/预报
buff_wide    增益/宽场
ramp_high    跳费/高费
draw_key     补牌/关键卡
research     研发/衍生
```

## findings

```text
PACKAGE_INCOMPLETE
```

只对非天气的“不完整”包提示；天气已有 `WEATHER_INCOMPLETE`。

## UI

右栏新增“包协同”：

```text
包          状态     开牌 → 收益
天气/预报   缺失     — → —
增益/宽场   完整     步兵… → 海陆空
跳费/高费   不完整   骑兵… → —
补牌/关键卡 完整     补牌… → 关键卡
```

## 测试

```text
P0/P1a/P1b tests: 7/7
SELFTEST OK (54 checks)
UI probe: 18/18
```

## 边界

- 包协同是启发式，不证明实战强度；
- 天气/研发的完整评估仍受单卡数据限制；
- 等 Codex 模板语义定稿后，可把 `effect` 文本匹配替换为标签匹配。

## 下一步

P2 候选：

1. 威胁 → 答案矩阵；
2. 多目标优化器（结构/协同/一致性/方向）；
3. 对局日志/人类评审校准；
4. 备牌/BO3 方案。
