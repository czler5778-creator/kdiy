# KDIY AI 评审助手 — ChatGPT 交接包

状态：2026-11-30（续作 v6）  
仓库：`D:\项目\kards DIY`  
分支：`main`  
最新提交：以 `git log -1 --oneline` 为准（本轮续作提交）  
最新 Release：`v0.11.2-demo`（G6 正式 Release 仍未发布）

> 现行更正（2026-11-30）：G1 候选卡表已建；天气双方效果纠偏后，G2–G4 为 204/248 条件理论值、44 条明确拒绝。四任务 v5b 已实跑，**所有者判定整体未通过**；v6 4 次真实复跑 4/4 schema 但第 3 问被否决；v7 第 3 问 accepted；v8 泛化 accepted_with_followup；v9/v10 加组合技/主国/board_width，v10 卡组宽度 accepted；v11 四问任务 1/2/3 accepted、任务 4 rejected（KDIY 证据缺卡文，Hs 129 self-buff 被当 team buff）；v12 补卡文/self-buff；任务4三次 `AI_SCHEMA_INVALID`，第三次确认 `finish_reason=max-tokens`；v14 删除 dimensions/prior_audit 等冗余输出，保留 evidence/换卡条件，待最后 1 次调用。下文 214/248、34 项拒绝及 G1 待办保留历史交接快照；以任务记录和 `docs/STATE.md` 首段为当前状态。

> 给 ChatGPT：先读完本文件，再读文末列出的 5 份文档。  
> 不要从 UI / 30/30 开始；先核对 G1 衍生卡表，再做 G2–G4。

## 0. 2026-11-30 继续进度

G1 已完成；G2–G4 已从“全 null”推进到：

```text
248 个事件
204 个理论值（显式理论情景）
44 个明确拒绝
0 个静默 null
```

拒绝原因：

```text
candidate_partial_theory_prior 19
candidate_opposing_or_hand_state_required 10
unresolved 15（missing 1 / state_required 11 / ambiguous 2 / delivery_conflict 1）
```

v5b 四任务的所有者判定（`docs/ai-review/p3-owner-v5b.json`）：任务 1 partial、任务 2/3 accepted、任务 4 conditional，**整体 not_passed**。v6 4 次复跑 4/4 schema 但第 3 问被否决；v7 第 3 问 accepted；v8 泛化 accepted_with_followup；v10 卡组宽度 accepted；v10 四问已 4 次复跑（`p3-real-v10-four.json`），任务 1/2/4 待所有者判定。

本轮新增：

```text
prompt v6：resource_context（补牌/跳费槽/临时指挥点/预报/回手复用分列）
换卡 when / keep_when 必填；缺失或“任何情况”被过滤
resource_claim_conflict：文字称资源不足但证据有资源时标未核实并降高置信
coverage_matrix：1 条合法 random 补充探针（不冒充参考卡组）
CKB 版本包修复：version_bundle --check OK；gates 11/11
全量 v7：571 套件 / 5473 测试 / 0 跳过 / source_unchanged=true；round kit 全步骤 exit 0
P3 v6：4 次授权调用 / 98.1s / 4 个 schema ok；第 3 问被所有者否决，整体 not_passed
v7：第 3 问 1 次复测明确拒绝，accepted；但只复述 owner_note，未泛化
v8：unit_viability 泛化 accepted_with_followup；要求组合技/主国上下文
v9：combo_notes（虎王德国铺场/OTK）+ nation_profiles + context_notes
v10：board_width（德澳大跳 weak；苏澳/日苏/日澳/美苏/苏美快攻 strong）；卡组宽度 accepted
v10 四问：4 次复跑 / 117.8s / 4 schema ok；任务 1 选 A、任务 2/3/4 accepted
v11 四问：4 次复跑；任务 1/2/3 accepted、任务 4 rejected（证据缺卡文，Hs 129 self-buff 误判）
v12/v14：cards.effect/meta/role_detail + self-buff→pressure；任务4三次 schema invalid，raw 1,427 finish=max-tokens；v14 删除 dimensions/prior_audit 等冗余，保留 evidence/条件，待最后 1 次
全量回归：571 套件 / 5473 测试 / 0 skip / source_unchanged / gates 11/11 PASS（v11 代码）
多轴上下文：最新 20 套已分析宽度/曲线/资源/交互/包/一致性/原型/主国/tier
预览包：kdiy-portable-20261130-ai-review-v6-preview（1381 文件；zip 12.2 MB；包内 54/54）
```

仍未完成：P3 v11 任务 4 重跑、G3 权重标定、独立盲评、G6 正式 Release。  
详细状态见 `docs/ai-review/g2-g5-audit.md` 和 `docs/tasks/2026-11-29-ai-review-v1.md`。

---

## 1. 任务是什么

KDIY 是 KARDS 的本地卡组工作台。  
AI 评审助手不是“胜率预测器”，而是：

```text
在具体卡组上下文中，给用户可验证、可解释、可执行的构筑建议；
无法验证时明确说不知道；
不预测胜率，不自动写回 occupancy。
```

当前最大缺口不是 AI 编排，也不是 UI，而是：

> **衍生卡收益没有算，也没有回写到源卡。**

---

## 2. 当前真实状态

### 已能工作

```text
卡组 AI 深评
单卡 AI 解读
卡组追问 / 单卡追问
应用建议后复评 + 对比
DSH 接入
白名单工具
schema / 引用 / validator
AI 评审 SSE 阶段流
先验 overlay（不写 occupancy）
```

### 已验证

```text
78 项测试通过
门禁 11/11
源码 UI 18/18
包内 SELFTEST 54/54
卡组真实评审 30/30（20 副用户指定 + 10 副 knowledge case）
单卡真实评审 30/30
```

### 未解决（旧 occupancy 快照）

```text
1646 张卡
216 张卡带衍生事件
248 个衍生事件
旧 occupancy 仍为 248 个 value = null
```

新接口 `context_value` 已给 214 个理论值、34 个明确拒绝；  
但旧 occupancy 尚未写回，不能把旧文件当成已估值。

天气只是最明显的错误样本，不是任务本身。

---

## 3. 目标体系 v2（已敲定）

完整文档：

- `docs/ai-review/goals.md`
- `docs/ai-review/acceptance.md`

### L0 产品目标

```text
具体卡组上下文 + 可验证 + 可解释 + 可执行
无法验证说不知道
不预测胜率
不自动写回 occupancy
```

### L1 硬约束

```text
不编造卡 ID / 卡文 / 数值
不输出非法换卡
不自动写回 occupancy
schema 合法
引用可追溯
```

### L2 能力

```text
单卡 / 卡组 / 追问 / 复评 / 衍生 / 轴上下文
```

### L3 质量

```text
248 个衍生事件不得静默 null
每个事件有 value 或明确 unpriced 原因
衍生收益回写源卡
衍生候选走普通卡估值
轴/搭配/衍生不重复计算
单卡与卡组上下文口径分开
```

### L4 决策

```text
为什么带这张？
为什么换这张？
这套牌最大短板？
给我一个可执行换卡
```

### L5 工程/覆盖

```text
模型调用 ≤6
非缓存 P95 ≤60s
缓存 ≤2s
覆盖矩阵，不用单点 30/30
```

**30/30、UI 18/18 只算能力冒烟，不算质量结论。**

---

## 4. 正确的估值架构

### 4.1 普通卡和衍生卡统一

```text
CardInstance
  effects
  axis_profile
  tags
  cost
```

```text
DeckContext
  axes
  curve
  packages
  threats
  targets
  cards
  pair_edges
```

统一估值：

```text
V(card | deck) =
  V_single(card)
  + Δ_context(card, deck)
  + Δ_generation(card, deck)
```

- `V_single`：单卡本身，少上下文；
- `Δ_context`：轴/曲线/包/威胁/搭配/目标群体；
- `Δ_generation`：衍生事件期望净收益。

### 4.2 源卡收益

```text
V_source(deck) =
  V_base(source | deck)
  + Σ V_derivative_event(deck)
```

**衍生收益必须加回源卡。**

例子：

```text
bpf       = 基础 + 两次开发期望
RAAF 海象 = 身材/老兵 + 预报天气期望
第44      = 伤害 + 预报天气期望
158       = 1/1 单位 + +2 槽资源
```

### 4.3 事件分布

```text
V_event =
  E[
    max_choice(
      V(candidate | deck)
    )
  ]
  - acquisition_cost
  - play_cost
  - timing_penalty
```

保留：

```text
floor
expected
ceiling
variance
```

不要只给一个标量。

### 4.4 轴是上下文，不是卡属性

```text
AxisState_a = {
  demand,
  direct_supply,
  enablers,
  payoffs,
  derivatives,
  targets,
  saturation
}
```

轴的价值用边际：

```text
Δ_axis(card | deck) =
  AxisValue(deck + card) - AxisValue(deck)
```

这样 79 步兵联队和晴天只算一次协同边，不双算。

### 4.5 单卡 vs 卡组

```text
单卡：V_single + EffectProfile
卡组：V_single + Δ_context + Δ_generation
```

单卡不假装有完整上下文。  
卡组才应用轴、曲线、包、搭配、目标群体、衍生。

---

## 5. 衍生卡的关键认知

### 5.1 天气不是一张牌

```text
天气牌共 27 张
晴天 9 / 降雨 9 / 风暴 9
晴天：热浪 2K、丛林热 4K、骄阳 6K
每张基础牌有 3 种形态
```

所以：

```text
晴天 = 9 张不同的衍生牌
```

不是“一个攻击 buff”。

热浪、丛林热、骄阳的具体效果不同。  
其中包含攻击加成、部署/加入加成、部署伤害、拉手牌等。

**不要再用 `weather_payoff` 作为主模型。**

### 5.2 79 步兵联队不是衍生牌

```text
79 步兵联队 = 搭配卡 / payoff
晴天 = 衍生卡
```

两者独立，形成协同边。

### 5.3 晴天价值不是“有没有天气收益卡”

```text
晴天 +攻击
→ 单位数 × 攻击频率

晴天 部署伤害
→ 部署频率 × 目标数量
```

铺场卡组价值高；不铺场价值低。  
这不需要卡牌文本写“晴天”。

### 5.4 衍生和搭配必须分开

```text
衍生：由源卡生成出来的牌
搭配：与衍生牌/源卡发生协同的已有卡
```

不能把 79 算进晴天自身，也不能把晴天算进 79 自身。

---

## 6. 已修过的坑

### 6.1 跳费统计

护理队 3 张、澳新军团精神 2 张曾被漏算，因为旧逻辑只看“主角色=ramp”。

现在：

```text
非 fallback 的 grant_cp 都计入
护理队 3 + 澳新 2 + 158 1 = 6
```

“转变攻击”的 fallback 不再误算。

### 6.2 NO_UNITS 误报

`deck_review` 缩进错误导致单位统计只跑部分卡，曾把德澳大跳误判为“没有任何单位”。已修。

### 6.3 天气 payoff

`weather_payoff=0` 只是“没有显式天气收益卡”的文本计数，  
不代表晴天没有效果。

### 6.4 30/30

30/30 只证明 schema/调用通过，不证明内容正确。  
不要再用它当质量结论。

---

## 7. 数据与代码地图

### 数据

```text
data/cards/official-*.sqlite3          官方 1646 张卡
data/mechanics/library-v219.json       机制/预报/27 天气牌说明
platform/local/card-occupancy-v0.json  1646 张卡估值/衍生事件
platform/local/prior-overlay-v1.json   先验 overlay
data/quality/knowledge-cases/*.json    真实参考卡组
data/quality/owner-reference-decks-*.json
```

### 关键代码

```text
tools/card_analysis/deck_review.py     卡组评审/轴/包/威胁/天气统计
tools/card_analysis/derivative_model.py 衍生事件枚举
tools/card_analysis/ability_model.py   效果/触发解析
tools/card_analysis/meta_effects.py    元效果
desktop/ai_review.py                   AI 编排/单卡/追问/流式
desktop/review.js                      单卡 AI 面板
desktop/deck_pages.js                  卡组 AI 面板
tools/ai_review/tools.py               白名单工具
```

### 文档

必读：

1. `docs/ai-review/goals.md`
2. `docs/ai-review/acceptance.md`
3. `docs/ai-review/architecture.md`
4. `docs/tasks/2026-11-29-ai-review-v1.md`
5. 本文件

---

## 8. 交接后的工作包（按顺序）

### G1 衍生卡表（第一件事）

建立：

```text
platform/local/derived-cards-v1.json
```

至少包含：

```text
27 张天气牌
所有 add_named / develop / transform / copy / forecast 目标
```

每张：

```text
card_id
name
cost
type
nation
text
effects
source
```

验收：

```text
248 个事件的所有候选都能映射到卡
不再有“未知 ID”
```

### G2 普通/衍生统一估值

```text
V(card | deck)
```

普通卡调用一次；衍生候选调用一次；  
不要把衍生卡做成第二套估值系统。

### G3 轴/包/搭配/目标群体

```text
轴 = 直接供给 + 入口 + payoff + 衍生 + 目标群体 + 饱和
```

用边际值，避免双算：

```text
Δ_axis(card | deck) = AxisValue(deck + card) - AxisValue(deck)
```

### G4 全量回写

```text
216 张源卡 / 248 个事件
value 或明确 unpriced
不允许静默 null
衍生收益回写源卡
```

固定样例：

```text
bpf
158
RAAF 海象
第 44 特混舰队
德澳大跳
79 步兵联队 × 晴天
```

### G5 覆盖矩阵 + 人工抽查

```text
国家/卡组类型/衍生类型/复杂度
四个用户任务
```

### G6 打包/Release

```text
测试/门禁/UI/包内自检
```

---

## 9. 禁止事项

```text
不要先做 UI
不要先刷 30/30
不要用 weather_payoff 标签代替效果
不要把 79 算进晴天自身
不要把晴天算进 79 自身
不要把衍生收益和轴收益双算
不要把 30/30 当质量结论
不要自动写 occupancy
不要编造卡文/数值
```

---

## 10. 给 ChatGPT 的启动 Prompt

把下面这段直接给 ChatGPT：

```text
你接手 KDIY AI 评审助手。

仓库：D:\项目\kards DIY
主分支：main
最新提交：ddbd6e9

先读：
1. docs/ai-review/HANDOFF-chatgpt.md
2. docs/ai-review/goals.md
3. docs/ai-review/acceptance.md
4. docs/ai-review/architecture.md
5. docs/tasks/2026-11-29-ai-review-v1.md

当前最大缺口：
旧 occupancy 的 248 个 value=null 尚未写回；
新接口虽已有 214 个理论值，但 34 个仍明确拒绝，
且理论值未校准、没有生产默认权重。

你的第一件事不是 UI，也不是 AI 评估，而是核对 G1：
platform/local/derived-cards-v1.json 是否覆盖 27 张天气牌和所有衍生候选，
每张有 card_id / cost / text / effects / source。

然后按 G2-G6 做：
- 普通卡与衍生卡统一 V(card|deck)
- 轴/搭配/目标群体上下文
- 248 事件无静默 null
- 覆盖矩阵
- 打包/Release

硬约束：
- 不编造卡 ID/卡文/数值
- 不自动写 occupancy
- 不把 30/30 当质量
- 不把 79 算进晴天自身
- 不用 weather_payoff 代替效果

先给 G1 的数据 schema 和首批 27 张天气卡表，
不要先写 UI。
```

---

## 11. 常用命令

```bash
# 测试
python -B -X utf8 -m unittest tools.ai_review.test_tools tools.ai_review.test_eval desktop.test_ai_review

# 门禁
python -B -X utf8 tools/mechanics/gates.py --json

# 打包
python -B -X utf8 tools/portable/build_package.py --name <name>

# 包内自检
python -B -X utf8 desktop/app.py --selftest
```

---

## 12. 交接完成标准

```text
G1 衍生卡表完整
G2 统一估值可运行
G3 轴/搭配无双算
G4 248 事件无静默 null
G5 覆盖矩阵 + 人工抽查
G6 打包/Release
```

在此之前，不宣称“AI 评审已完成”。

当前（2026-11-30）：G1 完成；G2–G4 部分（204/44，未校准）；G5 覆盖矩阵完成，P3 v5b/v6 未通过、v7/v8/v10 定向项 accepted、v10 四问任务 2/3/4 accepted、任务 1 待重述；最新 20 套多轴上下文分析完成；独立盲评未做；G6 未发布。
