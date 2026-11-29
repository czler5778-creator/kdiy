# DeckReview 校准集 v1

日期：2026-11-29

## 这组数据是什么

24 副卡组，全部从同一副合法的 Japan/Poland 基准卡组做单轴变异：

- 基准：1 副；
- 高费化：6 副；
- 低费化：5 副；
- 去抽牌：3 副；
- 去解场：3 副；
- 指令化/单位化：2 副；
- 碎片化（种类变多、单卡上限变薄）：4 副。

每副带：

```json
{
  "human_band": "A/B/C",
  "human_issues": ["curve", "draw", "removal", "units", "orders", "consistency"]
}
```

标注是**内部结构标注**：先定义“这副牌故意破坏了哪个结构轴”，再看系统是否识别。它不是外部棋手盲评，也不是胜率校准。

数据：

- `platform/local/deck-review-calibration-v1.json`
- 跑分报告：`artifacts/deck-review-calibration-v1.json`

## 当前结果

```text
cases: 24
valid: 24
exact band: 2/24 (8.3%)
within one band: 20/24 (83.3%)
issue hit in top changes: 18/24 (75.0%)
base score: 76
defect separated from base: 8/23 (34.8%)
```

解读：

- **优先修改**比总分更敏感：75% 的缺陷卡组在 top changes 里出现了对应问题；
- **总分仍偏宽**：只有 8.3% 落在人工 band，35% 的缺陷卡组低于基准；
- 高费化、碎片化能触发结构扣分，但“去抽牌/去解场”很多时候仍拿到 A-/B+；
- 指令化/单位化主要靠卡组合法性或单位数才被压分。

## 已做的守卫

`deck_review.py` 新增组合上限/扣分：

```text
单位 < 12        → 结构扣分，总分上限 60
5 费+ ≥ 5        → 结构扣分，总分上限 72
不同牌种 ≥ 30    → 结构扣分，总分上限 68
抽牌 ≤ 2         → 总分上限 72
解场 ≤ 2         → 总分上限 72
```

并新增 findings：

```text
NO_UNITS / LOW_UNITS
HIGH_CURVE_5
FRAGMENTED
```

以及对应的 top changes：

```text
补单位到 12+
降 1–2 张 5 费+
压缩到 24–28 种
```

## 结论与边界

这组校准说明：

1. 结构评级不能当胜率；
2. 目前 grade 对“轴破坏”的区分仍弱，不能宣称已校准；
3. 优先修改列表是更可用的诊断输出；
4. 24 副全部来自单一阵营对，不能代表全部卡组；
5. band 是内部结构标注，需要外部棋手复核。

## 重跑

```bash
python -B -X utf8 -m tools.card_analysis.deck_calibration --write-report
python -B -X utf8 -m unittest tools.card_analysis.test_deck_calibration tools.card_analysis.test_deck_review_p0
```

## 下一步

- 扩到 6 个主国、至少 60 副；
- 引入 2 名外部标注者，记录分歧；
- 把 `exact_rate` 目标从当前 8.3% 提到 50% 以上，再谈胜率校准；
- 对“低抽牌/低解场”单独建阈值，而不是只看 primary role 计数。
