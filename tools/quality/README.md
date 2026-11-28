# ITEM-0015 评价和反馈记录

第11例美英跳：来源独立追加，既有十例来源/计划不改；11计划/22具名组合，verify_owner_plans.py 13组通过。新增`--reference us-uk-defensive-ramp`评判这套；最低费指令战争机器与美国陆军航空队均2费，战争机器1张上手后仍可能并列，不标必中。详见自主标准“第11套美英跳补充”。

十套校准更新：所有者10套真实代码在官方218快照中全部解码/标准规则/往返通过，生成10个owner机制计划与19条具名组合；`verify_owner_plans.py`11组通过，记录12组/自主10组回归通过。原始版本/模式/日期未知，参考库明确标null，不因本地校验虚构当前环境强度。抽牌与空手不天然冲突，新增声明手牌流转探针按卸牌速度、抽牌批次和归零时点判断。示例`card_evaluator.py --reference us-au-empty-hand 7th_brigade 4th_brigade_nz 27th_mg_battalion`，可追加`--hand-flow <JSON>`。详细文件/限制/回滚见自主标准“十套所有者构筑校准”。重跑顺序verify_owner_plans.py、verify_card_evaluator.py、verify_item0015.py --record。

当前更新：所有者两条策略意见/接受理由已保存，记录断言12组、自主评价断言10组通过。前置0009/0014均完成；ITEM-0015原口径2/3（②③通过，①人工四维部分）。用户明确无需逐张人工核对，新增开放机制计划的自主评判工具，攻防/关键词/特效/类型/指令/整组支持与曲线分别输出依据，三个预设仅为数值初值，任意自定义计划可扩展角色与权重；详细标准、依据和回滚见docs/tasks/2026-10-02-ITEM-0015-自主评价标准.md。自主结果不作为human_evaluation事件，尚未接入网页生成链路。下文0条/0014待评估/10及11组为历史。

```powershell
& $qualityPython tools/quality/verify_card_evaluator.py
& $qualityPython tools/quality/verify_item0015.py --record
& $qualityPython tools/quality/card_evaluator.py --plan data/quality/plans/german-frontline-engine.json 22_infantry_regiment 27_fsiliers 36_kradschtzen
```

自定义计划JSON需schema_version=1、id、name、win_condition；weights覆盖attack/defense/operation/curve_target及roles/keywords/types，role_rules可定义任意新机制标签、原文pattern、interpretation及support（types/faction/min_cost）。报告保存原文匹配、计划内容哈希、官方版本及逐项分数。指令回收计划仅为扩展示例，未宣称真实环境强势。

续验新增：`feedback.py review <样例ID...>`输出可读评价材料；验收重跑同时生成artifacts/item-0015/human-review.md，包含前后可导入代码、卡牌费用/原文和完整模型理由。录入真实反馈后重跑保留记录并统计实际条数，不以“非零”自动判定主观验收通过；存储事件读取时复核契约，并按记录时间排序。当前11组离线断言，首轮10组为历史。

本地离线CLI，不新增外部模型请求，不读取DIY资料。五份样例复用ITEM-0009已保存且哈希核对的真实响应，覆盖一个德国标准原组的常规、库存、预算、零换卡和全锁定需求；不代表全部国家、模式或环境。无参考卡组库，ITEM-0014仍待评估。历史响应不宣称实时最新。模型端点在历史响应中未保存，以unknown标注，不读取密钥配置补填。

PowerShell运行：
```powershell
$qualityPython = 'C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
& $qualityPython tools/quality/verify_item0015.py --record
& $qualityPython tools/quality/feedback.py compare item0009-owner_confirmed item0009-budget
& $qualityPython tools/quality/feedback.py submit item0009-owner_confirmed review.json
```

`data/quality/cases`保存不可覆盖的需求、来源捕获时间/哈希、模型执行类型/名称、规则/数据内容版本、数据库哈希、前后组、解释和参考来源缺失说明。`case <JSON文件>`导入相同契约的新样例，已有ID内容不同会拒绝；`seed`可重跑且不覆盖。修改推荐创建新ID。比较在当前官方数据/规则下独立复算，并拒绝跨版本混用。

真实评价者填写以下JSON再submit，不能用模型或程序评分代替人。四维键对应合法性、目标满足、解释准确性、可用性；result可为pass/fail/uncertain/not_evaluated，每项必须说明原因。程序校验不自动填写人工合法性评价。

```json
{"kind":"human_evaluation","reviewer":"实际评价者名称","reviewer_type":"human","ratings":{"legality":{"result":"not_evaluated","reason":"尚未人工核对"},"goal_satisfaction":{"result":"not_evaluated","reason":"尚未评价目标"},"explanation_accuracy":{"result":"not_evaluated","reason":"尚未逐条审核解释"},"usability":{"result":"not_evaluated","reason":"尚未评价可用性"}}}
```

用户接受或拒绝独立提交，decision为accepted/rejected，user与reason必须非空；以下仅是格式，不是用户意见：
```json
{"kind":"user_decision","decision":"rejected","user":"实际用户名称","reason":"填写实际拒绝原因"}
```

事件使用独立UUID文件追加，保存记录时间和对应样例内容哈希；重复提交保留多条历史，不覆盖意见。误填后追加纠正意见并在context说明旧事件ID；CLI只记录填写的身份，不验证真实身份。比较保留全部历史，不自动选最新评分、汇总胜率或推断用户决策。人工评价和用户决策当前均为0，未用合成测试补齐。自动测试只在临时目录使用合成反馈。

证据为artifacts/item-0015/verification.json和comparison.json：10组断言，五个历史后组独立合法性校验；代码功能通过不等于真实人工质量通过。前置ITEM-0009完成、ITEM-0014待评估；原验收①②缺真实人工意见/决策，③通过，1/3待验证。没有客户端或实战验证，曲线指标不是实测胜率。正式门禁未配置未执行。

回滚：仅移除本轮tools/quality、data/quality/cases新增五文件和artifacts/item-0015，以及路线/INDEX/STATE新增ITEM-0015段；有新用户反馈时先备份data/quality/events，不删除。登记册只恢复artifacts/item-0015/register-before.json中的ITEM-0015字段（通过core.update_item），不恢复整个登记册，避免覆盖并发修改。平台历史更新保留审计记录；不改0009、0014或DIY资料。
