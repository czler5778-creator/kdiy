# 数据基线（单一入口）

> 本文件是本项目「数据在哪、谁是权威、怎么重跑检查」的唯一入口。
> CARD-0051 写这份入口与三处指向，不改 `docs/DATA-CATALOG.md`、不改 `data/`。
> CARD-0068（DOC-01）补入 ④ 维护与巡检（`data_maintain.py`）；当时记作 GATES 第 11 项，属历史说明——GATES 口径现由 `tools/mechanics/gates.py` 生成，见 ③。
> CARD-0076（DOC-02b）把 ④ 的三子系统名与 ③ 的 GATES 口径改为正面断言；当时的 9 项计数属于历史读数。现行计数以生成的 `docs/GATES.md` 为准。

## ① 权威基线

- **当前权威卡池库**：`data/cards/official-679fc82d…`（主库）。
  出处：`docs/rules/数据库与备份保留规则-423.md`「官方卡池库」行——「主库 679fc82d、219 基线 cb01496e、218 抓取 e3a425eb、218 模式库 modes-950f2ab9」。
- **v218 回滚基线**：
  - 机制库回滚位：`data/mechanics/library-v218.sqlite3`（规则-423：「当前 + 回滚各 1，不自动归档」）。
    出处：`docs/rules/数据库与备份保留规则-423.md`「机制库」行。
  - 卡池侧 v218 对照库（已归档，保留以便回滚对照）：
    - `official-e3a425ebbb36040880c038f7378d09d7819eb72d1b6f2c6d85558663947397ed.sqlite3`（218 抓取），sha256 `a338f916be79c1bbd96b6fa058b06ac101e1a941c2c5f006c36b88c6903ee993`，5591040 bytes
    - `official-modes-950f2ab96cf6b86c532356602ecc9e1f7f727f62b3d34384b0b27bd8e5d821b1.sqlite3`（218 模式库），sha256 `fdda3685ed13440d4174f16812559fee575be0a864edabc3cdc8297ae17da67b`，5672960 bytes
- **2026-11-25 归档批次**：`artifacts/archive/2026-11-25-kdiy-data-retire/`。
  该批次 `manifest.jsonl` 共 3 行，`moved_at` 均为 `2026-11-25T17:58:53`，每行同时记录 `path`（原 `data/cards/…`）、`archive_path`、`bytes`、`sha256`、`sha256_before_move`（移动前后一致，可核对未被改写）。
  其中「219 基线」`official-cb01496e…sqlite3` 的 sha256 为 `b24c897db7624dde5e255180a6278a45068e164184f41c61574afc84ddb96168`（5570560 bytes）。
  结论：归档是**只移动不删除**，3 份历史库离开 `data/cards` 后只剩主库 1 份。

## ② 文档与计数的来源

- `docs/COUNTS.md`：由 `python -X utf8 tools/mechanics/current_counts.py` 生成，勿手改上方脚本段。
- `docs/DATA-CATALOG.md`：由 `python -X utf8 tools/mechanics/data_catalog.py --write` 生成。
  **本卡（CARD-0051）不改其正文**——手改会在下一次 `--write` 时被生成器覆盖；要补数据说明请写进本文件，再在 DATA-CATALOG 之外引用。
- `docs/rules/数据库与备份保留规则-423.md`：保留上限/归档口径；由 `python -X utf8 tools/mechanics/backup_retention.py` 检查，`--archive` 执行归档并写清单。

## ③ 门禁

- **重跑命令**：`python -X utf8 tools/mechanics/data_audit.py --check`（会刷新根目录的 `data-audit.json`）。
- **身份**：在 GATES 中的门名为 `data.integration`。
- **GATES 口径**：项数与结果以 `tools/mechanics/gates.py` 生成的 `docs/GATES.md` 为准；2026-11-26 最近一次生成读数为 **11/11 PASS**，不把此历史读数当实时结果。
- 触发口径：数据/归档发生变化后（如本次 2026-11-25 归档）应重跑本项，再重跑 `current_counts.py` 与本文件 ② 中列出的生成器。

## ④ 维护与巡检（`data_maintain.py`）

- **入口**：`tools/mechanics/data_maintain.py`；它在 GATES 中的门名为 `data.maintain`。
- **用法（唯一登记形式）**：`python -X utf8 tools/mechanics/data_maintain.py --repo-root <仓库根>`
  - 巡检非当前检出时必须显式给 `--repo-root`，不要依赖当前工作目录；在仓库根执行时等价形式为 `--repo-root .`。
- **产物**：`artifacts/data-maintain/report.json`（机器可读，按子系统给逐项结果与判据）。
- **红/绿判据**：
  - **绿**：退出码 `0`，且 `artifacts/data-maintain/report.json` 中三子系统 `data_audit` / `kdiy_baseline` / `data_retire` 逐项为通过——即 data/cards 权威库份数、data/mechanics 当前库与 v218 基线、artifacts/archive 清单与 sha256 全部对得上。
  - **红**：退出码非 `0`，`report.json` 至少一个子系统记为失败；此时以报告里的失败项与判据为准，逐项修，不许只看日志口吻就判绿。
  - 判定只认**退出码 + report.json**两处，不看人工印象。
- **三子系统（登记口径，名称即 report.json 的 subsystem 键）**：
  1. `data_audit` —— 数据审计：卡池库份数与内容审计（`data/cards/`，权威库只剩当前一份 `official-679fc82d…`）与机制库当前库（`data/mechanics/`）。
  2. `kdiy_baseline` —— kDIY 基线对账：机制库 v218 回滚位与卡池侧 v218 对照库的基线一致性（见本文件 ①）。
  3. `data_retire` —— 退役归档：`artifacts/archive/`（归档清单 `manifest.jsonl` 的 sha256 对账，见本文件 ①）。
- **触发口径**：数据/归档发生变动后，先跑本项（门名 `data.maintain`），再跑 `data_audit.py`（门名 `data_audit`）与 ② 中的生成器，最后用 `tools/mechanics/gates.py` 复核门禁计数。

**证据边界**：巡检入口在真实仓库调用独立的 `data_audit.py`、`kdiy_baseline.py`、`data_retire.py`；`report.json` 逐项记录命令和退出码。报告的 `ok=true` 只表示这些脚本退出码均为 0，业务语义仍以各脚本的检查范围为限。

## ⑤ 证据与边界（必读）

已核对（本卡实际读过）：

- `artifacts/archive/2026-11-25-kdiy-data-retire/manifest.jsonl`（3 行，字段与 sha256 如上）。
- `docs/rules/数据库与备份保留规则-423.md`（主库/回滚口径来源）。
- `docs/COUNTS.md`（现役计数：official_cards 1646、clauses 3952、features 3952、combinations 13、relations 391、bindings 6864、rules compile 1646/0/0）。

历史 CARD-0076 工作区当时未核对（以下为历史边界，现行状态以真实仓库重跑为准）：

- `docs/COUNTS.md` 的数字未在本卡重跑生成器，只按文件现值引用；
- `data/cards/` 实际文件清单与「只剩 1 份 sqlite」未在本工作区 `ls` 到（工作区顶层只有 `docs/`），依据是归档 manifest 的 3 条 moved 记录 + 本卡验收条款；
- `tools/mechanics/data_audit.py` 的门名 `data_audit`（历史记作第 10 项）与脚本参数（如是否有 `--write`）未实读源码，来自本卡验收条款；
- `data/mechanics/library-v218.sqlite3` 未在本工作区实数，来自规则-423 表格表述。
- **CARD-0068 / CARD-0076 相关未核对项**：`tools/mechanics/data_maintain.py`、`tools/mechanics/gates.py` 未在本工作区实读——本工作区无 `tools/`、无 `data/`、无 `artifacts/`；其 `--repo-root` 参数、红/绿判据按 CARD-0068 验收条款登记，三子系统名按 CARD-0076 验收条款正面登记为 `data_audit` / `kdiy_baseline` / `data_retire`，GATES「9 项 9 PASS」按 CARD-0076 验收条款登记并以 `gates.py` 输出复核；`artifacts/data-maintain/report.json` 同样未在本工作区存在。

复核命令（交验收者）：

```
python -X utf8 tools/mechanics/data_audit.py --check    # 门名 data.integration；刷新 data-audit.json
python -X utf8 tools/mechanics/data_maintain.py --help  # 门名 data.maintain：读实际参数与子系统名
python -X utf8 tools/mechanics/data_maintain.py --repo-root .   # 门名 data.maintain：维护巡检（exit 0 为绿）
python -X utf8 tools/mechanics/gates.py                 # GATES 口径来源；运行前确认生成文件写入范围
python -X utf8 tools/mechanics/current_counts.py        # 重算 docs/COUNTS.md 计数
python -X utf8 tools/mechanics/backup_retention.py      # 保留上限检查（超限 exit 1）
```

## ⑥ 2026-11-26 巡检验收修复

- 查过既有 `tools/mechanics/data_audit.py`、`kdiy_baseline.py`、`data_retire.py` 和 `data_maintain.py` 的三种同名内置子命令。真实项目的巡检现在直接执行前三个独立脚本；小型自测夹具仍复用内置子命令。缺正式脚本时必须判红，不得回退报绿。
- 独立基线复核为 post-archive `4/4 PASS`；归档目标为 0。历史 `data/cards/README.md` 已明确旧数据库是归档版本，退役报告的 `authority_conflicts` 由 1 降为 0。
- `data_maintain.py --selftest` 通过；`gates.py --write` 重生成后为 11/11 PASS。`artifacts/data-maintain/report.json` 中三条 `cmd` 均指向独立脚本，退出码均为 0。
- 回滚：恢复 `data_maintain.py` 的旧 `build_specs/orchestrate`、本文件与 `data/cards/README.md` 原文，再运行生成器；权威 SQLite/JSON 未改动。

## ⑦ 现役版本包、依赖影响与玩家反馈（2026-11-26）

- `data/provenance/current-bundle.json` 绑定现役 release、官方数据库、规则档、机制库、逐卡语义、裁定、校验报告和 CKB 共 **26 个文件**的 SHA256。`tools/card_data/version_bundle.py --check` 只读核对；全部相关派生层重建并复核后才用 `--write` 更新清单。玩家网页服务启动时调用同一核对，混版即拒绝启动。现有 `upgrade_release.py` 仍负责数据升级与备份/回滚；此清单是最终就绪闸，单次原子切换由 ⑧ 的激活指针负责。
- [核心数据链](DATA-FLOW.md) 由 `tools/mechanics/data_impact.py --write` 生成；`--changed official-db` 等命令列出已登记的直接/传递重建影响。完整 40 类数据和权威仍看 `DATA-CATALOG.md`。
- `data/feedback/battle-feedback.json` 是玩家报告的实战反馈账。网页按学习案例修订、release、模式和卡组哈希追加记录；不从程序模拟生成，也不自动宣称胜率或把 ITEM-0013/0016 置为完成。人工评价继续用既有学习案例四维评价与 `record_evaluation.py`；真实样本仍需玩家提供。

## ⑧ 版本切换与回滚（staged release，2026-11-26 晚）

- **唯一激活指针**：`data/provenance/active.json`。有它时 `tools/provenance/layout.py` 把全部层路径解析到
  `artifacts/releases/generations/<id>/`；没有它时退回仓库物理层。当前**没有指针**，所以现役仍是物理层 v219。
- **入口**：`python -X utf8 tools/card_data/staged_release.py`（plan／stage／verify／publish／rollback／recover／status／probes）。
- **口径**：
  1. `stage` 只写隔离根（默认 `artifacts/releases/staging/<版本>-<时间>`），按 release 快照重建
     官方库／上下文／规则档／校验报告／consumer → 逐卡语义（须按 SHA 提供该期在线卡表快照，不能由卡池补丁推导）
     → 机制库 → CKB（含来源元数据） → 版本包；随后在隔离根里跑全部消费入口
     （版本包／引擎目录／机制库／CKB 查询／玩家服务启动／状态页）。
  2. 全部通过才装配 generation：逐文件 SHA256 写入 `generation.json`，目录整体原子改名；**此步不发布**。
  3. `publish` 只做"原子替换 `active.json`"这一件事；旧层与旧 generation 原样保留。
  4. `rollback` 可回到上一个 generation 或物理层，可重复执行（`--to previous` 回滚完成后幂等）；
     `recover` 按"指针是否已切"收口中断：未生效只撤日志，已生效补做发布后校验。
- **发布后必做**（本机制不做）：登记 `domain.PINS_BY_VERSION`、重跑两把尺与门禁、重生成
  `data_catalog`／`current_page`／交付清单与 L4 记录。未登记锚点时 `domain.invariants` 会红——有意的 fail-closed。
- **演练**：`python -X utf8 tools/card_data/staged_release_drill.py`（独立临时根；报告落
  `artifacts/releases/drills/<时间>/`）。演练不写生产 `data/`、`artifacts/kb` 或 `active.json`；
  2026-11-26 最近一次为 79/79 PASS，见 `artifacts/releases/drills/20261126T130526Z/report.json`。
