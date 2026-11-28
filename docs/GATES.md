# 门禁登记（生成文件，请勿手改）

由 `tools/mechanics/gates.py` 生成。**每个门禁都必须声明它不查什么**——
夸大覆盖范围的门禁比没有门禁更糟：平台档案门禁已声明 `证据内容真实性` 不在其范围内，
下列门禁正是补这一块，因此必须写明各自仍然不覆盖的部分。

总计 **11** 个门禁，通过 **11**，结果 **PASS**。

| 门禁 | 结果 | 强制什么 | 校验记录 |
|---|---|---|---|
| `facts.single-source` | PASS | 代码中不存在派生事实的重复字面量（唯一写死处在 domain.py） | `tools/mechanics/domain.py` |
| `domain.invariants` | PASS | 结构不变式成立：分项之和可重建总数、时序覆盖等于开放子项、owner 答复不得升级为 resolved | `data/mechanics/library-v219.json` |
| `tools.ownership` | PASS | tools/ 下每个模块都被某个工作项或承接记录归属 | `platform/tool-ownership.json` |
| `deliverables.manifest` | PASS | 每个交付物都有产物、验证命令与校验记录，且校验记录不报失败 | `artifacts/mechanics/deliverables.json` |
| `answers.no-promotion` | PASS | 用户报告直接作为官方报告；原话、条件及未说明范围保持，历史客户端核实读数不作为验收门槛 | `data/mechanics/player-reports.json` |
| `owner.asks-readable` | PASS | 向所有者提问/裁决必须写清“是什么/要做什么/不做的后果”，不许只给编号或状态 | `platform/owner-asks.json` |
| `chain.reproducible` | PASS | 证据链可重跑：全部校验脚本逐一通过且哈希入档 | `artifacts/mechanics/item0017-continuation.json` |
| `platform.archive` | PASS | 平台档案核查：必需档案、工作项字段、完成项证据、未完成点闭环契约 | `platform/data.json` |
| `data.integration` | PASS | 数据单一入口：data/cards 只剩当前权威；旧代只允许可解释引用；退役归档有清单且 sha256 对得上 | `data-audit.json` |
| `data.maintain` | PASS | 数据维护断言成立：维护脚本只读检查通过，且不静默改写权威数据 | `artifacts/data-maintain/report.json` |
| `items.pointers` | PASS | 修改了工作项引用的东西后，必须同步修改工作项的指向：引用必须可解析、记录的哈希必须与当前字节一致 | `platform/data.json` |

## 逐个门禁

### `facts.single-source`

代码中不存在派生事实的重复字面量（唯一写死处在 domain.py）

- 重跑：`utf8 tools/mechanics/fact_guard.py --json`
- 校验记录：`tools/mechanics/domain.py`　结果：**PASS**（exit 0）

覆盖：

- tools/ 下的断言与比较中的 pin 字面量
- pin 与产物的漂移

**不查**：

- docs/ 与 artifacts/ 中的历史计数（有日期的记录，按不改写历史处理）
- 小于 10 的 pin 值（与无关整数无法区分）
- 非断言语境中的提及

### `domain.invariants`

结构不变式成立：分项之和可重建总数、时序覆盖等于开放子项、owner 答复不得升级为 resolved

- 重跑：`utf8 tools/mechanics/domain.py`
- 校验记录：`data/mechanics/library-v219.json`　结果：**PASS**（exit 0）

覆盖：

- 卡/从句/机制状态/来源分桶的可重建性
- 时序契约的 resolved 与 source_kind 一致性
- owner 答复的 officially_verified=false 与 role=regression

**不查**：

- 机制条目语义是否正确（只查结构与内部一致）
- 未归档来源的可用性

### `tools.ownership`

tools/ 下每个模块都被某个工作项或承接记录归属

- 重跑：`utf8 tools/mechanics/tool_ownership.py --json`
- 校验记录：`platform/tool-ownership.json`　结果：**PASS**（exit 0）

覆盖：

- tools/ 五个目录下全部 .py 模块
- 归属规则指向的工作项是否存在
- 规则是否匹配到任何模块

**不查**：

- 归属是否“恰当”（只查是否存在与是否命中）

### `deliverables.manifest`

每个交付物都有产物、验证命令与校验记录，且校验记录不报失败

- 重跑：`utf8 tools/mechanics/manifest.py --json`
- 校验记录：`artifacts/mechanics/deliverables.json`　结果：**PASS**（exit 0）

覆盖：

- 交付物产物存在性
- 校验记录的 result/status/verdict
- 交付物哈希

**不查**：

- 交付物内容的正确性（由各自的验证脚本负责）

### `answers.no-promotion`

用户报告直接作为官方报告；原话、条件及未说明范围保持，历史客户端核实读数不作为验收门槛

- 重跑：`utf8 tools/mechanics/check_answer_integrity.py --json`
- 校验记录：`data/mechanics/player-reports.json`　结果：**PASS**（exit 0）

覆盖：

- player-reports 全量
- 时序契约中引用 owner_answered 的行
- 不得外推的声明是否存在

**不查**：

- 答复内容是否与客户端实际行为一致（需要客户端轨迹）

### `owner.asks-readable`

向所有者提问/裁决必须写清“是什么/要做什么/不做的后果”，不许只给编号或状态

- 重跑：`utf8 tools/mechanics/owner_asks.py --json`
- 校验记录：`platform/owner-asks.json`　结果：**PASS**（exit 0）

覆盖：

- platform/followups.json 中 ask_owner=true 的记录
- 五项字段齐全性与内容长度
- 工作项指向是否存在

**不查**：

- 消息发出后的沟通效果
- 非 ask_owner 记录的口吻与质量

### `chain.reproducible`

证据链可重跑：全部校验脚本逐一通过且哈希入档

- 重跑：`utf8 tools/mechanics/verify_continuation.py`
- 校验记录：`artifacts/mechanics/item0017-continuation.json`　结果：**PASS**（exit 0）

覆盖：

- 链上 10 个校验脚本
- 链上断言（缺口覆盖、无伪造轨迹、owner 答复边界、NEXT 与承接记录一致）

**不查**：

- 客户端执行
- 卡池语义正确性

### `platform.archive`

平台档案核查：必需档案、工作项字段、完成项证据、未完成点闭环契约

- 重跑：`import sys;sys.path.insert(0,"collab-system/platform");import core,json;print(json.dumps({k:v for k,v in core.gate().items() if k!="reports"},ensure_ascii=False))`
- 校验记录：`platform/data.json`　结果：**PASS**（exit 0）

覆盖：

- 档案存在性
- 工作项必需字段
- 完成项证据非空
- 未完成点闭环

**不查**：

- 全库引用有效性
- 索引孤儿
- 外部来源可用性
- 证据内容真实性
- 原生分析组件

### `data.integration`

数据单一入口：data/cards 只剩当前权威；旧代只允许可解释引用；退役归档有清单且 sha256 对得上

- 重跑：`utf8 tools/mechanics/data_audit.py --check`
- 校验记录：`data-audit.json`　结果：**PASS**（exit 0）

覆盖：

- 官方库份数与归档清单一致性
- 旧代运行时可读路径（注释/文档不计）
- 归档文件 sha256 与清单对账

**不查**：

- 卡表字段与规则语义正确性
- 归档后的业务回归
- 非 sqlite 大文件完整性

### `data.maintain`

数据维护断言成立：维护脚本只读检查通过，且不静默改写权威数据

- 重跑：`utf8 tools/mechanics/data_maintain.py --repo-root .`
- 校验记录：`artifacts/data-maintain/report.json`　结果：**PASS**（exit 0）

覆盖：

- 维护脚本对权威数据的前置断言
- 维护动作的只读检查（--json 输出 result/verdict）

**不查**：

- 卡表字段与规则语义正确性
- 真实维护写入后的业务回归
- 仓库外数据（如游戏客户端目录）

### `items.pointers`

修改了工作项引用的东西后，必须同步修改工作项的指向：引用必须可解析、记录的哈希必须与当前字节一致

- 重跑：`utf8 tools/mechanics/check_item_pointers.py --json`
- 校验记录：`platform/data.json`　结果：**PASS**（exit 0）

覆盖：

- 工作项 clause/evidence/acceptance 中全部仓库内路径引用与 @L4 引用
- 已记录产物的 hashes 块与当前字节的一致性
- 文件名重命名/删除后工作项仍指向旧路径的情形

**不查**：

- 仓库外路径（如游戏客户端目录）
- 明确标注为历史快照的产物（-before/versions/snapshot-）
- 引用内容的正确性（只查指向是否有效与新鲜）

