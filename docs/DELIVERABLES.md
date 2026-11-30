# 交付清单（生成文件，请勿手改）

交付物登记在 `platform/l4.json`，由协作系统 L4 层（`collab-system/platform/l4/manifest.py`）枚举；
本文件由 `tools/mechanics/manifest.py` 渲染。工作项以 `@L4:<id>` 指向交付物，不枚举产物与哈希。

当前库版本 `5cb28a05df8546254a37582888a9c29ed6b24162171745ce08ee86d8dbdc5a93`。

- 交付物：**26**　校验问题：**0**

| 交付物 | 工作项 | 验证命令 | 校验结果 | 产物 |
|---|---|---|---|---|
| `@L4:library` | ITEM-0017 | `tools/mechanics/library.py verify` | PASS | `data/mechanics/library-v218.json`<br>`data/mechanics/library-v218.sqlite3`<br>`data/mechanics/机制索引.md` |
| `@L4:sources` | ITEM-0017 | `tools/mechanics/verify_sourced_rules.py --record` | PARTIAL | `artifacts/mechanics/sourced-rules-verification.json`<br>`artifacts/mechanics/item0017-gap-audit.json` |
| `@L4:card-semantics` | ITEM-0017 | `tools/mechanics/card_semantics.py` | PARTIAL | `data/mechanics/card-semantics-v218/LATEST` |
| `@L4:owner-answers` | ITEM-0017 | `tools/mechanics/check_answer_integrity.py` | PARTIAL | `data/mechanics/player-reports.json` |
| `@L4:trace-scenarios` | ITEM-0042 | `tools/mechanics/verify_trace_scenarios.py --record` | PASS | `artifacts/mechanics/trace-scenarios.json`<br>`artifacts/mechanics/复现清单.md` |
| `@L4:timing-contracts` | ITEM-0043 | `tools/mechanics/build_timing_contracts.py --record` | PASS | `artifacts/mechanics/timing-contracts.json` |
| `@L4:client-pool` | ITEM-0017 | `tools/client/compare_offline_online.py` | IDENTICAL | `artifacts/client/offline-vs-online.json`<br>`artifacts/mechanics/sources/support-articles-v2.json`<br>`artifacts/mechanics/client-version-2026-10-04/manifest.json` |
| `@L4:single-source` | ITEM-0044 | `tools/mechanics/tool_ownership.py --json` | PASS | `tools/mechanics/domain.py`<br>`tools/mechanics/fact_guard.py`<br>`tools/mechanics/tool_ownership.py`<br>`platform/tool-ownership.json`<br>`collab-system/platform/l4/__init__.py`<br>`collab-system/platform/l4/facts.py`<br>`collab-system/platform/l4/gates.py`<br>`collab-system/platform/l4/manifest.py`<br>`collab-system/platform/l4/pointers.py`<br>`collab-system/platform/l4/rules.py`<br>`collab-system/platform/l4/rules.json`<br>`collab-system/platform/l4/contract.json`<br>`platform/l4.json`<br>`collab-system/platform/l4/conventions.py`<br>`collab-system/platform/l4/conventions.json`<br>`collab-system/platform/l4/consistency.py`<br>`collab-system/platform/l4/ledger.py` |
| `@L4:gates` | ITEM-0044 | `tools/mechanics/gates.py --write` | self-referential (existence checked) | `artifacts/mechanics/gates.json`<br>`docs/GATES.md`<br>`tools/mechanics/gates.py`<br>`tools/mechanics/check_answer_integrity.py`<br>`tools/mechanics/check_item_pointers.py`<br>`collab-system/platform/test_l4.py`<br>`collab-system/platform/test_l4_negver.py`<br>`collab-system/platform/test_l4_conventions.py`<br>`collab-system/platform/test_l4_coverage.py`<br>`collab-system/platform/test_l4_onboarding.py` |
| `@L4:manifest` | ITEM-0044 | `tools/mechanics/manifest.py --write` | self-referential (existence checked) | `artifacts/mechanics/deliverables.json`<br>`docs/DELIVERABLES.md`<br>`tools/mechanics/manifest.py` |
| `@L4:diy-review` | ITEM-0047 | `tools/mvp/verify_diy.py --record` | PASS | `tools/mvp/diy.py`<br>`tools/mvp/web/diy.html`<br>`tools/mvp/web/diy.js`<br>`tools/mvp/web/diy.css`<br>`tools/mvp/test_diy.py`<br>`tools/mvp/test_diy_browser.cjs`<br>`tools/mvp/verify_diy.py`<br>`artifacts/diy/verification.json` |
| `@L4:construction-methods` | ITEM-0034 | `tools/mvp/verify_deck_methods.py` | PASS | `tools/mvp/deck_methods.py`<br>`tools/mvp/deck_resources.py`<br>`tools/mvp/web/methods.js`<br>`tools/mvp/test_deck_methods.py`<br>`tools/mvp/test_deck_methods_browser.cjs`<br>`tools/mvp/verify_deck_methods.py`<br>`artifacts/deck-methods/verification.json`<br>`artifacts/deck-methods/owner-reports.json`<br>`artifacts/deck-methods/browser.json`<br>`tools/mvp/test_deck_scenarios.py`<br>`artifacts/deck-methods/scenario-checks.json`<br>`tools/mvp/probe_deck_methods.py`<br>`artifacts/deck-methods/live.json` |
| `@L4:deck-learning` | ITEM-0048 | `tools/mvp/verify_learning.py` | PASS | `tools/mvp/learning.py`<br>`tools/mvp/web/learning.js`<br>`tools/mvp/test_learning.py`<br>`tools/mvp/test_learning_browser.cjs`<br>`artifacts/learning/browser.json`<br>`artifacts/learning/live.json` |
| `@L4:friendly-ui` | ITEM-0049 | `tools/mvp/verify_friendly_ui.py` | PASS | `tools/mvp/friendly_ui.py`<br>`tools/mvp/web/friendly.js`<br>`tools/mvp/web/index.html`<br>`tools/mvp/web/style.css`<br>`tools/mvp/test_friendly_ui.py`<br>`tools/mvp/test_friendly_ui.cjs`<br>`tools/mvp/verify_friendly_ui.py`<br>`artifacts/friendly-ui/browser.json`<br>`artifacts/friendly-ui/live.json`<br>`artifacts/friendly-ui/desktop.png`<br>`artifacts/friendly-ui/mobile.png` |
| `@L4:tabs-ui` | ITEM-0050 | `tools/mvp/verify_tabs_ui.py` | PASS | `tools/mvp/web/tabs.js`<br>`tools/mvp/web/index.html`<br>`tools/mvp/web/style.css`<br>`tools/mvp/browser_tabs.cjs`<br>`tools/mvp/test_tabs_ui.cjs`<br>`tools/mvp/verify_tabs_ui.py`<br>`artifacts/tabs-ui/browser.json`<br>`artifacts/tabs-ui/desktop.png`<br>`artifacts/tabs-ui/mobile.png` |
| `@L4:value-system-engine` | ITEM-0052 | `tools/mvp/verify_value_system.py` | PASS | `tools/mvp/value_system.py`<br>`tools/mvp/web/value.js`<br>`artifacts/value-system/verification.json`<br>`artifacts/value-system/live-value.json`<br>`artifacts/value-system/browser.json` |
| `@L4:workitems-audit` | ITEM-0053 | `tools/mechanics/audit_workitems.py` | PASS | `tools/mechanics/audit_workitems.py`<br>`artifacts/value-system/workitems-audit.json`<br>`artifacts/value-system/工作项检查.md` |
| `@L4:independent-pages` | ITEM-0054 | `tools/mvp/verify_independent_pages.py` | PASS | `tools/mvp/web/tabs.js`<br>`tools/mvp/web/understanding.js`<br>`tools/mvp/web/methods.js`<br>`tools/mvp/web/learning.js`<br>`tools/mvp/test_independent_pages.cjs`<br>`tools/mvp/probe_independent_pages.cjs`<br>`artifacts/independent-pages/verification.json`<br>`artifacts/independent-pages/browser.json`<br>`artifacts/independent-pages/live.json` |
| `@L4:provider-diagnostics` | ITEM-0055 | `tools/mvp/test_provider_diagnostics.py` | PASS | `tools/mvp/engine.py`<br>`tools/mvp/understanding.py`<br>`tools/mvp/server.py`<br>`tools/mvp/test_provider_diagnostics.py`<br>`artifacts/understanding/provider-diagnostics.json` |
| `@L4:deck-strategy` | ITEM-0056 | `tools/mvp/test_strategy.py` | PASS | `tools/mvp/understanding.py`<br>`tools/mvp/engine.py`<br>`tools/mvp/build.py`<br>`tools/mvp/server.py`<br>`tools/mvp/web/understanding.js`<br>`tools/mvp/web/style.css`<br>`tools/mvp/test_strategy.py`<br>`tools/mvp/audit_prompt_suggestions.py`<br>`artifacts/understanding/strategy-tests.json`<br>`artifacts/understanding/strategy-live.json`<br>`artifacts/understanding/prompt-ab.json`<br>`artifacts/understanding/prompt-ab-runs.json` |
| `@L4:corrections` | ITEM-0063 | `tools/mvp/test_corrections.py` | PASS | `tools/mvp/corrections.py`<br>`tools/mvp/server.py`<br>`tools/mvp/understanding.py`<br>`tools/mvp/engine.py`<br>`tools/mvp/web/index.html`<br>`tools/mvp/web/corrections.js`<br>`tools/mvp/web/understanding.js`<br>`tools/mvp/test_corrections.py`<br>`artifacts/understanding/corrections-tests.json` |
| `@L4:deck-radar` | ITEM-0064 | `tools/mvp/test_radar.py` | PASS | `tools/mvp/radar.py`<br>`tools/mvp/value_system.py`<br>`tools/mvp/understanding.py`<br>`tools/mvp/web/radar.js`<br>`tools/mvp/web/style.css`<br>`tools/mvp/web/index.html`<br>`tools/mvp/test_radar.py`<br>`artifacts/understanding/radar-tests.json`<br>`artifacts/understanding/radar-single.png`<br>`artifacts/understanding/radar-before-after.png` |
| `@L4:derivation-pools` | ITEM-0068 | `tools/mvp/test_strategy.py` | PASS | `tools/mvp/derive.py`<br>`tools/mvp/understanding.py`<br>`tools/mvp/test_strategy.py`<br>`docs/tasks/2026-10-06-派生池与生成卡能力集.md` |
| `@L4:keyword-layers` | ITEM-0070 | `tools/mvp/test_strategy.py` | PASS | `tools/mvp/derive.py`<br>`tools/mvp/understanding.py`<br>`tools/mvp/test_strategy.py`<br>`docs/tasks/2026-10-06-A3按卡面补属性-词条分层.md` |
| `@L4:current-rules` | ITEM-0017 | `tools/mechanics/current_rules.py verify` | PASS | `tools/mechanics/current_rules.py`<br>`data/mechanics/current-rules-v218.json`<br>`data/mechanics/当前机制裁定.md`<br>`tools/mechanics/test_current_rules.py`<br>`artifacts/mechanics/current-rules-tests.json` |
| `@L4:owner-asks` | ITEM-0096 | `tools/mechanics/owner_asks.py --json` | PASS | `docs/rules/RULE-KARDS-0008-向所有者提问的格式.md`<br>`platform/owner-asks.json` |

## 每个交付物证明什么

### `@L4:library`（ITEM-0017）

1646 张官方卡的只读库：属性、机制条目、绑定与关系；不宣称可执行语义

- 产物：`data/mechanics/library-v218.json`、`data/mechanics/library-v218.sqlite3`、`data/mechanics/机制索引.md`
- 重跑：`python -X utf8 tools/mechanics/library.py verify`
- 校验记录：`artifacts/mechanics/build-summary.json`

### `@L4:sources`（ITEM-0017）

每条机制按来源分级并逐个锚点复验；缺口台账逐条列已答/仍缺/依据

- 产物：`artifacts/mechanics/sourced-rules-verification.json`、`artifacts/mechanics/item0017-gap-audit.json`
- 重跑：`python -X utf8 tools/mechanics/verify_sourced_rules.py --record`
- 校验记录：`artifacts/mechanics/sourced-rules-verification.json`

### `@L4:card-semantics`（ITEM-0017）

官方双语卡文逐从句索引：全部从句带标签、跨语言差异逐卡判定；索引层，非可执行语义

- 产物：`data/mechanics/card-semantics-v218/LATEST`
- 重跑：`python -X utf8 tools/mechanics/card_semantics.py`
- 校验记录：`artifacts/mechanics/item0017-continuation.json`

### `@L4:owner-answers`（ITEM-0017）

所有者答复逐字归档、officially_verified=false，且必须声明它未覆盖什么

- 产物：`data/mechanics/player-reports.json`
- 重跑：`python -X utf8 tools/mechanics/check_answer_integrity.py`
- 校验记录：`artifacts/mechanics/sourced-rules-verification.json`

### `@L4:trace-scenarios`（ITEM-0042）

16 个客户端采集场景，覆盖全部时序缺口；清单内不含任何已录制轨迹

- 产物：`artifacts/mechanics/trace-scenarios.json`、`artifacts/mechanics/复现清单.md`
- 重跑：`python -X utf8 tools/mechanics/verify_trace_scenarios.py --record`
- 校验记录：`artifacts/mechanics/trace-scenarios-verification.json`

### `@L4:timing-contracts`（ITEM-0043）

19 条时序边界逐条给出初始状态/动作/预期/判定与来源强弱；resolved 只对官方条文为真

- 产物：`artifacts/mechanics/timing-contracts.json`
- 重跑：`python -X utf8 tools/mechanics/build_timing_contracts.py --record`
- 校验记录：`artifacts/mechanics/timing-contracts-verification.json`

### `@L4:client-pool`（ITEM-0017）

官方在线卡池与本地 v218 快照逐字段一致；客户端版本来自所有者截图

- 产物：`artifacts/client/offline-vs-online.json`、`artifacts/mechanics/sources/support-articles-v2.json`、`artifacts/mechanics/client-version-2026-10-04/manifest.json`
- 重跑：`python -X utf8 tools/client/compare_offline_online.py`
- 校验记录：`artifacts/client/offline-vs-online.json`

### `@L4:single-source`（ITEM-0044）

派生事实单一来源；代码内无重复字面量；tools/ 模块全部有工作项归属；统一管理机制已提升为协作系统 L4 层

- 产物：`tools/mechanics/domain.py`、`tools/mechanics/fact_guard.py`、`tools/mechanics/tool_ownership.py`、`platform/tool-ownership.json`、`collab-system/platform/l4/__init__.py`、`collab-system/platform/l4/facts.py`、`collab-system/platform/l4/gates.py`、`collab-system/platform/l4/manifest.py`、`collab-system/platform/l4/pointers.py`、`collab-system/platform/l4/rules.py`、`collab-system/platform/l4/rules.json`、`collab-system/platform/l4/contract.json`、`platform/l4.json`、`collab-system/platform/l4/conventions.py`、`collab-system/platform/l4/conventions.json`、`collab-system/platform/l4/consistency.py`、`collab-system/platform/l4/ledger.py`
- 重跑：`python -X utf8 tools/mechanics/tool_ownership.py --json`
- 校验记录：`platform/tool-ownership.json`

### `@L4:gates`（ITEM-0044）

每个门禁登记并声明 covers 与 not_checked；门禁运行结果入档

- 产物：`artifacts/mechanics/gates.json`、`docs/GATES.md`、`tools/mechanics/gates.py`、`tools/mechanics/check_answer_integrity.py`、`tools/mechanics/check_item_pointers.py`、`collab-system/platform/test_l4.py`、`collab-system/platform/test_l4_negver.py`、`collab-system/platform/test_l4_conventions.py`、`collab-system/platform/test_l4_coverage.py`、`collab-system/platform/test_l4_onboarding.py`
- 重跑：`python -X utf8 tools/mechanics/gates.py --write`
- 校验记录：`artifacts/mechanics/gates.json`

### `@L4:manifest`（ITEM-0044）

交付物、验证命令、证明内容与哈希的唯一来源

- 产物：`artifacts/mechanics/deliverables.json`、`docs/DELIVERABLES.md`、`tools/mechanics/manifest.py`
- 重跑：`python -X utf8 tools/mechanics/manifest.py --write`
- 校验记录：`artifacts/mechanics/deliverables.json`

### `@L4:diy-review`（ITEM-0047）

独立规格编辑/官方快照对标/来源边界/JSON保存导入及本地HTTP、Edge、MVP回归；不证明对局平衡或完整语义

- 产物：`tools/mvp/diy.py`、`tools/mvp/web/diy.html`、`tools/mvp/web/diy.js`、`tools/mvp/web/diy.css`、`tools/mvp/test_diy.py`、`tools/mvp/test_diy_browser.cjs`、`tools/mvp/verify_diy.py`、`artifacts/diy/verification.json`
- 重跑：`python -X utf8 tools/mvp/verify_diy.py --record`
- 校验记录：`artifacts/diy/verification.json`

### `@L4:construction-methods`（ITEM-0034）

组卡方法、条件轴、原组思路、结构复测与给定上手/预算的面板核算；11例及本地受控AI/实际Edge；不证明完整效果结算或策略质量

- 产物：`tools/mvp/deck_methods.py`、`tools/mvp/deck_resources.py`、`tools/mvp/web/methods.js`、`tools/mvp/test_deck_methods.py`、`tools/mvp/test_deck_methods_browser.cjs`、`tools/mvp/verify_deck_methods.py`、`artifacts/deck-methods/verification.json`、`artifacts/deck-methods/owner-reports.json`、`artifacts/deck-methods/browser.json`、`tools/mvp/test_deck_scenarios.py`、`artifacts/deck-methods/scenario-checks.json`、`tools/mvp/probe_deck_methods.py`、`artifacts/deck-methods/live.json`
- 重跑：`python -X utf8 tools/mvp/verify_deck_methods.py`
- 校验记录：`artifacts/deck-methods/verification.json`

### `@L4:deck-learning`（ITEM-0048）

原分析与用户修订持久案例、版本模式及日期筛选、三条AI请求真实检索；临时合成案例，不证明模型微调或实战环境

- 产物：`tools/mvp/learning.py`、`tools/mvp/web/learning.js`、`tools/mvp/test_learning.py`、`tools/mvp/test_learning_browser.cjs`、`artifacts/learning/browser.json`、`artifacts/learning/live.json`
- 重跑：`python -X utf8 tools/mvp/verify_learning.py`
- 校验记录：`artifacts/learning/verification.json`

### `@L4:friendly-ui`（ITEM-0049）

官方国家中文与澳新盟国、卡名数量/中文轴及自由思路/资源路径、收藏预算备份、实际Edge及响应布局；不证明实战或模型策略

- 产物：`tools/mvp/friendly_ui.py`、`tools/mvp/web/friendly.js`、`tools/mvp/web/index.html`、`tools/mvp/web/style.css`、`tools/mvp/test_friendly_ui.py`、`tools/mvp/test_friendly_ui.cjs`、`tools/mvp/verify_friendly_ui.py`、`artifacts/friendly-ui/browser.json`、`artifacts/friendly-ui/live.json`、`artifacts/friendly-ui/desktop.png`、`artifacts/friendly-ui/mobile.png`
- 重跑：`python -X utf8 tools/mvp/verify_friendly_ui.py`
- 校验记录：`artifacts/friendly-ui/verification.json`

### `@L4:tabs-ui`（ITEM-0050）

独立功能分页、共享模式模型、原DOM状态保留、直达/浏览器返回/键盘与窄屏实际Edge；临时案例不写生产库

- 产物：`tools/mvp/web/tabs.js`、`tools/mvp/web/index.html`、`tools/mvp/web/style.css`、`tools/mvp/browser_tabs.cjs`、`tools/mvp/test_tabs_ui.cjs`、`tools/mvp/verify_tabs_ui.py`、`artifacts/tabs-ui/browser.json`、`artifacts/tabs-ui/desktop.png`、`artifacts/tabs-ui/mobile.png`
- 重跑：`python -X utf8 tools/mvp/verify_tabs_ui.py`
- 校验记录：`artifacts/tabs-ui/verification.json`

### `@L4:value-system-engine`（ITEM-0052）

官方事实与条件轴价值、前后副本职责及日期案例进入三条AI链；受控模型与Edge验证，不证明实战强度或胜率

- 产物：`tools/mvp/value_system.py`、`tools/mvp/web/value.js`、`artifacts/value-system/verification.json`、`artifacts/value-system/live-value.json`、`artifacts/value-system/browser.json`
- 重跑：`python -X utf8 tools/mvp/verify_value_system.py`
- 校验记录：`artifacts/value-system/verification.json`

### `@L4:workitems-audit`（ITEM-0053）

全工作项编号父项、逐条完成证据引用与未完成承接一致性；不替代历史业务验证

- 产物：`tools/mechanics/audit_workitems.py`、`artifacts/value-system/workitems-audit.json`、`artifacts/value-system/工作项检查.md`
- 重跑：`python -X utf8 tools/mechanics/audit_workitems.py`
- 校验记录：`artifacts/value-system/workitems-audit.json`

### `@L4:independent-pages`（ITEM-0054）

六个直达URL与独立卡组输入/目标/模式模型选择，学习本页分析与人工案例，明确复制快照，Edge隔离和正式服务本地分析；共享账号模型/收藏设置，不证明实战

- 产物：`tools/mvp/web/tabs.js`、`tools/mvp/web/understanding.js`、`tools/mvp/web/methods.js`、`tools/mvp/web/learning.js`、`tools/mvp/test_independent_pages.cjs`、`tools/mvp/probe_independent_pages.cjs`、`artifacts/independent-pages/verification.json`、`artifacts/independent-pages/browser.json`、`artifacts/independent-pages/live.json`
- 重跑：`python -X utf8 tools/mvp/verify_independent_pages.py`
- 校验记录：`artifacts/independent-pages/verification.json`

### `@L4:provider-diagnostics`（ITEM-0055）

模型失败分类（HTTP/网络、信封、缺choices、空内容、截断、契约拒绝）、仅按证据触发的一次重试与AI报告修正回喂、理解页422归类；受控响应测试，不改写实战或策略结论

- 产物：`tools/mvp/engine.py`、`tools/mvp/understanding.py`、`tools/mvp/server.py`、`tools/mvp/test_provider_diagnostics.py`、`artifacts/understanding/provider-diagnostics.json`
- 重跑：`python -X utf8 tools/mvp/test_provider_diagnostics.py`
- 校验记录：`artifacts/understanding/provider-diagnostics.json`

### `@L4:deck-strategy`（ITEM-0056）

整组思路（主轴/启动/运转/资源/条件化终结/风险/缺口）由卡牌原文与数量合成、AI整组理解按字段校验并与本地结果同显、该思路进入换卡/从零/理解三条AI链；不证明策略质量、上手概率或实战强度

- 产物：`tools/mvp/understanding.py`、`tools/mvp/engine.py`、`tools/mvp/build.py`、`tools/mvp/server.py`、`tools/mvp/web/understanding.js`、`tools/mvp/web/style.css`、`tools/mvp/test_strategy.py`、`tools/mvp/audit_prompt_suggestions.py`、`artifacts/understanding/strategy-tests.json`、`artifacts/understanding/strategy-live.json`、`artifacts/understanding/prompt-ab.json`、`artifacts/understanding/prompt-ab-runs.json`
- 重跑：`python -X utf8 tools/mvp/test_strategy.py`
- 校验记录：`artifacts/understanding/strategy-tests.json`

### `@L4:corrections`（ITEM-0063）

所有者纠错在卡牌平台内记录并被程序应用（可改修订/停用）、待核查去向可覆盖、可经平台自己的preview→create登记为工作项并回写编号、启用的纠错作为所有者已核实知识进入AI上下文；不证明纠错覆盖面、平台状态回读或人评可用性

- 产物：`tools/mvp/corrections.py`、`tools/mvp/server.py`、`tools/mvp/understanding.py`、`tools/mvp/engine.py`、`tools/mvp/web/index.html`、`tools/mvp/web/corrections.js`、`tools/mvp/web/understanding.js`、`tools/mvp/test_corrections.py`、`artifacts/understanding/corrections-tests.json`
- 重跑：`python -X utf8 tools/mvp/test_corrections.py`
- 校验记录：`artifacts/understanding/corrections-tests.json`

### `@L4:deck-radar`（ITEM-0064）

解析／生成／换卡前后共用的九轴雷达图：固定计数规则、0-4级、锚点/依据/反例齐备、可复算、改动按规则升降、换卡给出逐轴前后对照；不证明阈值校准、轴间相关性或视觉人评

- 产物：`tools/mvp/radar.py`、`tools/mvp/value_system.py`、`tools/mvp/understanding.py`、`tools/mvp/web/radar.js`、`tools/mvp/web/style.css`、`tools/mvp/web/index.html`、`tools/mvp/test_radar.py`、`artifacts/understanding/radar-tests.json`、`artifacts/understanding/radar-single.png`、`artifacts/understanding/radar-before-after.png`
- 重跑：`python -X utf8 tools/mvp/test_radar.py`
- 校验记录：`artifacts/understanding/radar-tests.json`

### `@L4:derivation-pools`（ITEM-0068）

生成卡的派生池按官方can_create/牌文卡名/可确定属性筛选得出、可达能力集（含目标卡属性与原文）、不可确定的池子如实标记不猜测；不证明词条级筛选、抽取概率或非开发类带出方式

- 产物：`tools/mvp/derive.py`、`tools/mvp/understanding.py`、`tools/mvp/test_strategy.py`、`docs/tasks/2026-10-06-派生池与生成卡能力集.md`
- 重跑：`python -X utf8 tools/mvp/test_strategy.py`
- 校验记录：`artifacts/understanding/strategy-tests.json`

### `@L4:keyword-layers`（ITEM-0070）

词条分层：印制词条（官方attributes＋所有者卡面补录，逐条带来源）与牌文引用/授予分开、'具有'歧义按条件前缀区分、未确认的卡不凭空多出印制词条；不证明词条词表完备或卡面词条的自动补录

- 产物：`tools/mvp/derive.py`、`tools/mvp/understanding.py`、`tools/mvp/test_strategy.py`、`docs/tasks/2026-10-06-A3按卡面补属性-词条分层.md`
- 重跑：`python -X utf8 tools/mvp/test_strategy.py`
- 校验记录：`artifacts/understanding/strategy-tests.json`

### `@L4:current-rules`（ITEM-0017）

既有所有者官方裁定逐条原文与来源哈希、历史未决裁定、当前查询及未知拒绝；不证明完整模拟或未回答语义

- 产物：`tools/mechanics/current_rules.py`、`data/mechanics/current-rules-v218.json`、`data/mechanics/当前机制裁定.md`、`tools/mechanics/test_current_rules.py`、`artifacts/mechanics/current-rules-tests.json`
- 重跑：`python -X utf8 tools/mechanics/current_rules.py verify`
- 校验记录：`artifacts/mechanics/current-rules-verification.json`

### `@L4:owner-asks`（ITEM-0096）

向所有者提交问题/裁决时，每条 ask_owner 记录都有内容、动作、默认后果与工作项指向；只给编号或状态词会被门禁拦下

- 产物：`docs/rules/RULE-KARDS-0008-向所有者提问的格式.md`、`platform/owner-asks.json`
- 重跑：`python -X utf8 tools/mechanics/owner_asks.py --json`
- 校验记录：`platform/owner-asks.json`

