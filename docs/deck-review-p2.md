# DeckReview P2（威胁覆盖矩阵）

## 2026-11-29 单卡理论口径接入复核

卡组评审现从单卡 `theory_review.evaluate` 取得展示置信度；部分估值卡明确计数、隐藏完整 `deck_value`，有部分估值或未收录卡时不再显示完整卡组平均价值。优化器对部分估值卡不使用旧的完整数值排序，也不把它列作换入或换出候选。示例 39 张卡组的证据覆盖由 62% 降为 49%、结论由中置信降为低置信，1 张部分估值卡的完整卡组均值显示为空。结构评级仍是未校准启发式，不等于胜率或人工准确率。

核验：`python -B -X utf8 -m unittest tools.card_analysis.test_deck_review_p0 tools.card_analysis.test_theory_audit tools.card_analysis.test_theory_overlap tools.card_analysis.test_theory_consistency -q` 为 34/34；桌面自测 54/54；`theory_audit` 为 1646 卡、91 部分、1069 含假设、结构问题 0；真实 `/api/deck/review` 返回低置信/覆盖 0.492/部分估值 1/均值 null，浏览器探针 `artifacts/kdiy-ui/deck-theory-contract/` 为 `ok=true`、控制台错误 0。本次未重跑 571 套件的模拟器全量门禁；修改范围仅为卡组评审与换卡展示口径。

分支：`lead/card-review-v2`  
状态：启发式框架，已接入右栏；不是规则保证。

## 输出

```json
"threat_coverage": {
  "matrix": [
    {"threat": "ground", "label": "地面单位", "status": "通用去除", "count": 7, "answers": []},
    {"threat": "air", "label": "空军/轰炸", "status": "未识别", "count": 0, "answers": []},
    {"threat": "wide", "label": "铺场/宽场", "status": "有候选答案", "count": 1, "answers": []}
  ],
  "confidence": "low",
  "note": "按卡文关键词匹配；未识别不等于无法回答，需人工确认目标规则"
}
```

威胁：

```text
ground  地面单位
air     空军/轰炸
order   指令/反制
wide    铺场/宽场
heavy   重甲/高防
counter 反制
```

## 逻辑

- 主角色 `removal` → 地面单位通用去除；
- 卡文含空军/战斗机/轰炸机/飞机 → 空军候选；
- 卡文含所有/相邻/群体/随机 → 宽场候选；
- 卡文含重甲/护甲/高防 → 重甲候选；
- 反制/干扰卡含指令/反制 → 指令/反制候选；
- 未识别不写成“无解”，明确标“未识别”。

## UI

右栏新增“威胁覆盖”表：

```text
威胁        状态       候选答案
地面单位    通用去除   步兵…、达努塔…
空军/轰炸   未识别     —
铺场/宽场   有候选答案 亡命之计
```

## 边界

这是 P2 的**框架**，不是完整规则推理：

- 卡文没写目标类型，不代表不能回答；
- 没有按实际目标合法性逐条校验；
- 需要人工/规则层确认；
- 置信度固定 low。

## 验证

```text
P0/P1a/P1b/P2 tests: 9/9
全量：39/39
SELFTEST OK (54 checks)
UI probe: 18/18
```

## 下一步

- 用规则目标字段替换卡文关键词；
- 加入实际目标合法性校验；
- 与对局日志/人类评审校准。

## 多目标可见性

优化建议现在同时返回：

`json
"deck_review": {
  "grade_before": {"letter": "B+"},
  "grade_after": {"letter": "A-"},
  "confidence_before": {"level": "medium"},
  "confidence_after": {"level": "medium"}
}
`

会话按钮显示：

`	ext
建议 1 · 2 处 · Δ1.2 · 评级 A-
`

这是 P2 的第一步：把“评分变化”和“结构评级变化”同时暴露给用户；
还不是完整的 Pareto/多目标搜索。

## 目标风格推断

优化器在 style=balanced 时，会从目标词推断：

`	ext
控制/慢速/防守/后期 → control
快攻/进攻/节奏/抢血 → aggro
`

显式 style 仍优先。这样“目标控制慢速”不会继续按 balanced 的 4 费目标评分。

## 威胁覆盖进入优先修改

优先修改 现在会消费威胁矩阵：

`	ext
air/order/wide 未识别 →
  补对应答案或确认规则（priority 45）
`

未识别不写成“无解”，只作为复核项。

## 备选首换

优化器现在额外返回最多 2 条第一手备选：

`json
"alternatives": [
  {"remove": {...}, "add": {...}, "delta": 0.8, "grade": {...}, "after_code": "..."}
]
`

会话显示：

`	ext
备选首换：A → B（B+）；C → D（B）
`

这不是完整多目标搜索；只是把第二、第三首换暴露出来，避免只看到一条贪心路径。
