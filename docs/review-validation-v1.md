# 评审系统内部验证 v1

日期：2026-11-29

目标：在没有外部真实对局/棋手评测的前提下，验证评审系统是否**自洽、可复现、可区分、知道边界**。  
这不是胜率校准，也不证明绝对分数正确。

## 1. 单卡正确性契约

工具：

- `tools/card_analysis/review_contract.py`
- `tools/card_analysis/test_review_contract.py`

检查结果：

```text
cards: 1646
stat + keyword + effect = total: 0 个不一致
detail 分项之和 = effect_points: 0 个不一致
unknown templates: 0
unmodeled 缺 assumption: 0
overlap 非零/引用缺失: 0
```

方向检查：

```text
攻击 +1 → 分数不降
行动费 +1 → 分数不升
+2+2 → +4+4 分数不降
未建模效果 → 显式 unpriced，不静默按 0 分
```

处理原则：

- 91 张原来的 `unknown` 模板改为 `unmodeled`；
- `unmodeled` 仍进入 partial，完整理论分数弃权；
- 不再把“没模板”显示成“已定价 0 分”。

## 2. 合成校准：120 副 severity 集

数据：

- `platform/local/deck-review-calibration-v2.json`
- 跑分器：`tools/card_analysis/deck_calibration.py`

120 副 = 24 副保留 + 96 副 severity 1–4 变异（6 轴 × 4 级 × 4 副本）。

当前：

```text
valid: 120/120
within one band: 93/120 (77.5%)
issue hit in top changes: 86/120 (71.7%)
exact band: 9/120 (7.5%)
base score: 76
defect separated from base: 46/119 (38.7%)
severity means: 77.67 → 76.58 → 73.84 → 68.62
severity monotonic pairs: 3/3 (100%)
```

结论：

- severity 越高，平均分越低，方向正确；
- top changes 命中 71.7%，比总分更敏感；
- exact band 仍只有 7.5%，绝对等级不可信；
- 单轴缺陷的分离率仍不高，不能宣称完成排序校准。

## 3. 优化器契约

工具：

- `tools/card_analysis/optimizer_contract.py`
- `tools/card_analysis/test_optimizer_contract.py`

当前全部通过：

```text
有建议
分数提升
delta ≥ 0
validator 合法
代码确实变化
两次调用确定性一致
grade 不下降
备选首换不优于主建议
备选有可应用代码
删除项有 card_id
无立即反转循环（再优化不会把刚加入的卡换回）
```

## 4. 权重扰动与证据覆盖

工具：

- `tools/card_analysis/review_robustness.py`
- `tools/card_analysis/test_review_robustness.py`

120 副、64 组权重（±20% 后归一）：

```text
mean Spearman: 0.9943
min Spearman: 0.9726
stable runs (ρ ≥ 0.98): 60/64 (93.8%)
low evidence cases: 0
```

结论：结构排序对权重扰动较稳定，但这只说明“排序不依赖某组权重”，不说明权重正确。

## 5. UI 低置信降级

- DeckReview grade 增加：
  - `evidence_coverage`
  - `stability`（low/medium/high）
  - 低置信时 note 明确“仅作筛查”
- 卡组右栏显示：证据覆盖、稳定性；
- 单卡评审增加区间：
  - `interval`：按展示置信度给粗区间（high ±10%、medium ±20%、low ±35%）；
  - `interval_note` 明确“不是统计置信区间”。

## 6. 复跑

```bash
python -B -X utf8 -m tools.card_analysis.review_contract
python -B -X utf8 -m tools.card_analysis.deck_calibration
python -B -X utf8 -m tools.card_analysis.optimizer_contract
python -B -X utf8 -m tools.card_analysis.review_robustness
python -B -X utf8 -m unittest tools.card_analysis.test_review_contract tools.card_analysis.test_optimizer_contract tools.card_analysis.test_review_robustness tools.card_analysis.test_deck_calibration tools.card_analysis.test_deck_review_p0 desktop.test_theory_review tools.card_analysis.test_theory_audit
```

## 7. 边界

- 120 副全部来自同一 Japan/Poland 基准卡组，不是多国校准；
- severity 标签来自构造，不是外部棋手盲评；
- 评级是结构筛查，不是胜率；
- exact band 7.5%，不能用于绝对强度排序；
- 单卡区间是启发式区间，不是统计置信区间；
- 没有外部真实评测，无法验证绝对正确性。
