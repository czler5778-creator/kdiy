# AI Review Architecture

## 1. 分层

```text
UI
  ├─ 程序筛查（现有 DeckReview）
  └─ AI 深评
        ↓
/api/ai/review
        ↓
AI orchestrator
  ├─ 构造 compact evidence packet
  ├─ 允许 AI 请求白名单工具
  ├─ 执行工具并回灌
  ├─ 最多 6 轮
  └─ 产出结构化评审
        ↓
Guardrails
  ├─ schema 校验
  ├─ 卡 ID 校验
  ├─ 数值/工具一致性
  ├─ validator
  └─ 引用/证据检查
        ↓
UI / 先验 proposal queue
```

## 2. 现有可复用资产

```text
tools/card_analysis/deck_review.py
tools/card_analysis/deck_optimizer.py
tools/card_analysis/deck_service.py
tools/card_analysis/review_contract.py
tools/card_analysis/optimizer_contract.py
tools/card_analysis/review_robustness.py
desktop/theory_review.py
desktop/review.js
desktop/deck_pages.js
desktop/ai_bridge.py
```

现有 `ai_bridge.py` 只做只读卡池摘要 + 聊天，不调用评审工具。  
V1 新增 `desktop/ai_review.py`，不改坏原有 chat。

## 3. 工具契约

每个工具：

```json
{
  "name": "review_deck",
  "args": {"code": "%%...", "mode": "standard", "goal": "控制慢速"},
  "result": {"ok": true, "data": {...}, "error": null}
}
```

工具只返回结构化数据，不返回自然语言。  
工具执行必须：

- 本机；
- 只读；
- 有超时；
- 有大小上限；
- 不把密钥写进日志。

## 4. AI 编排

第一轮 prompt 包含：

```text
用户问题
卡组代码（若有）
目标/约束
可用工具说明
输出 schema
禁止事项
```

AI 可以输出：

```json
{"action":"tool","tool":"review_deck","args":{...}}
```

服务端执行后回灌：

```json
{"tool":"review_deck","ok":true,"data":{...}}
```

最多 6 轮，然后必须输出 final。

## 5. 缓存

```text
deck analysis cache: sha256(code + mode + goal + tool_version)
AI review cache: sha256(deck_hash + question_hash + model + prompt_version)
card AST cache: sha256(card_text + parser_version)
```

缓存不跨模型版本混用。  
AI 评审缓存默认 TTL 24h，可手动 invalidate。

## 6. 延迟与成本

```text
单次 AI 评审最多 3 次模型调用
工具调用最多 6 次
目标 p95 ≤ 60s
超时后返回“证据包 + 超时说明”，不伪造评审
```

## 7. 失败模式

| 失败 | 行为 |
|---|---|
| 无 key/DSH | 返回 AI_DISABLED，程序筛查仍可用 |
| 工具失败 | AI 可重试 1 次，仍失败则降级 |
| schema 不合法 | 拒绝展示，记录日志 |
| 引用不存在卡 | 拒绝该结论 |
| 换卡非法 | 过滤该建议 |
| 输出超时 | 返回部分证据，不宣称完成 |

## 8. 安全

- 只允许 localhost；
- 工具白名单；
- 不开 shell；
- 不写文件；
- 不访问任意 URL；
- 不把 API key 放入 prompt/日志；
- AI 输出 HTML 必须转义；
- 用户卡组代码不离开本机，除非用户显式启用 AI。

## 9. 与现有程序评审的关系

```text
程序筛查：快速、确定、可复现，作为 AI 的证据包
AI 深评：综合、解释、批判，作为可选层
```

AI 不覆盖程序字段；两者并列展示。  
用户应用建议前，必须走 validator。
