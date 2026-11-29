# AI Review Schema v1

## 1. 请求

```json
{
  "code": "%%...",
  "mode": "standard",
  "goal": "控制慢速",
  "question": "这套牌为什么打不过快攻？",
  "constraints": {},
  "session_id": ""
}
```

## 2. AI 工具请求

```json
{
  "action": "tool",
  "tool": "review_deck",
  "args": {"code": "%%...", "mode": "standard", "goal": "控制慢速"}
}
```

允许的 tool：

```text
get_card
search_cards
review_card
review_deck
optimize_deck
validate_deck
get_deck_signals
get_effect_ast
```

## 3. 最终输出

```json
{
  "schema": "kdiy.ai-review/1",
  "status": "ok",
  "verdict": "一句话结论",
  "summary": "3-6 句综合判断",
  "dimensions": {
    "strategy": {"judgement": "...", "confidence": "medium"},
    "structure": {"judgement": "...", "confidence": "low"},
    "synergy": {"judgement": "...", "confidence": "medium"},
    "consistency": {"judgement": "...", "confidence": "low"},
    "interaction": {"judgement": "...", "confidence": "low"}
  },
  "evidence": [
    {"kind": "card", "card_id": "...", "field": "effect", "quote": "..."},
    {"kind": "tool", "tool": "review_deck", "field": "summary.units", "quote": "10"}
  ],
  "disagreements": [
    {"with": "program_grade", "program": "A-", "ai": "B", "reason": "..."}
  ],
  "confidence": "low",
  "proposed_changes": [
    {
      "remove": "card_id",
      "add": "card_id",
      "reason": "...",
      "expected_effect": "...",
      "validated": false
    }
  ],
  "prior_audit": [
    {
      "card_id": "...",
      "status": "accepted",
      "base_prior": {"band": "略高", "confidence": "low"},
      "ai_reading": {"functions": ["conditional_draw"]},
      "evidence": [{"field": "effect", "quote": "..."}],
      "proposed_changes": [],
      "writeback": false,
      "confidence": "medium"
    }
  ],
  "unverified": ["..."],
  "tool_calls": [{"tool": "review_deck", "ok": true}]
}
```

## 4. 字段规则

- `verdict` 必须一句话，不得写胜率；
- `summary` 必须引用至少 2 条 evidence；
- `dimensions` 可缺，但不得伪造工具没有的字段；
- `evidence.card_id` 必须存在；
- `proposed_changes` 的 remove/add 必须存在且合法；
- `prior_audit.writeback` 恒为 false；
- `confidence` 只能 low/medium/high；
- 无数据时必须写 `unverified`，不得补造。

## 5. 错误响应

```json
{
  "schema": "kdiy.ai-review/1",
  "status": "error",
  "error": {"code": "AI_DISABLED", "message": "..."}
}
```

错误码：

```text
AI_DISABLED
AI_KEY_MISSING
AI_QUOTA_EXCEEDED
AI_TIMEOUT
AI_SCHEMA_INVALID
AI_TOOL_DENIED
AI_TOOL_FAILED
DECK_INVALID
```

## 6. 前端展示

- AI 结论与程序筛查并列；
- 证据可展开；
- 分歧显式展示；
- 换卡建议先显示“未验证”，validator 通过后按钮才可点；
- 低置信默认降级显示；
- 工具调用日志折叠。
