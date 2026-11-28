# 单卡评审接管审计（方案 A）

日期：2026-11-28  
分支：`lead/card-review-v2`  
基线：Codex `ebcea15`

## 审计命令

```powershell
python -m tools.card_analysis.theory_audit
python -m unittest tools.card_analysis.test_theory_audit
```

## 当前状态

```text
cards_total: 1646
decomposed: 484
assumed: 1069
partial: 91
structural_problem_count: 0
partial_missing_reason: 0
assumed_missing_tag: 0
```

结论：

```text
THEORY_TAKEOVER ok=True
```

## 方案 A 验收

| 项 | 状态 |
|---|---|
| 结构性问题为 0 | ✅ |
| 每张 partial 有明确原因 | ✅ 91/91 |
| 每张 assumed 有假设标签/原因 | ✅ 1069/1069 |
| 结构审计可重跑 | ✅ `theory_audit` |
| 单元测试 | ✅ 25/25（含 4 个接管审计） |
| UI/包验证 | 沿用已通过的 54 项自测 / 18 步 UI 探针 |

## partial 的主要形态

91 张 partial 的 `unpriced_templates` 几乎都是单卡专属模板，
例如：

```text
defense_set
fight_enemy_unit
action_cp_refund
deploy_leftmost_extra_cp_slot
turnmod_deploy_cost_zero_after_death
...
```

这说明 partial 不是“漏填一个字段”，而是：

```text
91 个尚未定值的单卡/小模板
```

因此方案 A 不强行把它们清零，而是保证：

- 不进入完整档位；
- 显示 `included_points` 和明确原因；
- 可逐张进入后续定值队列。

## assumed 的主要模板

```text
grant_keyword 58
promote 47
choice 47
add_named_to_support 43
destroy_by_filter 41
add_named_to_hand 37
select_from_hand 27
destroy_target 25
cost_delta 23
...
```

后续按模板分组处理，而不是 1069 张逐张盲看。

## 下一步接管工作

1. **91 partial 逐张定值/明确保留 partial**；
2. **1013 assumed 按模板分组复核**；
3. 高残差 top30 优先；
4. 校准档位边界（用 v219 榜单/社区共识做弱标签）；
5. 单卡语义稳定后，合并 DeckReview P1a；
6. 再做 P1b：package enabler/payoff、威胁-答案矩阵、多目标优化。

## 边界

这份审计证明的是：

```text
工程可交付：结构一致、partial 有原因、assumed 有标签
```

不是：

```text
1646 张数值已经校准
```

校准和定值仍需要逐模板/逐卡验收。

## 接管包验证

`	ext
包：kdiy-portable-20261129-merged-m
1338 文件 / 50.8 MB
first_run data_missing = []
包内 selftest 54/54
包内 UI 探针 18/18
P2 威胁矩阵已包含
`

## 接管队列

`powershell
python -m tools.card_analysis.theory_queue
`

当前：

`	ext
partial_templates: 91（按模板去重；91 张卡）
assumed_templates: 310（按模板/flag 去重；1069 张卡）
`

partial 的前几组：

`	ext
defense_set                           3  伟大的卫国战争、季风侵袭、第 9 突击队
123s_compile                          1  第 123 步兵团
action_cp_refund                      1  第 182 国土防卫团
...
`

assumed 的高频模板：

`	ext
grant_keyword 58
choice        47
promote       47
add_named_to_support 43
destroy_by_filter 41
`

队列只读，不修改占模；用于按模板分批处理，避免 91/1069 张逐张盲看。

## legacy_named_card_prior 审计

	heory_audit 现在单独输出：

`json
"legacy_assumed_count": 25,
"legacy_assumed": [...]
`

这 25 张是 death_grant_* / devdeck_* 的 1.5 点兜底假设，需要优先人工复核。
