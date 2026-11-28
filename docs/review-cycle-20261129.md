# 理论评审短循环 · 2026-11-29

## 最新补强：卡组威胁候选

全池抽查发现原规则仍把“本单位受伤”“对战伤害翻倍”和“消灭敌方单位后”的条件算作解场候选。现要求在同一效果子句里找到对单位/目标的明确伤害、消灭或控制动作，并排除己方自伤、被动伤害和纯倍率；空军/宽场等标签只从已确认的动作子句提取。主角色为 removal 的全池候选由 227 缩至 172，这是文本筛选结果，不代表 55 张实际无解场能力。候选仍不证明目标在特定局面合法。

定向单测 69/69；最新包 `dist/portable/kdiy-portable-20261129-theory-review-v3.zip` 包内自检通过，1338 文件、12,503,732 字节，SHA-256 `fada05fb9d1078c949574a3d0ff8a378605e600f7d875154099a91a700b1c569`。真实 HTTP `/api/deck/review` 示例仍为 39 张、4 张部分估值、低置信，地面和宽场各 1 张候选。此补强不改占模派生数据；下方 v2 包为前一阶段存档。浏览器 UI 未改，上一阶段 Edge 探针仍为本轮的 UI 证据。

## 最新结果（续轮）

在第一轮基础上发现并修正两类误读：`1st_airborne`、`2e_brigade` 的“若具有动员”是条件，不是授予关键词；`heinkel_he_59` 观察友方晋升，本卡不执行晋升。两处误读均同步修正单卡点数与元效果语义；`heinkel_he_59` 的其他抽牌/指挥点效果保留。另把 8 张仅有通用 `legacy_named_card_prior` 的卡标为部分估值，隐藏完整理论分数与档位，使卡组均值和换卡候选弃权。`27_fsiliers` 的元效果由“获得指挥点”改为未校准的手牌入手减费；`persian_corridor` 由“召唤”改为未校准的亡计授予。没有为这 8 张硬填新分数。

以写前 `occupancy-before.json` 为基线重跑：1646 卡，50 张特效点数、4 张元效果直接改变；预算联动后 340 张记录、50 张档位变化，结构错误 0。最新 99 张部分估值、1061 张含假设、486 张已拆解；8 张 legacy 均在部分估值中。`diff-all.json` SHA-256 `1d94249718a719ab7ce0628b3cf6c87d92107a452fd44c1073687746d9aba8ef`；新占模 SHA-256 `6e7ca98720181c0fa6cb9d4011ceebd950069123605e27b33d22f664d0e8b97f`，评审索引 SHA-256 `ce81aba88ba73dc81d4afcb4f5243711349f183c0d4416e73004535bc5c28c3f`。

验证：定向单测 68/68、桌面自测 54/54、`theory_consistency` 1646 卡 0 错、`theory_audit` 缺失原因/假设标签均 0、`review_readiness --check` 通过；真实 API 中两张条件卡的特效点数为 1.5/2.0，晋升观察者为 3.5，两张 legacy 的完整分数为 `null`；示例 39 张卡组含 4 张部分估值、低置信，地面与宽场各 1 张候选。CZLH Edge UI 探针 `artifacts/kdiy-ui/review-cycle-20261129-v2/` 为 `ok=true`、控制台错误 0。新包 `dist/portable/kdiy-portable-20261129-theory-review-v2.zip`：1338 文件、12,503,278 字节，SHA-256 `ceb3650e45cb3b1570f42abd17c53030eb4ea95df9f4dfdbdb955f0989ad334d`，包内检查通过。未执行本轮模拟器全量套件；人工准确率仍未知。

## 第一轮记录

本轮按官方 v219 卡文和现有派生数据，修正两处可复用错误；不改官方数据库或 L1 档案。

1. 卡组威胁矩阵不再把所有主角色为 removal 的卡直接算成“地面通用去除”。要求卡文有明确单位/敌方目标去除动作；总部伤害、友方自伤和无目标的倍率效果不列入。示例 39 张卡组地面答案 7→1，状态为“有候选答案”，仍未证明完整局面合法性。
2. 47 张 `choice` 卡的灵活性原由模板和 `choice_premium` 各计一次。现只由后者计价，保留已有卡文效果补值。`5th_rangers` 特效点数 10→9、`shore_bombardment` 7→6。单卡状态仍为含假设，抉择分支本身尚未完整定价。

写前备份与全池差异：`D:\项目\CZLH\docs\evidence\2026-11-29-kdiy-review-cycle\`；旧占模 SHA-256 `a75097e8cd5112edf1c8bd277f6080fd84988eba96b7eb8f7f60e46814ac825a`，`diff-final.json` SHA-256 `5f4e2fd065ca3922efd11d4f9bd706e3d4c54b483f63993e5e2d80bdbd83c860`。1646 卡中 47 张特效点数直接改变，同组预算联动后 335 张记录、48 张档位变化；元效果清单不变。生成器现固定 LF 换行，避免 Windows 产生整份 JSON 的虚假差异；语义差异记录仍以上述 diff 为准。新占模 SHA-256 `384caba8249115c5dd28f4f4d4988c2cab12507803138edbc2b7fa0fb1790b85`，评审索引 SHA-256 `f7300b4507b0080346c0b3a83ffad5ce84ff722a406b8825b56486ef65e1c507`。

验证：`theory_iteration` 当前快照 1646 卡差异 0、结构错误 0；`theory_consistency` 0 错，`theory_audit` 为 91 部分、1069 含假设、8 张 legacy 仍待复核；定向单测 27/27、桌面自测 54/54。真实 `/api/card/review` 两张正例为 9.0/6.0，`/api/deck/review` 地面和宽场各 1 张候选。CZLH UI 探针 `artifacts/kdiy-ui/review-cycle-20261129/` 为 `ok=true`、控制台错误 0。新包 `dist/portable/kdiy-portable-20261129-review-cycle1.zip`：1338 文件、12,499,206 字节，SHA-256 `da4179635c4406f1f950c79a168a335d6e4218ab7d994434c8b0384b2b8fe8c4`，包内检查通过。本轮未跑耗时的模拟器全量套件；不能把这些验证解释成人工准确率。

下一轮基于当前审计：`grant_keyword` 58、`promote` 47 为高频含假设模板；8 张 legacy 与 91 张部分估值仍需证据化处理。先找共性错误，再重跑全池，不以减少 partial 数量本身作为质量目标。
