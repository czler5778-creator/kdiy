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

## 多卡组 30 条（真实参考卡组）

```text
total: 30
passed: 30
decks: 20 副用户指定卡组 + 10 副 knowledge case
evidence: 4–9 条/次，平均 6
confidence: low 29 / medium 1
换卡提案：7 副
方式：分 3 批（10 + 10 + 10），单副 90s 超时
```

前 20 副来自用户 2026-11-29 给定列表：

```text
德澳大跳、苏澳进攻、德日前家移除、英澳流星、日苏拼死 OTK、
英德控铺、日苏快攻、日澳快攻、苏美快攻、苏法控制、
美苏快攻、德芬车、英波断水、日美亡计 OTK、日法抵抗、
日波炸槽、德意直伤、德法奇迹、美澳没牌、苏波中速
```

后 10 副来自 `data/quality/knowledge-cases/`。

**不使用校准/学习变体。**

## 实际发现

- 30/30 返回 `kdiy.ai-review/1`；
- 29 副低置信、1 副中置信；
- 5 副标准构筑非法（预备卡进标准）；
- AI 正确指出了部分非法；
- 7 副给出了通过 validator 的换卡；
- 换卡仍不应视为自动改卡建议；
- 说明卡组目标不同，不能用固定“控制”目标评所有牌。

命令：

```bash
python -B -X utf8 -m tools.ai_review.multi_deck_eval --start 0 --limit 10 --timeout 90 --write
python -B -X utf8 -m tools.ai_review.multi_deck_eval --start 10 --limit 10 --timeout 90 --write
python -B -X utf8 -m tools.ai_review.multi_deck_eval --start 20 --limit 10 --timeout 90 --write
```

合并报告：

```text
artifacts/ai-review/multi-deck-real-eval-30.json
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
