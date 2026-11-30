# 分层框架落地审计（2026-11-30）

问题：之前确定的分层框架，到底有没有落实？为什么 AI 还会用 `payoff`/`primary_role` 这种旧计数器？

## 结论

**分析层已实现；AI 编排层此前没有闭环；包层还有一个归类 bug。** 不是“框架没做”，而是三层脱节：

1. 分析层：有 `context_value`、`derivative_value`、`weather_eval`、`derived_cards`、`theory_*`、`ability_model` 等实现与测试。
2. 编排层：`desktop/ai_review.py` 的证据包只调用 `review_deck`/`get_deck_signals` 的摘要；`review_deck` 工具甚至没有返回 `package_graph`，所以 AI 看不到 enabler/payoff，只能看 `packages` 计数和 `summary.weather.payoff`。
3. 提示层：prompt 没有要求交叉核对 `resource_context`/`package_graph`，于是 AI 把摘要当结论。
4. 包层：`deck_packages._by_primary(cards,"ramp")` 只认 `primary_role`；nzans 主角色是 defense、澳新军团精神主角色是 draw，导致 `ramp_high.enablers=[]`，错误产生 `PACKAGE_INCOMPLETE`。

## 逐层对照

| 层 | 分析层实现 | 证据 | AI 编排层是否使用 |
|---|---|---|---|
| 单卡理论 | `desktop/theory_review.py`、`ability_model.py` | `evaluate_theory` | 部分：`review_card`/`review_deck.cards.theory` |
| 衍生物 | `derived_cards.py`、`context_value.event_value/source_value`、`derivative_value.py` | `--check` 216/248/666/27 | 部分：`review_deck.cards.derivative_*`、`review_card.derivative_context`；未校准 |
| 天气 | `weather_eval.py`、`context_value.weather_utility` | 27 变体，19 有值/8 缺局面 | **此前只用 `summary.weather.payoff`；v11 才接 `weather_context.variant_utility`** |
| 轴/包 | `context_value.deck_context`、`deck_review.packages/package_graph` | `packages`/`package_graph` | **此前只吃 `packages` 计数；v11 才暴露 `package_graph`** |
| 组合/主国/宽度 | `combo_notes.json`、`nation_profiles.json`、`context_notes.py` | 虎王铺场/OTK、五套宽卡组 strong | v9/v10 新增接入 |
| 一致性 | `grade`/`evidence_coverage` | B+/C/0.39 | 已使用 |
| 覆盖矩阵 | `coverage_matrix.py` | 30 副/291 卡 | 已生成 |

## nzans/澳新军团精神漏识别：属于哪类错误

**不是元功能错误**：`meta_effects` 已正确标 `grant_cp` + `source_template=grant_cp_slot`（跳费）与
`grant_cp`（临时指挥点）。

是**角色映射与跨层契约错误**：

1. `_role_profile` 只看 verb，`grant_cp → resource`，丢掉 `source_template`，卡级 `roles` 没有 ramp。
2. `deck_review` 聚合层用 `slot_ramp_count` 补 `role_primary_counts["ramp"]`，但只补计数、不补卡级角色。
3. `deck_packages` 只读 `primary_role`，所以 nzans=defense、anzac=draw 被漏掉，误报 `PACKAGE_INCOMPLETE`。
4. AI 工具此前不返回 `package_graph`，prompt 也没要求交叉核对。

一句话：**元功能有 source_template，角色层没有沿用，包层又只看 primary_role**；属于单源语义未贯穿，不是元功能没做。

## 根因

- 分析层是后续几轮逐步加的；AI 证据包是早期 Phase 2 的契约，没有随分析层升级而更新。
- `review_deck` 工具把 `package_graph` 过滤掉了，只返回 `packages` 摘要。
- `deck_packages` 的 ramp 归类只看 `primary_role`，没有看卡文“指挥点槽”。
- prompt 没有要求“摘要计数不是结论，必须交叉核对资源/包图”。

## 已修

- `review_deck`/`get_deck_signals` 返回 `package_graph`；`_is_ramp` 按“获得/额外获得指挥点槽”识别，nzans/澳新军团精神进入 `ramp_high.enablers`，`ramp_high=完整`，`PACKAGE_INCOMPLETE` 不再出现。
- `weather_context.variant_utility` 接 27 变体理论值；prompt v11 规则 17/18 禁止用 `payoff=0` 或 `PACKAGE_INCOMPLETE` 单独判弱。
- `resource_context` 增加 `production_sources`/`burst_resource_summary`。

## 仍未闭环

- G3 轴/搭配权重没有可靠标定；G4 旧 occupancy 未写回；G5 独立盲评未做；G6 未发布。
- 天气 8/27 变体仍缺局面；所有理论值未校准。
- “分析层有实现”不等于“AI 会正确使用”；本轮修的是接线，不是校准。
