# 数据种类登记表（权威 / 再生成 / 保留）

> 由 `python -X utf8 tools/mechanics/data_catalog.py --write` 生成，**不要手改**。
> 新增数据种类必须三列一次写全：authority、regenerate、RETENTION_BY_KIND；缺一即门禁红。

共 42 条。

| 条目 | 种类 | 权威 | 再生成 | 保留 |
| --- | --- | --- | --- | --- |
| `profile` | profile | main | `python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply` | 长期保留；发布版本变更时保留旧版 1 份 |
| `official-db` | database | main | `python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply` | 长期保留；官方新版本发布后旧版本标 superseded 并保留可回滚（数据库与备份保留规则-423） |
| `weather-evaluation` | facts | derived | `python -B -X utf8 -m tools.card_analysis.weather_eval --write` | 长期保留；数值随轮次更新时保留历史 |
| `meta-review-v2` | review | main | `先核对卡文/模拟器源码与测试，再用 python -B -X utf8 -m tools.card_analysis.audit_meta --review-hashes --template <name> 更新对应核验哈希` | 长期保留；核验语义或输入变更时另存旧版及其哈希、评审依据，不能直接抹除旧结论 |
| `provenance-release` | source | main | `python -X utf8 tools/card_data/capture_release.py（抓官方接口）` | 长期保留（原始来源）；不得改写，只能新增 |
| `official-context` | engine-input | derived | `python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply` | 长期保留；由生成器重算时保留旧版 1 份 |
| `library` | library | main | `python -X utf8 tools/mechanics/library.py（重建）` | 长期保留；每次重建生成新 library_version，旧版本只留回滚所需 1 份 |
| `card-semantics` | semantics | main | `python -X utf8 tools/mechanics/card_semantics.py` | 可重算；保留最新版 + 语义版本号 |
| `derived-relations` | derived | derived | `python -X utf8 tools/sim/derived_relations.py` | 可随时由源重算；保留最新版 + 生成时的源哈希 |
| `ckb` | database | main | `python -X utf8 tools/kb/build_ckb.py` | 长期保留；官方新版本发布后旧版本标 superseded 并保留可回滚（数据库与备份保留规则-423） |
| `rulings` | ledger | main | `python -X utf8 tools/mechanics/build_ruling_ledger.py` | 长期保留（台账）；只追加不覆盖 |
| `keyword-counter` | timing | derived | `python -X utf8 tools/mechanics/keyword_counter_interactions_423.py --write（词条变化后重跑）` | 长期保留；时序契约按轮次追加 |
| `unit-matrix` | timing | derived | `手工维护：所有者答复或新证据加入后更新；未知格不得填推断默认值` | 长期保留；时序契约按轮次追加 |
| `owner-answers-ledger` | owner-answers | main | `只追加不改写；并入 player-reports 需重建 library（改哈希，单独做）` | 长期保留（答复台账）；只追加不覆盖 |
| `player-reports` | owner-answers | main | `只追加、不改写；来源与日期必须记录` | 长期保留（答复台账）；只追加不覆盖 |
| `eval-cases` | eval | main | `手工维护（schema 2）` | 长期保留；评测集只增不改，改则新版本号 |
| `timing-contracts` | contracts | main | `python -X utf8 tools/mechanics/build_timing_contracts.py --record` | 长期保留；契约变更须新旧并存并附理由 |
| `timing-evidence` | evidence-harvest | derived | `python -X utf8 tools/mechanics/timing_evidence.py --write` | 长期保留（抓取归档）；不得覆盖，只能新增 |
| `patch-evidence` | evidence | main | `一次性证据（抓取记录与哈希在文件内）` | 长期保留（证据链）；不得覆盖，只能新增 |
| `counts` | facts | derived | `python -X utf8 tools/mechanics/current_counts.py` | 长期保留；数值随轮次更新时保留历史 |
| `data-inventory` | inventory | derived | `python -X utf8 tools/mechanics/data_inventory.py --write` | 每轮审计留档；历史轮次按 artifacts/audit 保留策略（保留最近 3 轮） |
| `data-unity` | audit | derived | `python -X utf8 tools/mechanics/data_unity.py --write` | 留档不删；只允许归档到 artifacts/archive |
| `deliverables` | manifest | main | `python -X utf8 tools/mechanics/manifest.py --write` | 长期保留；产品/交付清单变更按版本追加，不覆盖历史 |
| `client-help` | source | main | `一次性抓取（哈希在 client-encyclopedia-verification.json）` | 长期保留（原始来源）；不得改写，只能新增 |
| `reaa-answer` | external-answer | main | `外部答复，不改写` | 长期保留（所有者/外部答复原话）；不得改写 |
| `named-target-contract` | contract | main | `按所有者口径更新（契约变更需记录来源）` | 长期保留；契约变更须新旧并存并附理由 |
| `quality` | rubric | main | `按案例逐条记录（人工维护，追加不改写历史）` | 长期保留；评分表变更须留旧版 |
| `provenance-store` | source | main | `抓取时写入（含 sha256，不改写历史）` | 长期保留（原始来源）；不得改写，只能新增 |
| `rules-extra` | ledger | main | `python -X utf8 tools/mechanics/build_ruling_ledger.py（bindings）；regressions 手工追加` | 长期保留（台账）；只追加不覆盖 |
| `mechanics-extras` | library-extras | derived | `python -X utf8 tools/mechanics/current_rules.py verify（current-rules）；其余手工维护` | 随 library 版本走；旧版本只留回滚所需 1 份 |
| `evidence-mechanics` | evidence-group | derived | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` | 长期保留（证据链目录）；不得覆盖，只能新增 |
| `evidence-client` | evidence-group | derived | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` | 长期保留（证据链目录）；不得覆盖，只能新增 |
| `evidence-item0003` | evidence-group | derived | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` | 长期保留（证据链目录）；不得覆盖，只能新增 |
| `evidence-reaa-package` | evidence-group | derived | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` | 长期保留（证据链目录）；不得覆盖，只能新增 |
| `evidence-reaa-client` | evidence-group | derived | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` | 长期保留（证据链目录）；不得覆盖，只能新增 |
| `evidence-understanding` | evidence-group | derived | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` | 长期保留（证据链目录）；不得覆盖，只能新增 |
| `evidence-kb` | evidence-group | derived | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` | 长期保留（证据链目录）；不得覆盖，只能新增 |
| `evidence-audit` | evidence-group | derived | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` | 长期保留（证据链目录）；不得覆盖，只能新增 |
| `evidence-item0015` | evidence-group | derived | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` | 长期保留（证据链目录）；不得覆盖，只能新增 |
| `card-rules-etl` | tool | derived | `python -X utf8 tools/card_data/card_rules_etl.py` | 长期保留（工具目录）；随代码版本走 |
| `version-bundle` | manifest | main | `python -X utf8 tools/card_data/staged_release.py stage --release <id>（隔离根生成并校验全部层） → publish（原子发布唯一激活指针）；只重建清单用 version_bundle.py --write` | 长期保留；产品/交付清单变更按版本追加，不覆盖历史 |
| `battle-feedback` | ledger | main | `不可从模拟结果再生成；由玩家提交追加记录，不改写历史记录` | 长期保留（台账）；只追加不覆盖 |

## 种类汇总

- `audit`：1 条
- `contract`：1 条
- `contracts`：1 条
- `database`：2 条
- `derived`：1 条
- `engine-input`：1 条
- `eval`：1 条
- `evidence`：1 条
- `evidence-group`：9 条
- `evidence-harvest`：1 条
- `external-answer`：1 条
- `facts`：2 条
- `inventory`：1 条
- `ledger`：3 条
- `library`：1 条
- `library-extras`：1 条
- `manifest`：2 条
- `owner-answers`：2 条
- `profile`：1 条
- `review`：1 条
- `rubric`：1 条
- `semantics`：1 条
- `source`：3 条
- `timing`：2 条
- `tool`：1 条
