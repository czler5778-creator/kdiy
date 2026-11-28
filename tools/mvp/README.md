# ITEM-0001 顶层交付复验

ITEM-0012当前专项入口为 bundled Python运行 `tools/mvp/verify_item0012.py --record`，仅更新0012。121专项/64构筑/13实际Edge断言通过，仍2/3待验证；取胜路线语义与策略质量未验。本地贪心失败后会执行精确资源搜索，成功见证再次完整校验；无解给资源冲突读数，部分未知收藏保持信息不足。不证明自然语言策略目标无解。已有卡牌服务需重启加载build.py。旧record_build.py不再回写0012；后文贪心失败限制为历史。详细依据及回滚见docs/tasks/2026-10-02-ITEM-0012-从零构筑专项.md。

从零构筑现有独立“构筑目标”栏，可描述打法、配合和偏好（最多2000字符）。点击“使用所选 AI 从零构筑”会发送该描述，修正时保留；修改目标后旧卡组代码清除。快速生成只按费用风格，未执行自然语言策略。已打开页面请刷新；本轮64构筑断言/13浏览器断言通过，详情docs/tasks/2026-10-02-从零构筑目标栏.md。

本地已有卡组修改MVP完整流程通过，顶层2/2完成：完整用户流程、子项逐条证据及范围确认通过；非阻塞子项ITEM-0017完整机制与时序仍2/3。0002至0009完成；顶层不把索引完整当作语义完整。运行本机Python执行 `tools/mvp/verify_epic.py --rerun --record` 重跑10条离线/本地命令并复核已授权真实AI保存响应。`verify_delivery.py --record` 和 `record_delivery.py` 仅汇总记录0001，不再重写已完成子项。证据artifacts/item-0001/verification-summary.json、child-acceptance-matrix.json、epic-rerun.json；文件依据、限制和回滚见docs/tasks/2026-10-02-ITEM-0001-MVP执行.md“顶层收尾”。以下更早轮次未配置/0/2描述属历史，以本段为准。

# 本地 KARDS 换卡原型

DeepSeek官方API修复：V4.1 Flash使用模型ID deepseek-flash；官方主机请求使用非思考JSON输出、最多4096输出token及120秒等待（其他服务45秒），HTTP错误显示状态与处理提示。依据https://api-docs.deepseek.com/updates/及官方Chat Completions文档。重跑test_provider_diagnostics.py核对状态提示与参数。真实生成可用性用分阶段探测核对：`& $mvpPython tools/planning/probe_live_model.py --full --repeat 3`（A只读/models、B最小生成、C最小生成+JSON模式、D主人确认德国样例完整换卡），读数写入artifacts/item-0002/live-model-stages.json；密钥不输出、不写入、不哈希。2026-10-02实测A/B/C均HTTP 200，D 3/3次返回通过程序校验且可再导入的方案，最快1.46秒；此前超时的live-model-probe.json保留为历史证据。

2026-10-02 ITEM-0010新增“从零构筑”：选主盟国、三种费用风格、核心最低副本JSON，沿用上方模式及收藏预算JSON。可使用本地构筑，或使用所选模型生成完整卡组与路线，最多三次规则/核心/预算校验修正。风格为 aggro（费用目标2）、balanced（4）、control（6），仅启发式；模型路线与实战质量未验。收藏手工修改纠错，仅随请求存在于内存。显示完整卡组、缺卡和万能牌成本来源、校验、建议及替代JSON，合法代码可复制；不调用游戏账号接口、不合成。core例：[{"card_id":"102_grenadier","count":4}]。仅owned_only可不提供预算；craft必须明确inventory、inventory_complete及wildcards，未给信息不补零。

重跑：使用下列$mvpPython运行tools/mvp/record_build.py，重跑59构筑断言及11实际浏览器断言并回写0010/0011/0012；单独运行test_build.py，或Node test_build_browser.cjs。测试端口18768/18769须空闲，受控HTTP不代表真实AI。记录与回滚见docs/tasks/2026-10-02-ITEM-0010-从零构筑.md；证据artifacts/item-0010。/api/build接收main、ally、mode、style、core、constraints；/api/build-ai额外接收model_id。贪心失败不证明全局无解；AI当前需合法本地种子，种子搜索失败时未调用模型。

ITEM-0007专项重跑：同下方Python执行tools/mvp/verify_item0007.py（--record仅回写0007）。9项断言、17次受控HTTP调用覆盖结构契约、未知ID、非法JSON修正与三次上限、503、超时注入、无非零换卡证明和合法原组保留。已收到但不可解析的模型JSON会反馈修正，网络异常直接返回service_error。实际提供商联调仍未通过；详见docs/tasks/2026-10-02-ITEM-0007-AI换卡.md。

2026-10-02用户要求配置并记忆：卡牌页“模型 API 设置”可添加、编辑、删除多个服务。点击保存后，配置与密钥由Windows当前用户DPAPI加密写入platform/local/model-profiles.dpapi，服务重启自动恢复；编辑密钥留空保留，删除会持久生效。密钥不回显、不写浏览器存储。下文“仅内存/停止清除”为此前行为，以此段为准。真实服务仍须用户填写完整API地址、模型ID与密钥；未把ChatGPT与DeepSeek意向视为已配置。测试可设置KARDS_MODEL_STORAGE=memory隔离生产配置。重跑test_model_memory.py验证加密与重启恢复，Windows用户加密需在正常用户环境执行。

这是面向玩家的卡牌网页，入口http://127.0.0.1:8767，源码tools/mvp/web。协作系统网页在collab-system/platform，用于任务管理；两者功能与模型配置独立。以下模型API设置均指卡牌网页。

用户已确认本地网页、标准/经典、稀有度万能牌预算。仅官方版本218；不读取DIY文件，不合成卡牌、不登录游戏。研究原型不表示数据已获公开应用授权。

2026-10-02新增网页多模型配置：在“模型 API 设置”填写显示名称、完整API地址、模型名和密钥，保存后可继续添加其他模型。在下拉框中选择本次换卡服务；支持编辑及删除，编辑密钥留空保留旧密钥。当前支持兼容Chat Completions并支持JSON response_format的接口，其他原生协议尚未接入。密钥只保存在本地后端内存，不写文件或浏览器存储、不回显，停止服务后清除；环境变量模型可作为启动默认项。模型API重定向会拒绝，避免将密钥转发到其他地址。切换模型会清除待接受方案。每次生成使用所选的一个模型，尚无多模型同时协作或自动切换。

新增重跑：同下方Python运行 `tools/mvp/test_models.py`。4组模型配置断言、12项浏览器断言通过，浏览器包含4次受控模型HTTP调用；不是实际提供商质量验收。网页配置后无需为每个模型重启服务。

PowerShell启动：

```powershell
$mvpPython = 'C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
# 可配置兼容 Chat Completions 的模型服务；不要把真实密钥写进项目文件
$env:KARDS_AI_URL = 'https://你的服务地址/v1/chat/completions'
$env:KARDS_AI_MODEL = '你的模型名'
# KARDS_AI_KEY 通过本地环境设置
& $mvpPython tools/mvp/server.py
```

打开 http://127.0.0.1:8767 。未配置模型时仍可导入、诊断与导出，生成方案会明确报告未配置。接口必须支持JSON response_format；超时45秒，校验修正最多3次，不自动切换模型。模型配置按上文加密保存；玩家收藏仅页面使用，可显式下载JSON后主动重导保存；目标不自动保存。模型接收目标、卡组、约束和候选卡效果。关闭终端结束服务。服务绑定127.0.0.1并拒绝不同Host/Origin。

导入 → 选择模式/输入目标与JSON收藏约束 → 锁定核心 → 生成 → 审阅真实效果、模型理由、缺卡和预算 → 接受或拒绝 → 复制代码。只接受合法原卡组，暂不支持修复原本违法的卡组。模型返回空换卡仅说明未给方案，不证明无解。解释未做全卡语义审核；已提供基于官方费用和类型的起手/打法启发式及经过校验的逐缺卡自有替代。

离线重跑：

```powershell
& $mvpPython tools/mvp/test_engine.py
& 'C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' tools/mvp/test_browser.cjs
& $mvpPython tools/deck_rules/test_validator.py
```

浏览器测试使用已安装Edge和临时受控模型端点，不用真实密钥、不发送实际AI请求；固定端口18766/18767须空闲，结束会关闭测试子进程。运行环境依赖路径为本机路径。原型无额外包安装；浏览器测试需要已配置运行时Playwright。官方在线探测：同Node运行 `tools/mvp/probe_official.cjs`，是只读探测，不保存卡组。失败证据保留，不将离线函数测试当在线接受证据。

代码格式来自保存的官方构筑器源文件 `artifacts/item-0003/official-3653-8778751a5604d231.js`：`%%主国盟国|单张ID串;双张ID串;三张ID串;四张ID串`；每ID两字符，盟国10编码为a，纯主国代码以另一个合法国家填必需盟国头，无实际盟国牌时本地解析归一为null。总部从官方国家上下文推导，普通卡必须39张。模型响应只允许 changes 中 remove_id、add_id、count、reason；服务器补全名称效果并生成代码。完整39张逐一经规则模块校验。

诊断曲线按官方部署费；抽牌/解场标签来自带匹配原文的中文正则，漏标与条件不确定性显式提示。上手概率为39张中均匀抽4张，无换牌/额外抽牌假设。候选筛选仅为单张可加入预筛，完整组合、重复上限和合成费用仍以最终程序校验为准。指标不表示胜率或满足目标。

2026-10-02再次验收新增：可追溯诊断与候选说明、卡组对应的低费起手/打法提示、逐缺卡自有替代及完整方案再次校验；零换卡上限/全部副本锁定可证明非零换卡不可行并跳过模型。建议均标为启发式，替代不保证效果等价，空模型输出仍不证明全局无解。建议仅依据部署费和类型，不包含完整策略搜索。

纯主国代码现使用不同国家作为必需的盟国头（非英国默认英国，英国默认德国），防止官方网页对同国头重复计数。没有实际盟国牌的导入头归一为 `ally=null`，因此未使用的盟国声明会规范化，候选只限主国；不会自动增加盟国牌。当前界面尚不支持为纯主国卡组另选一个盟国以扩大候选。标准前后及经典样例在真实官方网页均为40/40，ID与39副本匹配；不声称游戏客户端接受已验证。

当前完整重跑：test_models.py（4组）、test_engine.py（12组）、test_browser.cjs（19断言/11受控HTTP调用），再运行 `verify_official_import.py --builder-offline`（3份实际官方网页导入证据）、`verify_delivery.py`（汇总与当前文件哈希）。加 `--record` 回写登记册。原 `record_delivery.py` 现转到同一汇总入口，避免旧脚本覆盖新用户确认及验证结论。官方在线重新采集用probe_official.cjs；需可联网的执行环境。

用户确认样例在artifacts/item-0001/owner-confirmed-request.json：39张德国卡，核心102_grenadier全4副本锁定、最多换3张、改善前期。受控验证方案换1张，低费副本16→17，平均部署费2.590→2.487；这是指标与流程证据，真实AI服务尚待网页配置及联调。

本次增量回滚：关闭8767服务，按 `artifacts/item-0001/verify-2026-10-02-before` 文件备份恢复engine.py/server.py/app.js/index.html/test_engine.py/test_browser.cjs及旧记录入口；移除新增analysis.py、verify_official_import.py、verify_delivery.py，并通过API恢复verify-register-before.json对应工作项。详见执行记录；不覆盖其他会话后来的修改。没有Git仓库，不能使用git reset。保留原卡牌数据库、规则、机制库及DIY资料。

ITEM-0011：页面“玩家收藏与合成预算”支持手工编辑和主动选择授权JSON文件，数量纠错后点击应用并重新导入卡组。收藏仅在当前页面使用，下载文件保存，下次主动选择恢复；不自动写浏览器存储或服务端收藏文件。格式schema_version=1、game_version=218，inventory为官方cardId到非负整数，inventory_complete为布尔值，inventory_policy为owned_only/craft；craft的wildcards按稀有度输入，未填写预算为未知。成本采用保存的官方规则快照并显示来源/版本/核实时间。查看缺卡需先导入卡组。修改收藏后请重新应用。

重跑：bundled Python运行tools/mvp/test_collection.py，bundled Node运行tools/mvp/test_collection.cjs，再用Python运行tools/mvp/verify_collection.py（--record回写ITEM-0011）。测试占用18768端口，收藏文件为测试样例，不读取玩家文件或生产模型配置。详细证据/回滚见docs/tasks/2026-10-02-ITEM-0011-收藏成本.md。已运行中的旧服务需重启卡牌服务才能加载新增API。

ITEM-0007专项复验：bundled Python运行 tools/mvp/verify_item0007.py --live --record。--live使用首个本机加密保存模型配置，可能产生API费用；未配置或解密不可用明确失败。不加--live仅验证9项受控断言/17次HTTP调用，不能声称本轮真实AI通过。当前真实DeepSeek合法换卡、完整规则校验和代码内容往返通过，登记册3/3完成。解释质量未审核，正式门禁未配置未执行。通用适配器超时45秒，DeepSeek120秒，最多3次校验修正；详见专项执行记录。
# ITEM-0009 专项验收

运行 `tools/mvp/verify_item0009.py --record` 重跑受控回归并仅回写0009（2/3）；完整复验使用 `--live --record`，仅选择本机保存的api.deepseek.com的DeepSeek配置，执行德国样例、合成充分库存、1张Standard预算、0上限及全锁定五种HTTP导入/推荐/独立校验/导出再导入。2026-10-02所有者明确授权后五例通过，0009完成3/3。真实调用可能产生API费用且结果可变；后两例不调用模型。证据artifacts/item-0009/verification.json、live-cases.json，限制与回滚见docs/tasks/2026-10-02-ITEM-0009-端到端验收.md。
