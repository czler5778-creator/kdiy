# 单卡与多卡组 AI 评估 v1.2

日期：2026-11-29  
性质：内部回归，不是胜率/外部棋手评估。

## 单卡 30 条

```text
total: 30
passed: 30
schema: kdiy.ai-card-review/1
evidence: 3–8 条/次
平均耗时: 约 19s
```

覆盖从卡池按步长抽取的 30 张卡：

```text
步兵、坦克、炮兵、战斗机、轰炸机、指令
低费/高费
简单单位/复杂开发/衍生
不同国家
```

命令：

```bash
python -B -X utf8 -m tools.ai_review.card_live_eval --limit 30 --write
```

报告：

```text
artifacts/ai-review/card-live-eval.json
```

## 多卡组 10 条

```text
total: 10
passed: 10
decks: 10 副参考卡组
evidence: 5–10 条/次
```

覆盖：

```text
日波自炸、英美米色团、日澳、英澳抽奖、美澳空手、
美英铺场小跳、德芬车、德苏老兵、苏澳控、弹药苏
```

命令：

```bash
python -B -X utf8 -m tools.ai_review.multi_deck_eval --limit 10 --write
```

报告：

```text
artifacts/ai-review/multi-deck-live-eval.json
```

## 观察

- 单卡 AI 能引用卡文、效果 AST、先验和衍生池；
- 卡组 AI 能跨多国稳定返回 schema；
- 模型仍不稳定地给具体换卡；
- 30/30 和 10/10 只证明结构与调用稳定，不证明内容质量；
- 部分卡组只有 10 副，未达到原计划 30–50 副。

## 边界

- 不是胜率；
- 不是外部棋手盲评；
- 单卡问题集固定；
- 真实卡组仅 10 副；
- 换卡建议需 validator，不能当自动改卡。
