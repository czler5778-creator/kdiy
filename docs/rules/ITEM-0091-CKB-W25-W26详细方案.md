# ITEM-0091 CKB 与 AI 接入详细方案（W-25a/b/c、W-26、W-32）

> 状态：**未开工（按所有者指示暂排除）**。本文件把 CKB 要做什么、怎么做、验收什么写清楚，供所有者决定是否启动。
> 版本口径：全部数据绑定 **v219**（升级时随版本重建，旧版保留）。

## 1. 为什么需要 CKB（它解决什么问题）

组卡/评卡 AI 与分析工具现在面对的是：
- `data/mechanics/library-v219.json`（约 15MB JSON）：官方卡事实、机制、关系、来源；
- `data/mechanics/card-semantics-v219/clauses-*.jsonl`：逐句子句索引（3923 条）；
- `tools/sim/` 里的可执行语义：509 个效果模板、`WIRED_BY`、执行回执、假设台账、边界案例；
- `data/rules/rulings-unified.json`：所有者裁定 65 条（12 条已绑定 129 张卡次）。

问题：这些数据**分散、无统一 join、无证据等级**。AI 要么把 15MB 塞进上下文（不可行），要么凭记忆回答（幻觉）。
CKB（Card Knowledge Base）的目标：**一个可查询、带证据等级、按版本绑定的本地库**，让每个回答都能回到「官方原文/裁定/实现证据」。

## 2. 数据源盘点（v219 现状）

| 数据 | 位置 | 规模 |
|---|---|---|
| 官方卡事实/机制/关系 | `library-v219.json` / `.sqlite3` | 1646 卡、92 机制、391 关系、83 来源、6861 绑定 |
| 逐句子句索引 | `card-semantics-v219`（sha `b8eb5be3cfa5`） | 3923 子句（EN 1962 / ZH 1961） |
| 可执行语义/回执 | `tools/sim` + `artifacts/sim/full-pool-20261016/` | 509 模板、WIRED_BY、1553 行边界矩阵、未接线 0 |
| 所有者裁定 | `rulings-unified.json` + `ckb-ruling-bindings.json` | 65 条裁定；12 条→129 卡次 |
| 天气变体 | `wx_*` | 27 张（8 张补编译后 27/27） |
| 无牌文单位 | 93 张 | 矩阵已覆盖 |

## 3. W-25a：CKB schema + join（1–2 轮）

**产出**：`artifacts/kb/ckb-v1.sqlite3`（含 FTS5）＋ `ckb-v1.jsonl`（每卡一行导出）＋ `schema.sql`＋`build_ckb.py`＋填充报告。

**表结构（v1）**：
- `cards`（card_id, name_en, name_zh, type, nation, rarity, set, attack, defense, kredits, operation_cost, attributes, text_en, text_zh, has_effect, version）
- `clauses`（card_id, lang, idx, text, label, axes, keywords, effects, negation, source_sha）
- `mechanisms` / `card_mechanism`（机制、绑定、证据等级）
- `relations`（source, target, kind, direction, resolved）
- `implementations`（card_id, template, wired, receipt_status, test_ref）
- `evidence`（card_id, kind, path, sha256, grade）
- `rulings`（id, topic, quote, effect, source, date）
- `card_ruling`（card_id, ruling_id, binding_kind）
- `features`（W-25b 填充：trigger/atom/target/filter/amount/duration/role）
- `synergy_edges` / `counter_edges`（协同/克制边）
- `boundary_cases`（正例/反例、来源）
- `fts_cards`（FTS5：name/text/clause）

**join 完整率指标**：卡→子句、卡→实现、卡→裁定、卡→证据、子句→模板；目标 1673 张（1646＋27 wx）全部有行；缺失项显式列出（不静默）。
**验收**：库可重建（同输入同哈希）；1673/1673 有行；join 完整率报告；`pragma integrity_check` ok。

## 4. W-25b：子句原子＋AI 特征层（2 轮）

**目标**：把「官方文本」变成 AI 可操作的结构化特征，而不是让 AI 猜。
- 子句原子：`trigger/event`（部署/攻击/被攻击/死亡/回合开始/结束/使用指令…）、`target`（自身/友方/敌方/总部/区域）、`filter`（兵种/费用/国家/属性）、`amount`、`duration`（即时/本回合/永久）、`condition`（若/除非/当）、`choice/random`；
- 角色标签：输出/解场/站场/过牌/资源/组合件/核心；
- 协同/克制边：谁给谁加成、谁克制谁、组合技依赖；
- 边界案例关联：每卡 ≥1 正例/1 反例（复用 `boundary-matrix-351`）。

**验收**：子句覆盖率 ≥95%；每卡 ≥1 正 1 反；每条特征必须带 `source`（官方原文/裁定/实现证据）与 `grade`；无依据特征标 D 并排除出 AI 答案。

## 5. W-25c：查询 API + CLI（1 轮）

**产出**：`tools/kb/ckb_query.py`（CLI）与 Python API：
- `search_cards(query, faction=None, cost=None, type=None)`
- `card_semantics(card_id)`（子句+原子+实现+证据）
- `synergies(card_id)` / `counters(card_id)`
- `deck_validate(deck_code, mode)`（复用 deckbuilder）
- `deck_report(deck_code)`（复用 deck_eval 证据，不推导胜率）

**硬约束**：每个答案必须返回 `card_id / clause / evidence_path / grade`；无依据时返回 `"no_evidence"`，**不允许猜测**。
**验收**：示例查询可跑；每条答案带证据等级；未知卡/无依据查询有稳定拒绝格式。

## 6. W-26：组卡/评卡 AI 接入（1–2 轮）

**目标**：AI 回答组卡/评卡问题时，先查 CKB、再回答，并引用证据。
- 接入协议：`question → CKB 查询（多次）→ 结构化答案（结论 + 依据 + 不确定项）`；
- 引用格式：`card_id + clause_id + evidence grade + source hash`；
- 回答模板：组卡（轴/曲线/资源/协同/克制/替换）、评卡（强度来源/使用条件/证据等级/反例）；
- 拒绝规则：C 级以下不得作为结论；D 级（无依据）不得出现在答案；
- 评测集：固定 N 个问题（组卡/评卡/替换）＋期望证据路径，回归检查引用完整率。

**验收**：评测集引用完整率 100%；无依据问题返回“无证据”而不是编造；接入示例可重跑。

## 7. W-32：总图与 G1–G6 一致性门禁（与 W-25 并行，1 轮）

总图已落盘：`docs/rules/ITEM-0091-完整数据库架构-各级与CKB.md`。门禁：
- **G1** 官方池完整性：1646＋27 wx，卡 ID/文本/类型与版本快照一致；
- **G2** 子句覆盖：3923 子句全部有索引；unparsed 显式列出且不冒充完成；
- **G3** 解读有依据：CKB 每条解读必须引用 `official_text` 或 `ruling_ref`；
- **G4** 实现映射：CKB 声明的实现必须能在 `WIRED_BY`/回执里找到落点；
- **G5** 裁定落地：65 条裁定→实现/卡绑定可查询；
- **G6** 来源可追溯：所有证据文件有 sha256 与路径。
**验收**：G1–G6 各有回归测试且 0 失败；失败即阻断构建。

## 8. 顺序、工作量与依赖

```
W-25a（1–2 轮）
  └─ W-25b（2 轮）
       └─ W-25c（1 轮）
            └─ W-26（1–2 轮）
W-32 G1/G2 可立即做；G3–G6 随 W-25a/b/c 落地
```
合计约 **5–7 轮**（不含升级重建）。每次版本升级需重跑 `build_ckb.py` 并保留旧版库。

## 9. 风险与对策

| 风险 | 对策 |
|---|---|
| 版本漂移（库绑 v219，内容却旧） | 所有表带 `version`；构建时校验 `library_version`/`semantics_sha`；旧版保留 |
| 证据等级被滥用 | 回答强制带 grade；C/D 级不得作为结论（W-26 检查） |
| 文本来源是派生快照 | 已获所有者接受作为升级证据（ANS-Q-20261022-02）；CKB 内标 `derived_from_release_candidate`，官方原文等级按来源区分 |
| 15MB JSON 塞 prompt | CKB 只返回查询命中的少量行；禁止整库入 prompt |
| 子句特征过度推断 | 每条特征必须有 source；无 source 标 D 并排除 |
| 维护成本 | 构建脚本一条命令；门禁 G1–G6 阻断错误入库 |

## 10. 需要所有者决定的事项

1. **是否现在启动 CKB**（W-25a/b/c+W-26）？还是等 ITEM-0031 收口后？
2. **证据等级政策**是否按 A（官方原文）/B（所有者裁定）/C（有依据推断）/D（无依据，禁用）执行？
3. **W-26 接入范围**：只做“本地查询工具契约”（离线、无 LLM API 调用），还是也要接实际 LLM 生成链路？
4. **CKB 是否必须覆盖** 27 张 wx 变体与 93 张无牌文单位（建议：是，否则 AI 会答“不知道”）？
5. **验收归属**：CKB 完成后并入 ITEM-0031 验收③（AI 端到端证据），还是单列验收？

## 11. 交付物清单（预估）

- `artifacts/kb/ckb-v1.sqlite3`、`ckb-v1.jsonl`、`schema.sql`、`build_ckb.py`
- `tools/kb/ckb_query.py`＋查询示例
- `features`/`synergy_edges`/`boundary_cases` 填充报告
- G1–G6 门禁脚本＋回归
- W-26 接入协议＋评测集＋引用完整率报告
- 文档：本文＋`docs/rules/ITEM-0091-完整数据库架构-各级与CKB.md`
