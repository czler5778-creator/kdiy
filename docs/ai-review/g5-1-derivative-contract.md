# G5.1 衍生物全局语义契约

状态：**PASS**（2026-11-30）  
目标：不是“逐张卡补”，而是覆盖所有衍生物事件类型，保证 AI 不会因为输出缺文本/缺语义而自行补脑。

## 覆盖

```text
248 个衍生事件
11 类 kind：
add_named 162
transform 15
shuffle_or_add_deck 15
develop_catalog 13
state_dependent_copy_or_develop 10
forecast 10
random_add 7
develop_named_pool 7
copy_self 6
develop_counted 2
granted_develop 1
```

## 契约

| 类型 | 必须满足 |
|---|---|
| `add_named` / `shuffle_or_add_deck` / `copy_self` | 有 resolved/candidate；产物有文本或 vanilla 攻防 |
| `transform` | 产物 ID 可解析；有文本或 stats |
| `develop_catalog` / `develop_named_pool` / `develop_counted` / `random_add` | 有候选池；named_pool 无 missing_names；候选有文本或 stats |
| `forecast` | 27 天气变体存在；每个有理论值或显式 unpriced 原因 |
| `state_dependent_copy_or_develop` | 有显式 `state_required` 或 `state_source`；不静默 null |
| `granted_develop` | 产物可解析 |
| 全部 | kind 已知、resolution 显式；`missing`/`unresolved` 必须带 output_name，记为 warning 而非静默 |

## 结果

```text
DERIVATIVE_CONTRACT_PASS
events=248
kinds=11
violations=0
warnings=1
```

唯一 warning：

```text
advanced_royal_research → 主动声纳（active_sonar）
resolution=missing
```

不是静默 null：事件显式标记 missing，AI 应写“未解析”，不得编造。

## AI 证据侧

- `review_deck.cards.derivatives[]` 现包含：
  - `output_name/card_id/candidate_ids`
  - `text`
  - `stats`（cost/attack/defense/type）
  - `value/status`
- `resource_context.derivative_draw_sources` / `draw_bundle`：把 `plan`、`convoy_hx_175` 等衍生抽牌计入补牌判断。
- 本地复验：`uk-pl-mill` 任务 2 从“补牌少”改为“直接 6 张 + 衍生 21 个，补牌本身不薄”。

## 测试

```text
python -B -X utf8 -m tools.card_analysis.derivative_contract
python -B -X utf8 -m unittest tools.card_analysis.test_derivative_contract
```

测试覆盖：

- 248 事件全量契约 0 violation；
- 11 类 kind 全部出现且被覆盖；
- `explicit_unresolved` 是 warning 不是 violation；
- 未知 kind 必须失败。

## 边界

- 这是**结构契约**，不是每个产物都已校准；天气变体/随机池/开发选择仍需局面。
- `active_sonar` 仍是显式未解析事件。
- 契约通过不等于 G5 通过：G5 还需所有者盲评与任务 4 重做。
