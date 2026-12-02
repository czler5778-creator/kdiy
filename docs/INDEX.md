- 项目现状一页纸（摘要）：[项目现状一页纸.md](项目现状一页纸.md)
- 核心数据依赖与变更影响：[DATA-FLOW.md](DATA-FLOW.md)；改版前现状页：[history/项目现状一页纸-改版前-20261126.md](history/项目现状一页纸-改版前-20261126.md)
- 单卡衍生物统一评审（含预报天气、具名加牌、洗入、转化和开发）：[2026-11-29-衍生物统一评审.md](tasks/2026-11-29-衍生物统一评审.md)。天气精确枚举保留为内部子模型 `tools/card_analysis/weather_eval.py`，前端不单列天气评分。
- AI 评审 v6–v10（2026-11-30 续作）：资源/换卡守卫、覆盖补充与门禁收口见 [AI 评审任务](tasks/2026-11-29-ai-review-v1.md)；v5b 判定见 [p3-owner-v5b.json](ai-review/p3-owner-v5b.json)，v6 第 3 问否决见 [p3-owner-v6.json](ai-review/p3-owner-v6.json)，v7 第 3 问 accepted 见 [p3-owner-v7.json](ai-review/p3-owner-v7.json)，v8 泛化 accepted_with_followup 见 [p3-owner-v8.json](ai-review/p3-owner-v8.json)，v10 卡组宽度 accepted 见 [p3-owner-v10.json](ai-review/p3-owner-v10.json)；最新 20 套参考卡组的多轴上下文分析（宽度/曲线/资源/交互/包/一致性/原型/主国/tier）见 [owner-decks-context-20261129.md](ai-review/owner-decks-context-20261129.md)；分层框架“分析层→AI 编排层”接线审计见 [layer-wiring-audit.md](ai-review/layer-wiring-audit.md)；任务 1 的天气 payoff/跳费爆费/包不完整答疑见 [task1-weather-ramp-explanation.md](ai-review/task1-weather-ramp-explanation.md)；P3 v6 4 次授权复跑见 [p3-real-run.md](ai-review/p3-real-run.md)；v10 四问任务 1 选 A、任务 2/3/4 accepted，①/③ 修正待确认见 [p3-owner-v10-four.json](ai-review/p3-owner-v10-four.json)；v11 四问结果见 [p3-real-v11-four.json](../artifacts/ai-review/p3-real-v11-four.json)，任务 1/2/3 accepted、任务 4 rejected 见 [p3-owner-v11.json](ai-review/p3-owner-v11.json)；v14 任务4成功结果见 [p3-real-v14-task4.json](../artifacts/ai-review/p3-real-v14-task4.json)；v15 修战利品卡文/draw 后任务4见 [p3-real-v15-task4.json](../artifacts/ai-review/p3-real-v15-task4.json)；v16 递归研发估值后任务4见 [p3-real-v16-task4.json](../artifacts/ai-review/p3-real-v16-task4.json)，待判定。
- AI 评审 G1 衍生候选卡表：`platform/local/derived-cards-v1.json`；生成与校验入口 `tools/card_analysis/derived_cards.py`，记录见 [AI 评审任务](tasks/2026-11-29-ai-review-v1.md)。
- 单卡评价体系 v2（进行中）：`tools/card_analysis/meta_effects.py` 隔离语义候选、`audit_meta.py` 只读门禁、`meta-review-v2.json` 哈希核验记录；数据目录 `meta-review-v2`；当前未切主模型，见 [STATE.md](STATE.md) 首段。
- 理论评审最新短循环：抉择计价去重、卡组威胁候选纠错、全池差异与验证见 [review-cycle-20261129.md](review-cycle-20261129.md)。
- 数据版本与反馈闭环实施（分阶段发布、单一激活指针、进程快照与运行中服务切版演练）：[tasks/2026-11-26-数据版本与反馈闭环优化.md](tasks/2026-11-26-数据版本与反馈闭环优化.md)
- 官方数据本地使用边界（2026-10-27，所有者仅本地）：[rules/官方数据本地使用边界-2026-10-27.md](rules/官方数据本地使用边界-2026-10-27.md)
- CZLH ITEM-0013 隔离核验接入、真实卡应用与未满足证据：[tasks/2026-11-07-ITEM-0013-CZLH核验接入.md](tasks/2026-11-07-ITEM-0013-CZLH核验接入.md)
- 历史归档：STATE-archive-20261027.md
- 历史归档（轮 ≤ 393）：[docs/history/INDEX-archive-20261027.md](history/INDEX-archive-20261027.md)
- 2026-10-26 · 轮 422：`docs/tasks/2026-10-26-ITEM-0012-专业化收口-422.md`；代码 `tools/mvp/ai_search.py`（新）、`tools/mvp/model_routing.py`（探测/兜底）、`tools/kb/ai_protocol.py`（质量分层字段）、`data/kb/ai-eval-cases.json`（10→38）；测试 `tools/sim/test_sim_ai_specialization_422.py`、`tools/kb/test_ai_eval_422.py`；证据 `artifacts/item-0012/ai-search.json`、`artifacts/kb/ai-eval-422.json`、`artifacts/item-0012/model-routing-422.json`。

- 2026-10-26 · 轮 421：`docs/tasks/2026-10-26-ITEM-0040-真实模型联调-421.md`；代码 `tools/mvp/strategy_e2e.py`（`--send`/`--verify-live`/回执守卫、product_outputs）；`tools/mvp/verify_strategy_build.py`（改为从证据读取第三条）；测试 `tools/mvp/test_strategy_live_send_420.py`（12 项）；证据 `artifacts/item-0040/live-send.json`、`artifacts/item-0040/live-verify.json`、`artifacts/item-0012/strategy-verification.json`。

- 2026-10-26 · 轮 420：`docs/tasks/2026-10-26-ITEM-0040-0012-端点缺口处理-420.md`；代码 `tools/mvp/strategy_e2e.py`（`--check-destination`/`--send`/默认回归）；测试 `tools/mvp/test_strategy_live_send_420.py`（9 项）；证据 `artifacts/item-0040/live-send.json`、`artifacts/item-0040/strategy-e2e-local.json`、`artifacts/sim/full-pool-20261016/workpool-tx-b420.json`。

- 2026-10-26 · 轮 419（收尾）：`docs/tasks/2026-10-26-ITEM-0091-轮419-收尾.md`；`docs/rules/ITEM-0091-牌文取牌口径.md`（NAMED-1／DRAW-1／SHUFFLE-1 规范）；`docs/tasks/2026-10-26-ITEM-0091-REAA-8问最终处置-419.md`；证据 `artifacts/sim/full-pool-20261016/derived-219-activation.json`、`draw-named-reachability-419.json`、`data/rules/named-target-contract.json`、`workpool-tx-b419.json`、`round-kit-b419.json`、`tests-b419.json`。

2026-10-25 轮 418：0040 payload 单位更正（197,556 字符达标）＋W67 英文修订暂存（仅 6 条 en-EN 差异，未启用）；kit PASS 8/8。

2026-10-25 轮 417：ITEM-0040 发送预览（317KB 实测，未发送）＋收口复核刷新（本地待执行=0）；kit PASS 8/8。

2026-10-25 轮 416：W55 真实版本往返 PASS（两次 apply＋hook changed=12、回滚逐文件字节核对）；W67 转所有者决定；kit PASS 8/8。

2026-10-25 轮 415：218↔219 差异三源核对（12 卡/17 字段＋图片识图）；发现 W67（6 条英文未更新）；kit PASS 8/8。

2026-10-25 轮 414：目标收口复核（10 承接分类：1 本地完成待载体、4 需外部输入、5 依赖 0012）；kit PASS 8/8。

2026-10-25 轮 413：ITEM-0091 收口就绪审计（现行两尺/证据索引/点覆盖/依赖）；kit PASS 8/8。

2026-10-25 轮 412：组合验证共享只读 CardFacts；e2e 220s→43s；kit PASS 8/8。

2026-10-25 轮 411：W66 升级备份/回滚防污染修复＋沙箱受控演练 5/5；W55 保持 open；kit PASS 8/8。

2026-10-25 轮 410：W53 7/7（德美大跳／美英跳组合）；CKB 13 组合；覆盖守卫机制查明；kit PASS 8/8。

2026-10-25 轮 409：W53 案例组合（日德剃头／美法高油）转 spec 验证；CKB 11 组合；kit PASS 8/8。

2026-10-25 轮 408：W53 案例组合（虎王 OTK／美英铺场小跳）转 spec 验证；CKB 9 组合；kit PASS 8/8。

2026-10-25 轮 407：ITEM-0040 本地端到端回归集＋真实发送授权范围（未发送）；kit PASS 8/8。

2026-10-25 轮 406：ITEM-0033 盟国自动比较/硬限制/拒绝路径；0033 完成；kit PASS 8/8。

2026-10-25 轮 405：ITEM-0034 验收② 五情形真实执行轨迹；0034 完成；kit PASS 8/8。

2026-10-25 轮 404：天气×老兵组合；kit PASS 8/8。

2026-10-25 轮 403：0039完成+模型路由+回滚守卫；kit PASS 8/8。

2026-10-25 轮 401：ITEM-0044 真正解决（PLAN+L4C 实做）；kit PASS 8/8。

2026-10-25 轮 400：依赖链阻塞确认；无源码变更。

2026-10-25 轮 399：晋升口径按所有者澄清改正；kit PASS 8/8。

2026-10-25 轮 398：发现老兵晋升主语问题（W65）；W54 完成；无源码变更。

2026-10-25 轮 397：W54 页面目视完成（截图）；无源码变更。

2026-10-25 轮 396：依赖链调查；平台承接阻塞；无源码变更。

2026-10-25 轮 395：218 残留修复；依赖核验；平台嵌套缺口阻塞承接；kit PASS 8/8。

2026-10-24 轮 394：总验收材料完成（1646/0/0、边界 1646）；kit PASS 8/8；剩外部依赖与 W53–W55。

2026-10-24 轮 393：DEVELOP 逐卡完成（unknown=0）；kit PASS 8/8；承接被 ITEM-0044 阻塞。

<!-- CURRENT-COUNTS:START -->
当前口径以 `docs/COUNTS.md` / `artifacts/mechanics/current-counts.json` 为准；历史计数见 `docs/history/2026-10-25-counts-archive.md`。
<!-- CURRENT-COUNTS:END -->

<!-- DOCS-ORPHAN-INDEX:START -->
- [`deck-review-p0.md`](docs/deck-review-p0.md)
- [`deck-review-p1a.md`](docs/deck-review-p1a.md)
- [`deck-review-p1b.md`](docs/deck-review-p1b.md)
- [`RELEASE-v0.1-demo.md`](docs/RELEASE-v0.1-demo.md)
- [`RELEASE-v0.2-demo.md`](docs/RELEASE-v0.2-demo.md)
- [`RELEASE-v0.2.1-demo.md`](docs/RELEASE-v0.2.1-demo.md)
- [`theory-takeover-a.md`](docs/theory-takeover-a.md)
- [`deck-review-calibration-v1.md`](docs/deck-review-calibration-v1.md)
- [`derivative-boundaries-v1.md`](docs/derivative-boundaries-v1.md)
- [`2026-11-29-p0-p3.md`](docs/tasks/2026-11-29-p0-p3.md)
- [`review-validation-v1.md`](docs/review-validation-v1.md)
- [`ai-review/README.md`](docs/ai-review/README.md)
- [`ai-review/goals.md`](docs/ai-review/goals.md)
- [`ai-review/HANDOFF-chatgpt.md`](docs/ai-review/HANDOFF-chatgpt.md)
- [`ai-review/architecture.md`](docs/ai-review/architecture.md)
- [`ai-review/schema.md`](docs/ai-review/schema.md)
- [`ai-review/acceptance.md`](docs/ai-review/acceptance.md)
- [`ai-review/g2-g5-audit.md`](docs/ai-review/g2-g5-audit.md)
- [`ai-review/tool-eval.md`](docs/ai-review/tool-eval.md)
- [`ai-review/live-eval.md`](docs/ai-review/live-eval.md)
- [`ai-review/card-eval.md`](docs/ai-review/card-eval.md)
- [`ai-review/real-deck-eval-30.md`](docs/ai-review/real-deck-eval-30.md)
- [`ai-review/p3-owner-blind-template.md`](docs/ai-review/p3-owner-blind-template.md)
- [`ai-review/p3-owner-blind-v2.md`](docs/ai-review/p3-owner-blind-v2.md)
- [`ai-review/p3-owner-blind-v2-results.md`](docs/ai-review/p3-owner-blind-v2-results.md)
- [`ai-review/p3-owner-blind-v3-results.md`](docs/ai-review/p3-owner-blind-v3-results.md)
- [`ai-review/p3-owner-blind-v2.json`](docs/ai-review/p3-owner-blind-v2.json)
- [`ai-review/p3-owner-blind-v3.json`](docs/ai-review/p3-owner-blind-v3.json)
- [`ai-review/g5-1-derivative-contract.md`](docs/ai-review/g5-1-derivative-contract.md)
- [`ai-review/g4-derivative-overlay-preview.md`](docs/ai-review/g4-derivative-overlay-preview.md)
- [`ai-review/g4-unpriced-ledger.md`](docs/ai-review/g4-unpriced-ledger.md)
- [`ai-review/g4-prior-decomposition-preview.md`](docs/ai-review/g4-prior-decomposition-preview.md)
- [`ai-review/g4-three-value-preview.md`](docs/ai-review/g4-three-value-preview.md)
- [`ai-review/hq-segmented-preview.md`](docs/ai-review/hq-segmented-preview.md)
- [`ai-review/damage-model-phase1.md`](docs/ai-review/damage-model-phase1.md)
- [`ai-review/damage-pending-ledger.md`](docs/ai-review/damage-pending-ledger.md)
- [`ai-review/damage-variable-scenarios.md`](docs/ai-review/damage-variable-scenarios.md)
- [`ai-review/damage-model-final.md`](docs/ai-review/damage-model-final.md)
- [`ai-review/g4-three-value-writeback-preview.md`](docs/ai-review/g4-three-value-writeback-preview.md)
- [`ai-review/g6-release-readiness.md`](docs/ai-review/g6-release-readiness.md)
- [`ai-review/g4-boundary-frozen.md`](docs/ai-review/g4-boundary-frozen.md)
- [`ai-review/g3-pairwise-round2.md`](docs/ai-review/g3-pairwise-round2.md)
- [`ai-review/g3-axis-weights-v2.md`](docs/ai-review/g3-axis-weights-v2.md)
- [`ai-review/release-demo-v1.md`](docs/ai-review/release-demo-v1.md)
- [`ai-review/release-demo-v1.1.md`](docs/ai-review/release-demo-v1.1.md)
- [`ai-review/release-demo-v1.2.md`](docs/ai-review/release-demo-v1.2.md)
- [`ai-review/release-demo-v1.3.md`](docs/ai-review/release-demo-v1.3.md)
- [`ai-review/release-demo-v1.4.md`](docs/ai-review/release-demo-v1.4.md)
- [`ai-review/release-demo-v1.5.md`](docs/ai-review/release-demo-v1.5.md)
- [`ai-review/g3-pairwise-questions.md`](docs/ai-review/g3-pairwise-questions.md)
- [`ai-review/g3-axis-weights-v1.md`](docs/ai-review/g3-axis-weights-v1.md)
- [`ai-review/p3-owner-v5b.json`](docs/ai-review/p3-owner-v5b.json)
- [`ai-review/p3-real-run.md`](docs/ai-review/p3-real-run.md)
- [`ai-review/followup.md`](docs/ai-review/followup.md)
- [`2026-11-29-ai-review-v1.md`](docs/tasks/2026-11-29-ai-review-v1.md)
- [`p3-owner-blind-v3-results.md`](docs/ai-review/p3-owner-blind-v3-results.md)
<!-- DOCS-ORPHAN-INDEX:END -->
