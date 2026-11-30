# G2–G5 抽查与覆盖（2026-11-29）

性质：源码与程序抽查，**不是所有者盲评**，也不是准确率/胜率测试。现阶段不满足正式 Release 门槛。

> **现行更正（2026-11-30）**：下文 214/248 和 27 张天气全有理论值是上一轮读数。独立复核发现 8 张天气的双方效果或手牌代价可能产生负收益，缺局面时改为明确弃权。现为 19/27 天气有未校准理论值、204/248 衍生事件有条件值，44 项有具体拒绝原因。德澳大跳 5 张事件卡中 2 张可合并、1 张部分贡献、2 张未定价。四任务 v5b 已实跑；所有者已判定整体未通过（原文见 `p3-owner-v5b.json`）。矩阵及原始结果见 `artifacts/ai-review/coverage-matrix-v2.json`、`p3-real-v5b.json`。
>
> **续轮 4（2026-11-30）**：所有者已判定 v5b **整体未通过**：任务 1 只认可“高费终端偏多”，不认可“资源支撑薄”；任务 2/3 接受；任务 4 仅在快攻多时可换交叉火力、慢速多时保留鼠式。对应本地修正已入 prompt v6 与确定性证据包；v6 已于同日复跑 4 次（4/4 schema ok），但第 3 问被所有者否决，整体 **not_passed**；v7 已修待复测。覆盖矩阵补 1 条合法 random 补充探针（不冒充参考卡组），random 类型缺口归零；参考 30 副本身仍无 random。门禁 11/11、CKB 版本包自洽。

## 可重跑证据

```powershell
python -B -X utf8 -m unittest tools.card_analysis.test_context_value tools.card_analysis.test_derivative_value tools.card_analysis.test_derived_cards tools.ai_review.test_tools
python -B -X utf8 -m tools.ai_review.coverage_matrix --check
```

`artifacts/ai-review/coverage-matrix-v2.json` 由 20 副用户参考卡组、10 副 knowledge case 生成：30 副，291 种不同卡，27 个主国/盟国组合，标准合法 25/非法 5。名称启发式分组覆盖快攻 5、中速 1、控制 6、OTK 3、跳费 2，另有 13 副未归类；这不是玩法真实性认证。30 副中有 49 种衍生来源卡，出现 add_named/copy/develop/forecast/shuffle/transform，缺 random 生成样本；全池 216 源卡/248 事件已逐项给出状态。

矩阵分别记录 `derivative_event_pool`（不提供情景时 0 项定价、233 项需情景）与 `derivative_event_theory`（显式默认理论情景下 204 项有条件值、44 项拒绝）；两者是不同输入口径，后者不能当作生产默认估值。

## 固定案例抽查

| 案例 | 当前可核对结果 | 仍缺什么 |
|---|---|---|
| BPF 双开发 | 第一事件 1.5；第二事件 3.6（递归候选 base-only 回退）；合并 5.1 | 真实触发/使用假设；base-only 回退不计候选自身衍生 |
| 158 补给营 +2 指挥点 | `deck_context` 将 `grant_cp` 归到 `command_points`，不算跳费槽；护理队/澳新军团精神才是 `grant_cp_slot` 跳费 | 抽到/部署时机，不能把临时指挥点等同卡分或槽 |
| RAAF 海象预报 | 27 个天气候选及模拟器执行描述可追溯；缺各变体局面效用时明确 `effect_model_missing` | 局面目标/展示方向/使用机会 |
| 第 44 特混舰队 | 原有伤害组件保留，预报事件单列；未把天气收益当 0 | 同上；最左侧伤害条件 |
| 德澳大跳 | 有 6 张预报来源；不再因“显式天气收益卡=0”而扣协同分或建议删除预报 | 天气变体实际收益、对局场面 |
| 79 联队 × 晴天 | 显式权重的同一配对边只计算一次；天气与 79 分别保留卡值 | 边权重尚无可靠标定，不作生产默认加分 |
| 转化 / 洗入 | 转化缺被替换单位效用、洗入缺抽到率时明确拒答 | 对局目标、抽牌时机 |

## 续轮 2：天气 27 变体理论效用与事件覆盖

新增 `context_value.weather_utility()`：从 `weather_effects.VARIANTS` 的执行组件生成**理论、未校准**的点数效用。它不是生产校准，也不是胜率，只用于让 27 张天气候选走同一条 `card_value` 入口。

当前默认 `theoretical=True` 覆盖：

```text
源卡 216 / 事件 248
可给理论值：214
仍明确拒绝：34
  candidate_partial_theory_prior 19
  unresolved 15
```

递归候选现在允许一次 `base_only_derivative` 回退：只计基础卡值，不计其自身衍生，避免递归双算；该回退会在事件结果中标记 `base_fallbacks`。

固定案例：

```text
bpf 第 1 事件 1.5；第 2 事件 3.6（base-only 回退）；合计 5.1
RAAF 海象：derivative_contribution 3.622222；combined_value 9.722222
27 张天气：全部有理论值，范围 1.0–10.0
666 个候选：539 有值，90 递归、37 partial
```

这些数值只代表“在默认理论假设下的条件值”，不是经验校准。  
旧 occupancy 的 248 个 null 未写回；AI 只读 `derivative_context`，不得把它当生产分值。

## 续轮 3：卡组工具暴露衍生账

`review_deck` 的每张卡现在带：

```json
{
  "derivative_value": 3.622222,
  "derivative_combined_value": 9.722222,
  "derivative_events": 1,
  "derivative_unpriced_reason": null
}
```

示例德澳大跳：

```text
RAAF 海象：derivative_value 3.622222；combined 9.722222
第 44 特混舰队：derivative_value 3.622222；combined 5.622222
957 国民掷弹兵团：derivative_value 1.5；combined 6.1
```

卡组返回同时带 `derivative_summary`：

```json
{"cards_with_events": 2, "priced_cards": 2, "unpriced_cards": 0,
 "scope": "theoretical_uncalibrated"}
```

这是把衍生收益接回卡组证据层的第一步；仍未写入旧 occupancy，也未用未校准值替代生产评分。

## 续轮 4：v6 资源/换卡守卫与覆盖补充（2026-11-30）

所有者对 v5b 的判定原文见 `docs/ai-review/p3-owner-v5b.json`：任务 1 `partial`（只认可高费偏多，不认可资源支撑薄）、任务 2/3 `accepted`、任务 4 `conditional`（快攻多时可换、慢速多时保留），整体 `not_passed`。这不是待判定；v6 尚无真实模型复跑，不能声称修复后通过。

本轮只做确定性合同与覆盖补充：

- `_evidence_packet` 新增 `resource_context`，分列补牌包、永久指挥点槽（跳费）、临时指挥点、预报来源、友方回手/撤退复用卡文，并为每类加标签；明确“临时指挥点不是跳费槽”。
- 守卫新增两类拒绝：① 文字称“资源不足/资源支撑薄”而证据包存在上述资源通道时，写 `resource_claim_conflict` 并把 high 降为 medium；② 换卡 `when`/`keep_when` 为空或过于笼统（“任何情况/不需要”等）时过滤。
- 换卡仍逐条走 `_apply_changes` 的副本上限与构筑校验；`validation_scope=deck_legality_only`，不证明效果收益。
- 覆盖矩阵补 `synthetic-random-add`：从 `uk-de-control` 换入 1 张 `atlantic_convoy`（合法），只作 random 衍生类型补充探针，不冒充第 31 副参考卡组。矩阵现记录 `derivative_types_in_reference=["random"]`、`derivative_types=[]`。
- 理论覆盖口径仍是 204/248 有条件值、44 项明确拒绝（19 partial + 10 天气局面 + 15 身份/状态/交付）；无静默 null。旧 occupancy 未写回。

复跑（本轮实测）：

```text
定向 182 项 OK（context_value / derivative_value / derived_cards / ai_review tools /
desktop ai_review / coverage_matrix / sim combined clauses / sim effect lang）
desktop/app.py --selftest：SELFTEST OK (54 checks)
tools/mvp/test_corrections.py：PASS（14 项，1 skip）
tools/mvp/test_radar.py：PASS（14 项）
tools/mechanics/test_current_rules.py：5/5 OK
tools/sim/test_sim_fast_pins_extends_423.py：4/4 OK
coverage_matrix --check：COVERAGE_MATRIX_PASS decks=30 cards=291
version_bundle --check：VERSION_BUNDLE_OK 219 26
round_kit check --batch ai-review-v7：571 套件 / 5473 测试 / 0 跳过 / source_unchanged=true / 848.6s；
全步骤 exit 0；全池 1646 complete=1646；gates 11/11；green snapshot e9da9f50aff434da
```

全量轮次只证明本轮源码回归与门禁稳定，不改变 P3 未通过、G3 未标定、G6 未发布的事实。

## 续轮 5：P3 v6 真实复评（2026-11-30）

所有者授权 4 次真实调用；`tools/ai_review/p3_real_v6.py --authorized` 强制 `--authorized` 并在包装层按模型调用次数计数，`use_cache=False`、`schema_retry=False`。实测：**4 次模型调用 / 4 个评审请求 / 98.1 秒 / deepseek-flash / 4 个 schema=ok**。结果 `artifacts/ai-review/p3-real-v6.json`（SHA-256 `8fb72c034f0bb1e726a8070355dd23b981365b8c4dc75f4fb216e205a71b9e0a`），未写 occupancy、未应用换卡。

四个回答：

1. 最大短板：明确“资源本身并不薄”，列出 draw 10、跳费槽 5、158 临时指挥点、forecast 6；短板改为方向兑现、buff/站场薄弱与高费曲线。
2. 158：正确说明是击杀触发 2 个临时指挥点的资源件，不是跳费槽。
3. 暂避锋芒→虎式 H：给出 `when`/`keep_when` 条件方案，写明高费卡手与低费回手协同代价；`validated=true / deck_legality_only`。
4. 可执行换卡：`maus→crossfire`，`when=快攻/中速较多、Maus 常卡手`，`keep_when=慢速内卷、需要 12 费终结时保留`；与所有者“快攻多可换、慢速保留鼠式”的取舍一致。`validated=true / deck_legality_only`。

真实结果同时暴露两处守卫误报：模型写“不能据此断言资源不足”“不能断言该替换普遍更优”，旧守卫仍按肯定主张标记。已改为否定语境感知，并放宽对“未重新运行 validator / validated=false”陈旧说明的清理；用保存的模型原文做本地重放，**0 次新模型调用**。原文与重放前状态备份为 `p3-real-v6-before-guardrail-replay.json`（SHA-256 `9055f5ec0c40f41dc32e74804c7cf96c19d710a106cb424d3414c1c4782b0710`）。

边界：4/4 schema 通过不等于质量通过；所有者已否决 v6 第 3 问——虎式 H 作为慢速大件不合格（笨重、8 费、油费 3、8/8 易被解、无及时收益，常空过一回合），v6 整体 `not_passed`；任务 1/2/4 本轮未逐项判定；v5b 仍为 `not_passed`；G2–G4 未校准；G6 未发布。P3 后定向 37 项、桌面自测 54/54、docs links 9/9、manifest PASS；更早的全量 v7 通过，最终代码未再跑全量轮次。

### 续轮 6：v7 虎式 H 前提否定（2026-11-30）

所有者对 v6 第 3 问的原文见 `docs/ai-review/p3-owner-v6.json`：虎 H 不是合格的慢速大件，v6 不应给条件换卡，而应先指出前提错误。本轮修正：

- `tools/card_analysis/card_notes.json` 记录 `tiger_ih: scope=slow_deck_finisher, verdict=not_qualified`，来源为 owner 2026-11-30 判定。
- `get_card` 与 `mentioned_cards` 返回 `owner_note`；prompt 升到 `ai-review/7`，规则 13 要求高费、高油费、无立即收益的身材件不能仅凭身材/重甲当慢速合格大件。
- 守卫在换入卡带 `owner_note.verdict=not_qualified` 且理由/环境涉及慢速、控制、后期、终结、大件时过滤换卡并写未核实；不再允许条件换卡绕过。
- 验证：`desktop.test_ai_review` + `tools.ai_review.test_tools` 28/28；tiger H 慢速换入被过滤；coverage matrix 将 v6 记为 `not_passed`。
- **真实复测（1 次授权调用，2026-11-30 09:04）**：`p3-real-v7-task3.json`（SHA-256 `1e8dc4ce4a7e83a9115a2829f51679345dc25a3824dca807a540cf0bef917716`，37.8s）。回答明确“**不建议把暂避锋芒换成虎式坦克 H 型**”，引用 owner_note、8 费/8/8/油费 3/无立即收益、理论分低置信、曲线偏高、buff 薄弱、资源不薄；`proposed_changes=[]`。
- 该拒绝文本曾误触发“文字给出具体换卡”，已改为否定语境感知（`_has_unnegated_swap_text`）并本地重放，0 次新模型调用；备份 `p3-real-v7-task3-before-guardrail-replay.json`（SHA-256 `45b6a0d3d06a78cff7871f0a9b874847f63fcb42b602ca46fc88f72283a19c7f`）。
- **所有者判定**：v7 第 3 问 accepted（算通过），但指出回答本质是重复 owner_note，没有让 AI 理解其他大单位/卡牌；原文 `docs/ai-review/p3-owner-v7.json`。v7 其余三问未复跑，不能宣称 P3 整体通过。

### 续轮 7：v8 高费单位泛化（2026-11-30）

所有者要求把“虎 H 不合格”从单卡裁决升级为可泛化理解。新增 `tools/card_analysis/unit_viability.py`，对所有 7+ 费单位输出 cost/operation_cost/attack/defense/immediate_impact/meaningful_effect/pure_stat/tempo_risk/removal_risk/slow_deck_fit/reason；明确是启发式、未校准，owner_note 只是约束不是唯一判据。

- `get_card`、`mentioned_cards` 与新增 `big_unit_profiles` 返回该画像，模型能看到卡组内及其他高费候选。
- prompt 升到 `ai-review/8`，规则 14 要求用 unit_viability 解释任何 7+ 费单位靠什么立即影响场面，不要只复述 owner_note。
- 守卫泛化：`slow_deck_fit=not_qualified` 且语境涉及慢速/控制/后期/终结/大件时过滤，不再只认 `tiger_ih`。`lancaster_mk_i`（8 费纯身材轰炸机）同样被拦；`big_red_one`、`m26_pershing` 有正向静态功能，只标 conditional，不一刀切。
- 验证：`desktop.test_ai_review` + `tools.ai_review.test_tools` + `test_unit_viability` 33/33；tiger/lancaster 均 `not_qualified`。
- **真实复测（1 次授权调用，2026-11-30 09:17）**：`p3-real-v8-generalization.json`（SHA-256 `6e0ba387f75f2b32adf5805ba65bbe95365aafbe8a177adf112ea29036e98a59`，39.9s，`ai-review/8`）。对比题“虎式 E vs 虎王，谁更适合慢速大件”，回答用 unit_viability 判虎式 E（8 费 7/7、油 3、无立即影响、纯身材）为 `not_qualified`，虎王（12 费 10/10、部署/行动获得指挥点）为 `neutral`；虎式 E 没有 owner_note，因此不是复述。另给条件换卡 `tactical_retreat→king_tiger`，`validated=deck_legality_only`。
- **所有者判定**：v8 对比题 accepted_with_followup——算是理解了，但要结合卡组搭配/组合技与主国特征（美国更跳费慢速），并指出虎王在德国铺场/虎王 OTK 中的终端核心作用；原文 `docs/ai-review/p3-owner-v8.json`。

### 续轮 8：v9 组合技与主国上下文（2026-11-30）

已有 `context_value.deck_context`（轴/天气/跳费/配对边）与 `deck_review`（包/曲线/威胁），但 AI 证据包没有显式给具名组合技和主国倾向；v8 仍是单卡画像。v9 新增：

- `combo_notes.json`：虎王德国铺场（德国单位≥3）、虎王 OTK（第二战线 + 3 号 F；转变战法/重新部署为可选日本件），来源 owner 2026-11-30，机制未模拟。
- `nation_profiles.json`：德国 `board_flood_midrange_otk`、美国 `ramp_slow`、澳新为观察项；主国倾向只是先验。
- `context_notes.py`：按卡组计算 combo `active/near/not_active`、缺失件、德国单位数；`nation_context`。
- 证据包增加 `nation_context`、`mentioned_cards[*].combo_context`、`big_unit_profiles[*].combo_context`；prompt 升到 `ai-review/9`，规则 15 要求组合技成立/接近时不能只凭高费一刀切。
- 当前 `de-au-ramp`：德国单位≥3 → 德国铺场 `active`；虎王 OTK `not_active`（缺 `second_front`、`panzer_iiif`）。
- 验证：定向 36/36、桌面自检 54/54、docs links 9/9、coverage matrix `--check` 通过。
- **未做**：v9 尚无真实模型复跑；需 1 次授权调用验证组合技/主国语境是否真的被使用。

### 续轮 9：v10 卡组宽度（2026-11-30）

所有者补充：要考虑**什么样的卡组才能稳定铺场**；德澳大跳不太能稳定铺场，参考卡组中苏澳进攻、日苏、日澳、美苏、苏美快攻算宽卡组。v9 只数德国单位数量不够。

- `context_notes.board_width_context`：单位数、低费（≤3）单位、低费占比、铺场产出、群体增益 → `score 0–4` / `strong/medium/weak`，启发式未校准。
- 实测：`de-au-ramp` 19 单位 / 10 低费 / 0.53 → `weak`；`su-au-aggro`、`jp-su-aggro`、`jp-au-aggro`、`su-us-aggro`、`us-su-aggro` → `strong`；`德苏老兵`、`德芬车` → `strong`。
- `combo_notes` 的“德国铺场虎王”增加 `board_width=strong` 条件：德澳大跳为 `not_active`，`德苏老兵` 为 `active`；虎王 OTK 仍缺 `second_front`/`panzer_iiif`。
- 证据包新增顶层 `board_width`；prompt 升到 `ai-review/10`，规则 16 要求 ramp/control 不能假设能铺场。
- 验证：定向 38/38、桌面自检 54/54、docs links 9/9、coverage matrix `--check` 通过。
- **真实复测（1 次授权调用，2026-11-30 09:40）**：`p3-real-v10-boardwidth.json`（SHA-256 `46433e524dcdd815ff378c29a6d93e5ebe9acf0225375ce6e01dd942235aab1f`，47.9s，`ai-review/10`）。回答按三种情况：普通慢速条件终端；德国铺场是最合理形态但本套 `board_width=weak`（19 单位/10 低费/0.526/score1），组合 `not_active`；OTK `not_active` 缺 `second_front`/`panzer_iiif`，可选日本件与 Anzac 不匹配。`proposed_changes=[]`。
- **所有者判定**：v10 这题 **accepted（通过）**，原文 `docs/ai-review/p3-owner-v10.json`；`combo_nation_context`、`board_width_context`、`v10_board_width` 均记为 accepted。
- **未做**：P3 四问在 v10 下未整体复跑；v10 只验证卡组宽度/虎王组合这一题。

### 续轮 10：P3 v10 四问整体复跑（2026-11-30）

4 次授权调用 / 117.8 秒 / 4 个 schema ok，结果 `p3-real-v10-four.json`（SHA-256 `d5ee5fdf07f47213c7691b3498be21d323da0e5c7c8ae8fe8c20465f98c430a7`）。

- 任务 1：补牌充足，不归因缺牌；天气 forecast 6/payoff 0 只说明显式收益缺失；board_width weak、ramp/high-cost 不完整、高费曲线；不换卡。
- 任务 2：158 是临时指挥点资源触发器，不是跳费槽；需其他去除完成击杀。
- 任务 3：明确拒绝虎 H；unit_viability + owner_note；不换卡。
- 任务 4：`maus→crossfire` 条件方案，快攻/中速宽场时换、慢速保留；`validated=deck_legality_only`。

守卫误报：任务 3 的“换成 8 费虎式会…”与卡文引文“加入手中”被旧规则误判为文字换卡；已收窄为动作词（去掉/移除/删除/补入），本地重放 0 次新调用，备份 `p3-real-v10-four-before-guardrail-replay.json`（SHA-256 `e362a41603d4f53a3e1f47a62242b2359d168b65e308bac1896d7c7390144d4a`）。

所有者判定：任务 1 选 **A**（高费是事实，但必须结合跳费/爆费判断，不能单独当短板）；任务 2/4 认，任务 3 已 accepted。任务 1 的答疑见 `docs/ai-review/task1-weather-ramp-explanation.md`：① 显式 payoff 不是必要，已接 `weather_context.variant_utility`（27 变体，19 有值/8 缺局面）；② 高费是事实，跳费 5 槽、158 临时指挥点、957×4 生产要一起看；③ **已修正** `deck_packages._is_ramp`，nzans/the_anzac_spirit 已进入 `ramp_high.enablers`，包状态“完整”，`PACKAGE_INCOMPLETE` 不再出现。①/③ 修正待所有者确认。

上下文分析增强：最新 20 套报告已从单一 `board_width` 扩展到宽度、曲线、资源（补牌/跳费/生产/天气）、交互/威胁、包完整性、一致性/证据覆盖、原型/主国/tier 多轴；见 `docs/ai-review/owner-decks-context-20261129.md`，`de-pl-walk` 代码不合法。

### 续轮 11：v11 四问整体复跑（2026-11-30）

4 次授权调用 / 110.1s / 4 schema ok，结果 `p3-real-v11-four.json`（SHA-256 `14230b4aae1d1c888799860b07cd98a84c9d343d7562befb260b49667fe78dcd`）。任务 1 改判最大短板为“宽场/低费站场不足”，明确不是补牌/跳费资源不够，写出 5 跳费槽、1 临时 CP、4 张生产、6 预报，天气 27 变体 19/7 不再用 payoff 判弱；任务 2 正确区分临时 CP 与跳费；任务 3 再次拒绝虎 H；任务 4 给 Hs 129→抑制的条件方案。所有者判定：任务 1/2/3 **accepted**，任务 4 **rejected**（`p3-owner-v11.json`）。根因：KDIY/DSH 会话只拿到角色/包摘要，`review_deck.cards` 没有 `effect`/`meta_effects`，看不到 Hs 129 的自身 +2 与部署战斗，只能信 `buff` 标签。已修：证据返回 `effect`/`meta_effects`/`role_detail`；self-buff 归 `pressure`，Hs 129 不再进 buff 包；prompt v12 规则 19。

v12 任务 4 首次真实尝试（1 次，59.5s）返回 `AI_SCHEMA_INVALID`。复查证据包 **30,937 字符**，旧 `json.dumps(packet)[:24000]` 截断在 `package_graph` 中间，模型收到非法 JSON；不是任务 4 判断。已改 `_model_packet` 去重压缩、`_evidence_text` 超限报错而不截断，并加测试锁定合法 JSON ≤24000。第二次（1 次，68.7s）证据合法 20,047 字符仍 schema invalid。第三次（1 次，63.1s）原始输出 1,427 字符、`finish_reason=max-tokens`，在 evidence 中途截断，确认是**输出 token 上限**。已加 prompt 规则 20（总输出 ≤1200 字）并升到 v13；任务 4 仍需最后 1 次调用。

v17 任务4复跑给出蝾螈→抑制，但没有 alternatives；v17 只在 prompt 要求、schema 未强制。已加硬门禁：换卡类问题必须至少 1 个 alternatives；同时修“资源不支持笼统称资源薄”的误报。prompt v18，任务4待重跑。

G5 盲评 v2（4 套未参与规则开发卡组）：任务1 苏法控制 8/8 accepted；任务2 英波断水 4/8 rejected（第46突击队→“计划”、汉普郡团→“护航队”等衍生过牌未计入，AI 说补牌少）；任务3 德意直伤 8/8 accepted；任务4 日法抵抗 rejected（主方案/备选所有者认为不行，未给分）。总分 20/32，G5 **not_passed**。v21 已加 `derivative_draw_sources`/`draw_bundle` 与规则25；在 uk-pl-mill 上复验，回答改为“直接 6 张、衍生 21 个，补牌不薄”，但这是修复验证、不是新盲评样本。

全量回归：571 套件 / 5473 测试 / 0 skip / `source_unchanged=True` / gates 11/11 PASS / 947.9s；汇总 SHA-256 `acdac04d…`。首次失败为 task1 链接路径和工作池 seal 陈旧，已修正并重新封印。

## 仍不能通过的发布项

- G2：普通/衍生统一入口已运行；19 张天气变体有未校准理论值，8 张因双方局面或手牌代价缺失而明确弃权。其余理论值仍依赖固定目标数量。
- G3：轴、目标群体、饱和与配对结构可见；边际计算仅接受显式权重，尚无可靠自动权重。
- G4：新接口 248 事件无静默 null；现行理论情景下 204 项有值、44 项明确拒绝（19 partial/10 weather state/15 unresolved）；递归候选使用 base-only 回退并标记；旧 occupancy 不写回。
- G5：覆盖矩阵已建并补 random 补充探针；四类决策任务 v5b 整体未通过；v6 4/4 schema ok 但第 3 问被否决；v7 第 3 问 accepted；v8 泛化 accepted；v10 卡组宽度 accepted、四问任务 1 选 A/2/3/4 accepted；v11 四问任务 1/2/3 accepted、任务 4 rejected；独立人工/所有者盲评仍未执行。
- G6：正式 Release 受 P2/P3 门槛约束，当前不能标完成。

## 四任务真实抽查（本轮已获发送授权；模型原版 prompt v3）

使用用户参考卡组 `de-au-ramp`，同一代码按四个问题分别调用 DeepSeek/DSH，`use_cache=False`，共 4 次，未超过授权上限。第一次未授权的沙箱尝试因 profile 写入 EPERM 而没有得到模型响应；随后自动审批拒绝对外传输；取得用户明确授权后才执行以下四次。这里记录的毫秒数是进程内调用耗时，非大样本 P95。

| 用户任务 | 返回 | 耗时 | 观察 |
|---|---|---:|---|
| 最大短板 | 合法 `kdiy.ai-review/1`，证据 6 条 | 18.8 秒 | 指出增益/站场薄、曲线偏高与低置信；仅结构筛查 |
| 为什么带 158 | 合法 schema，证据 6 条 | 23.9 秒 | 引用了新 `context_state.axes.ramp_high`；却声称无法确认精确卡文，属于证据使用不足 |
| 为什么换暂避锋芒→虎式坦克 H 型 | 合法 schema，拒绝换卡 | 23.1 秒 | 正确指出费用与低费动作代价；错误声称缺虎式卡 ID/卡文，尽管本地库可查 |
| 给可执行换卡 | 合法 schema，明确拒答 | 24.1 秒 | 解释低置信与缺候选证据；没有形成可执行建议，不能算“建议能力通过” |

针对第三项：`desktop/ai_review.py` prompt v4 在模型调用前把问题里能精确匹配的候选卡事实放进 `mentioned_cards`，并要求查卡后才能声称缺卡。`deck_optimizer.py` 同时去掉没有变体估值支撑的固定天气包奖励；德澳大跳本地优化器不再因“补显式天气 payoff”推荐换卡。两处修改仅做了本地测试；**4 次真实调用全部发生在修改前，修改后的真实质量尚未复验**。

衍生候选表现绑定 `weather_cards.py` 与 `weather_effects.py` 双哈希，27 张天气每张有模拟器执行计划，仍无默认效用。显式嵌套情景可估候选自身的衍生收益；循环自复制拒答，避免无限递归。合成情景单测仅核算公式，不能作为生产效用证据。

## 所有者盲评输入模板

对四个问题各选至少 1 副未用于规则开发的卡组，记录卡组代码/版本/目标、AI 原回答、你认可的结论与理由：

1. 为什么带这张？
2. 为什么换这张？
3. 这套牌最大短板是什么？
4. 给我一个可执行换卡。

按事实正确、上下文恰当、建议可执行、代价说明、拒答合理逐项判定。未收到这份独立记录前，不能用程序自测替代盲评。
