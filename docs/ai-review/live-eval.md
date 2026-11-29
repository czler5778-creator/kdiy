# AI Live Evaluation v1

日期：2026-11-29  
样本：10 条真实 DSH 模型评审  
性质：内部回归，不是外部棋手/胜率评估。

## 结果

```text
passed: 10/10
每条均有 verdict / confidence / evidence
evidence 数：4–9
平均耗时：约 20s
一条问题曾产出 1 个合法换卡（另一次运行未提案）
```

覆盖问题：

- 主轴与最大短板；
- 控制目标与曲线冲突；
- 补牌是否足够；
- 解场数量/质量；
- 具体换卡与代价；
- 空军答案；
- 曲线问题；
- 是否适合快攻；
- 最该换哪张；
- 为什么置信度低。

## 观察

- 模型能正确引用工具字段；
- 低置信会明确降级；
- 不会把结构评级说成胜率；
- 换卡提案不稳定：同一问题有时给、有时不给；
- 具体换卡必须经 validator，当前只接受合法项。

## 重跑

```bash
python -B -X utf8 -m tools.ai_review.live_eval --limit 10 --write
```

报告：`artifacts/ai-review/live-eval.json`。

## 边界

- 10 条不是 30 条验收集；
- 同一副 Japan/Poland 卡组；
- 没有真实棋手评分；
- 模型提案稳定性仍不足，不能保证每次给换卡。
