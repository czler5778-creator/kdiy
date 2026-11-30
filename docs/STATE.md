## 1. 当前阶段

2026-11-30（v6 续作）：按所有者对 v5b 的判定继续收口——任务 1 只成立“高费终端偏多”、不成立“资源支撑薄”，任务 4 需按快攻/慢速环境条件化，整体未通过。KDIY 已落 prompt v6：证据包分列补牌/永久指挥点槽/临时指挥点/预报/友手回手复用并加标签；换卡 `when`/`keep_when` 必填，缺失或“任何情况”被过滤；文字称资源不足而证据有资源时记 `resource_claim_conflict` 并降高置信。覆盖矩阵补 1 条合法 random 补充探针（`uk-de-control` 换入 `atlantic_convoy`，不冒充第 31 副参考），`derivative_types` 缺口归零，参考 30 副本身仍无 random；所有者 v5b 判定已入矩阵与 `p3-owner-v5b.json`。理论覆盖仍为 204/248 有条件值、44 项明确拒绝、0 静默 null；旧 occupancy 未写回。CKB 重建确定性并通过 `version_bundle --check`（219/26），`gates.py` 11/11。验证：定向 182 项、桌面自检 54/54、corrections 14/14、radar 14/14、current_rules 5/5、fastpins 4/4；全量 v7 为 571 套件 / 5473 测试 / 0 跳过 / source_unchanged=true / 848.6s，round kit exit 0，gates 11/11，green snapshot `e9da9f50aff434da`；预览包 `kdiy-portable-20261130-ai-review-v6-preview`（1381 文件 / zip 12.2 MB / SHA-256 `258e65c4…`）包内 54/54 与首启检查通过。P3 v6 已获授权复跑 4 次（98.1s，4/4 schema ok，结果 `artifacts/ai-review/p3-real-v6.json`）；第 3 问被所有者否决（虎式 H 不适合慢速大件），**v6 整体 not_passed**；v7 已加 `card_notes.json` / `owner_note` / prompt 规则 13 与守卫过滤；第 3 问 1 次授权复测被所有者 **accepted**，但指出回答只复述 owner_note、未泛化其他大单位/卡牌；v8 泛化被所有者 accepted_with_followup，要求结合卡组搭配/组合技与主国特征；v9 已加组合技/主国上下文；v11 四问：任务 1/2/3 accepted，任务 4 rejected（Hs 129→抑制）。根因是 KDIY/DSH 证据只给角色标签、不给卡文；v12 已补 effect/meta，self-buff 归 pressure。v14 任务4成功（28.4s，`finish_reason=completed`，raw 1,246 字符）：`He 115→第3张暂避锋芒`，条件完整，低置信。随后发现战利品 `spoils_of_war` 卡文未传给 AI、`select_from_deck_top` 被归为 generation；v15 已改为 draw、暴露 `derivatives[].text/value`、prompt 规则21，任务4需重跑。全量 571/5473 PASS 为 v11 代码，v15 需重跑。真实结果还暴露否定句守卫误报，已修正并以原文本地重放（0 次新调用）。G3 权重、独立盲评与 G6 Release 未完成。

2026-11-30：接手 DeepSeek 的 AI 评审续作后独立复核：27 张天气中 8 张双方效果或手牌代价的正负依赖局面，原固定正分已撤回；现 19 张有未校准理论值、8 张明确弃权。248 个衍生事件在显式理论情景下 204 项有条件值、44 项明确拒绝，旧占模未改。卡组衍生摘要区分完整/部分/未定价；德澳大跳 5 张事件卡为 2/1/2。四任务 v5b 已真实返回；后续所有者判定整体未通过（见本日首段）。第 4 问虽经服务端换后合法性校验，模型文本仍有“未执行”的陈旧说明，现守卫展示程序校验范围。正式 G2–G6 与 Release 仍未收口，见 [G2–G5 抽查](ai-review/g2-g5-audit.md) 与 [AI 评审任务](tasks/2026-11-29-ai-review-v1.md)。

2026-11-29：AI 评审 G2–G5 继续施工，尚未达到正式发布门槛。新增普通卡/衍生候选共用的只读估值入口与 248 事件逐项状态；显式理论情景下 143 项可定价，默认仍有 233 项需情景，另 15 项身份/状态/交付未解。源卡仅在旧生成先验可拆分且所有事件定价时合并，避免双算；天气 27 变体效用、递归候选、轴边权重仍缺可靠输入。德澳大跳已不再因没有显式天气收益牌而误扣分/建议删预报。30 副参考卡组覆盖矩阵已建；随机生成样本和独立盲评待做，G6 正式 Release 未发布。见 [G2–G5 抽查](ai-review/g2-g5-audit.md) 与 [AI 评审任务](tasks/2026-11-29-ai-review-v1.md)。

同日续查：用户授权的 4 次 DeepSeek/DSH 真实问题均返回 schema，但两次具体换卡拒答，第三次误称库内虎式卡 ID/卡文缺失。后续本地修正为预取问题点名的候选卡、取消优化器无依据的固定天气包奖励；授权 4 次已用尽，修后尚无真实模型复评。27 张天气候选已补逐张模拟器计划，但效用仍未定价。

2026-11-29：AI 评审助手 G1 衍生候选卡表落地：216 张来源卡、248 事件、666 个已列举候选（含 27 张天气变体），12 个事件保留状态依赖或缺失目标原因；候选 ID 全部可回读，数值仍未定价，occupancy 未因 G1 改写。见 [AI 评审任务](tasks/2026-11-29-ai-review-v1.md)。

2026-11-29：P0–P3 收口。deck 工作树已与 main 同步（0/0）；DeckReview 校准扩到 120 副 severity 集，within-one 77.5%、top-change 命中 71.7%，severity 排序 100%，但 exact band 仅 7.5%，评级仍不能当胜率；新增单位<12、5费+≥5、牌种≥30、抽牌/解场≤2 的结构上限。衍生物最后 8 张 legacy 兜底清零，PAMS/同名惩戒/静态池/state_required 边界写入 `docs/derivative-boundaries-v1.md`；README 与 CI 已更新。详见 [P0–P3 收口](tasks/2026-11-29-p0-p3.md)。

2026-11-29：衍生物统一评审 v2 重分 42 个旧未解析案例，4 张无产物、具名生成和静态候选已补；对局状态来源与 PAMS 交付歧义明确保留。227 张卡有统一衍生描述，1646 卡原始特效点／元效果／档位不变；完整理论展示为部分 194、含假设 998、已拆解 454。新增显式输入的情景贡献计算器，不把结果回写基础分；确认并修复 BPF 把「计划」错用成「加急生产」的模拟器错误。全量门禁 11/11、定向 51/51、模拟器 24/24、桌面自检 54/54、源码/包内 UI 18/18、便携包 1345 文件自检通过；详见 [2026-11-29-衍生物统一评审.md](tasks/2026-11-29-衍生物统一评审.md)。

2026-11-29：自动优化/按轴重构/组建统一排除部分估值卡的自动删除与加入；用户指定核心卡仍可保留。定向 70/70、桌面 54/54、真实 HTTP 重构与组建、新 v4 便携包自检通过。见 `docs/review-cycle-20261129.md`。

2026-11-29：卡组威胁候选再收紧：排除被动受伤、战斗倍率和“消灭后”的条件误报，全池 removal 候选 227→172；只称文本候选，未证明场景合法性。定向 69/69、真实卡组 HTTP 与 v3 便携包自检通过；UI 未改，沿用本日 Edge 探针。见 `docs/review-cycle-20261129.md`。

2026-11-29：理论评审短循环续轮：修正 2 张“若具有动员”伪关键词授予、1 张晋升观察者伪晋升；8 张异质 legacy 卡由完整先验改为部分估值展示，修正其中 2 张元效果类别。相对写前基线，50 张特效点数、4 张元效果直接变化，340 张记录/50 张档位联动；现 99 部分、1061 含假设、486 已拆解，结构 0 错。定向 68/68、桌面 54/54、真实 API/UI 和新便携包自检通过；模拟器全量未重跑，准确率未测。见 `docs/review-cycle-20261129.md` 最新结果。

2026-11-29：理论评审新短循环修正 47 张抉择卡灵活性重复计价，并收紧卡组威胁候选的目标动作证据。1646 卡中 335 张派生记录/48 张档位联动变化；理论结构 0 错，91 张部分估值、1069 张含假设保持诚实标注。真实 API/UI、定向单测与便携包自检通过；未重跑模拟器全量门禁。详见 `docs/review-cycle-20261129.md`。下一步审高频 `grant_keyword`、`promote` 与 8 张 legacy，不以减少 partial 数量代替模型正确性。

2026-11-29：卡组评审 P0–P2 与单卡理论展示口径复核：DeepSeek 的评级、起手概率、包协同、威胁覆盖和优化器已合入 main；发现卡组评审仍使用原始占模置信度与部分估值卡完整 `deck_value`。现改用单卡 `theory_review` 的置信度和部分估值状态，卡组均值在存在部分估值或未收录卡时弃权；优化器不把部分估值卡作为换入/换出候选。示例 39 张卡组由中置信/62% 变为低置信/49%，结构评级仍为 A-（启发式），不能据此宣称卡组强度或胜率已校准。定向与真实 API/UI 结果见 `docs/deck-review-p2.md`；官方卡库与占模派生数据未改。

2026-11-28：单卡理论评审短循环 1 完成：7 张临时增益同句重复计价归一，8 张友方/自身涨费由收益改为代价，元效果同步修正减费方向。官方库/L1 档案未改；1646 卡中 15 张特效点数、49 张元效果清单直接变化，同组预算联动后 249 张记录、24 张档位变化。当前 151 部分、1011 含假设、484 已拆解；全卡一致性 0 错、定向 48/48、轮 424 全量 571 套件/5470 测试/0 跳过/11 门禁、真实 API/UI 与包内自检通过。新增 `tools/card_analysis/theory_iteration.py` 只读预演全池，当前快照约 1 秒即可发现差异与结构问题。最新包 `dist/portable/kdiy-portable-20261128-theory-v1-4.zip`；详细证据见 CZLH `docs/evidence/2026-11-28-kdiy-theory-review/iteration-1/README.md`。独立人工准确率仍未测得。

2026-11-28：理论评审展示口径最终复核：对有条件、累计或随机触发的计价效果，以及按固定 2 目标估算的群体效果，显式标为含假设并限制展示置信度；底层 1646 卡点数和官方数据均未改。全池 151 部分估值、985 含假设、510 已拆解；结构审计 0 错、定向 36/36、桌面自测 54/54、真实 API/UI 和便携包自检通过。包为 `dist/portable/kdiy-portable-20261128-theory-v1-3.zip`。这完成当前收窄的单卡理论筛查产品，不代表数值已校准或 G0–V1 总计划完成；证据见 CZLH `docs/evidence/2026-11-28-kdiy-theory-review/README.md`。

2026-11-28：单卡理论测评进一步纠错：`select_from_hand`（27 卡）由错误的抽牌价改为 0.5 点低置信选择灵活性先验，已明确计价的增益不再叠加同句卡文启发式；默认数量卡仍保留卡文近似。全卡 `theory_consistency.py` 审计 1646 卡、结构问题 0，保留高残差前 30 待审清单。44 张特效点数、27 张元效果清单直接变化，预算联动后 349 张记录和 71 张档位变化；旧数据备份与逐卡 diff 在 `D:\项目\CZLH\docs\evidence\2026-11-28-kdiy-theory-review\`。定向 32/32、桌面 54/54、真实 API/UI、包内门禁通过；新包 `dist/portable/kdiy-portable-20261128-theory-v1-2.zip`。仍未声称 85–90% 准确率。

2026-11-28：单卡理论模型纠错续轮。按官方 v219 卡文与 L1 模板修复 6 张三重伤害、5 张双倍伤害的重复计价；3 张固定防御值转部分估值；随机三选一只计一项期望，`rush` 扣直接友伤。旧占模已备份，1646 总数不变，16 张特效点数改变，预算联动后 76 张记录差异，11 张档位改变；当前 151 部分估值、785 含假设、710 已拆解先验。定向 29/29、桌面 54/54、实际 API/UI、包内检查通过；新包 `dist/portable/kdiy-portable-20261128-theory-v1-1.zip`。这仍是未校准理论模型，不宣称 85–90% 准确率；证据在 `D:\项目\CZLH\docs\evidence\2026-11-28-kdiy-theory-review\README.md` 续轮节。

2026-11-28：单卡理论测评 v1 已可用。对现有 1646 卡先验评析增加严格展示口径：148 张部分估值不显示完整理论分数/残差/卡组价值，783 张显示默认假设，715 张为已拆解先验；16 张原高置信但含默认值的卡在展示层降为低置信。官方库和原占模文件未改。实际 API、UI 探针、包内 1646 卡口径与定向测试通过；新包 `dist/portable/kdiy-portable-20261128-theory-v1.zip`。准确率未独立测得，完整 v2 校准仍未完成。证据见 `D:\项目\CZLH\docs\evidence\2026-11-28-kdiy-theory-review\README.md`。

2026-11-28：KDIY 可用评审产品 v1 已落地。单卡右栏和 `/api/card/review` 增加来源哈希绑定的模板机制状态与待复核原因；1646 张卡均有索引，20 张当前模板机制已核实、1626 张待复核，**全部现有数值仍仅供未校准筛查**。索引来源变化时不沿用旧认证状态；`review_readiness.py --queue` 按影响排序待审模板。浏览器探针与接口实测通过；新便携包 `dist/portable/kdiy-portable-20261128-review-ready-v1.zip` 已包内自检。证据见 `D:\项目\CZLH\docs\evidence\2026-11-28-kdiy-review-product\README.md`。v2 定价、DIY/卡组逐卡统一及参数校准仍未完成。

2026-11-28：单卡评价体系 v2 总计划正在实施，**未完成**。历史 471 模板中 1 条误匹配“随机消灭”的手牌授予桥已退役，另新增 1 条 `2e_rmt` 回合开始触发模板；当前 471 个有效模板（历史有效 470 + 新增 1），隔离 v2 候选为显式归类 225/名称回退 246/无归类 0，9 个哈希绑定核验、53 个候选、409 个未复核；主占模仍有 148 张 `unknown_templates` 卡，M1 门禁未通过。先前 8 张误匹配卡已重编并重建 v0；本轮又将 `2e_rmt` 从静态光环移到友方回合开始事件路径，并删除 `909th_roslavl` 同句误命中的 `grant_keyword`，仅刷新 7 张 L1 快照。1646 张总量不变，最新 v0 派生数据只变 2 张：`2e_rmt` 总分/deck 值仍 13.2/12.32；`909th_roslavl` 为 18.2→16.2、17.52→14.77。原档案/v0 已备份，差异可重跑，L1 编译漂移 0/1646。`2e_rmt` 场景单测覆盖回合前后、重复触发与来源离场；另 6 张静态光环 v2 已拆分牌文语义但仍为候选。**未接入 v2 定价或 UI**，数值仍未校准。定向 54/54、桌面自测 54/54、数据目录 42 条 PASS；修复后的完整轮次退出码 0，571 套件、5470 测试、0 跳过、11/11 门禁及回执通过。回归通过不等于 M1 验收。证据与限制见 `D:\项目\CZLH\docs\evidence\2026-11-28-kdiy-eval-v2\README.md`；总计划与状态见交接包 `MASTER-PLAN.md` / `STATUS.md`。

2026-11-28：单卡天气机制评估 v1 补充。复用 R53 的 27 张虚拟 `wx_*` 变体，21 张官方卡增加天气角色字段（方向入口 3、预报来源 10、观察者 2、天气条件 7、减费 1；角色可重叠）；入口不可打出/不占构筑位，UI 不显示其误导性残差/卡组值。`weather_eval.py` 在调用方提供局面效用及手牌/使用/延迟参数时精确枚举 27 种预报展示组合；默认 `value=null`、未校准，不把示例值当强度。4 张卡的天气元效果误分类已修正；原先验总分、档位和全部 deck 值保持不变。天气评估单测 6/6、模拟器天气流程 9/9、天气 UI 5/5、原 UI 17/17；新便携包 `dist/portable/kdiy-portable-20261128-weather-v1.zip`（1309 文件）构建自检及包内 API 通过。证据与限制见 `D:\项目\CZLH\docs\evidence\2026-11-28-kdiy-weather\README.md`。


2026-11-28：单卡评价体系 v1 收口。右栏已在强度解析与使用方向之间显示卡组维度六字段；元效果模板覆盖从 435/471 提至 450/471（95.54%），21 个 unknown 保留。重生成占模派生数据后总卡 1646、基础 1473、全部 deck 数值与 summary 未变，仅 19 张卡的 meta 字段变化；UI 探针 17/17（含卡组段字段/顺序/未校准断言），`desktop/app.py --selftest` 54/54，`ai_bridge.py --selftest` 通过。新便携包 `dist/portable/kdiy-portable-20261128-card-eval-v1.zip`（1306 文件，11.8 MB）构建自检与包内单卡接口通过，旧包保留。Hedonic 融合为可选项，本轮不接；所有先验参数/价值未做模拟校准，模板识别率不代表实战强度。完整证据：`D:\项目\CZLH\docs\evidence\2026-11-28-kdiy-card-eval\README.md`；交接状态：`D:\项目\CZLH\docs\handoff\kdiy-card-eval\STATUS.md`。

2026-11-27：分阶段发布复核补齐进程内版本快照与运行中 HTTP 服务自动重启；独立夹具演练 22 阶段、85/85 检查通过，服务同一端口实测 219→220→219；定向单测 15/15、门禁 11/11。证据见 `docs/tasks/2026-11-26-数据版本与反馈闭环优化.md` §6 与 `artifacts/releases/drills/20261126T162513Z/report.json`。官方尚未推出下一版，生产维持物理层 v219 是正确现状。所有者确认 11 条历史参考构筑来自 v218，独立复核原始来源哈希及 v218 卡牌 ID 后 ITEM-0013 验收①通过；验收②仍缺真人实战/人工评价，见同任务 §7–§8。

2026-10-27：工程项已收口——工作项 81 完成 / 3 待评估（ITEM-0013 版本维护与推荐评价闭环、ITEM-0016 实战反馈分析、ITEM-0035 官方数据许可）；ITEM-0043 已关闭并入 ITEM-0017；剩余仅需所有者数据/授权。门禁 9/9；浏览器回归 verify_learning 14/14 PASS。

- 历史归档（轮 ≤ 393）：[docs/history/STATE-archive-20261027.md](history/STATE-archive-20261027.md)
- 2026-10-26 · 轮 422（b422-specialization）：ITEM-0012 收尾完成。①`tools/mvp/ai_search.py`（搜索式候选＋独立结构批评者，40 候选/beam 3×2/最优 0.9831，零随机数可复现，`strategy_quality=未验证`）→ `artifacts/item-0012/ai-search.json`；②评测集 10→38 例（fact10/combo14/refusal8/quality6，引用 1.0、拒答 1.0、D 级 0、重跑一致）→ `artifacts/kb/ai-eval-422.json`；③`model_routing.py` 档位映射＋真实探测（reasoner 0.756s/chat 0.563s，缺端点零请求）＋A 兜底 → `artifacts/item-0012/model-routing-422.json`。平台：专业化承接 resolved、`item.verdict` 3/3 → ITEM-0012 完成、开放承接 0。测试：`test_sim_ai_specialization_422`（10）、`test_ai_eval_422`（14）。门禁 8/8。
- 限制：批评者非策略预言机；评测集不调 LLM；组合上限 13 条；路由每档 1 次且命名等价性未核实；不推导胜率。

- 2026-10-26 · 轮 421（b421-live）：所有者提供 DeepSeek 端点/密钥后完成**真实模型联调**：`strategy_e2e.py --send` 2 次调用（call1 被本地校验拒绝 COPY_LIMIT/DECK_SIZE/INVALID_COUNT，call2 通过），`--verify-live` 9 项 check 全 true（代码往返、validation、路线审查、起手 4/5+1 与二次换牌拒绝绑定 sha、配置标识、规则版本、替代卡 102_grenadier→158_nachschub）。ITEM-0040 逐条验收 **3/3 → 完成**，其开放阻塞承接按证据 resolved。ITEM-0012 第三条 `strategy-verification.json` 改为从证据读取，现 acceptance=[true,true,true]，但项仍被 `KARDS-AI-SPECIALIZATION` 阻塞，保持待验证。过程修掉：回执被测试覆盖事故（加守卫并重发）、219 迁移遗留（写死 218 的 validate 与 UI 夹具/pin）、两处过强表述。
- 限制：真实样本仅 2 次；策略质量未验证、不推导胜率；ITEM-0012 未完成。

- 2026-10-26 · 轮 420（b420-endpoint）：真实发送改为**端点门**。事实更正：本机无外部模型端点（三个环境变量全空、ModelStore 0 profile、平台 deepseek 未配置、无本地模型服务），授权只是第二条件。`tools/mvp/strategy_e2e.py` 三档：`--check-destination`（缺端点 exit 3 逐项列缺）／`--send`（≤3 次、重试≤2、逐次输入输出与拒绝原因、不落密钥）／默认回归（永不联网，写 `live-send.json`）。`authorization_scope` 写死目的地/内容/次数/重试，`real_send_status` 由探测得出。新增 `tools/mvp/test_strategy_live_send_420.py` 9 项全绿；旧 e2e 套件两处旧期望按事实同步。ITEM-0012 点③ 保持 2/3，记"2026-10-24 真实 3 次不达标"，措辞改"待端点配置"。门禁 8/8。
- 剩余：端点三值配置后 `--send`；不配置则保持零发送、不标通过。

- 2026-10-26 · 轮 419（b419-close）：ITEM-0091 收尾完成。派生 219 启用（`1af6add9…`，仅 6 条 en-EN；回滚落点＝官方 219 基线 `8f2b…`）；DRAW-NAMED 三项口径＝明文规范 `docs/rules/ITEM-0091-牌文取牌口径.md`＋`tools/sim/named_target.py`＋22 项测试（全池 115 处具名引用零漂移）；REAA 8 问逐条处置归档。平台一条同事务：5 条承接按证据 resolved ＋ `item.verdict` 4/4 通过 ⇒ **ITEM-0091＝完成，开放承接 0、observe 0**。读数：编译 1553/0/0、回执 1553/476/236/16、manifest 959、CKB 13/13；fast_pins 539/0 失败；kit b419-close PASS 8/8（source_unchanged=true）。
- 限制（不得删除）：219 的 6 条英文以公告为准、客户端未核；NAMED-1／DRAW-1／SHUFFLE-1 为本项目明文规范、与官方条文一致性未证；REAA 答复为外部输入、Q6 的 4 张重连卡未定位；ITEM-0040 真实发送／ITEM-0012 点③ 不属于本项验收。

2026-10-25 ITEM-0091 轮 418（**0040 单位口径更正＋W67 英文修订暂存**）：
· 更正轮 417 误报：user JSON **197,556 字符**（UTF-8 316,866 字节）≤ 声明 200,000 **字符**，未超限；预览同时记 chars/bytes 与单位说明；
· W67 预置：`stage_en_correction` 生成 219 派生副本（derived id `1af6add9…`），相对官方 219 **只差 6 条 en-EN**、
  17 个中文/数值字段保持原值（合计 23 字段）；暂存 `artifacts/…/derived-219-en-staging.json`，未写 releases/、consumer 仍绑官方 219；
· 启用需所有者批准（官方 EN 快照或授权派生 release）；回归 strategy_e2e 6 项、en_staging 5 项通过；两尺 1553/0/0 不变。

2026-10-25 ITEM-0091 轮 417（**ITEM-0040 发送预览（未发送）＋收口复核刷新**）：
· `send_preview` 走真实 `model_call` 构造请求体但在 `_model_attempt` 前中止：system 1,809 字、user JSON **316,866 bytes**
  （context 197,556、候选 155）、无网络/不读密钥；产物 send-preview.json（would_send=false）；
· 发现 payload 超原声明 200,000 → authorization_scope 记录实测值并要求授权时确认或裁剪（裁剪未实现）；
· 收口复核刷新：11 承接全分类——本地完成待载体 2（W53/W55）、外部输入 4（DRAW/REAA/0040 授权/W67 所有者决定）、
  依赖 0012 自身 5、未分类 0；结果 SCOPE_COMPLETE_WITH_EXTERNAL_BLOCKERS（本地待执行=0）；
· 回归：strategy_e2e 6 项、closure_review 6 项通过；两尺 1553/0/0 不变。

2026-10-25 ITEM-0091 轮 416（**W55 真实版本往返 PASS；W67 转所有者决定**）：
· 真仓 219→官方218→官方219 两次 apply（新 DB/上下文/规则/绑定）、hook 两次 changed=12、两组补丁值探针全对；
· 真回滚 219→218 后逐文件字节等于 218 快照；回滚 218→219 后逐文件字节等于开演前 219 快照（人工说明未被覆盖）；
· CKB 重验重建 13/13 verified、G1–G6 PASS、coverage gate_ok；两尺 1553/0/0、manifest 959 不变；
· W55 工作完成（覆盖守卫要求保留 open 作点2/4 载体，待总验收裁决）；W67 转「待所有者决定：官方 EN 快照或授权派生 release」；
· 产物 real-version-roundtrip-416.json（16 项检查全 PASS）＋任务文档。

2026-10-25 ITEM-0091 轮 415（**218↔219 唯一差异三源核对（含图片识图）＋W67 新发现**）：
· 所有者给 B 站 opus（218/219 唯一区别）；原页验证码拦截→官方同源 Steam API/更新页/17173，12 卡图下载留 sha256；
· release 逐字段 diff：**12 卡 / 17 个 zh-Hans＋数值叶子字段**（新增/移除 0）；图片独有字段经 vision 识图与 diff 双向核对
  （2 西非旅费1→2/防2→3、238 联队防3→2、特攻费2→3、图-2 费4→3/防4→3、RAAF 防4→5、喀尔巴阡攻4→2＋改钢铁师等）；
· **新发现 W67**：219 release 的 en-EN 未随补丁更新（6 卡；17＋6＝登记口径 23 字段）；两尺按 zh-Hans 不受影响；
· W55 外部依赖解除（真实 219→218→219 往返改为本地待执行）；W53 仍本地完成待载体；
· 新增 patch_diff_218_219（5 项测试/PASS）；产物 patch-218-219-evidence.json＋差异核对/外部输入说明文档；
· 事故如实记录：本轮开轮忘记 `round_clock.py start`，**无官方墙钟**（不补记、不伪造时长）。

2026-10-25 ITEM-0091 轮 414（**目标收口复核**）：
· 新增 closure_review_414：当前 10 条开放承接全分类——本地完成待载体 1（W53，7/7）、需外部输入 4
  （W55／DRAW-NAMED／REAA-DECRYPT／ITEM-0040）、依赖 ITEM-0012 自身 5；unclassified=0；
· 结论 SCOPE_COMPLETE_WITH_EXTERNAL_BLOCKERS：0033/0034/W66 完成、W53 本地完成、0040 待授权、W55 待版本数据、
  0012 点③待 0040；两尺 1553/0/0、证据索引缺失 0、CKB 13/13 verified；
· 所有者输入清单：0040 授权（目的地/内容/次数）、W55 版本数据或 218 快照、DRAW/REAA 口径。

2026-10-25 ITEM-0091 轮 413（**收口就绪审计（现行事实）**）：
· 新增 acceptance_readiness_413：两尺/回执/manifest/claims（1553/0/0、1553/476/236、959、66）、
  21 项证据索引（存在+sha256，缺失 0）、开放阻塞承接、四验收点现行覆盖、依赖状态、CKB 13/13 verified；
· 点覆盖：1＝DRAW/REAA/W53、2/4＝W55、3＝W53（W53 作点3载体待总验收裁决关闭）；结论 READY_WITH_GAPS；
· 产物 acceptance-readiness-413.json ＋ 收口就绪文档；历史快照 360/367/394 不回改；
· 守卫 test_sim_acceptance_readiness_413（6 项/18.2s）；两尺 1553/0/0 不变。

2026-10-25 ITEM-0091 轮 412（**组合验证性能：共享只读 CardFacts**）：
· 根因：每个组合 handler 新建 CardFacts ⇒ 第二把尺 audit（按 facts 实例缓存）每组合重扫全池；
· combo_verify 新增 shared_facts() 单例并用于全部 handler/session：e2e 219.7s→**42.7s**（5.1×）、
  test_sim_case_combos_410 24.7s→**7.3s**（3.4×）；组合仍 13、e2e ok、语义与期望不变；
· 守卫 test_sim_combo_perf_412（3 项）：单例、预热后两组合验证 <3s、e2e 工件 13 组合 ok；
· 两尺 1553/0/0 不变；gates 8/8、kit PASS 8/8。

2026-10-25 ITEM-0091 轮 411（**W66 修复：升级备份/回滚防污染＋受控演练**）：
· upgrade_release：备份 MANIFEST 升 schema2（版本+每文件 sha256）；apply 前置拒绝「已同版本重拍」（ALREADY_AT_VERSION）
  与「备份已存在」（需 --refresh-backup 改名留档）；rollback 先验可用性/污染/哈希/恢复后版本，失败 exit 2；
· 沙箱受控演练 5/5 PASS（字节往返、同版本拒绝、旧格式拒绝、篡改拒绝、备份不覆盖）；真实 219 污染备份被只读拒绝
  （legacy_no_version_no_hash），--rollback 219 返回 2、--apply 返回 3 且不写；
· W66 resolved（点4由 W55 继续承载）；W55 保持 open：真实升级未触发＋218 快照缺失致真实回滚不可执行；
· 回归 test_sim_upgrade_backup_411（4 项/0.2s）；迁移索引重生成；两尺 1553/0/0 不变。

2026-10-25 ITEM-0091 轮 410（**W53 7/7 完成；覆盖守卫机制查明**）：
· 最后 2 个案例种子：德美大跳→maus_sweep（消灭费≤3单位，每消灭 1 个 2 伤；destroyed 2/damage 4，反例只剩低费=0 伤、
  无低费=不消灭）；美英跳→usaaf_filtered_draw（抽 1 美国轰炸机＋1 美国战斗机；反例无美国空军=明确拒绝且指令留手）；
· 均 L3/B＋反例＋replay_hash；CKB combos 11→13（13/13 verified）、G1–G6 PASS、coverage gate_ok、e2e 13 组合；
  回归 test_sim_case_combos_410（5 项）；
· 尝试 resolved W53 被平台覆盖守卫拒绝（『修改会丢失验收承接：[(ITEM-0091, 3)]』）——查明是 workpool.py:117-119：
  项未完成时不能删掉某验收点的最后一条阻塞承接；故 W53 记「工作完成」，承接保留到总验收/缺口裁决时关闭；
· 两尺 1553/0/0 不变；gates 8/8、kit PASS 8/8。

2026-10-25 ITEM-0091 轮 409（**W53 再转化 2 个案例种子：日德剃头／美法高油，6/7**）：
· ki30_hq_chip：Ki-30 攻击附带 2 点总部伤害（攻击单位为目标也触发；不出手=0）；
  michigan_high_op：2nd_michigan 让行动费≥3 友军行动 +2 指挥点（leopold op3 → +2；低行动费/无观察者=0）；
· 均 L3/B＋反例＋replay_hash 并入 CKB：combos 9→11（全部 verified），G1–G6 PASS、coverage gate_ok、e2e 11 组合；
  回归 test_sim_case_combos_409（5 项）；W53 进度 4/7→6/7，剩德美大跳／美英跳；
· 两尺 1553/0/0 不变；gates 8/8、kit PASS 8/8。

2026-10-25 ITEM-0091 轮 408（**W53 案例种子：虎王 OTK／美英铺场小跳 → L3/B**）：
· 两个新组合 handler：虎王按友方德国单位数获指挥点（自身计入/非德国不计，gain 6 vs 2）；工兵营按前线占位加槽＋全体加攻
  （slot+2/attack+2 vs 空前线 0）；spec 绑定假设队列 case id，combo_verify verified=true（含反例＋replay_hash）；
· CKB combos 7→9（案例来源 2→4），G1–G6 PASS、coverage gate_ok、e2e 9 组合通过；回归 test_sim_case_combos_408（5 项）；
· W53 保持 open：剩余 德美大跳／日德剃头／美英跳／美法高油；
· 两尺 1553/0/0 不变；gates 8/8、kit PASS 8/8。

2026-10-25 ITEM-0091 轮 407（**ITEM-0040 本地端到端回归＋真实发送授权范围**）：
· 新增 strategy_e2e：11 个具名用例（受控响应走产品 construct_ai 的成功/纠正/拒绝/重试上限/服务错误＋真实引擎起手 4/5+1
  与双方换牌替代＋同方二次换牌真实拒绝＋路线审查），证据分级 controlled/local_real/local_analysis，无 real_ai；
· 真实发送固定 blocked_pending_authorization（目的地/内容/次数/密钥策略/前置/采证清单），**不发送、不伪造联调**；
· ITEM-0040 追加证据但状态仍「待评估」；承接 gap 收敛为「所有者具体授权＋真实响应绑定」；0012 点③仅差该真实联调；
· fast_pins 529/0、gates 8/8、kit PASS 8/8（533 套件/5265 tests/0 skipped、source_unchanged）；两尺 1553/0/0 不变；
· 剩余：ITEM-0040（待授权）、0012 点③（差 0040）、DRAW/REAA-DECRYPT、W53/W55。

2026-10-25 ITEM-0091 轮 406（**ITEM-0033 完成：盟国自动比较**）：
· 新增 ally_selection：主国固定→比较纯主国与合法盟国（官方候选＋轴证据）、按风格固定维度取舍、指定盟国硬限制、
  同一套规则/预算/核心校验、拒绝路径可重跑；自动比较 10 个合法候选选中 USA，两具名反例（苏联防守 vs 日本发力时段）选择互换；
· ITEM-0033 逐条验收 3/3 → 完成；两条 0033 承接与 0012 的 0033 依赖缺口同事务 resolved；
· 修正 tool_ownership 规则写在代码常量里（轮 405 只改 JSON 会被重生成冲掉），4 条显式归属前移到兜底前；
· fast_pins 528/0、gates 8/8、kit PASS 8/8（532 套件/5260 tests/0 skipped、source_unchanged）；两尺 1553/0/0 不变；
· 剩余：ITEM-0040（需独立回归集＋真实发送授权）、0012 点③（差 0040）、DRAW/REAA-DECRYPT、W53/W55。

2026-10-25 ITEM-0091 轮 405（**ITEM-0034 验收② 收口**）：
· 五种坏上手/打断情形进真实引擎：失败事件（2 伤无收益触发／无晋升／窗口抽不到来源／部署拒绝零副作用／来源被消灭）
  ＋返回层（2/2/1/3/4）＋各自 1 张组件改动（规则/库存/锁卡/上限/往返全过）＋独立轨迹真实 promote/promote_face_fired（总部伤害 2→4）；
· ITEM-0034 逐条验收 3/3 → 完成；三条 0034 承接与 0012 的 0034 依赖缺口同事务 resolved；
· fast_pins 527/0、gates 8/8、kit PASS 8/8（531 套件/5253 tests/0 skipped、source_unchanged）；两尺 1553/0/0 不变；
· 剩余：ITEM-0033/0040、0012 点③、DRAW/REAA-DECRYPT、W53/W55。

2026-10-25 ITEM-0091 轮 404：
· 天气×老兵 L3/B；CKB 7 组合；
· fast_pins 526/0、gates 8/8、kit PASS 8/8；
· 剩余 0033/0034/0040、0012点③、DRAW/REAA-DECRYPT、W53/W55。

2026-10-25 ITEM-0091 轮 403：
· ITEM-0039 完成；模型路由落地；回滚守卫；gates 8/8、fast_pins 526/0、kit PASS 8/8；
· 剩余 0033/0034/0040、0012点③、DRAW/REAA-DECRYPT、W53/W55。

2026-10-25 ITEM-0091 轮 401（**ITEM-0044 真正解决**）：
· PLAN：计数脚本/当前值/历史归档/归属规则实做；
· L4C：shot-game l4 write+pointers+report 全 PASS；
· ITEM-0044 重新完成，DEVELOP 重关；
· fast_pins 526/0、gates 8/8、kit PASS 8/8。

2026-10-25 ITEM-0091 轮 400（**依赖链阻塞确认**）：
· 1646 验收材料稳定；平台承接连续4轮被 ITEM-0044/ITEM-0012 阻塞；
· W53/W55 增强项剩余；无源码变更未跑 kit。

2026-10-25 ITEM-0091 轮 399（**晋升口径改正**）：
· 12th_guards 自己升为老兵并抽2（所有者澄清）；错误修正已回滚；
· 错误组合已删除，CKB 6 组合；W65 非缺陷关闭；W53 open；
· fast_pins 526/0、gates 8/8、kit PASS 8/8；全池 1646/0/0。

2026-10-25 ITEM-0091 轮 398（**W65 发现**）：
· 老兵晋升主语可疑：观察者自己晋升→W65 open；
· W54 完成；W53 暂不以该路径入库；
· 无源码变更，未跑 kit；平台依赖仍阻塞。

2026-10-25 ITEM-0091 轮 397（**W54 完成**）：
· 页面目视验收：headless Edge 全页截图 + 证据；
· W54 resolved；W53/W55 与平台依赖剩余；
· 无源码变更，未跑 kit。

2026-10-25 ITEM-0091 轮 396（**依赖链调查**）：
· ITEM-0044 被 PLAN/L4C 阻塞；ITEM-0012 点③ 2/3；
· 平台覆盖守卫不允许绕开承接；
· 卡牌/规则/验收材料已完成；无源码变更，未跑 kit。

2026-10-25 ITEM-0091 轮 395（**依赖核验；218 残留修复**）：
· build.py 3 处 218 修复；ITEM-0012 121 断言但 2/3；ITEM-0044 门禁全过但 2 条嵌套缺口；
· DEVELOP/DRAW/REAA-DECRYPT 平台承接仍阻塞（实现已完成）；
· fast_pins 526/0、gates 8/8、kit PASS 8/8。

2026-10-24 ITEM-0091 轮 394（**总验收材料完成**）：
· 1646 双尺 1646/0/0；条款 unknown 0；边界 1646/1646；证据/限制/回滚齐全；
· ACCEPTANCE-4、REAA-DEEP resolved；
· fast_pins 526/0、gates 8/8、kit PASS 8/8；
· 剩余平台依赖（DRAW/DEVELOP/REAA-DECRYPT）与 W53–W55。

2026-10-24 ITEM-0091 轮 393（**DEVELOP 逐卡完成，平台承接阻塞**）：
· 5 张整句开发模板＋22 张审计 unknown=0；
· fast_pins 526/0、gates 8/8、kit PASS 8/8；全池 1646/0/0；
· DEVELOP-CATEGORY 平台承接依赖 ITEM-0044（待评估），保持 open。

<!-- CURRENT-COUNTS:START -->
当前口径以 `docs/COUNTS.md` / `artifacts/mechanics/current-counts.json` 为准；历史计数见 `docs/history/2026-10-25-counts-archive.md`。
<!-- CURRENT-COUNTS:END -->
