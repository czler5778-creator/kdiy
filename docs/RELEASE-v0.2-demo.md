# KDIY Demo v0.2 — 单卡接管 + DeckReview P1b/P2

> 本地优先、确定性、可解释的 KARDS 单卡与卡组工作台。

## 本版重点

- 单卡接管审计：partial / assumed 可审计、可排队；
- 单卡 partial：151 → 128；
- DeckReview：
  - P0：未知卡、置信度、角色去重、五维评级、优先修改；
  - P1a：起手概率、原型目标区间；
  - P1b：包 enabler/payoff；
  - P2：威胁覆盖、优化建议暴露评级变化。

## 单卡审计

```text
cards_total: 1646
partial:     128
assumed:    1032
structural_problem_count: 0
partial_missing_reason:   0
assumed_missing_tag:      0
```

说明：

> 方案 A 完成不等于 1646 张数值定稿；partial/assumed 都有明确标签。

## 验证

```text
单卡 + 卡组 + 队列测试：39/39
SELFTEST：54/54
源码 UI 探针：18/18
包内 SELFTEST：54/54
包内 UI 探针：18/18
REVIEW_READINESS_OK
```

## 便携包

```text
kdiy-portable-20261129-merged-c
1338 文件 / 50.8 MB
zip 11.9 MB
sha256 f9ab0d4eb5f6ab6db12931a4e164e611951826384861e8e3acc279813becdd0c
```

## 截图

- `docs/screenshots/review-rich.png`
- `docs/screenshots/review-compact.png`
- `docs/screenshots/axis-chat.png`
- `docs/screenshots/build-compact.png`

## 边界

- AI 会话需要 DSH + key；未配置 `ai_ready=false`；
- 不是胜率工具；
- 智能组建默认忽略收藏/预算；
- 轴是角色/包轴；
- 天气/威胁覆盖仍是启发式。
