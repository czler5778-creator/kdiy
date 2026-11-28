# 官方卡牌数据库 · ITEM-0003

2026-10-02所有者确认调整①为来源/使用条件调查、版本及ID对照、明确未证实项和社区备用策略；登记册按新口径完成3/3。权威口径data/cards/item0003-acceptance.json，汇总重跑tools/card_data/verify_item0003.py。目标应用许可、固定更新周期和长期ID承诺仍未证实；完成不意味着这些事项已获确认，不解除推荐视图限制。

## 2026-10-02 复验新增版本

完整字段与模式数据库：`official-modes-950f2ab96cf6b86c532356602ecc9e1f7f727f62b3d34384b0b27bd8e5d821b1.sqlite3`。
原始数据库继续保留，以下历史 NULL 模式说明仅针对原始版本。新版本不替换现有消费者绑定的数据库。

`cards.mode_availability` 为 JSON：`standard`/`classic` 表示单卡构筑资格。基于官方可构筑ID集合和预备状态，954张两模式可用、563张仅经典、129张衍生两模式均不可构筑。经典卡组入口仍要求至少一张预备卡；国家、副本、流亡等组合约束另由规则模块校验。其他模式未核实，不推定可用。

`mode_versions` 保存原始库版本与哈希、规则版本与哈希、来源清单哈希和语义；新内容版本绑定以上元数据及全部模式映射。其余字段及原文保持不变，未知费用/攻防/文本仍为NULL；许可未确认，推荐视图仍为空。

重跑：`& $cardPython tools/card_data/mode_database.py verify`（运行时路径见下文），内部先重建验证ITEM-0005官方来源规则，再逐条重算并比对SQLite。证据 `artifacts/item-0003/mode-verification.json`。重建用 `build`，拒绝覆盖已有版本；先在项目副本移开该新增文件，原始库和规则证据必须保留。

本轮全部数据库证据和登记册结论复核：`& $cardPython tools/card_data/verify_item0003.py`，汇总读数 `artifacts/item-0003/recheck-verification.json`；许可缺口属于未验证项，不会由机器断言转为获准。

ITEM-0003 当时使用的历史数据库（现已归档）：`official-e3a425ebbb36040880c038f7378d09d7819eb72d1b6f2c6d85558663947397ed.sqlite3`。当前权威库以 `docs/DATA-BASELINE.md` ① 为准。
源快照、请求和哈希位于 `artifacts/item-0003`；数据库可离线重建。仅采集公开文本 JSON，没有下载卡面，也没有读取同目录 DIY 资料。

用户已指定KARDS Decker图鉴（https://1939.kardsdecker.com/collection）作为官方渠道不可用时优先考虑的社区备用来源。已有独立快照/候选库与官方逐字段对照；切换前需核对版本、ID与字段差异，社区补零/空值不得冒充官方原值。该偏好不解除目标应用许可未确认状态，本次没有切换数据输入。

官方构筑器 `https://www.kards.com/decks/deck-builder` 的公开前端使用 `https://herokuapi.kards.com/graphql`。本次列表开启预备、衍生与流亡查询，收录 1,646 个唯一 `cardId`。这是该接口的全量响应，不保证包含客户端所有特殊实体。总部信息单独保存到 `nations` 表及 `official-context.json`，不混入普通卡牌。

版本上下文：218 / `v53 - Ring of fire`。SHA-256 内容版本包含卡牌原文和官方上下文；版本 218 显式查询的完整复核见 `artifacts/item-0003/version-audit.json`。抓取日期不等于游戏发布日期；未核实发布日期、固定同步频率或接口 SLA。

表 `cards` 保存中英文名称、国家、类型、稀有度、部署费用、行动费用、攻击、防御、中文效果、原始关键词属性、系列、预备状态、官方 `cardId`、`importId`、内部数字节点 ID、来源及完整多语言原始 JSON。`cardId` 用于项目身份，`importId` 留给卡组代码模块；数字节点 ID 不作为跨版本身份。关键词保留原始属性，不臆造中文解析规则。

缺失值为 SQL `NULL`，`missing_fields` 明确列出缺失列。指令和反制的攻防、行动费等官方未提供值，不补零；官方未给出的效果、属性也不补空字符串或空数组。模式可用性全部为 `NULL`。预备状态并非完整的逐模式合法性规则。

官方身份已核实，但目标应用许可及逐模式规则未完成核实。`recommendation_cards` 视图当前返回零行；后续开发不得绕过这个未验收状态，将该数据库宣称为已可用于生产推荐。社区 API 仅作对照，不作为官方数据库输入。

运行（PowerShell；无需安装包）：

```powershell
$cardPython = 'C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
& $cardPython tools/card_data/official_database.py verify --snapshot artifacts/item-0003/official-snapshot-2026-10-02 --community artifacts/item-0003/snapshot-2026-10-02
& $cardPython tools/card_data/version_audit.py verify
```

离线重建：把主数据库复制到明确的备份位置，再移开该文件，运行同参数的 `official_database.py build`；程序拒绝覆盖已有版本。可在项目副本中重建，避免改动原数据库。新抓取使用 `fetch_official.py --snapshot <新目录>`；目前官方上下文和版本复核脚本绑定本次证据，更新时必须同时重新采集官方页面上下文并调整显式版本，不能仅抓新列表后沿用旧上下文。自动维护闭环属于 ITEM-0014，尚未实现。

许可依据：[官方 Community License](https://support.kards.com/hc/en-us/articles/360027838532-KARDS-Community-License)。其中第 2、3、4、5、6 节分别涉及商业用途、游戏/应用、第三方内容、商标和声明要求。本次没有证据证明该许可覆盖目标 AI 工具，也没有书面授权证据。公开可查询不等于获准再发布；保留本地研究数据，不执行发布。贡献者许可只适用于 KCP 成员，不能推定本项目具备资格。
