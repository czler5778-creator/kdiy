# 任务 1 答疑：天气 payoff、跳费/爆费、包不完整

日期：2026-11-30  
对应：P3 v10 任务 1（`artifacts/ai-review/p3-real-v10-four.json`）  
性质：解释程序字段与 AI 措辞，不是新的模型回答。

## ① 为什么把“显式天气收益牌”当成必要？

**不应该当成必要。** `review_deck.summary.weather.payoff` 的统计口径是
`payoff_scope=explicit_text_only`：只数卡文里显式提到“天气牌/晴天/降雨/风暴”的卡。
它不统计：

- 预报本身生成的天气变体；
- 按局面选择 2/4/6 费天气带来的即时效果；
- 天气与单位、目标、时机的组合价值。

所以 `payoff=0` 只能说明“没有显式文本收益牌”，不能说明天气轴弱。预报 6 张本身仍会
生成天气，具体价值需要局面/变体/使用机会；AI 应说“无法定价”，而不是把它列为最大短板。
v11 已把分层框架接进 `weather_context.variant_utility`：27 张变体理论值，19 有值、8 缺局面，
未校准；模型应优先用它，而不是 `payoff`。v10 任务 1 的措辞过强，这是产品缺陷，不是所有者理解问题。

## ② 原问题是“费用曲线”，不是“跳费/爆费”

原②问的是：**5 费以上 10 张、均费 3.41，费用偏高**。这是曲线事实：

```text
hist：1费8 / 2费11 / 3费6 / 4费4 / 5费5 / 6费1 / 8费2 / 10费1 / 12费1
5 费以上合计 10 张；均费 3.41
高费端点：鼠式 12、利奥波德 10、澳新军团精神 8×2
```

但“高费”不等于自动短板，必须结合跳费/爆费：

```text
跳费槽：nzans×3 + the_anzac_spirit×2 = 5
临时指挥点：158_nachschub×1（击杀获得 2 指挥点）
“生产”来源：957_volksgrenadier×4（部署将 1 张“生产”加入手中；生产 = 0 费获得 1 指挥点）
```

正确表述应是：“曲线偏高是事实；它是不是最大短板，取决于这些跳费/爆费/补牌能否按时兑现，不能单独判定。”

**更正**：上一版答疑把 ② 写成了“跳费与爆费”，那是补充条件，不是原问题；等于答错了项。原 ② 是费用曲线，这里补回。

## ③ “跳费/高费包不完整”具体怎么来的

`deck_packages.build()` 用 `_by_primary(cards, "ramp")` 取 **primary_role 等于 ramp** 的卡：

- `nzans`：`primary_role=defense`，`roles=[buff, defense, resource]`
- `the_anzac_spirit`：`primary_role=draw`，`roles=[buff, draw, removal, resource]`
- 因此 `package_graph.ramp_high.enablers=[]`
- 而高费 payoffs 非空（黑桃 A、利奥波德、鼠式、澳新军团精神）
- `_status([], high) = "不完整"` → `PACKAGE_INCOMPLETE`

这是 **primary_role 归类**的结果，不是“这套牌没有跳费”。AI 把程序 finding 原样当成
短板，没有交叉核对 `resource_context`；这也是产品缺陷。

**已修正**：`deck_packages._is_ramp` 现在同时看卡文是否“获得/额外获得指挥点槽”，
`nzans` 与 `the_anzac_spirit` 已进入 `ramp_high.enablers`，该包状态为“完整”，
`de-au-ramp` 的 `PACKAGE_INCOMPLETE` 不再出现。`ramp.quality=0` 仍是旧占模权重，不是没有跳费。

### 这属于哪类错误

**不是元功能识别错误。** `meta_effects` 已经正确区分：
`nzans` / `the_anzac_spirit` 是 `grant_cp` + `source_template=grant_cp_slot`；
`158_nachschub` 是 `grant_cp` + `source_template=grant_cp`（临时指挥点）。

错误出在**角色映射与跨层契约**：

1. `_role_profile` 只看 verb：`grant_cp → resource`，把 `source_template` 丢了，卡级 `roles` 没有 ramp。
2. `deck_review` 在聚合层用 `slot_ramp_count` 补了 `role_primary_counts["ramp"]`，但只补计数，没补卡级角色（半实现）。
3. `deck_packages` 只读 `primary_role`（nzans=defense、anzac=draw），所以 `enablers=[]`，误报“不完整”。
4. AI 工具此前不返回 `package_graph`，prompt 也没有要求交叉核对。

所以这是**角色语义的单源不一致（meta 有 source_template，role 只看 verb，package 只看 primary_role）**，属于 schema/契约错误，不是元功能没识别。

**已修**：`_role_profile` 现在把 `grant_cp_slot` 映射为 `ramp`，nzans/澳新军团精神卡级 `roles` 含 `ramp`；158 仍是 `resource`；`review_deck` 暴露 `roles` 与 `package_graph`。

## 产品修正

- `resource_context` 新增 `production_sources` 与 `burst_resource_summary`
  （ramp_slots / temporary_command_points / production_cards / production_potential_cp）。
- 证据包新增 `weather_context`，明确 `payoff_scope=explicit_text_only`、`payoff=0`
  不是天气弱。
- prompt 升到 `ai-review/11`：
  - 规则 17：不得仅凭 payoff=0 或“天气包不完整”断言天气轴弱；无法定价写无法判断。
  - 规则 18：PACKAGE_INCOMPLETE / ramp.quality=0 是 primary_role 归类，必须交叉核对
    resource_context 的跳费槽、临时指挥点与“生产”牌。
- 最新 20 套报告增加“生产”列与第 8 条观察，明确德澳大跳的包不完整是归类缺口。

边界：以上是本地修正，尚无 v11 真实模型复跑；任务 1 仍需所有者确认解释是否成立。
