# ITEM-0091 完整数据库架构：各级数据库与 CKB（2026-10-22 记录）

> 所有者 2026-10-22 指示：**记录整个完整数据库（各级 + CKB）**，所有者有相关任务；本文是唯一总图。
> 状态：L1 裁定库已建、L2 官方事实库已有（CKB 待建）、L3 证据库已有；L2 的 CKB 层由 W-25a/b/c 实施。

## 一、总图（四层 + 三座桥）

```
┌─ L0 官方原始数据（只读，外部权威）────────────────────────────────┐
│  data/catalog/*（v218 卡池 1646 张）  weather_cards._BY_ID（27 wx）│
│  data/mechanics/library-v218.sqlite3（官方机制库，14.7MB）         │
│  artifacts/…/client_encyclopedia（客户端百科原文）                 │
└───────────────┬───────────────────────────────────────────────────┘
                │ 抽取（W-25a/b/c、W-30 来源校准）
┌───────────────▼─ L2 官方事实库 / CKB 卡片知识库（规划中，W-25）────┐
│  data/kb/ckb-v1.sqlite3 + ckb-v1.jsonl                             │
│  牌文→子句→原子→机制绑定→证据等级→协同/克制边                      │
│  回答：这张牌本来是什么、机制怎么运作、官方依据在哪                  │
└───────┬───────────────────────────────┬───────────────────────────┘
        │ 引用 ruling_ref                │ 引用 implementation_status
┌───────▼─ L1 裁定库（已建）─────────┐  │
│  data/rules/rulings-unified.json   │  │
│  63 条：R1–R44 机读 + R44–R67 文档 │  │
│  + 2 条未编号答复；pending 队列     │  │
│  回答：歧义口径按什么算（视为官方） │  │
└───────┬────────────────────────────┘  │
        │ 绑定（ckb-ruling-bindings.json）│
        └──────────────┬──────────────────┘
┌───────────────────────▼─ L3 实现与证据库（已有）──────────────────┐
│  platform/followups.json（承接/缺口/证据）                          │
│  artifacts/sim/…/receipt_*.json（执行回执）  ruler-snapshot.json    │
│  round-kit-*.json（每轮 8 门禁）  tests-*.json（逐套件读数）        │
│  assumption_evidence（assumption→证据）  docs/tasks/（轮次记录）    │
│  回答：这条知识/裁定做到哪一步、证据在哪、还缺什么                  │
└─────────────────────────────────────────────────────────────────────┘
```

三座桥（均已落地或已规划）：
1. **裁定 → CKB**：`data/rules/ckb-ruling-bindings.json`（12 条裁定、129 张卡次）；
2. **裁定/知识 → 实现**：`assumption_evidence` + 回执 + 测试（W-16 逐卡边界、W-10 两尺一致）；
3. **提问守卫（三库路由）**：`ask_guard.py` 先查 L1、再查 L2/CKB、都无记录才允许问所有者。

## 二、L1 裁定库（已建）

| 项 | 内容 |
|---|---|
| 文件 | `data/rules/rulings-unified.json`（63 条）、`data/rules/ckb-ruling-bindings.json` |
| 生成器 | `tools/mechanics/build_ruling_ledger.py`（合并机读库 + 文档裁定，含 aliases/scheme） |
| 字段 | `id, aliases, scheme, date, topic, quote（原话）, effect（落地口径）, scope, status, source, keywords` |
| 编号冲突 | 机读库 R44＝情报 vs 文档 R44＝收缴 ⇒ 用 `DOC-R{n}` + aliases 消解 |
| 更新时点 | 所有者每次答复**当轮**入库（`ask_guard answer` 或新 DOC 条目 + `--build`） |
| 校验 | `test_sim_ruling_ledger.py`（5 项：唯一性/字段/事故问题命中/未知问题/CLI 码）、`audit` 近似重复检查 |
| 消费者 | ask_guard、CKB 建库、实现层（按裁定实现）、审计（口径覆盖核查） |

## 三、L2 官方事实库 / CKB（现状：库在，CKB 待建）

### 3.1 已有：`data/mechanics/library-v218.sqlite3`
表：`cards, mechanisms, bindings, relations, unresolved, sources, player_reports, interactions, client_encyclopedia, units, metadata`；
全部为 `id + json` 结构；`effect_interpretation` 对 1646 张全未解析、`semantic_verified=false`（6860 条绑定）。
**它回答"官方数据里有什么"，但不回答"CKB 所需的可查询语义"。**

### 3.2 待建：`artifacts/kb/ckb-v1.sqlite3`（W-25a/b/c）
| 表 | 关键列 | 说明 |
|---|---|---|
| `cards` | card_id, name, name_en, nation, type, cost, attack, defense, rarity, attributes_json, text_zh, text_en, catalog_version | 卡身份（含 27 张 wx_* 天气变体） |
| `clauses` | clause_id, card_id, ord, raw_text, trigger_kind, condition_json, effect_kind | 子句切分（R61：从左到右） |
| `atoms` | atom_id, clause_id, atom_kind, target_kind, amount, extra_json | 可执行原子（伤害/抽牌/增益/移动…） |
| `mechanisms` | mechanism_id, name, kind, family, description, source_ref | 机制族（动员、收缴、预报…） |
| `mechanism_bindings` | card_id, mechanism_id, clause_id, role, evidence_tier, ruling_refs_json | **每条解读必须引用 official_text 或 ruling_ref** |
| `owner_rulings` | ruling_id, topic, quote, effect, date, source | 从 L1 导入 |
| `card_ruling` | card_id, ruling_id, scope_kind | 从桥文件导入 |
| `interactions` | a_kind, a_id, b_kind, b_id, relation, note, evidence_tier | 跨机制交互（W-29） |
| `synergy_edges` / `counter_edges` | card_id, other_id, weight, reason, evidence_tier | 组卡/评测用的协同与克制边 |
| `evidence` | evidence_id, kind, ref, sha256, retrieved_at | 证据索引（W-23） |
| `implementation` | card_id, state, receipt_ref, test_ref, updated_at | L3 回执的只读投影（W-10 两尺一致） |
| `search_fts` | FTS5(card_id, name, text, clause_text, ruling_quote) | 查询入口（默认 zh+en） |

### 3.3 CKB 证据等级（D 级不写"已解释"）
| 等级 | 含义 | 例子 |
|---|---|---|
| A-official-text | 官方牌文/手册原文 | "造成 2 点伤害" |
| A-official-wiki | 官方 Wiki/客户端百科 | 词条定义 |
| B-owner-ruling | 所有者裁定（R1：视为官方） | R66 动员、R67 空战 |
| C-assumption | 实现假设（有出处但未裁定） | 随机分配旧算法（已被 R65 覆盖） |
| D-unknown | 无依据解释 ⇒ **禁止**计入已解释 | `effect_interpretation` 未解析项 |

### 3.4 查询接口（W-25c 交付）
```python
ckb.card("c6n_saiun")                 # 身份 + 牌文 + 属性
ckb.clauses("c6n_saiun")              # 子句列表（ord 顺序）
ckb.rulings_for("c6n_saiun")          # DOC-R67（含原话）
ckb.search("随机分配 总部")            # FTS5
ckb.synergy("stalins_organ", top=10)  # 协同边
ckb.implementation("c6n_saiun")       # 静态规则已接线 + 回执证据
```

## 四、L3 实现与证据库（已有）

| 文件 | 作用 | 更新时点 |
|---|---|---|
| `platform/followups.json` | 承接项（gap/solution/next_action/verification/evidence） | 每轮收口（workpool 事务） |
| `artifacts/sim/full-pool-20261016/receipt_*.json` | 执行回执（逐卡状态） | 每轮全量 |
| `ruler-snapshot.json` | 双尺快照（编译/执行/manifest） | 每轮读数后 |
| `round-kit-*.json` / `tests-*.json` | 8 门禁与逐套件结果 | 每轮恰好一次全量 |
| `docs/tasks/*.md` | 轮次记录、裁定、暂停、顺序表 | 每轮 |

L3 是"证据在哪"的唯一入口；CKB 的 `implementation` 表只读投影它，不另存第二份事实。

## 五、一致性门禁（必须全绿才算数据库可信）

| 门禁 | 内容 | 现有测试 |
|---|---|---|
| G1 裁定唯一/字段 | L1 无重复 id、字段齐全、来源存在 | `test_sim_ruling_ledger.py` |
| G2 裁定↔卡绑定 | 绑定卡在 facts 可读；关键卡命中 | `test_sim_ckb_ruling_bridge.py` |
| G3 CKB 解读有依据 | 每条绑定 tier∈{A,B} 或显式 C；D 级不得计完成 | **待 W-25a** |
| G4 两尺一致 | 回执状态与编译/执行读数一致 | `test_sim_caliber_a_audit.py` 等 |
| G5 裁定→实现 | 有 ruling_ref 的卡必须有回执/测试落点 | **待 W-25b + W-16** |
| G6 来源可追溯 | 每条知识有 source + sha256 | **待 W-25b + W-30** |

## 六、构建顺序（与顺序表对齐）

1. **L1**（已建）：裁定统一台账 + 提问守卫 + 桥；
2. **W-25a**：CKB 建库（cards/clauses/atoms/mechanisms/bindings + owner_rulings/card_ruling 导入）；
3. **W-25b**：证据等级与来源校准（W-30 联动）、FTS5、JSONL 导出；
4. **W-25c**：查询接口 + 组卡/评测 AI 接入（W-26 联动）；
5. **W-16/W-10/W-29/W-23**：逐卡边界、两尺一致、跨机制交互、完整性报告（CKB 作为证据索引）；
6. **W-09**：83 条旧承接复核时，凡涉及口径的必须回填 L1 / CKB。

## 七、变更规则

- CKB schema 版本号写入 `metadata.schema_version`；迁移脚本放 `tools/mechanics/migrations/`；
- L1 每次变更必须重建桥文件并跑 G1/G2；
- CKB 重建必须记录 `catalog_version`、`library_sha256`、`rulings_sha256`，否则视为不可信；
- 任何"已解释/已接线"的宣称必须能追到 evidence_id；否则不得写入。

## 八、当前状态一览

| 组件 | 状态 |
|---|---|
| L1 裁定台账（63 条） | ✅ 已建 + 2 个回归套件 |
| 提问守卫（check/find/add/answer/audit） | ✅ 已建 + 协议第 0 步 |
| 裁定→CKB 绑定桥（12 裁定/129 卡次） | ✅ 已建 + 4 项回归 |
| L3 证据库 | ✅ 已有（followups/回执/kit/快照） |
| L2 官方库 | ✅ 已有（library-v218） |
| **CKB 本库（ckb-v1.sqlite3）** | ⏳ W-25a/b/c 待实施（顺序表后段） |
| CKB 查询接口 / AI 接入 | ⏳ W-25c / W-26 |
| 一致性门禁 G3/G5/G6 | ⏳ 随 W-25/W-30/W-16 落地 |
