# 数据目录（AI 唯一入口）

> 由 `python -X utf8 tools/mechanics/data_catalog.py --write` 生成，**不要手改**。
> 规矩：回答卡牌/机制/组合/时序/裁定/已答问题前，先在这里查"该读哪份"；
> 已答问题（PLAYER-xxx / 裁定台账）**禁止重复询问**。

## 问题 → 先读哪份

| 问什么 | 条目 | 权威 | 先读 | 读取方式 | 再生成 |
| --- | --- | --- | --- | --- | --- |
| 问"当前是哪个版本/某模式可用什么牌/规则表在哪" | `profile` | main | `data/rules/kards-v219.json` | `python -c "import json;print(list(json.load(open('data/rules/kards-v219.json',encoding='utf-8'))))"` | `python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply` |
| 问某张卡的费用/攻防/国家/稀有度/卡池归属 | `official-db` | main | `data/cards/official-679fc82de456a9ba2d73a036b5dd1ef39ec29aad8ea2ac2f0c2877ff3388143d.sqlite3` | `import sqlite3; con=sqlite3.connect(db); con.execute("SELECT card_id,name_zh,cost,attack,defense FROM cards")` | `python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply` |
| 问天气变体、预报选项、天气关联单卡或未校准评估状态 | `weather-evaluation` | derived | `platform/local/weather-evaluation-v1.json` | `python -B -X utf8 -m tools.card_analysis.weather_eval` | `python -B -X utf8 -m tools.card_analysis.weather_eval --write` |
| 问某个元效果模板是否真的完成语义核验、评审依据或输入漂移 | `meta-review-v2` | main | `tools/card_analysis/meta-review-v2.json` | `python -B -X utf8 -m tools.card_analysis.audit_meta --json` | `先核对卡文/模拟器源码与测试，再用 python -B -X utf8 -m tools.card_analysis.audit_meta --review-hashes --template <name> 更新对应核验哈希` |
| 问"这条数据哪来的/有没有来源" | `provenance-release` | main | `data/provenance/releases` | `python -X utf8 -c "from provenance.store import load; print(load('<release_id>'))"` | `python -X utf8 tools/card_data/capture_release.py（抓官方接口）` |
| 问卡组代码解析/导入需要什么数据 | `official-context` | derived | `data/cards/official-context.json` | `python -X utf8 -c "import json;d=json.load(open('data/cards/official-context.json',encoding='utf-8'));print(list(d)[:10])"` | `python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply` |
| 问某张卡有哪些机制/关键词、机制绑定到哪些卡 | `library` | main | `data/mechanics/library-v219.json` | `python -X utf8 -c "import json;d=json.load(open('data/mechanics/library-v219.json',encoding='utf-8'));print(list(d))"` | `python -X utf8 tools/mechanics/library.py（重建）` |
| 问"这条牌文在程序里怎么实现的/是否已实现" | `card-semantics` | main | `data/mechanics/card-semantics-v219` | `python -X utf8 -c "import glob;print(glob.glob('data/mechanics/card-semantics-v219/*.jsonl'))"` | `python -X utf8 tools/mechanics/card_semantics.py` |
| 问某张卡能生成/衍生出哪些卡 | `derived-relations` | derived | `data/mechanics/derived-relations-v219.json` | `python -X utf8 -c "import json;d=json.load(open('data/mechanics/derived-relations-v219.json',encoding='utf-8'));print(list(d)[:8])"` | `python -X utf8 tools/sim/derived_relations.py` |
| 问"某卡参与哪些已验证组合/怎么反制/某卡是什么角色"——**回答必须带 CKB 引用** | `ckb` | main | `artifacts/kb/ckb-v1.sqlite3` | `python -X utf8 tools/kb/ckb_query.py <op> [arg]    # op ∈ search_cards/card_capability/combos_with/combo_steps/counters` | `python -X utf8 tools/kb/build_ckb.py` |
| 问某条规则/交互到底怎么算——先查裁定台账，再查玩家报告 | `rulings` | main | `data/rules/rulings-unified.json` | `python -X utf8 -c "import json;d=json.load(open('data/rules/rulings-unified.json',encoding='utf-8'));print(list(d)[:8])"` | `python -X utf8 tools/mechanics/build_ruling_ledger.py` |
| 问“某关键词遇到反击矩阵怎么算”——先查本表 | `keyword-counter` | derived | `data/mechanics/keyword-counter-interactions-423.json` | `python -X utf8 -c "import json;d=json.load(open('data/mechanics/keyword-counter-interactions-423.json',encoding='utf-8'));print(len(d['rows']),'条')"` | `python -X utf8 tools/mechanics/keyword_counter_interactions_423.py --write（词条变化后重跑）` |
| 问“某兵种能否反击/能否上前线/能否打某目标”——先查本矩阵 | `unit-matrix` | derived | `data/mechanics/unit-matrix-423.json` | `python -X utf8 -c "import json;d=json.load(open('data/mechanics/unit-matrix-423.json',encoding='utf-8'));print(len(d['unknown_cells']),'未知格')"` | `手工维护：所有者答复或新证据加入后更新；未知格不得填推断默认值` |
| 问「某条口头规则/答复在哪」——先查本台账 | `owner-answers-ledger` | main | `data/mechanics/owner-answers-2026-10-26.json` | `python -X utf8 -c "import json;d=json.load(open('data/mechanics/owner-answers-2026-10-26.json',encoding='utf-8'));print(len(d['answers']))"` | `只追加不改写；并入 player-reports 需重建 library（改哈希，单独做）` |
| 任何"要不要问所有者/这个问题是否已答"——先查这里，**已答问题禁止重复询问** | `player-reports` | main | `data/mechanics/player-reports.json` | `python -X utf8 tools/kb/ckb_query.py owner_reports --query <关键词> 或 owner_report --query PLAYER-xxx；源文件：python -X utf8 -c "import json;d=json.load(open('data/mechanics/player-reports.json',encoding='utf-8'));print([r['id'] for r in d['reports']])"` | `只追加、不改写；来源与日期必须记录` |
| 问 AI 答得好不好/有没有评测口径 | `eval-cases` | main | `data/kb/ai-eval-cases.json` | `python -X utf8 tools/kb/test_ai_eval_422.py（或读 cases 字段）` | `手工维护（schema 2）` |
| 问"谁先触发/结算顺序"——先看契约里是已定还是 unknown | `timing-contracts` | main | `artifacts/mechanics/timing-contracts.json` | `python -X utf8 -c "import json;d=json.load(open('artifacts/mechanics/timing-contracts.json',encoding='utf-8'));print([b['id'] for b in d['boundaries']])"` | `python -X utf8 tools/mechanics/build_timing_contracts.py --record` |
| 问"时序问题有没有数据支撑、查过哪些来源" | `timing-evidence` | derived | `artifacts/audit/timing-evidence-423.json` | `python -X utf8 tools/mechanics/timing_evidence.py --write` | `python -X utf8 tools/mechanics/timing_evidence.py --write` |
| 问某张卡在 218→219 改了什么 | `patch-evidence` | main | `artifacts/sim/full-pool-20261016/patch-218-219-evidence.json` | `python -X utf8 -c "import json;d=json.load(open('artifacts/sim/full-pool-20261016/patch-218-219-evidence.json',encoding='utf-8'));print(d['summary'])"` | `一次性证据（抓取记录与哈希在文件内）` |
| 问"一共有多少张卡/多少条子句"——用这里，别用旧文档里的数字 | `counts` | derived | `artifacts/mechanics/current-counts.json` | `python -X utf8 tools/mechanics/current_counts.py` | `python -X utf8 tools/mechanics/current_counts.py` |
| 问"项目里到底有哪些数据/某文件算什么" | `data-inventory` | derived | `artifacts/audit/data-inventory-423.json` | `python -X utf8 tools/mechanics/data_inventory.py` | `python -X utf8 tools/mechanics/data_inventory.py --write` |
| 问"哪份是权威/两份数据为什么不一样" | `data-unity` | derived | `artifacts/audit/data-unity-423.json` | `python -X utf8 tools/mechanics/data_unity.py` | `python -X utf8 tools/mechanics/data_unity.py --write` |
| 问"怎么验证某个能力/有没有证据" | `deliverables` | main | `artifacts/mechanics/deliverables.json` | `python -X utf8 tools/mechanics/manifest.py --write（重建）` | `python -X utf8 tools/mechanics/manifest.py --write` |
| 问"官方怎么说这个机制"——先查帮助原文，再查裁定 | `client-help` | main | `artifacts/mechanics/sources/round2/help-articles-api.raw` | `python -X utf8 -c "import json;d=json.load(open('artifacts/mechanics/sources/round2/help-articles-api.raw',encoding='utf-8'));print(d['count'], [a['title'] for a in d['articles'][:5]])"` | `一次性抓取（哈希在 client-encyclopedia-verification.json）` |
| 问"另一个仓怎么答的/接口约定是什么" | `reaa-answer` | main | `artifacts/item0091-reaa-client-evidence-v1/ANSWER-to-kardsdiy-0091.md` | `读 md 原文` | `外部答复，不改写` |
| 问"按名字取牌怎么算/取牌口径是什么" | `named-target-contract` | main | `data/rules/named-target-contract.json` | `python -X utf8 -c "import json;d=json.load(open('data/rules/named-target-contract.json',encoding='utf-8'));print(d.get('release'), d.get('shape_counts'))"` | `按所有者口径更新（契约变更需记录来源）` |
| 问"一副牌好不好/按什么标准评"——先看标尺与案例，不推导胜率 | `quality` | main | `data/quality` | `python -X utf8 -c "import json;d=json.load(open('data/quality/card-rubric-v1.json',encoding='utf-8'));print(list(d)[:10])"` | `按案例逐条记录（人工维护，追加不改写历史）` |
| 问"官方原文/抓取记录在哪" | `provenance-store` | main | `data/provenance` | `python -X utf8 -c "import json;d=json.load(open('data/provenance/consumer.json',encoding='utf-8'));print(list(d)[:10])"` | `抓取时写入（含 sha256，不改写历史）` |
| 问"这个问题以前问过吗"——先查 owner-question-regressions 与 player-reports | `rules-extra` | main | `data/rules/ckb-ruling-bindings.json` | `python -X utf8 -c "import json;print(len(json.load(open('data/rules/owner-question-regressions.json',encoding='utf-8'))))"` | `python -X utf8 tools/mechanics/build_ruling_ledger.py（bindings）；regressions 手工追加` |
| 问"生成池/命名卡补丁/当前裁定源" | `mechanics-extras` | derived | `data/mechanics/named-patches.json` | `python -X utf8 -c "import json;print(list(json.load(open('data/mechanics/named-patches.json',encoding='utf-8'))))"` | `python -X utf8 tools/mechanics/current_rules.py verify（current-rules）；其余手工维护` |
| 问「某历史结论/回执在哪」——先查该证据组 | `evidence-mechanics` | derived | `artifacts/mechanics` | `python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/mechanics').iterdir())[:20])"` | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` |
| 问「某历史结论/回执在哪」——先查该证据组 | `evidence-client` | derived | `artifacts/client` | `python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/client').iterdir())[:20])"` | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` |
| 问「某历史结论/回执在哪」——先查该证据组 | `evidence-item0003` | derived | `artifacts/item-0003` | `python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/item-0003').iterdir())[:20])"` | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` |
| 问「某历史结论/回执在哪」——先查该证据组 | `evidence-reaa-package` | derived | `artifacts/item0091-reaa-package-20261015` | `python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/item0091-reaa-package-20261015').iterdir())[:20])"` | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` |
| 问「某历史结论/回执在哪」——先查该证据组 | `evidence-reaa-client` | derived | `artifacts/item0091-reaa-client-evidence-v1` | `python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/item0091-reaa-client-evidence-v1').iterdir())[:20])"` | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` |
| 问「某历史结论/回执在哪」——先查该证据组 | `evidence-understanding` | derived | `artifacts/understanding` | `python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/understanding').iterdir())[:20])"` | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` |
| 问「某历史结论/回执在哪」——先查该证据组 | `evidence-kb` | derived | `artifacts/kb` | `python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/kb').iterdir())[:20])"` | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` |
| 问「某历史结论/回执在哪」——先查该证据组 | `evidence-audit` | derived | `artifacts/audit` | `python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/audit').iterdir())[:20])"` | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` |
| 问「某历史结论/回执在哪」——先查该证据组 | `evidence-item0015` | derived | `artifacts/item-0015` | `python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/item-0015').iterdir())[:20])"` | `历史证据：不再生成；追加必须记录来源与日期，不覆盖` |
| 问卡牌数据是怎么加工出来的 | `card-rules-etl` | derived | `data/cards` | `python -X utf8 tools/card_data/card_rules_etl.py --help（若存在）` | `python -X utf8 tools/card_data/card_rules_etl.py` |
| 问当前产品使用的整套数据是否同版、如何切换到新版本 | `version-bundle` | main | `data/provenance/current-bundle.json` | `python -X utf8 tools/card_data/version_bundle.py --check；python -X utf8 tools/card_data/staged_release.py status` | `python -X utf8 tools/card_data/staged_release.py stage --release <id>（隔离根生成并校验全部层） → publish（原子发布唯一激活指针）；只重建清单用 version_bundle.py --write` |
| 问某次推荐对应的玩家实战反馈 | `battle-feedback` | main | `data/feedback/battle-feedback.json` | `玩家网页实战反馈区或 tools/mvp/feedback.py 的 FeedbackStore.list()` | `不可从模拟结果再生成；由玩家提交追加记录，不改写历史记录` |

## 全部条目

### `profile`（profile / main）
- 是什么：规则与模式 profile（当前 219：卡池快照、模式、来源清单、catalog_version）
- 路径：`data/rules/kards-v219.json`
- 读取：`python -c "import json;print(list(json.load(open('data/rules/kards-v219.json',encoding='utf-8'))))"`
- 再生成：`python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply`
- 适用问题：问"当前是哪个版本/某模式可用什么牌/规则表在哪"
- 关键词：规则、模式、标准、经典、卡池版本、game_version、catalog_version

### `official-db`（database / main）
- 是什么：官方卡池库（当前 catalog_version 对应的 sqlite：cards/nations/versions）
- 路径：`data/cards/official-679fc82de456a9ba2d73a036b5dd1ef39ec29aad8ea2ac2f0c2877ff3388143d.sqlite3`
- 读取：`import sqlite3; con=sqlite3.connect(db); con.execute("SELECT card_id,name_zh,cost,attack,defense FROM cards")`
- 再生成：`python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply`
- 适用问题：问某张卡的费用/攻防/国家/稀有度/卡池归属
- 关键词：卡牌、费用、攻击、防御、卡池、卡表、1646、卡牌属性

### `weather-evaluation`（facts / derived）
- 是什么：统一衍生物评审的预报子模型：27 张虚拟变体、21 张关联卡及未校准情景期望入口；前端不单列天气评分
- 路径：`platform/local/weather-evaluation-v1.json`
- 读取：`python -B -X utf8 -m tools.card_analysis.weather_eval`
- 再生成：`python -B -X utf8 -m tools.card_analysis.weather_eval --write`
- 适用问题：问天气变体、预报选项、天气关联单卡或未校准评估状态
- 关键词：天气、预报、蓝天、薄雾、狂风、weather、forecast

### `meta-review-v2`（review / main）
- 是什么：单卡元效果 v2 模板语义核验记录：逐模板当前输入哈希、评审者与源码/测试证据；陈旧记录不计通过
- 路径：`tools/card_analysis/meta-review-v2.json`
- 读取：`python -B -X utf8 -m tools.card_analysis.audit_meta --json`
- 再生成：`先核对卡文/模拟器源码与测试，再用 python -B -X utf8 -m tools.card_analysis.audit_meta --review-hashes --template <name> 更新对应核验哈希`
- 适用问题：问某个元效果模板是否真的完成语义核验、评审依据或输入漂移
- 关键词：单卡、元效果、核验、评审、模板、meta、review

### `provenance-release`（source / main）
- 是什么：官方发布快照（release json：来源、抓取记录、字段原文）
- 路径：`data/provenance/releases`
- 读取：`python -X utf8 -c "from provenance.store import load; print(load('<release_id>'))"`
- 再生成：`python -X utf8 tools/card_data/capture_release.py（抓官方接口）`
- 适用问题：问"这条数据哪来的/有没有来源"
- 关键词：来源、出处、release、抓取、哈希、官方数据

### `official-context`（engine-input / derived）
- 是什么：引擎卡牌上下文（official-context.json：技能/派生/卡组代码所需字段）
- 路径：`data/cards/official-context.json`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/cards/official-context.json',encoding='utf-8'));print(list(d)[:10])"`
- 再生成：`python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply`
- 适用问题：问卡组代码解析/导入需要什么数据
- 关键词：引擎、上下文、卡组代码、导入、导出

### `library`（library / main）
- 是什么：机制库（cards/mechanisms/bindings/relations/unresolved；JSON 与 SQLite 两份）
- 路径：`data/mechanics/library-v219.json`、`data/mechanics/library-v219.sqlite3`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/mechanics/library-v219.json',encoding='utf-8'));print(list(d))"`
- 再生成：`python -X utf8 tools/mechanics/library.py（重建）`
- 适用问题：问某张卡有哪些机制/关键词、机制绑定到哪些卡
- 关键词：机制、关键词、绑定、兵种、能力、bindings、mechanisms

### `card-semantics`（semantics / main）
- 是什么：卡句子句语义（clauses-<sha>.jsonl：每卡逐子句的代码语义表示）
- 路径：`data/mechanics/card-semantics-v219`
- 读取：`python -X utf8 -c "import glob;print(glob.glob('data/mechanics/card-semantics-v219/*.jsonl'))"`
- 再生成：`python -X utf8 tools/mechanics/card_semantics.py`
- 适用问题：问"这条牌文在程序里怎么实现的/是否已实现"
- 关键词：子句、语义、代码语义、执行、实现

### `derived-relations`（derived / derived）
- 是什么：衍生关系（can_create/BecomesVeteran/VeteranOf 等，191 条关系来源）
- 路径：`data/mechanics/derived-relations-v219.json`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/mechanics/derived-relations-v219.json',encoding='utf-8'));print(list(d)[:8])"`
- 再生成：`python -X utf8 tools/sim/derived_relations.py`
- 适用问题：问某张卡能生成/衍生出哪些卡
- 关键词：衍生、can_create、老兵、晋升、关系

### `ckb`（database / main）
- 是什么：CKB 证据库（22 表：组合/反制/角色/裁定/子句/feature；含 27 张 weather_variant）
- 路径：`artifacts/kb/ckb-v1.sqlite3`
- 读取：`python -X utf8 tools/kb/ckb_query.py <op> [arg]    # op ∈ search_cards/card_capability/combos_with/combo_steps/counters`
- 再生成：`python -X utf8 tools/kb/build_ckb.py`
- 适用问题：问"某卡参与哪些已验证组合/怎么反制/某卡是什么角色"——**回答必须带 CKB 引用**
- 关键词：组合、组合技、combo、反制、counter、角色、证据、引用、身份

### `rulings`（ledger / main）
- 是什么：裁定台账（所有者口径与官方条文合并台账，含来源哈希）
- 路径：`data/rules/rulings-unified.json`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/rules/rulings-unified.json',encoding='utf-8'));print(list(d)[:8])"`
- 再生成：`python -X utf8 tools/mechanics/build_ruling_ledger.py`
- 适用问题：问某条规则/交互到底怎么算——先查裁定台账，再查玩家报告
- 关键词：裁定、判定、所有者口径、官方条文、规则冲突

### `keyword-counter`（timing / derived）
- 是什么：关键词特例 × 反击矩阵：从各词条条目推导的逐条交互（不另立组合问题）
- 路径：`data/mechanics/keyword-counter-interactions-423.json`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/mechanics/keyword-counter-interactions-423.json',encoding='utf-8'));print(len(d['rows']),'条')"`
- 再生成：`python -X utf8 tools/mechanics/keyword_counter_interactions_423.py --write（词条变化后重跑）`
- 适用问题：问“某关键词遇到反击矩阵怎么算”——先查本表
- 关键词：关键词、伏击、冲击、烟幕、守护、反击

### `unit-matrix`（timing / derived）
- 是什么：五兵种反击矩阵（5×5）与攻击/移动规则：已知格带来源，未知格显式列出
- 路径：`data/mechanics/unit-matrix-423.json`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/mechanics/unit-matrix-423.json',encoding='utf-8'));print(len(d['unknown_cells']),'未知格')"`
- 再生成：`手工维护：所有者答复或新证据加入后更新；未知格不得填推断默认值`
- 适用问题：问“某兵种能否反击/能否上前线/能否打某目标”——先查本矩阵
- 关键词：兵种矩阵、反击、炮兵、轰炸机、移动

### `owner-answers-ledger`（owner-answers / main）
- 是什么：所有者口头答复台账（2026-10-26 起：问题/回答/覆盖范围/未覆盖项，逐条可查）
- 路径：`data/mechanics/owner-answers-2026-10-26.json`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/mechanics/owner-answers-2026-10-26.json',encoding='utf-8'));print(len(d['answers']))"`
- 再生成：`只追加不改写；并入 player-reports 需重建 library（改哈希，单独做）`
- 适用问题：问「某条口头规则/答复在哪」——先查本台账
- 关键词：所有者答复、裁定、支援线、明确未知

### `player-reports`（owner-answers / main）
- 是什么：所有者答复（77 条 PLAYER-xxx：原话、条件、是否官方核实）——**提问前必查**
- 路径：`data/mechanics/player-reports.json`
- 读取：`python -X utf8 tools/kb/ckb_query.py owner_reports --query <关键词> 或 owner_report --query PLAYER-xxx；源文件：python -X utf8 -c "import json;d=json.load(open('data/mechanics/player-reports.json',encoding='utf-8'));print([r['id'] for r in d['reports']])"`
- 再生成：`只追加、不改写；来源与日期必须记录`
- 适用问题：任何"要不要问所有者/这个问题是否已答"——先查这里，**已答问题禁止重复询问**
- 关键词：已答、问过、所有者、玩家报告、PLAYER-、别再问

### `eval-cases`（eval / main）
- 是什么：AI 评测集（38 例：事实/组合/拒答/策略质量分层）
- 路径：`data/kb/ai-eval-cases.json`
- 读取：`python -X utf8 tools/kb/test_ai_eval_422.py（或读 cases 字段）`
- 再生成：`手工维护（schema 2）`
- 适用问题：问 AI 答得好不好/有没有评测口径
- 关键词：评测、拒答、引用覆盖、质量分层、用例

### `timing-contracts`（contracts / main）
- 是什么：时序 19 条边界契约（TB-01…TB-19：judgement/unstated/证据状态）
- 路径：`artifacts/mechanics/timing-contracts.json`
- 读取：`python -X utf8 -c "import json;d=json.load(open('artifacts/mechanics/timing-contracts.json',encoding='utf-8'));print([b['id'] for b in d['boundaries']])"`
- 再生成：`python -X utf8 tools/mechanics/build_timing_contracts.py --record`
- 适用问题：问"谁先触发/结算顺序"——先看契约里是已定还是 unknown
- 关键词：时序、先后、反制、亡计、冲击、终局、转换、满线

### `timing-evidence`（evidence-harvest / derived）
- 是什么：时序 19 条边界在四类本地来源里的候选取证表（只报候选，不下结论）
- 路径：`artifacts/audit/timing-evidence-423.json`
- 读取：`python -X utf8 tools/mechanics/timing_evidence.py --write`
- 再生成：`python -X utf8 tools/mechanics/timing_evidence.py --write`
- 适用问题：问"时序问题有没有数据支撑、查过哪些来源"
- 关键词：时序证据、候选来源、确无

### `patch-evidence`（evidence / main）
- 是什么：官方公告 218↔219 差异证据（官方 source、文字与图片识图结论）
- 路径：`artifacts/sim/full-pool-20261016/patch-218-219-evidence.json`
- 读取：`python -X utf8 -c "import json;d=json.load(open('artifacts/sim/full-pool-20261016/patch-218-219-evidence.json',encoding='utf-8'));print(d['summary'])"`
- 再生成：`一次性证据（抓取记录与哈希在文件内）`
- 适用问题：问某张卡在 218→219 改了什么
- 关键词：补丁、公告、改动、平衡性

### `counts`（facts / derived）
- 是什么：当前口径计数（1646 卡/1553 有文/3952 子句/13 组合/6864 绑定等）
- 路径：`artifacts/mechanics/current-counts.json`、`docs/COUNTS.md`
- 读取：`python -X utf8 tools/mechanics/current_counts.py`
- 再生成：`python -X utf8 tools/mechanics/current_counts.py`
- 适用问题：问"一共有多少张卡/多少条子句"——用这里，别用旧文档里的数字
- 关键词：计数、多少张、1646、1553、3952、6864

### `data-inventory`（inventory / derived）
- 是什么：数据资产全景（18,172 文件分类 + 15 条唯一真相候选 + CSV 全量清单）
- 路径：`artifacts/audit/data-inventory-423.json`、`artifacts/audit/data-inventory-423.csv`
- 读取：`python -X utf8 tools/mechanics/data_inventory.py`
- 再生成：`python -X utf8 tools/mechanics/data_inventory.py --write`
- 适用问题：问"项目里到底有哪些数据/某文件算什么"
- 关键词：数据全景、孤儿、分类、资产、有没有这份数据

### `data-unity`（audit / derived）
- 是什么：数据统一性核对（主库唯一/CKB 差异 27 张/派生绑定/旧源引用）
- 路径：`artifacts/audit/data-unity-423.json`
- 读取：`python -X utf8 tools/mechanics/data_unity.py`
- 再生成：`python -X utf8 tools/mechanics/data_unity.py --write`
- 适用问题：问"哪份是权威/两份数据为什么不一样"
- 关键词：统一、主库、差异、CKB 差 27、来源绑定

### `deliverables`（manifest / main）
- 是什么：交付物清单与哈希（每条交付物 → 产物、验证命令、覆盖范围）
- 路径：`artifacts/mechanics/deliverables.json`
- 读取：`python -X utf8 tools/mechanics/manifest.py --write（重建）`
- 再生成：`python -X utf8 tools/mechanics/manifest.py --write`
- 适用问题：问"怎么验证某个能力/有没有证据"
- 关键词：交付物、验证命令、哈希、覆盖

### `client-help`（source / main）
- 是什么：客户端官方帮助文章 56 篇（原始 API 响应，含标题与正文）
- 路径：`artifacts/mechanics/sources/round2/help-articles-api.raw`
- 读取：`python -X utf8 -c "import json;d=json.load(open('artifacts/mechanics/sources/round2/help-articles-api.raw',encoding='utf-8'));print(d['count'], [a['title'] for a in d['articles'][:5]])"`
- 再生成：`一次性抓取（哈希在 client-encyclopedia-verification.json）`
- 适用问题：问"官方怎么说这个机制"——先查帮助原文，再查裁定
- 关键词：官方帮助、客户端条文、帮助文章、机制说明

### `reaa-answer`（external-answer / main）
- 是什么：REAA 对 ITEM-0091 的跨仓答复（接口/断言/覆盖边界）
- 路径：`artifacts/item0091-reaa-client-evidence-v1/ANSWER-to-kardsdiy-0091.md`、`artifacts/item0091-reaa-client-evidence-v1/CONFIRMED-TABLE-to-0091.md`
- 读取：`读 md 原文`
- 再生成：`外部答复，不改写`
- 适用问题：问"另一个仓怎么答的/接口约定是什么"
- 关键词：REAA、跨仓、仓库、另一个仓、接口、断言、缺口回复

### `named-target-contract`（contract / main）
- 是什么：取牌口径契约（DRAW-NAMED：按卡名/类别取牌的口径与形状计数，轮 419 立）
- 路径：`data/rules/named-target-contract.json`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/rules/named-target-contract.json',encoding='utf-8'));print(d.get('release'), d.get('shape_counts'))"`
- 再生成：`按所有者口径更新（契约变更需记录来源）`
- 适用问题：问"按名字取牌怎么算/取牌口径是什么"
- 关键词：取牌、卡名、DRAW-NAMED、口令、形状

### `quality`（rubric / main）
- 是什么：构筑质量评分标尺与案例（rubric v1、archetype 案例、质量事件、知识案例包）
- 路径：`data/quality`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/quality/card-rubric-v1.json',encoding='utf-8'));print(list(d)[:10])"`
- 再生成：`按案例逐条记录（人工维护，追加不改写历史）`
- 适用问题：问"一副牌好不好/按什么标准评"——先看标尺与案例，不推导胜率
- 关键词：质量、评分、标尺、rubric、案例、口碑

### `provenance-store`（source / main）
- 是什么：来源仓库（consumer.json、diffs/、references/：抓取记录与引用原文）
- 路径：`data/provenance`
- 读取：`python -X utf8 -c "import json;d=json.load(open('data/provenance/consumer.json',encoding='utf-8'));print(list(d)[:10])"`
- 再生成：`抓取时写入（含 sha256，不改写历史）`
- 适用问题：问"官方原文/抓取记录在哪"
- 关键词：来源仓库、引用原文、抓取记录、provenance、diff

### `rules-extra`（ledger / main）
- 是什么：裁定相关补充台账（ckb-ruling-bindings 绑定、owner-question-regressions 已问问题回归）
- 路径：`data/rules/ckb-ruling-bindings.json`、`data/rules/owner-question-regressions.json`
- 读取：`python -X utf8 -c "import json;print(len(json.load(open('data/rules/owner-question-regressions.json',encoding='utf-8'))))"`
- 再生成：`python -X utf8 tools/mechanics/build_ruling_ledger.py（bindings）；regressions 手工追加`
- 适用问题：问"这个问题以前问过吗"——先查 owner-question-regressions 与 player-reports
- 关键词：已问问题、回归、裁定绑定、问题覆盖

### `mechanics-extras`（library-extras / derived）
- 是什么：机制库补充数据（命名补丁、生成池策略、当前规则、文本补充源、所有者规则文档）
- 路径：`data/mechanics/named-patches.json`、`data/mechanics/generation-pool-policy.json`、`data/mechanics/current-rules-v218.json`、`data/mechanics/text-sources-additions.json`、`data/mechanics/user-rule-document.json`
- 读取：`python -X utf8 -c "import json;print(list(json.load(open('data/mechanics/named-patches.json',encoding='utf-8'))))"`
- 再生成：`python -X utf8 tools/mechanics/current_rules.py verify（current-rules）；其余手工维护`
- 适用问题：问"生成池/命名卡补丁/当前裁定源"
- 关键词：命名补丁、生成池、当前规则、文本补充、所有者规则

### `evidence-mechanics`（evidence-group / derived）
- 是什么：机制类历史证据与快照（item0017 前后对照、升级备份等）
- 路径：`artifacts/mechanics`
- 读取：`python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/mechanics').iterdir())[:20])"`
- 再生成：`历史证据：不再生成；追加必须记录来源与日期，不覆盖`
- 适用问题：问「某历史结论/回执在哪」——先查该证据组
- 关键词：证据、mechanics、历史、回执

### `evidence-client`（evidence-group / derived）
- 是什么：客户端字符串/帮助原文抓取（version 1.60.27292）
- 路径：`artifacts/client`
- 读取：`python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/client').iterdir())[:20])"`
- 再生成：`历史证据：不再生成；追加必须记录来源与日期，不覆盖`
- 适用问题：问「某历史结论/回执在哪」——先查该证据组
- 关键词：证据、client、历史、回执

### `evidence-item0003`（evidence-group / derived）
- 是什么：ITEM-0003 数据来源核实的历史原型与候选库
- 路径：`artifacts/item-0003`
- 读取：`python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/item-0003').iterdir())[:20])"`
- 再生成：`历史证据：不再生成；追加必须记录来源与日期，不覆盖`
- 适用问题：问「某历史结论/回执在哪」——先查该证据组
- 关键词：证据、item0003、历史、回执

### `evidence-reaa-package`（evidence-group / derived）
- 是什么：REAA 交付包（跨仓证据桥接输入）
- 路径：`artifacts/item0091-reaa-package-20261015`
- 读取：`python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/item0091-reaa-package-20261015').iterdir())[:20])"`
- 再生成：`历史证据：不再生成；追加必须记录来源与日期，不覆盖`
- 适用问题：问「某历史结论/回执在哪」——先查该证据组
- 关键词：证据、reaa-package、历史、回执

### `evidence-reaa-client`（evidence-group / derived）
- 是什么：REAA 客户端证据答复（ANSWER/CONFIRMED-TABLE/statements）
- 路径：`artifacts/item0091-reaa-client-evidence-v1`
- 读取：`python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/item0091-reaa-client-evidence-v1').iterdir())[:20])"`
- 再生成：`历史证据：不再生成；追加必须记录来源与日期，不覆盖`
- 适用问题：问「某历史结论/回执在哪」——先查该证据组
- 关键词：证据、reaa-client、历史、回执

### `evidence-understanding`（evidence-group / derived）
- 是什么：理解/雷达/轴/词条等回执与审计读数
- 路径：`artifacts/understanding`
- 读取：`python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/understanding').iterdir())[:20])"`
- 再生成：`历史证据：不再生成；追加必须记录来源与日期，不覆盖`
- 适用问题：问「某历史结论/回执在哪」——先查该证据组
- 关键词：证据、understanding、历史、回执

### `evidence-kb`（evidence-group / derived）
- 是什么：CKB 与评测回执（ckb-v1.sqlite3、ai-eval 读数）
- 路径：`artifacts/kb`
- 读取：`python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/kb').iterdir())[:20])"`
- 再生成：`历史证据：不再生成；追加必须记录来源与日期，不覆盖`
- 适用问题：问「某历史结论/回执在哪」——先查该证据组
- 关键词：证据、kb、历史、回执

### `evidence-audit`（evidence-group / derived）
- 是什么：轮 423 数据审查产物（盘点/统一性/孤儿/时序取证）
- 路径：`artifacts/audit`
- 读取：`python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/audit').iterdir())[:20])"`
- 再生成：`历史证据：不再生成；追加必须记录来源与日期，不覆盖`
- 适用问题：问「某历史结论/回执在哪」——先查该证据组
- 关键词：证据、audit、历史、回执

### `evidence-item0015`（evidence-group / derived）
- 是什么：ITEM-0015 卡组审计与评价样例
- 路径：`artifacts/item-0015`
- 读取：`python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path('artifacts/item-0015').iterdir())[:20])"`
- 再生成：`历史证据：不再生成；追加必须记录来源与日期，不覆盖`
- 适用问题：问「某历史结论/回执在哪」——先查该证据组
- 关键词：证据、item0015、历史、回执

### `card-rules-etl`（tool / derived）
- 是什么：卡牌静态规则 ETL 与校验（cards.jsonl / rules 中间产物）
- 路径：`data/cards`
- 读取：`python -X utf8 tools/card_data/card_rules_etl.py --help（若存在）`
- 再生成：`python -X utf8 tools/card_data/card_rules_etl.py`
- 适用问题：问卡牌数据是怎么加工出来的
- 关键词：ETL、静态规则、卡牌规则

### `version-bundle`（manifest / main）
- 是什么：现役整套数据（卡池/规则/机制/语义/CKB）的版本与文件哈希绑定；有激活指针时读它指向的 generation，没有指针时读仓库物理层
- 路径：`data/provenance/current-bundle.json`、`?data/provenance/active.json`
- 读取：`python -X utf8 tools/card_data/version_bundle.py --check；python -X utf8 tools/card_data/staged_release.py status`
- 再生成：`python -X utf8 tools/card_data/staged_release.py stage --release <id>（隔离根生成并校验全部层） → publish（原子发布唯一激活指针）；只重建清单用 version_bundle.py --write`
- 适用问题：问当前产品使用的整套数据是否同版、如何切换到新版本
- 关键词：版本包、发布版本、混版、整体绑定、激活指针、分阶段发布

### `battle-feedback`（ledger / main）
- 是什么：玩家报告的对局结果，绑定学习案例修订、release 与卡组哈希；不证明真实胜率
- 路径：`data/feedback/battle-feedback.json`
- 读取：`玩家网页实战反馈区或 tools/mvp/feedback.py 的 FeedbackStore.list()`
- 再生成：`不可从模拟结果再生成；由玩家提交追加记录，不改写历史记录`
- 适用问题：问某次推荐对应的玩家实战反馈
- 关键词：实战、反馈、对局结果、玩家评价

## 限制

- 目录只登记"已归档可查"的数据；未登记的数据视为待补（`data_inventory` 的 orphan_candidate 需人工确认后再登记）
- 权威字段只说明"该读哪份"，不证明内容正确（内容由各条目自带的验证命令与门禁负责）
- 本目录由脚本生成；路径变化必须重跑 `--write`，否则 `--check` 会红
