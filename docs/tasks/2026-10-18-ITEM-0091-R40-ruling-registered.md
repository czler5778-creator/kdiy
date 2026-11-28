# ITEM-0091 轮 146（裁定 R40 机读登记：所有者原话入库并校验）

日期：2026-10-18 · R1–R9 · goal 轮次 26

## 1. 本轮事项（上轮登记的未完成点）

轮 145 把所有者裁定原文落到了实现 assumption 与任务文档，但**尚未机读登记**进 ITEM-0017 裁定库。
本轮按该库流程完成登记与验证：

- `artifacts/sim/owner-rulings-20261008/rulings.json` 追加
  `R40-german-tank-weight-by-cost`（`basis_kind=owner_ruling_official`、`treated_as_official=true`、
  `owner_answer_verbatim` 逐字＝「德国轻型坦克是花费1-3k的坦克，中或重型是4k及以上」）；
- `tools/mechanics/current_rules.py` 的 TOPICS 增加 `R40: ['develop','random','target']`
  （缺映射时 builder 会 ValueError 故障关闭——已按此机制补齐）；
- 运行 `python -X utf8 tools/mechanics/current_rules.py verify`：
  **PASS，裁定 33 条**（含 R40），当前缺口组 2／子项 2 **未新增未决项**；生成物
  `data/mechanics/current-rules-v218.json` 与 `data/mechanics/当前机制裁定.md` 随 verify 重建，
  源哈希已含 rulings.json 新 sha256；
- `docs/tasks/2026-10-08-ITEM-0017-当前裁定知识视图.md` 追加「增补：裁定 R40 机读登记」小节（不动历史原文）；
- 新增 `tools/sim/test_sim_r40_ruling_registered.py` **3 项零跳过**：库中原话逐字一致＋authority 字段、
  current-rules 视图含 R40 且源哈希与库文件一致（漂移即红）、实现口径与裁定一致（轻型 1–3／中重 ≥4）。

## 2. 两把尺

| 尺 | 轮前 → 轮后 |
|---|---|
| 编译 complete／partial／unmatched | 1351／24／178 **不变**（本轮为登记与校验，不动模板集合） |
| 执行 行数／打出即结算／部署／授予 | 1380／371／217／15 **均不变** |

## 3. 收尾（R5 唯一权威）

- 套件 **270**／用例 **3,313**／零跳过／`passed=true`
- `source_unchanged=true`（`tools/sim/*.py` 源码哈希 `df331a88fcbda3e0fefc77b7105db6327a65cf736ca9ae4fd9ee92bef24af0d2`）
- 门禁 **8/8 PASS**、回执 exit=0（行数 1380／打出即结算 371／未接线 395／授予 15／部署 217）
- 全量墙钟 **223.0s**，**首跑即绿**；轮钟 round 146

## 4. 裁定编号口径（如实）

模拟器内代码注释沿用「R31」作为同一原话的旧称；**裁定库正式编号为 R40**（库内既有 R1–R39 占用，
R40 为下一个可用号）。两者指同一条所有者原话，`effects_develop_weight.ASSUMPTION` 已指向 R31，
本轮登记条目 id 为 `R40-german-tank-weight-by-cost`；测试同时核对原话与实现口径，避免编号口径漂移。

## 5. 下一步

W-05 仅剩 `ki61ii_tony`（语义待官方依据/所有者裁定）；W-04 待所有者裁定；
观察者/静态规则余量（`savoia_cavalleria`「也算作是坦克」需先列类型消费者再动共享层）、W-01 `p40_kittyhawk`。
