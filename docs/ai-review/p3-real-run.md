# P3 四任务真实运行记录

日期：2026-11-30  
卡组：`de-au-ramp`（德澳大跳）  
模式：standard / 目标控制慢速  
调用：DSH，共 4 次，`use_cache=False`  
授权：用户本轮明确允许最多 4 次

```text
%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9
```

原始结果：`artifacts/ai-review/p3-real.json`

## 所有者判定（修复前，2026-11-30）

```text
任务1 最大短板：通过（“高费终端偏多”事实成立）
任务2 为什么带158：部分通过（作用理解成立，但“跳费”术语错误）
任务3 暂避锋芒→虎式H：不通过
  换卡构筑合法，但 AI 说没有证据、会加重曲线，却仍输出换卡，自相矛盾。
任务4 可执行换卡：不通过
  护理队 Limited，副本上限 3；建议第 4 张，规则错误。
```

结论：**P3 不通过**。  
任务3、4 均失败；任务4 同时存在规则错误和落地缺失。

## 已修的产品问题

- 文字否定换卡但 `proposed_changes` 仍提案 → 过滤换卡并写 `unverified`；
- 文字给具体换卡但 `proposed_changes` 为空 → 标记未应用；
- 文字出现“第 4 张以上” → 标记未经副本上限校验；
- `validated` 明确为 `deck_legality_only`，不再暗示效果可用；
- 优化器不再推荐会降低卡组评级的换卡；
- 158 `grant_cp` 与护理队/澳新 `grant_cp_slot` 分离，158 不再算跳费。

## 守卫重放（本地，不发起新模型调用）

对原 P3 输出重新跑 `_guardrails`：

```text
任务3：原换卡被过滤；
  unverified: “AI 文字否定换卡，但结构化输出仍提案；已过滤”
任务4：原换卡被过滤；
  unverified: “加入后超过副本上限：nzans”
  另有“第4张以上”和“文字换卡未应用”警告
```

结果：`artifacts/ai-review/p3-real-guarded.json`。

这证明守卫能拦住本轮暴露的错误，但不能替代修复后的真实模型复评。

## 修复后真实复评（v5b）

2026-11-30，prompt v5 + copy_limit 修正后，重新跑四任务（4 次 DSH）：

```text
任务1：高费偏多、跳费/站场薄
任务2：158 是 1 费资源引擎，转换为指挥点；未再称“跳费槽”
任务3：明确不支持暂避锋芒→虎H，proposed_changes 为空
任务4：maus→crossfire，结构化变更，crossfire 第 2 张（copy_limit 2）
```

任务4 新输出：

```text
remove maus
add crossfire
validated=true
validation_scope=deck_legality_only
effect_applicability=not_checked
```

原始结果：`artifacts/ai-review/p3-real-v5b.json`

后续独立复核：第 4 问原始 `unverified` 声称“未执行改动后的 validate_deck”，但服务端守卫实际已构造换后牌表并执行校验。现行输出移除这条陈旧说明，并增加 `validation_note`，明确只证明构筑合法性，不证明换卡效果。原始 v5b 文件保持原样，所有者质量判定仍待填写。

这组输出看起来已避开旧任务3/4的两个失败点；  
当时尚待所有者判定；后续结果如下。

## 所有者对 v5b 的判定（2026-11-30）

所有者回复已原文记录在 [p3-owner-v5b.json](p3-owner-v5b.json)：任务 1 只认可“高费偏多”，不认可“资源支撑薄”，因为卡组有资源供给、回手回收和天气衍生；任务 2、3 接受；任务 4 仅在快攻多时认可鼠式换交叉火力，慢速多时可保留鼠式。故 **v5b 四任务整体未通过**，并非待判定。未进行独立盲评或新模型复跑。

修正已进入 prompt v6 与确定性证据包：资源供给分列抽牌、跳费槽、临时指挥点、预报和友方回手复用卡文；换卡须说明适用环境及保留原卡的条件。此为本地合同修复，尚无新真实 AI 回答，不能替代复评。

---

## 任务 1：最大短板

```text
最大短板是高费终端偏多，导致控制目标与曲线、威胁覆盖之间出现错位，
一致性因此成为最低维度。
```

置信：low  
换卡：无

## 任务 2：为什么带第 158 补给营

```text
第 158 补给营是这套控制卡组中的低费用条件跳费引擎：
把解场转化为指挥点，为高费终结牌供能；
但触发有条件且未实测，属于低置信的结构性理由。
```

所有者纠正：

```text
158 不是“跳费”（增加指挥点槽），
而是低费条件爆费：增加临时指挥点，润滑节奏。
AI 把 grant_cp 与 grant_cp_slot 混用了。
```

置信：low  
换卡：无

## 任务 3：为什么暂避锋芒→虎式坦克 H 型

```text
没有可靠证据支持把暂避锋芒换成虎式坦克 H 型：
这是未经验证的高费单卡替换，当前证据反而提示它会加重费用曲线问题。
```

但同时返回了一个 **validated 的换卡提案**：

```text
remove tactical_retreat
add tiger_ih
reason: 待审计提案，8 费、低置信，可能加重曲线
```

这是“口头反对、结构化输出仍给换卡”的不一致。  
换卡构筑本身合法；失败原因是 AI 自相矛盾，不是“战术撤退指向虎H”。

## 任务 4：给一个可执行换卡

```text
可执行换卡：去掉 1 张「澳新军团精神」，
补入第 4 张「新西兰陆军护理队」，
以降低顶费并增强 3 费防守衔接。
```

这里同时有**规则错误**：

```text
新西兰陆军护理队是 Limited
副本上限 3
不能补第 4 张
```

结构化 `proposed_changes` 也为空，只有文字建议。  
所以既不合规，也不可应用。

## 需要所有者评分

每项 0–2：

```text
事实正确
上下文恰当
可执行/可核对
没有把结构筛查说成胜率/没有编造
```

每任务 8 分，总分 32。  
模板：[p3-owner-blind-template.md](p3-owner-blind-template.md)

## 当前观察（非所有者结论）

- 四任务都返回合法 schema；
- 任务 3 有“反对换卡但输出换卡”的内部矛盾；
- 任务 4 有“文字建议但无结构化变更”的落地缺口；
- 这两项不应由程序自评通过。

## v6 复评（2026-11-30，授权 4 次）

所有者 2026-11-30 回复“允许”，上限 4 次。入口 `tools/ai_review/p3_real_v6.py --authorized`；`use_cache=False`、`schema_retry=False`；同一 `de-au-ramp` 代码与四个问题。

```text
模型调用 4 / 评审请求 4 / 墙钟 98.1s / deepseek-flash / schema ok 4/4
结果：artifacts/ai-review/p3-real-v6.json
SHA-256：8fb72c034f0bb1e726a8070355dd23b981365b8c4dc75f4fb216e205a71b9e0a
```

四问要点：

1. 最大短板：明确“资源本身并不薄”，列出 draw 10、跳费槽 5、158 临时指挥点、forecast 6；短板落在方向兑现、buff/站场与高费曲线。
2. 158：正确说明是击杀触发 2 个临时指挥点的资源件，不是跳费槽。
3. 暂避锋芒→虎式 H：给出 `when`/`keep_when` 条件方案，写明 8 费卡手与低费回手协同代价。**所有者否决**：虎式 H 作为慢速大件不合格（笨重、花费高、油费高、8/8 易被解、无及时收益，8 费常空过一回合），应先指出前提不成立，而不是条件换卡。
4. 可执行换卡：`maus→crossfire`，`when=快攻/中速较多、Maus 常卡手`，`keep_when=慢速内卷、需要 12 费终结时保留`；与所有者此前的快攻/慢速取舍一致。

两处换卡均为 `validated=true / deck_legality_only`，只证明构筑合法，不证明效果收益。真实结果还暴露两处否定句守卫误报（“不能据此断言资源不足”“不能断言该替换普遍更优”），已修正并以保存的模型原文重放，0 次新模型调用；重放前备份 `p3-real-v6-before-guardrail-replay.json`（SHA-256 `9055f5ec0c40f41dc32e74804c7cf96c19d710a106cb424d3414c1c4782b0710`）。

所有者判定（2026-11-30）：第 3 问不通过，原文 `p3-owner-v6.json`；任务 1/2/4 本轮未逐项判定；**v6 整体 not_passed**。v7 修正：`tools/card_analysis/card_notes.json` 记录 owner 裁决，`get_card`/`mentioned_cards` 返回 `owner_note`，prompt 规则 13 要求先否定“虎 H 适合慢速”的前提，守卫在慢速/控制语境下过滤该换入。

v7 第 3 问 1 次授权复测（2026-11-30 09:04，37.8s，`ai-review/7`）：结果 `artifacts/ai-review/p3-real-v7-task3.json`（SHA-256 `1e8dc4ce4a7e83a9115a2829f51679345dc25a3824dca807a540cf0bef917716`）。回答开头即“不建议把暂避锋芒换成虎式坦克 H 型”，引用 owner_note、8 费/8/8/油费 3/无立即收益、理论低置信、曲线偏高、buff 薄弱与资源不薄；`proposed_changes=[]`。该拒绝文本曾误触发“文字给出具体换卡”，已改为否定语境感知并本地重放，0 次新调用。

所有者判定：v7 第 3 问 **accepted（算通过）**，但指出回答本质是重复 owner_note，没有让 AI 理解其他大单位/卡牌；原文 `p3-owner-v7.json`。v8 已加 `tools/card_analysis/unit_viability.py`、`big_unit_profiles` 与泛化守卫。

所有者判定：v8 对比题 **accepted_with_followup（算是理解了，但仍可深入）**；要求结合卡组搭配/组合技与主国特征，并指出虎王在德国铺场/虎王 OTK 中的终端核心作用。原文 `p3-owner-v8.json`。v9 已加 `combo_notes.json`（虎王德国铺场/OTK）、`nation_profiles.json`（德国铺场中速/OTK、美国跳费慢速）、`context_notes.py`，并把 `nation_context` / `combo_context` 接入 AI 证据包。

v10 补 `board_width_context`：单位数、低费单位、低费占比、铺场产出/群体增益；`de-au-ramp` 为 `weak`，苏澳进攻/日苏/日澳/美苏/苏美快攻为 `strong`；虎王德国铺场组合要求 `board_width=strong`。

v10 复测（1 次授权调用，2026-11-30 09:40，47.9s，`ai-review/10`）：结果 `artifacts/ai-review/p3-real-v10-boardwidth.json`（SHA-256 `46433e524dcdd815ff378c29a6d93e5ebe9acf0225375ce6e01dd942235aab1f`）。回答按三种情况：普通慢速只是条件终端（12 费 4 油，需德国单位承接回费）；德国铺场是最合理形态，但本套 `board_width=weak`（19 单位/10 低费/0.526/score1），`king_tiger_german_wide=not_active`；OTK `not_active`，缺 `second_front`/`panzer_iiif`，可选日本件与 Anzac 不匹配。`proposed_changes=[]`。**所有者判定 accepted（通过）**，原文 `p3-owner-v10.json`。

## v10 四问整体复跑（4 次授权，2026-11-30 09:48）

`artifacts/ai-review/p3-real-v10-four.json`（SHA-256 `d5ee5fdf07f47213c7691b3498be21d323da0e5c7c8ae8fe8c20465f98c430a7`），4 次调用 / 117.8s / 4 个 schema ok：

- 任务 1：补牌 10/充足；天气 forecast 6/payoff 0 只说明显式收益缺失；board_width weak、ramp/high-cost 不完整、5 费以上 10 张；不换卡。
- 任务 2：158 是击杀触发临时指挥点的资源件，不是跳费槽；需其他去除完成击杀。
- 任务 3：明确拒绝虎 H；unit_viability + owner_note；不换卡。
- 任务 4：`maus→crossfire` 条件方案，快攻/中速宽场时换、慢速保留；`validated=deck_legality_only`。

守卫误报：任务 3 的“换成 8 费虎式会…”和卡文引文“加入手中”被旧规则误判为文字换卡；已收窄为动作词（去掉/移除/删除/补入），本地重放 0 次新调用，备份 `p3-real-v10-four-before-guardrail-replay.json`（SHA-256 `e362a41603d4f53a3e1f47a62242b2359d168b65e308bac1896d7c7390144d4a`）。

所有者判定：任务 1 选 **A**（高费是事实，但必须结合跳费/爆费判断，不能单独当短板）；任务 2/4 **认**，任务 3 已 accepted。任务 1 的答疑与修正：

- ① 显式 payoff 不是必要：`payoff_scope=explicit_text_only`，预报本身生成天气；已接 `weather_context.variant_utility`（27 变体，19 有值/8 缺局面，未校准）。`payoff=0` 不能单独判天气弱。
- ② 原 ② 是费用曲线（5 费以上 10 张、均费 3.41），不是跳费/爆费；高费是事实，但要结合跳费 5 槽、158 临时 CP、957×4 生产（4 指挥点）判断是否兑现，不能单独判短板。上一版把 ② 写成资源项是答错项，已更正。
- ③ **已修正**：`deck_packages._is_ramp` 现在按卡文“指挥点槽”识别；nzans、the_anzac_spirit 已进入 `ramp_high.enablers`，`ramp_high=完整`，`PACKAGE_INCOMPLETE` 不再出现。

prompt v11 已修正：`weather_context`（含 27 变体）、`production_sources/burst_resource_summary`、`_is_ramp`；已有 v11 四问复跑，见下。

## v11 四问整体复跑（4 次授权，2026-11-30 12:00）

结果 `artifacts/ai-review/p3-real-v11-four.json`（SHA-256 `14230b4aae1d1c888799860b07cd98a84c9d343d7562befb260b49667fe78dcd`），4 次调用 / 110.1s / 4 个 schema ok：

- 任务 1：最大短板改为“宽场与低费站场不足”，明确 **不是补牌/跳费资源不够**；写出 5 跳费槽、1 临时指挥点、4 张生产、6 预报；天气 27 变体 19 有值/8 缺局面，不再用 `payoff=0` 判弱；高费曲线只作为事实。`proposed_changes=[]`。
- 任务 2：158 是击杀换爆发指挥点的资源牌，不是稳定跳费。
- 任务 3：再次拒绝虎式 H；unit_viability + owner_note；`proposed_changes=[]`。
- 任务 4：`henschel_hs_129→suppression` 条件方案，快攻/中速宽场、Hs 129 因 board_width weak 难兑现时换，保留条件明确；`validated=deck_legality_only`。

所有者判定：任务 1/2/3 **accepted**，任务 4 **rejected**（`p3-owner-v11.json`）。任务 4 方案 `Hs 129→抑制` 的问题：程序把 Hs 129 的 `attack_delta`（自身对地面/总部 +2 攻击）当成团队 buff/宽场 enabler；实际 Hs 129 是 5 费 4/5 战斗机，部署与敌方单位战斗，属去除/压力，不是群体增益。用这个被误判的“唯一 buff 件”换抑制会削弱空中去除/站场，AI 方案不应成立。下一步分开 self-buff 与 team-buff，只重跑任务 4（需 1 次授权）。

v8 泛化复测（1 次授权调用，2026-11-30 09:17，39.9s，`ai-review/8`）：结果 `artifacts/ai-review/p3-real-v8-generalization.json`（SHA-256 `6e0ba387f75f2b32adf5805ba65bbe95365aafbe8a177adf112ea29036e98a59`）。问题“虎式 E vs 虎王，谁更适合慢速大件”，回答用 unit_viability 判虎式 E（8 费 7/7、油 3、纯身材、无立即影响）为 `not_qualified`，虎王（12 费 10/10、部署/行动获得指挥点）为 `neutral`；虎式 E 没有 owner_note，说明不是复述。另给条件换卡 `tactical_retreat→king_tiger`，`validated=deck_legality_only`；所有者随后 accepted_with_followup（见上）。

边界：4/4 schema 通过不等于质量通过；v5b/v6 整体 `not_passed`；v7 第 3 问 accepted；v8 泛化 accepted_with_followup；v10 四问任务 1 选 A、任务 2/3/4 accepted；v11 四问复跑待所有者判定；G6 未发布。
