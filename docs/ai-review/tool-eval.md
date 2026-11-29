# AI Review Tool Evaluation v1

日期：2026-11-29

范围：AI 评审所依赖的 8 个白名单工具。  
**不是模型质量评估，不是胜率评估。**

## 结果

```text
cases: 30
passed: 30
failed: 0
p95: 约 524 ms
```

覆盖：

- 10 次卡组评审；
- 8 张单卡评审；
- 非法工具/未知卡/非法卡组/未知参数；
- 搜索、效果 AST、校验、信号接口；
- 工具白名单拒绝。

重跑：

```bash
python -B -X utf8 -m tools.ai_review.eval
```

## 模型侧

模型输出质量不由该脚本判定。  
真实 DSH 评审已验证：

```text
status ok
verdict/摘要/置信度/证据返回
```

模型侧仍需 Phase 4/5 的 schema/引用/拒答/一致性回归。
