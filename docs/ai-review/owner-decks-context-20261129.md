# 所有者最新参考卡组上下文分析（2026-11-29）

性质：只读上下文分析。**tier 是所有者给的强度标记，不是胜率，也不是卡组宽度**；下列轴都是启发式筛查，不是胜负预测。

来源：`data/quality/owner-reference-decks-2026-11-29.json`。
文件共 **21** 条，其中 **20** 条可解析；`de-pl-walk` 条代码不合法，见文末。

分析轴：宽度、曲线、资源（补牌/跳费/天气）、交互（去除/威胁）、包完整性、一致性/证据覆盖、原型/主国/tier。

## 结构与节奏

| 卡组 | t 级 | 主国/盟国 | 原型（名称） | 宽度 | 均费/≥5 | 补牌 | 去除 | 跳费 | 生产 | 增益 | 一致性 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `de-au-ramp` 德澳大跳(随星所遇) | t0.5 | Germany/Anzac | ramp | **weak** | 3.41 / 10 | 充足(10) | 充足(9) | 可用(5) | 4 | 薄弱(2) | C / 0.39 |
| `su-au-aggro` 苏澳进攻(腾腾mtt) | t0.5 | Soviet/Anzac | aggro | **strong** | 2.51 / 4 | 充足(7) | 充足(9) | 仅副角色(0) | 0 | 可用(3) | C / 0.41 |
| `de-jp-removal` 德日前家移除(腾腾mtt) | t1 | Germany/Japan | unclassified | **medium** | 2.85 / 9 | 充足(10) | 充足(10) | 仅副角色(0) | 0 | 可用(4) | C / 0.42 |
| `jp-su-otk` 日苏拼死otk(失其本心八幡) | t1 | Japan/Soviet | otk | **strong** | 1.59 / 0 | 充足(15) | 充足(6) | 仅副角色(0) | 2 | 可用(3) | B- / 0.48 |
| `uk-au-meteor` 英澳流星(基准线) | t1 | Britain/Anzac | unclassified | **weak** | 3.18 / 6 | 充足(8) | 充足(10) | 可用(5) | 1 | 薄弱(1) | C+ / 0.44 |
| `jp-au-aggro` 日澳快攻(卡牌的力量) | t1.5 | Japan/Anzac | aggro | **strong** | 2.15 / 2 | 充足(10) | 充足(13) | 缺失(0) | 0 | 充足(6) | C+ / 0.49 |
| `jp-su-aggro` 日苏快攻(失其本心八幡) | t1.5 | Japan/Soviet | aggro | **strong** | 2.59 / 3 | 可用(4) | 充足(17) | 缺失(0) | 0 | 可用(4) | C+ / 0.43 |
| `su-fr-control` 苏法控制(失其本心八幡) | t1.5 | Soviet/France | control | **medium** | 4.18 / 12 | 充足(6) | 可用(5) | 仅副角色(0) | 0 | 可用(4) | C- / 0.44 |
| `su-us-aggro` 苏美快攻(失其本心八幡) | t1.5 | Soviet/USA | aggro | **strong** | 2.38 / 5 | 可用(4) | 可用(5) | 仅副角色(0) | 0 | 充足(8) | B- / 0.47 |
| `uk-de-control` 英德控铺(腾腾mtt) | t1.5 | Britain/Germany | control | **medium** | 2.72 / 6 | 充足(9) | 可用(5) | 仅副角色(0) | 1 | 可用(4) | C / 0.40 |
| `us-su-aggro` 美苏快攻(失其本心八幡) | t1.5 | USA/Soviet | aggro | **strong** | 2.46 / 8 | 可用(5) | 充足(6) | 缺失(0) | 0 | 充足(11) | B- / 0.42 |
| `de-fi-cars` 德芬车(腾腾mtt) | t2 | Germany/Finland | unclassified | **strong** | 2.08 / 3 | 充足(13) | 缺失(0) | 仅副角色(0) | 0 | 充足(16) | B- / 0.47 |
| `jp-fr-resist` 日法抵抗(三好薪王灰烬) | t2 | Japan/France | unclassified | **medium** | 3.18 / 9 | 充足(6) | 充足(21) | 缺失(0) | 0 | 缺失(0) | C+ / 0.52 |
| `jp-pl-bomb` 日波炸槽(常见构筑) | t2 | Japan/Poland | combo_or_burn | **medium** | 2.13 / 0 | 充足(12) | 薄弱(2) | 缺失(0) | 0 | 充足(8) | B- / 0.53 |
| `jp-us-death-otk` 日美亡计otk(米基哈) | t2 | Japan/USA | otk | **weak** | 3.15 / 6 | 可用(4) | 充足(7) | 充足(11) | 0 | 薄弱(1) | B- / 0.44 |
| `uk-pl-mill` 英波断水(常见构筑) | t2 | Britain/Poland | combo_or_burn | **medium** | 3.1 / 7 | 充足(6) | 充足(9) | 仅副角色(0) | 0 | 薄弱(1) | C / 0.36 |
| `de-fr-miracle` 德法奇迹(SOB-liu) | t3 | Germany/France | combo_or_burn | **medium** | 2.46 / 7 | 充足(15) | 可用(5) | 仅副角色(0) | 0 | 可用(3) | C+ / 0.40 |
| `de-it-burn` 德意直伤(不太想电离的CH3COOH) | t3 | Germany/Italy | combo_or_burn | **medium** | 2.49 / 4 | 充足(15) | 可用(5) | 缺失(0) | 3 | 充足(8) | C+ / 0.39 |
| `de-pl-walk` | t3 | 解析失败 | - | `parse_error` | - | - | - | - | - | - |
| `su-pl-mid` 苏波中速(煎饼1) | t3 | Soviet/Poland | midrange | **medium** | 3.21 / 8 | 充足(9) | 充足(6) | 仅副角色(0) | 0 | 可用(5) | C / 0.44 |
| `us-au-empty` 美澳没牌(皇东来) | t3 | USA/Anzac | unclassified | **strong** | 1.15 / 0 | 充足(9) | 缺失(0) | 仅副角色(0) | 0 | 充足(23) | B / 0.46 |

## 威胁与旗标

| 卡组 | t 级 | 地面 | 空军 | 指令 | 宽场 | 重甲 | 反制 | 关键 findings |
|---|---|---|---|---|---|---|---|---|
| `de-au-ramp` | t0.5 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | NOT_SIMULATED, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, PARTIAL_THEORY |
| `su-au-aggro` | t0.5 | 有候选答案 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | TEMPLATE_UNMATCHED, NOT_SIMULATED, LOW_CONFIDENCE, PACKAGE_INCOMPLETE, PARTIAL_THEORY, ARCHETYPE_GAP |
| `de-jp-removal` | t1 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | NOT_SIMULATED, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, PARTIAL_THEORY, ARCHETYPE_GAP |
| `jp-su-otk` | t1 | 有候选答案 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | NOT_SIMULATED, LOW_CONFIDENCE, PARTIAL_THEORY |
| `uk-au-meteor` | t1 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | TEMPLATE_UNMATCHED, NOT_SIMULATED, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, PARTIAL_THEORY |
| `jp-au-aggro` | t1.5 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | NOT_SIMULATED, NO_RAMP, LOW_CONFIDENCE, PACKAGE_INCOMPLETE, PARTIAL_THEORY |
| `jp-su-aggro` | t1.5 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | NOT_SIMULATED, NO_RAMP, LOW_CONFIDENCE, PACKAGE_INCOMPLETE, PARTIAL_THEORY, ARCHETYPE_GAP |
| `su-fr-control` | t1.5 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | TEMPLATE_UNMATCHED, NOT_SIMULATED, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, OPENING_RISK, PARTIAL_THEORY, ARCHETYPE_GAP |
| `su-us-aggro` | t1.5 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | TEMPLATE_UNMATCHED, NOT_SIMULATED, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, PARTIAL_THEORY |
| `uk-de-control` | t1.5 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | TEMPLATE_UNMATCHED, NOT_SIMULATED, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, ARCHETYPE_GAP |
| `us-su-aggro` | t1.5 | 有候选答案 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | NOT_SIMULATED, NO_RAMP, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, PARTIAL_THEORY |
| `de-fi-cars` | t2 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | NOT_SIMULATED, NO_REMOVAL, LOW_CONFIDENCE, PACKAGE_INCOMPLETE, PARTIAL_THEORY, ARCHETYPE_GAP |
| `jp-fr-resist` | t2 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | NOT_SIMULATED, NO_RAMP, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, PACKAGE_INCOMPLETE, PARTIAL_THEORY, ARCHETYPE_GAP |
| `jp-pl-bomb` | t2 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | NOT_SIMULATED, NO_RAMP, LOW_CONFIDENCE, PARTIAL_THEORY |
| `jp-us-death-otk` | t2 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | NOT_SIMULATED, NO_RAMP, LOW_CONFIDENCE, LOW_UNITS, HIGH_CURVE_5, PACKAGE_INCOMPLETE, PARTIAL_THEORY, ARCHETYPE_GAP |
| `uk-pl-mill` | t2 | 有候选答案 | 未识别 | 有候选答案 | 有候选答案 | 未识别 | 有候选答案 | NOT_SIMULATED, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, PARTIAL_THEORY, ARCHETYPE_GAP |
| `de-fr-miracle` | t3 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | TEMPLATE_UNMATCHED, NOT_SIMULATED, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, PARTIAL_THEORY |
| `de-it-burn` | t3 | 有候选答案 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | TEMPLATE_UNMATCHED, NOT_SIMULATED, NO_RAMP, LOW_CONFIDENCE, PACKAGE_INCOMPLETE, PARTIAL_THEORY |
| `de-pl-walk` | t3 | - | - | - | - | - | - | `parse_error` |
| `su-pl-mid` | t3 | 有候选答案 | 未识别 | 未识别 | 有候选答案 | 未识别 | 未识别 | TEMPLATE_UNMATCHED, NOT_SIMULATED, LOW_CONFIDENCE, HIGH_CURVE_5, PACKAGE_INCOMPLETE, ARCHETYPE_GAP |
| `us-au-empty` | t3 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | 未识别 | NOT_SIMULATED, NO_REMOVAL, LOW_CONFIDENCE, PACKAGE_INCOMPLETE, PARTIAL_THEORY, ARCHETYPE_GAP |

## t 级 × 宽度

| t 级 | strong | medium | weak |
|---|---:|---:|---:|
| t0.5 | 1 | 0 | 1 |
| t1 | 1 | 1 | 1 |
| t1.5 | 4 | 2 | 0 |
| t2 | 1 | 3 | 1 |
| t3 | 1 | 3 | 0 |

## 多轴观察

1. **t0.5 不等于能铺场**：`de-au-ramp`（t0.5）宽度 weak、均费偏高；`su-au-aggro`（t0.5）宽度 strong、低费占比高。强度标记和结构轴是两个维度。
2. 你点名的宽卡组在 strong 里：`su-au-aggro`、`jp-su-aggro`、`jp-su-otk`、`jp-au-aggro`、`su-us-aggro`、`us-su-aggro`；`de-fi-cars`、`us-au-empty` 也是 strong。
3. `uk-au-meteor`（t1）宽度 weak 但控制/生成/预报资源强；`su-fr-control`、`uk-de-control`（t1.5）宽度 medium 但去除/资源足。不能只凭 tier 或宽度判断整副牌。
4. `de-fi-cars`、`us-au-empty` 是 t2/t3 的 strong 宽度卡组；tier 低不等于结构差，也不等于应该带虎王。
5. 威胁覆盖普遍只对地面/宽场有候选，空军/指令/重甲/反制多为“未识别”；这是筛选缺口，不是无解，也不能用它单独给卡组定强弱。
6. 一致性/证据覆盖大多 low，说明所有结论仍只适合筛查；tier 是所有者标记，不是本地校准结果。
7. 原型列按**卡组名**归类；`deck_review` 另按曲线推断 `review_archetype`，两者可能不一致（例如苏澳进攻按名称是 aggro），报告不把任一启发式当结论。
8. `de-au-ramp` 的 `PACKAGE_INCOMPLETE` 是 **primary_role 归类**：`nzans` 主角色是 defense、`the_anzac_spirit` 主角色是 draw，`package_graph.ramp_high.enablers=[]` 才判不完整；实际资源层有 5 个跳费槽、158 的临时指挥点、957×4 的“生产”（每张 1 指挥点）。所以不能把“包不完整”写成“没有跳费”；要看 resource 证据。

## 解析失败

- `de-pl-walk`（t3）：`InputError: 卡牌导入ID必须恰为两字符`

请所有者补发该卡组代码；本报告未把它算入统计。
