2026-10-08 ITEM-0017：当前裁定知识视图已接入 library 查询，采用所有者官方报告；旧 unresolved 明确为历史，当前以 current_unresolved 为准。归档裁定29条（含并行任务新增R29），已取代R25不再进入当前特种查询；客户端取证要求取消，剩余来源缺口仍保留，未知不猜测。重跑 tools/mechanics/verify_continuation.py --record；新规则索引 data/mechanics/当前机制裁定.md；过程 docs/tasks/2026-10-08-ITEM-0017-当前裁定知识视图.md。验收①尚缺队列、继承等规则事实，不能声称完整机制库完成。

# 对战机制知识库

2026-10-04官方抓取通道打通：`web_fetch` 到 kards.com 不通，但系统HTTP栈可抓（`powershell -ExecutionPolicy Bypass -File tools/mechanics/capture_official.ps1`、`search_official.ps1`）。已抓官方帮助API全量56篇（合并为 `artifacts/mechanics/sources/support-articles-v2.json`，旧22篇capture留着当历史）、how-to-play/resources/faq 原文与5组官方检索。来源79份（76官方+1用户词条+1客户端百科+玩家报告单列），81锚点按被引文件哈希复验；85机制（38 documented、12 partial、34文本索引）。新增 documented：`draw_out_of_turn`、`countermeasure_lock`（C6N SAIUN）、`deployment_suppression`（PETLYAKOV/EVASIVE ACTION/CLOSE CALL）、`surrender`、`deck_composition`、`start_hand`、`blitz_deploy_mode`、`frontline_control`、`countermeasure_deploy_refund`、`order_delay`、`hq_ceiling`、`hq_defense_report`（初始20仅玩家报告）、`units_taxonomy`；`guard` 锚点用官方原文“headquarter can be guarded”。查询例：`library.py unit tank`、`library.py mechanism deployment_suppression`、`library.py mechanism kredits`。重跑 `python -X utf8 tools/mechanics/verify_continuation.py --record`；证据 `artifacts/mechanics/sourced-rules-verification.json`。仍2/3、13类缺口；官方全文与检索均未给出总部初始防御数值。

2026-10-04百科补证：7用户截图/56可读定义已归档，新增client_encyclopedia JSON/SQLite表。`library.py mechanism suppress`附截图原文（攻击力、最大防御力及行动费重置）及版本未知标记；Pin压制与Suppress抑制分开，Fight战斗与交战分开。重跑verify_continuation.py --record现为11库组，包含截图哈希/56定义/SQLite/query验证，仍2/3、9类核心缺口；图文定义不是实际对局证据，不绑定218。归档核查client_encyclopedia.py verify；重新导入只比较相同原图不覆盖。见任务文首最新节与10-04差异审阅。

2026-10-03续验：`python -X utf8 tools/mechanics/verify_continuation.py --record`，10组/391关系边界/7查询/2漂移拒绝/3新CLI，仍2/3及9类完整缺口。`python -X utf8 tools/mechanics/relation_boundaries.py card production_order`查询区域和对象，不保证己方获得、部署或继承。Suppress采用“抑制”，与Pin钉住不同；攻防重置不解释为修复。PLAYER-014报告无增益原始3/5受2伤后抑制为3/3，未提供版本及客户端证据；suppress+damage为player_reported，未推广到增益/光环。42保存来源/14报告，详见任务文首“2026-10-03续验”。报告幂等重建入口record_suppression.py，仅重放已保存真实回答。

2026-10-02本轮补证：42官方来源、13玩家报告、69机制（25文档局部定义/10部分定义/34文本索引）。schema_version=2新增interactions表；`interaction ambush+shock`返回documented_partial，只说明首次冲击攻击时伏击不造成伤害，仍给出未决边界；其他无官方交互保持unknown或player_reported。老兵条目partial，含条件晋升及永久重甲增益重置来源，不推断完整继承矩阵。完整验收仍2/3、9类未决，不代表完整模拟。

专项可重跑：本机Python执行 `tools/mechanics/verify_item0017.py --record`，9组/18局部案例/5CLI及来源/数据库/缺口证据复核，仅回写0017。`record_verdict.py`委托同一入口。新增三篇文章抓取用 `fetch_supplement.py`（网络），既有sources.py/build/verify均离线；网页抓取时间与版本218同步分开。旧7组/39来源/12报告读数是历史。文件依据、缺口与增量回滚见执行记录“本轮补证”。

当前卡池版本218，包含标准/经典可构筑与衍生卡。`data/mechanics/library-v218.json`为全量知识库，SQLite有cards、mechanisms、bindings、relations、sources、unresolved、player_reports、metadata表。`versions/<内容SHA256>.json`保留每次生成的历史知识快照。没有完整对战解释器或模拟器。

运行（仓库根目录，Python标准库即可）：

```powershell
python tools/mechanics/sources.py
python tools/mechanics/library.py build
python tools/mechanics/library.py verify
python tools/mechanics/test_library.py
python tools/mechanics/library.py mechanism bond
python tools/mechanics/library.py card 102_grenadier
python tools/mechanics/library.py interaction ambush+shock
python tools/mechanics/library.py audit
```

本机无PATH Python时用 `C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe`。全部命令离线运行；来源网页快照已保存。查询未知或仅玩家报告的交互退出码2，正常检索退出码0；脚本异常非0。JSON返回来源URL、摘录锚点、卡池与机制库内容版本、边界和未决记录。

## 证据等级
- documented：官方已保存文档支持该条局部陈述，仍受条目limits约束；不代表整项机制或现代例外全部核实。
- partial：官方支持部分定义，数值或时序仍不完整。
- card_text_only：卡牌属性/文本检索标签，不推导通用算法。
- player_reported：用户提供交互结论，单独保存原答、日期、游戏版本（未提供时NULL）及证据缺口；不升格为官方或可重跑对局证据。
- unknown：没有核实该交互；不猜测结算。

`bindings`仅为官方属性或英文词法候选。匹配“draw”不代表必定抽牌，不解析否定、条件、量词、指代或嵌套效果。全部卡牌的`effect_interpretation=unparsed`、绑定的`semantic_verified=false`是有意保留的限制。93张没有英文效果的卡牌原始缺失保持原样，不能推断无能力。`OnlySpawnable`内部标记不可当作可构筑性；可构筑集合来自ITEM-0005已核实配置。

`probe.evaluate`只实现6种局部条件：守护绕过、重甲减免来源、羁绊回合开始快照、烟幕单位攻击限制、7种战斗关键词计数及首次条件是否已消耗。它不判定完整攻击合法性、计算致死或触发队列；未知类型或必要状态缺失返回unknown。不要把返回值当整场战斗结果。

## 来源与版本更新
`catalog.py`为人工整理的中文局部规则，每条有官方来源与锚点；构建强制检查锚点存在。`sources.py`从官方帮助API及官网HTML/Next.js载荷提取文本，不执行网页脚本。序列化载荷含共享404备用组件，不能据此认定文章404；已保存来源并不等于每篇都是有效机制定义，规则必须有正文锚点才引用。

数据版本由输入卡牌数据库、规则配置、资料、整理代码及内容共同决定。更新先保存新原始来源，不替换已保存历史知识快照。不同卡池版本须更改输出命名和显式版本配置后重跑；当前构建器只支持218，不能假称自动追踪最新客户端。

本地数据库沿用ITEM-0003研究用途范围，不解除目标应用数据使用许可待核实项。没有正式项目门禁或客户端实战验证。
# 2026-10-04 具名官方补丁附件

用户规则文档独立入口：`python -X utf8 tools/mechanics/user_rule_document.py build`、`verify`、`query veteran`（亦可中文名）。56词条/59查询，54排版一致及2措辞差异，原文分别保留。`record`先保存承接再回写2/3；用户文档版本未知，非实际对局或完整时序。

`python -X utf8 tools/mechanics/named_patches.py build` 重建独立附件；`verify` 核对5条具名陈述、8查询及2漂移拒绝；`claim P001`（至P005）查询来源/边界，未知键退出2。附件绑定主库内容版本，来源或主库变化须重建并审阅，不直接升级旧证据。补丁不保证与218同步，未执行客户端。记录验收用 `record_named_patches.py`，先存承接再回写2/3。
