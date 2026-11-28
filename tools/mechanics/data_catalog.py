# -*- coding: utf-8 -*-
"""数据目录（ITEM-0097「唯一入口」）：AI 不必知道去哪读，先问目录。

所有者 2026-10-26 的需求原话：**不要一个数据因为未被收录／AI 不知道去哪读取／AI 不读取，
而产生不同 AI 对同一问题反复询问**。

本工具把"项目里有哪些数据、权威是哪份、怎么读、怎么再生成、对应哪类问题"做成一张**唯一入口**：
  · `data/CATALOG.json`        —— 机器可读（AI/程序都从这里查）
  · `docs/DATA-CATALOG.md`     —— 人可读（问题域 → 先读哪个 → 读取命令）

用法：
  python -X utf8 tools/mechanics/data_catalog.py --query 组合      # 回答"组合"该读哪
  python -X utf8 tools/mechanics/data_catalog.py --query 时序
  python -X utf8 tools/mechanics/data_catalog.py --write           # 重建两份目录
  python -X utf8 tools/mechanics/data_catalog.py                   # 校验（路径存在/字段完整/未陈旧）

规矩（写进 AGENTS.md 与本模块 requires 字段）：卡牌/机制/组合/时序/裁定/已答问题类提问，
**先查本目录 → 再读对应主库 → 已答问题不得重复询问**。
"""
import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
CATALOG_JSON = ROOT / 'data' / 'CATALOG.json'
CATALOG_DOC = ROOT / 'docs' / 'DATA-CATALOG.md'
KINDS_DOC = ROOT / 'docs' / 'DATA-KINDS.md'

# 每条：id/kind/what/权威/paths(可含<占位>)/read/regenerate/keywords/answer_if
# 派生/绑定清单的**唯一声明处**（data_unity 从这里派生，不再维护第二份硬编码表）。
# 每条：路径 -> 必须存在的来源绑定字段；新增派生文件时在此声明（或在目录条目写 binding=[...] 自动纳入）。
BINDING_DECLARATIONS = {
    'data/rules/kards-v219.json': ('catalog_sha256',),
    'data/mechanics/library-v219.json': ('catalog_sha256', 'input_sha256'),
    'data/mechanics/library-v218.json': ('catalog_sha256', 'input_sha256'),
    'data/mechanics/derived-relations-v219.json': ('generated_from', 'source_sha256', 'catalog_sha256'),
    'data/mechanics/named-patches.json': ('library_version', 'card_snapshot_version'),
    'data/mechanics/generation-pool-policy.json': ('generated_from', 'source_sha256', 'library_version'),
    'data/cards/official-context.json': ('currentGameVersion', 'gameVersions'),
    'data/rules/named-target-contract.json': ('release',),
    'data/rules/rulings-unified.json': ('source_hashes',),
    'data/kb/ai-eval-cases.json': ('schema',),
    'artifacts/mechanics/current-counts.json': ('counts',),
    'artifacts/mechanics/deliverables.json': ('hashes',),
}


# 每种数据种类的保留规则（ITEM-0097-DATA-KIND-REGISTRY）。
# 新增 kind 必须同时写：权威（authority）、再生成（regenerate）、保留（本表）三件事，否则 check() 报红。
RETENTION_BY_KIND = {
    'database': '长期保留；官方新版本发布后旧版本标 superseded 并保留可回滚（数据库与备份保留规则-423）',
    'library': '长期保留；每次重建生成新 library_version，旧版本只留回滚所需 1 份',
    'library-extras': '随 library 版本走；旧版本只留回滚所需 1 份',
    'manifest': '长期保留；产品/交付清单变更按版本追加，不覆盖历史',
    'derived': '可随时由源重算；保留最新版 + 生成时的源哈希',
    'inventory': '每轮审计留档；历史轮次按 artifacts/audit 保留策略（保留最近 3 轮）',
    'audit': '留档不删；只允许归档到 artifacts/archive',
    'evidence': '长期保留（证据链）；不得覆盖，只能新增',
    'evidence-group': '长期保留（证据链目录）；不得覆盖，只能新增',
    'evidence-harvest': '长期保留（抓取归档）；不得覆盖，只能新增',
    'external-answer': '长期保留（所有者/外部答复原话）；不得改写',
    'facts': '长期保留；数值随轮次更新时保留历史',
    'contract': '长期保留；契约变更须新旧并存并附理由',
    'contracts': '长期保留；契约变更须新旧并存并附理由',
    'engine-input': '长期保留；由生成器重算时保留旧版 1 份',
    'eval': '长期保留；评测集只增不改，改则新版本号',
    'ledger': '长期保留（台账）；只追加不覆盖',
    'owner-answers': '长期保留（答复台账）；只追加不覆盖',
    'profile': '长期保留；发布版本变更时保留旧版 1 份',
    'rubric': '长期保留；评分表变更须留旧版',
    'review': '长期保留；核验语义或输入变更时另存旧版及其哈希、评审依据，不能直接抹除旧结论',
    'semantics': '可重算；保留最新版 + 语义版本号',
    'source': '长期保留（原始来源）；不得改写，只能新增',
    'timing': '长期保留；时序契约按轮次追加',
    'tool': '长期保留（工具目录）；随代码版本走',
}


def kinds_registry():
    """数据种类登记表：每类数据的 权威 / 再生成 / 保留 三列一次写全。

    返回 (rows, problems)；problems 用于 --write 与门禁判定。
    """
    rows, problems = [], []
    for item in CATALOG:
        kind = item.get('kind')
        retention = RETENTION_BY_KIND.get(kind)
        row = {'id': item['id'], 'kind': kind, 'authority': item.get('authority'),
               'regenerate': item.get('regenerate'), 'retention': retention,
               'paths': item.get('paths') or []}
        rows.append(row)
        if not kind:
            problems.append('%s: 缺 kind（数据种类）' % item['id'])
        elif not retention:
            problems.append('%s: 种类 %s 未登记保留规则（写 RETENTION_BY_KIND）' % (item['id'], kind))
        if not item.get('regenerate'):
            problems.append('%s: 缺 regenerate（怎么再生成）' % item['id'])
        if not item.get('authority'):
            problems.append('%s: 缺 authority（权威）' % item['id'])
    return rows, problems


def render_kinds_doc(rows):
    lines = ['# 数据种类登记表（权威 / 再生成 / 保留）', '',
             '> 由 `python -X utf8 tools/mechanics/data_catalog.py --write` 生成，**不要手改**。',
             '> 新增数据种类必须三列一次写全：authority、regenerate、RETENTION_BY_KIND；缺一即门禁红。', '',
             '共 %d 条。' % len(rows), '',
             '| 条目 | 种类 | 权威 | 再生成 | 保留 |', '| --- | --- | --- | --- | --- |']
    for row in rows:
        lines.append('| `%s` | %s | %s | `%s` | %s |' % (
            row['id'], row['kind'], row['authority'], row['regenerate'], row['retention']))
    lines += ['', '## 种类汇总', '']
    kinds = {}
    for row in rows:
        kinds[row['kind']] = kinds.get(row['kind'], 0) + 1
    for kind in sorted(kinds):
        lines.append('- `%s`：%d 条' % (kind, kinds[kind]))
    lines.append('')
    return '\n'.join(lines)


def binding_expectations():
    """派生绑定期望：显式声明 + 目录条目里的 binding=[...] 自动纳入。

    返回 (expectations, problems)：
      · expectations: {path: tuple(required fields)}
      · problems: 声明路径不存在、或目录条目 binding 与显式声明冲突
    """
    import pathlib as _pathlib
    root = _pathlib.Path(__file__).resolve().parents[2]
    expectations = {path: tuple(fields) for path, fields in BINDING_DECLARATIONS.items()}
    problems = []
    for entry in CATALOG:
        declared = entry.get('binding')
        if not declared:
            continue
        for path in entry.get('paths') or []:
            fields = tuple(declared)
            if path in expectations and expectations[path] != fields:
                problems.append('%s: 目录条目 %s 的 binding 与显式声明冲突' % (path, entry['id']))
            expectations[path] = fields
    for path in expectations:
        if not (root / path).exists():
            problems.append('%s: 声明了绑定但文件不存在' % path)
    return expectations, problems


CATALOG = [
    {'id': 'profile', 'kind': 'profile', 'authority': 'main',
     'what': '规则与模式 profile（当前 219：卡池快照、模式、来源清单、catalog_version）',
     'paths': ['data/rules/kards-v219.json'],
     'read': 'python -c "import json;print(list(json.load(open(\'data/rules/kards-v219.json\',encoding=\'utf-8\'))))"',
     'regenerate': 'python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply',
     'keywords': ['规则', '模式', '标准', '经典', '卡池版本', 'game_version', 'catalog_version'],
     'answer_if': '问"当前是哪个版本/某模式可用什么牌/规则表在哪"'},
    {'id': 'official-db', 'kind': 'database', 'authority': 'main',
     'what': '官方卡池库（当前 catalog_version 对应的 sqlite：cards/nations/versions）',
     'paths': ['data/cards/official-679fc82de456a9ba2d73a036b5dd1ef39ec29aad8ea2ac2f0c2877ff3388143d.sqlite3'],
     'read': 'import sqlite3; con=sqlite3.connect(db); con.execute("SELECT card_id,name_zh,cost,attack,defense FROM cards")',
     'regenerate': 'python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply',
     'keywords': ['卡牌', '费用', '攻击', '防御', '卡池', '卡表', '1646', '卡牌属性'],
     'answer_if': '问某张卡的费用/攻防/国家/稀有度/卡池归属'},
    {'id': 'weather-evaluation', 'kind': 'facts', 'authority': 'derived',
     'what': '统一衍生物评审的预报子模型：27 张虚拟变体、21 张关联卡及未校准情景期望入口；前端不单列天气评分',
     'paths': ['platform/local/weather-evaluation-v1.json'],
     'read': 'python -B -X utf8 -m tools.card_analysis.weather_eval',
     'regenerate': 'python -B -X utf8 -m tools.card_analysis.weather_eval --write',
     'binding': ['source_sha256', 'occupancy_sha256'],
     'keywords': ['天气', '预报', '蓝天', '薄雾', '狂风', 'weather', 'forecast'],
     'answer_if': '问天气变体、预报选项、天气关联单卡或未校准评估状态'},
    {'id': 'meta-review-v2', 'kind': 'review', 'authority': 'main',
     'what': '单卡元效果 v2 模板语义核验记录：逐模板当前输入哈希、评审者与源码/测试证据；陈旧记录不计通过',
     'paths': ['tools/card_analysis/meta-review-v2.json'],
     'read': 'python -B -X utf8 -m tools.card_analysis.audit_meta --json',
     'regenerate': '先核对卡文/模拟器源码与测试，再用 python -B -X utf8 -m tools.card_analysis.audit_meta --review-hashes --template <name> 更新对应核验哈希',
     'keywords': ['单卡', '元效果', '核验', '评审', '模板', 'meta', 'review'],
     'answer_if': '问某个元效果模板是否真的完成语义核验、评审依据或输入漂移'},
    {'id': 'provenance-release', 'kind': 'source', 'authority': 'main',
     'what': '官方发布快照（release json：来源、抓取记录、字段原文）',
     'paths': ['data/provenance/releases'],
     'read': 'python -X utf8 -c "from provenance.store import load; print(load(\'<release_id>\'))"',
     'regenerate': 'python -X utf8 tools/card_data/capture_release.py（抓官方接口）',
     'keywords': ['来源', '出处', 'release', '抓取', '哈希', '官方数据'],
     'answer_if': '问"这条数据哪来的/有没有来源"' },
    {'id': 'official-context', 'kind': 'engine-input', 'authority': 'derived',
     'what': '引擎卡牌上下文（official-context.json：技能/派生/卡组代码所需字段）',
     'paths': ['data/cards/official-context.json'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/cards/official-context.json\',encoding=\'utf-8\'));print(list(d)[:10])"',
     'regenerate': 'python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply',
     'keywords': ['引擎', '上下文', '卡组代码', '导入', '导出'],
     'answer_if': '问卡组代码解析/导入需要什么数据'},
    {'id': 'library', 'kind': 'library', 'authority': 'main',
     'what': '机制库（cards/mechanisms/bindings/relations/unresolved；JSON 与 SQLite 两份）',
     'paths': ['data/mechanics/library-v219.json', 'data/mechanics/library-v219.sqlite3'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/mechanics/library-v219.json\',encoding=\'utf-8\'));print(list(d))"',
     'regenerate': 'python -X utf8 tools/mechanics/library.py（重建）',
     'keywords': ['机制', '关键词', '绑定', '兵种', '能力', 'bindings', 'mechanisms'],
     'answer_if': '问某张卡有哪些机制/关键词、机制绑定到哪些卡'},
    {'id': 'card-semantics', 'kind': 'semantics', 'authority': 'main',
     'what': '卡句子句语义（clauses-<sha>.jsonl：每卡逐子句的代码语义表示）',
     'paths': ['data/mechanics/card-semantics-v219'],
     'read': 'python -X utf8 -c "import glob;print(glob.glob(\'data/mechanics/card-semantics-v219/*.jsonl\'))"',
     'regenerate': 'python -X utf8 tools/mechanics/card_semantics.py',
     'keywords': ['子句', '语义', '代码语义', '执行', '实现'],
     'answer_if': '问"这条牌文在程序里怎么实现的/是否已实现"'},
    {'id': 'derived-relations', 'kind': 'derived', 'authority': 'derived',
     'what': '衍生关系（can_create/BecomesVeteran/VeteranOf 等，191 条关系来源）',
     'paths': ['data/mechanics/derived-relations-v219.json'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/mechanics/derived-relations-v219.json\',encoding=\'utf-8\'));print(list(d)[:8])"',
     'regenerate': 'python -X utf8 tools/sim/derived_relations.py',
     'keywords': ['衍生', 'can_create', '老兵', '晋升', '关系'],
     'answer_if': '问某张卡能生成/衍生出哪些卡'},
    {'id': 'ckb', 'kind': 'database', 'authority': 'main',
     'what': 'CKB 证据库（22 表：组合/反制/角色/裁定/子句/feature；含 27 张 weather_variant）',
     'paths': ['artifacts/kb/ckb-v1.sqlite3'],
     'read': 'python -X utf8 tools/kb/ckb_query.py <op> [arg]    # op ∈ search_cards/card_capability/combos_with/combo_steps/counters',
     'regenerate': 'python -X utf8 tools/kb/build_ckb.py',
     'keywords': ['组合', '组合技', 'combo', '反制', 'counter', '角色', '证据', '引用', '身份'],
     'answer_if': '问"某卡参与哪些已验证组合/怎么反制/某卡是什么角色"——**回答必须带 CKB 引用**'},
    {'id': 'rulings', 'kind': 'ledger', 'authority': 'main',
     'what': '裁定台账（所有者口径与官方条文合并台账，含来源哈希）',
     'paths': ['data/rules/rulings-unified.json'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/rules/rulings-unified.json\',encoding=\'utf-8\'));print(list(d)[:8])"',
     'regenerate': 'python -X utf8 tools/mechanics/build_ruling_ledger.py',
     'keywords': ['裁定', '判定', '所有者口径', '官方条文', '规则冲突'],
     'answer_if': '问某条规则/交互到底怎么算——先查裁定台账，再查玩家报告'},
    {'id': 'keyword-counter', 'kind': 'timing', 'authority': 'derived',
     'what': '关键词特例 × 反击矩阵：从各词条条目推导的逐条交互（不另立组合问题）',
     'paths': ['data/mechanics/keyword-counter-interactions-423.json'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/mechanics/keyword-counter-interactions-423.json\',encoding=\'utf-8\'));print(len(d[\'rows\']),\'条\')"',
     'regenerate': 'python -X utf8 tools/mechanics/keyword_counter_interactions_423.py --write（词条变化后重跑）',
     'keywords': ['关键词', '伏击', '冲击', '烟幕', '守护', '反击'],
     'answer_if': '问“某关键词遇到反击矩阵怎么算”——先查本表'},
    {'id': 'unit-matrix', 'kind': 'timing', 'authority': 'derived',
     'what': '五兵种反击矩阵（5×5）与攻击/移动规则：已知格带来源，未知格显式列出',
     'paths': ['data/mechanics/unit-matrix-423.json'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/mechanics/unit-matrix-423.json\',encoding=\'utf-8\'));print(len(d[\'unknown_cells\']),\'未知格\')"',
     'regenerate': '手工维护：所有者答复或新证据加入后更新；未知格不得填推断默认值',
     'keywords': ['兵种矩阵', '反击', '炮兵', '轰炸机', '移动'],
     'answer_if': '问“某兵种能否反击/能否上前线/能否打某目标”——先查本矩阵'},
    {'id': 'owner-answers-ledger', 'kind': 'owner-answers', 'authority': 'main',
     'what': '所有者口头答复台账（2026-10-26 起：问题/回答/覆盖范围/未覆盖项，逐条可查）',
     'paths': ['data/mechanics/owner-answers-2026-10-26.json'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/mechanics/owner-answers-2026-10-26.json\',encoding=\'utf-8\'));print(len(d[\'answers\']))"',
     'regenerate': '只追加不改写；并入 player-reports 需重建 library（改哈希，单独做）',
     'keywords': ['所有者答复', '裁定', '支援线', '明确未知'],
     'answer_if': '问「某条口头规则/答复在哪」——先查本台账'},
    {'id': 'player-reports', 'kind': 'owner-answers', 'authority': 'main',
     'what': '所有者答复（77 条 PLAYER-xxx：原话、条件、是否官方核实）——**提问前必查**',
     'paths': ['data/mechanics/player-reports.json'],
     'read': 'python -X utf8 tools/kb/ckb_query.py owner_reports --query <关键词> 或 owner_report --query PLAYER-xxx；源文件：python -X utf8 -c "import json;d=json.load(open(\'data/mechanics/player-reports.json\',encoding=\'utf-8\'));print([r[\'id\'] for r in d[\'reports\']])"',
     'regenerate': '只追加、不改写；来源与日期必须记录',
     'keywords': ['已答', '问过', '所有者', '玩家报告', 'PLAYER-', '别再问'],
     'answer_if': '任何"要不要问所有者/这个问题是否已答"——先查这里，**已答问题禁止重复询问**'},
    {'id': 'eval-cases', 'kind': 'eval', 'authority': 'main',
     'what': 'AI 评测集（38 例：事实/组合/拒答/策略质量分层）',
     'paths': ['data/kb/ai-eval-cases.json'],
     'read': 'python -X utf8 tools/kb/test_ai_eval_422.py（或读 cases 字段）',
     'regenerate': '手工维护（schema 2）',
     'keywords': ['评测', '拒答', '引用覆盖', '质量分层', '用例'],
     'answer_if': '问 AI 答得好不好/有没有评测口径'},
    {'id': 'timing-contracts', 'kind': 'contracts', 'authority': 'main',
     'what': '时序 19 条边界契约（TB-01…TB-19：judgement/unstated/证据状态）',
     'paths': ['artifacts/mechanics/timing-contracts.json'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'artifacts/mechanics/timing-contracts.json\',encoding=\'utf-8\'));print([b[\'id\'] for b in d[\'boundaries\']])"',
     'regenerate': 'python -X utf8 tools/mechanics/build_timing_contracts.py --record',
     'keywords': ['时序', '先后', '反制', '亡计', '冲击', '终局', '转换', '满线'],
     'answer_if': '问"谁先触发/结算顺序"——先看契约里是已定还是 unknown'},
    {'id': 'timing-evidence', 'kind': 'evidence-harvest', 'authority': 'derived',
     'what': '时序 19 条边界在四类本地来源里的候选取证表（只报候选，不下结论）',
     'paths': ['artifacts/audit/timing-evidence-423.json'],
     'read': 'python -X utf8 tools/mechanics/timing_evidence.py --write',
     'regenerate': 'python -X utf8 tools/mechanics/timing_evidence.py --write',
     'keywords': ['时序证据', '候选来源', '确无'],
     'answer_if': '问"时序问题有没有数据支撑、查过哪些来源"'},
    {'id': 'patch-evidence', 'kind': 'evidence', 'authority': 'main',
     'what': '官方公告 218↔219 差异证据（官方 source、文字与图片识图结论）',
     'paths': ['artifacts/sim/full-pool-20261016/patch-218-219-evidence.json'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'artifacts/sim/full-pool-20261016/patch-218-219-evidence.json\',encoding=\'utf-8\'));print(d[\'summary\'])"',
     'regenerate': '一次性证据（抓取记录与哈希在文件内）',
     'keywords': ['补丁', '公告', '改动', '平衡性'],
     'answer_if': '问某张卡在 218→219 改了什么'},
    {'id': 'counts', 'kind': 'facts', 'authority': 'derived',
     'what': '当前口径计数（1646 卡/1553 有文/3952 子句/13 组合/6864 绑定等）',
     'paths': ['artifacts/mechanics/current-counts.json', 'docs/COUNTS.md'],
     'read': 'python -X utf8 tools/mechanics/current_counts.py',
     'regenerate': 'python -X utf8 tools/mechanics/current_counts.py',
     'keywords': ['计数', '多少张', '1646', '1553', '3952', '6864'],
     'answer_if': '问"一共有多少张卡/多少条子句"——用这里，别用旧文档里的数字'},
    {'id': 'data-inventory', 'kind': 'inventory', 'authority': 'derived',
     'what': '数据资产全景（18,172 文件分类 + 15 条唯一真相候选 + CSV 全量清单）',
     'paths': ['artifacts/audit/data-inventory-423.json', 'artifacts/audit/data-inventory-423.csv'],
     'read': 'python -X utf8 tools/mechanics/data_inventory.py',
     'regenerate': 'python -X utf8 tools/mechanics/data_inventory.py --write',
     'keywords': ['数据全景', '孤儿', '分类', '资产', '有没有这份数据'],
     'answer_if': '问"项目里到底有哪些数据/某文件算什么"'},
    {'id': 'data-unity', 'kind': 'audit', 'authority': 'derived',
     'what': '数据统一性核对（主库唯一/CKB 差异 27 张/派生绑定/旧源引用）',
     'paths': ['artifacts/audit/data-unity-423.json'],
     'read': 'python -X utf8 tools/mechanics/data_unity.py',
     'regenerate': 'python -X utf8 tools/mechanics/data_unity.py --write',
     'keywords': ['统一', '主库', '差异', 'CKB 差 27', '来源绑定'],
     'answer_if': '问"哪份是权威/两份数据为什么不一样"'},
    {'id': 'deliverables', 'kind': 'manifest', 'authority': 'main',
     'what': '交付物清单与哈希（每条交付物 → 产物、验证命令、覆盖范围）',
     'paths': ['artifacts/mechanics/deliverables.json'],
     'read': 'python -X utf8 tools/mechanics/manifest.py --write（重建）',
     'regenerate': 'python -X utf8 tools/mechanics/manifest.py --write',
     'keywords': ['交付物', '验证命令', '哈希', '覆盖'],
     'answer_if': '问"怎么验证某个能力/有没有证据"'},
    {'id': 'client-help', 'kind': 'source', 'authority': 'main',
     'what': '客户端官方帮助文章 56 篇（原始 API 响应，含标题与正文）',
     'paths': ['artifacts/mechanics/sources/round2/help-articles-api.raw'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'artifacts/mechanics/sources/round2/help-articles-api.raw\',encoding=\'utf-8\'));print(d[\'count\'], [a[\'title\'] for a in d[\'articles\'][:5]])"',
     'regenerate': '一次性抓取（哈希在 client-encyclopedia-verification.json）',
     'keywords': ['官方帮助', '客户端条文', '帮助文章', '机制说明'],
     'answer_if': '问"官方怎么说这个机制"——先查帮助原文，再查裁定'},
    {'id': 'reaa-answer', 'kind': 'external-answer', 'authority': 'main',
     'what': 'REAA 对 ITEM-0091 的跨仓答复（接口/断言/覆盖边界）',
     'paths': ['artifacts/item0091-reaa-client-evidence-v1/ANSWER-to-kardsdiy-0091.md',
               'artifacts/item0091-reaa-client-evidence-v1/CONFIRMED-TABLE-to-0091.md'],
     'read': '读 md 原文',
     'regenerate': '外部答复，不改写',
     'keywords': ['REAA', '跨仓', '仓库', '另一个仓', '接口', '断言', '缺口回复'],
     'answer_if': '问"另一个仓怎么答的/接口约定是什么"'},
    {'id': 'named-target-contract', 'kind': 'contract', 'authority': 'main',
     'what': '取牌口径契约（DRAW-NAMED：按卡名/类别取牌的口径与形状计数，轮 419 立）',
     'paths': ['data/rules/named-target-contract.json'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/rules/named-target-contract.json\',encoding=\'utf-8\'));print(d.get(\'release\'), d.get(\'shape_counts\'))"',
     'regenerate': '按所有者口径更新（契约变更需记录来源）',
     'keywords': ['取牌', '卡名', 'DRAW-NAMED', '口令', '形状'],
     'answer_if': '问"按名字取牌怎么算/取牌口径是什么"'},
    {'id': 'quality', 'kind': 'rubric', 'authority': 'main',
     'what': '构筑质量评分标尺与案例（rubric v1、archetype 案例、质量事件、知识案例包）',
     'paths': ['data/quality'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/quality/card-rubric-v1.json\',encoding=\'utf-8\'));print(list(d)[:10])"',
     'regenerate': '按案例逐条记录（人工维护，追加不改写历史）',
     'keywords': ['质量', '评分', '标尺', 'rubric', '案例', '口碑'],
     'answer_if': '问"一副牌好不好/按什么标准评"——先看标尺与案例，不推导胜率'},
    {'id': 'provenance-store', 'kind': 'source', 'authority': 'main',
     'what': '来源仓库（consumer.json、diffs/、references/：抓取记录与引用原文）',
     'paths': ['data/provenance'],
     'read': 'python -X utf8 -c "import json;d=json.load(open(\'data/provenance/consumer.json\',encoding=\'utf-8\'));print(list(d)[:10])"',
     'regenerate': '抓取时写入（含 sha256，不改写历史）',
     'keywords': ['来源仓库', '引用原文', '抓取记录', 'provenance', 'diff'],
     'answer_if': '问"官方原文/抓取记录在哪"'},
    {'id': 'rules-extra', 'kind': 'ledger', 'authority': 'main',
     'what': '裁定相关补充台账（ckb-ruling-bindings 绑定、owner-question-regressions 已问问题回归）',
     'paths': ['data/rules/ckb-ruling-bindings.json', 'data/rules/owner-question-regressions.json'],
     'read': 'python -X utf8 -c "import json;print(len(json.load(open(\'data/rules/owner-question-regressions.json\',encoding=\'utf-8\'))))"',
     'regenerate': 'python -X utf8 tools/mechanics/build_ruling_ledger.py（bindings）；regressions 手工追加',
     'keywords': ['已问问题', '回归', '裁定绑定', '问题覆盖'],
     'answer_if': '问"这个问题以前问过吗"——先查 owner-question-regressions 与 player-reports'},
    {'id': 'mechanics-extras', 'kind': 'library-extras', 'authority': 'derived',
     'what': '机制库补充数据（命名补丁、生成池策略、当前规则、文本补充源、所有者规则文档）',
     'paths': ['data/mechanics/named-patches.json', 'data/mechanics/generation-pool-policy.json',
               'data/mechanics/current-rules-v218.json', 'data/mechanics/text-sources-additions.json',
               'data/mechanics/user-rule-document.json'],
     'read': 'python -X utf8 -c "import json;print(list(json.load(open(\'data/mechanics/named-patches.json\',encoding=\'utf-8\'))))"',
     'regenerate': 'python -X utf8 tools/mechanics/current_rules.py verify（current-rules）；其余手工维护',
     'keywords': ['命名补丁', '生成池', '当前规则', '文本补充', '所有者规则'],
     'answer_if': '问"生成池/命名卡补丁/当前裁定源"'},
    {'id': 'evidence-mechanics', 'kind': 'evidence-group', 'authority': 'derived',
     'what': '机制类历史证据与快照（item0017 前后对照、升级备份等）',
     'paths': ['artifacts/mechanics'],
     'read': 'python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path(\'artifacts/mechanics\').iterdir())[:20])"',
     'regenerate': '历史证据：不再生成；追加必须记录来源与日期，不覆盖',
     'keywords': ['证据', 'mechanics', '历史', '回执'],
     'answer_if': '问「某历史结论/回执在哪」——先查该证据组'},
    {'id': 'evidence-client', 'kind': 'evidence-group', 'authority': 'derived',
     'what': '客户端字符串/帮助原文抓取（version 1.60.27292）',
     'paths': ['artifacts/client'],
     'read': 'python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path(\'artifacts/client\').iterdir())[:20])"',
     'regenerate': '历史证据：不再生成；追加必须记录来源与日期，不覆盖',
     'keywords': ['证据', 'client', '历史', '回执'],
     'answer_if': '问「某历史结论/回执在哪」——先查该证据组'},
    {'id': 'evidence-item0003', 'kind': 'evidence-group', 'authority': 'derived',
     'what': 'ITEM-0003 数据来源核实的历史原型与候选库',
     'paths': ['artifacts/item-0003'],
     'read': 'python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path(\'artifacts/item-0003\').iterdir())[:20])"',
     'regenerate': '历史证据：不再生成；追加必须记录来源与日期，不覆盖',
     'keywords': ['证据', 'item0003', '历史', '回执'],
     'answer_if': '问「某历史结论/回执在哪」——先查该证据组'},
    {'id': 'evidence-reaa-package', 'kind': 'evidence-group', 'authority': 'derived',
     'what': 'REAA 交付包（跨仓证据桥接输入）',
     'paths': ['artifacts/item0091-reaa-package-20261015'],
     'read': 'python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path(\'artifacts/item0091-reaa-package-20261015\').iterdir())[:20])"',
     'regenerate': '历史证据：不再生成；追加必须记录来源与日期，不覆盖',
     'keywords': ['证据', 'reaa-package', '历史', '回执'],
     'answer_if': '问「某历史结论/回执在哪」——先查该证据组'},
    {'id': 'evidence-reaa-client', 'kind': 'evidence-group', 'authority': 'derived',
     'what': 'REAA 客户端证据答复（ANSWER/CONFIRMED-TABLE/statements）',
     'paths': ['artifacts/item0091-reaa-client-evidence-v1'],
     'read': 'python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path(\'artifacts/item0091-reaa-client-evidence-v1\').iterdir())[:20])"',
     'regenerate': '历史证据：不再生成；追加必须记录来源与日期，不覆盖',
     'keywords': ['证据', 'reaa-client', '历史', '回执'],
     'answer_if': '问「某历史结论/回执在哪」——先查该证据组'},
    {'id': 'evidence-understanding', 'kind': 'evidence-group', 'authority': 'derived',
     'what': '理解/雷达/轴/词条等回执与审计读数',
     'paths': ['artifacts/understanding'],
     'read': 'python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path(\'artifacts/understanding\').iterdir())[:20])"',
     'regenerate': '历史证据：不再生成；追加必须记录来源与日期，不覆盖',
     'keywords': ['证据', 'understanding', '历史', '回执'],
     'answer_if': '问「某历史结论/回执在哪」——先查该证据组'},
    {'id': 'evidence-kb', 'kind': 'evidence-group', 'authority': 'derived',
     'what': 'CKB 与评测回执（ckb-v1.sqlite3、ai-eval 读数）',
     'paths': ['artifacts/kb'],
     'read': 'python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path(\'artifacts/kb\').iterdir())[:20])"',
     'regenerate': '历史证据：不再生成；追加必须记录来源与日期，不覆盖',
     'keywords': ['证据', 'kb', '历史', '回执'],
     'answer_if': '问「某历史结论/回执在哪」——先查该证据组'},
    {'id': 'evidence-audit', 'kind': 'evidence-group', 'authority': 'derived',
     'what': '轮 423 数据审查产物（盘点/统一性/孤儿/时序取证）',
     'paths': ['artifacts/audit'],
     'read': 'python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path(\'artifacts/audit\').iterdir())[:20])"',
     'regenerate': '历史证据：不再生成；追加必须记录来源与日期，不覆盖',
     'keywords': ['证据', 'audit', '历史', '回执'],
     'answer_if': '问「某历史结论/回执在哪」——先查该证据组'},
    {'id': 'evidence-item0015', 'kind': 'evidence-group', 'authority': 'derived',
     'what': 'ITEM-0015 卡组审计与评价样例',
     'paths': ['artifacts/item-0015'],
     'read': 'python -X utf8 -c "import pathlib;print(sorted(p.name for p in pathlib.Path(\'artifacts/item-0015\').iterdir())[:20])"',
     'regenerate': '历史证据：不再生成；追加必须记录来源与日期，不覆盖',
     'keywords': ['证据', 'item0015', '历史', '回执'],
     'answer_if': '问「某历史结论/回执在哪」——先查该证据组'},
    {'id': 'card-rules-etl', 'kind': 'tool', 'authority': 'derived',
     'what': '卡牌静态规则 ETL 与校验（cards.jsonl / rules 中间产物）',
     'paths': ['data/cards'],
     'read': 'python -X utf8 tools/card_data/card_rules_etl.py --help（若存在）',
     'regenerate': 'python -X utf8 tools/card_data/card_rules_etl.py',
     'keywords': ['ETL', '静态规则', '卡牌规则'],
     'answer_if': '问卡牌数据是怎么加工出来的'},
    {'id': 'version-bundle', 'kind': 'manifest', 'authority': 'main',
     'what': '现役整套数据（卡池/规则/机制/语义/CKB）的版本与文件哈希绑定；有激活指针时读它指向的 generation，'
             '没有指针时读仓库物理层',
     'paths': ['data/provenance/current-bundle.json', '?data/provenance/active.json'],
     'read': 'python -X utf8 tools/card_data/version_bundle.py --check；'
             'python -X utf8 tools/card_data/staged_release.py status',
     'regenerate': 'python -X utf8 tools/card_data/staged_release.py stage --release <id>（隔离根生成并校验全部层）'
                   ' → publish（原子发布唯一激活指针）；只重建清单用 version_bundle.py --write',
     'keywords': ['版本包', '发布版本', '混版', '整体绑定', '激活指针', '分阶段发布'],
     'answer_if': '问当前产品使用的整套数据是否同版、如何切换到新版本'},
    {'id': 'battle-feedback', 'kind': 'ledger', 'authority': 'main',
     'what': '玩家报告的对局结果，绑定学习案例修订、release 与卡组哈希；不证明真实胜率',
     'paths': ['data/feedback/battle-feedback.json'],
     'read': '玩家网页实战反馈区或 tools/mvp/feedback.py 的 FeedbackStore.list()',
     'regenerate': '不可从模拟结果再生成；由玩家提交追加记录，不改写历史记录',
     'keywords': ['实战', '反馈', '对局结果', '玩家评价'],
     'answer_if': '问某次推荐对应的玩家实战反馈'},
]


def resolve(path):
    """把条目路径解析成实际存在的文件/目录集合；返回 (ok, resolved, missing)。

    `?` 前缀表示"只在发布后才存在"（如激活指针）：缺失不算问题，存在才计入 resolved。
    """
    optional = path.startswith('?')
    rel_path = path[1:] if optional else path
    target = ROOT / rel_path
    if '<' in rel_path:
        pattern = rel_path.replace('<catalog_version>', '*').replace('<release_id>', '*')
        matches = sorted(ROOT.glob(pattern))
        return (bool(matches) or optional, [m.relative_to(ROOT).as_posix() for m in matches],
                [] if matches or optional else [path])
    if target.exists():
        return True, [rel_path], []
    if optional:
        return True, [], []
    return False, [], [path]


def build_catalog():
    entries = []
    problems = []
    for item in CATALOG:
        ok_all = True
        resolved = []
        missing = []
        for path in item['paths']:
            ok, got, lost = resolve(path)
            resolved.extend(got)
            missing.extend(lost)
            ok_all = ok_all and ok
        if not ok_all:
            problems.append('%s: 路径缺失 %s' % (item['id'], missing))
        for field in ('what', 'read', 'regenerate', 'keywords', 'answer_if', 'authority'):
            if not item.get(field):
                problems.append('%s: 缺字段 %s' % (item['id'], field))
        entries.append({**item, 'resolved_paths': resolved, 'missing_paths': missing})
    payload = {
        'schema': 1,
        'kind': 'data-catalog',
        'purpose': ('唯一入口：回答"这类问题该读哪份数据、权威是哪份、怎么再生成"。'
                    'AI 回答卡牌/机制/组合/时序/裁定/已答问题前必须先查本目录；已答问题禁止重复询问。'),
        'requires': ['先 --query 主题 → 再读主库 → 已答问题先查 player-reports/rulings/ckb'],
        'entries': entries,
        'counts': {'entries': len(entries),
                   'by_authority': {auth: sum(1 for e in entries if e['authority'] == auth)
                                    for auth in sorted({e['authority'] for e in entries})}},
        'problems': problems,
    }
    fingerprint_rows = [[e['id'], e['paths'], e['resolved_paths']] for e in entries]
    payload['catalog_sha256'] = hashlib.sha256(
        json.dumps(fingerprint_rows, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
    return payload


def render_doc(payload):
    lines = ['# 数据目录（AI 唯一入口）', '',
             '> 由 `python -X utf8 tools/mechanics/data_catalog.py --write` 生成，**不要手改**。',
             '> 规矩：回答卡牌/机制/组合/时序/裁定/已答问题前，先在这里查"该读哪份"；',
             '> 已答问题（PLAYER-xxx / 裁定台账）**禁止重复询问**。', '',
             '## 问题 → 先读哪份', '',
             '| 问什么 | 条目 | 权威 | 先读 | 读取方式 | 再生成 |',
             '| --- | --- | --- | --- | --- | --- |']
    for entry in payload['entries']:
        shown = [path[1:] if path.startswith('?') else path for path in entry['paths']]
        lines.append('| %s | `%s` | %s | `%s` | `%s` | `%s` |' % (
            entry['answer_if'], entry['id'], entry['authority'],
            shown[0], entry['read'], entry['regenerate']))
    lines += ['', '## 全部条目', '']
    for entry in payload['entries']:
        lines.append('### `%s`（%s / %s）' % (entry['id'], entry['kind'], entry['authority']))
        lines.append('- 是什么：%s' % entry['what'])
        lines.append('- 路径：%s' % '、'.join('`%s`' % path for path in entry['paths']))
        lines.append('- 读取：`%s`' % entry['read'])
        lines.append('- 再生成：`%s`' % entry['regenerate'])
        lines.append('- 适用问题：%s' % entry['answer_if'])
        lines.append('- 关键词：%s' % '、'.join(entry['keywords']))
        lines.append('')
    lines += ['## 限制', '',
              '- 目录只登记"已归档可查"的数据；未登记的数据视为待补（`data_inventory` 的 orphan_candidate 需人工确认后再登记）',
              '- 权威字段只说明"该读哪份"，不证明内容正确（内容由各条目自带的验证命令与门禁负责）',
              '- 本目录由脚本生成；路径变化必须重跑 `--write`，否则 `--check` 会红']
    return '\n'.join(lines) + '\n'


def query(term):
    term_low = term.lower()
    hits = []
    for entry in CATALOG:
        haystack = ' '.join([entry['id'], entry['kind'], entry['what'], entry['answer_if']]
                           + entry['keywords']).lower()
        if term_low in haystack:
            hits.append(entry)
    return hits


# 覆盖要求：这些模式命中的每个文件都必须被某个条目覆盖（或列在 EXEMPT 里并给理由）
COVERAGE_PATTERNS = [
    'data/cards/official-*.sqlite3',
    'data/cards/official-context.json',
    'data/kb/*.json',
    'data/rules/*.json',
    'data/quality/**/*.json',
    'data/provenance/**/*.json',
    'data/mechanics/*.json',
    'data/mechanics/*.sqlite3',
    'data/mechanics/card-semantics-v219/*.jsonl',
    'data/mechanics/card-semantics-v219/*.json',
]
EXEMPT = {
    'artifacts/archive/2026-11-25-kdiy-data-retire/data/cards/official-cb01496e277fc30b80b1a52c36c3cd30abcc298670d7d99464f478f50bd27c82.sqlite3':
        '219 基线（无 W67 预置句），2026-11-25 退役归档，保留供回滚对照',
    'artifacts/archive/2026-11-25-kdiy-data-retire/data/cards/official-e3a425ebbb36040880c038f7378d09d7819eb72d1b6f2c6d85558663947397ed.sqlite3':
        '218 官方抓取快照，2026-11-25 退役归档，历史证据',
    'artifacts/archive/2026-11-25-kdiy-data-retire/data/cards/official-modes-950f2ab96cf6b86c532356602ecc9e1f7f727f62b3d34384b0b27bd8e5d821b1.sqlite3':
        '218 模式库快照，2026-11-25 退役归档，历史证据',
    'data/rules/kards-v218.json': '218 规则 profile，回滚/对照用，不是当前主库',
    'data/mechanics/library-v218.json': '218 机制库 JSON，回滚/对照用',
    'data/mechanics/library-v218.sqlite3': '218 机制库 SQLite，回滚/对照用',
    'data/mechanics/card-semantics-v218': '218 子句语义目录，回滚/对照用',
    'data/mechanics/derived-relations-v218.json': '218 衍生关系，回滚/对照用',
    'data/cards/item0003-acceptance.json': 'ITEM-0003 验收记录（历史证据）',
    'data/cards/README.md': '卡池目录说明文档',
}


def coverage_problems(entries):
    """data/ 下的主库/数据集必须被目录覆盖：未覆盖即问题（治"未被收录"）。"""
    covered = set()
    for entry in entries:
        covered.update(entry.get('resolved_paths') or [])
        for path in entry.get('paths') or []:
            rel_path = path[1:] if path.startswith('?') else path
            covered.add(rel_path)
            if rel_path.endswith('/') or (ROOT / rel_path).is_dir():
                covered.update(p.relative_to(ROOT).as_posix()
                               for p in (ROOT / rel_path).rglob('*') if p.is_file())
    problems = []
    matched = set()
    for pattern in COVERAGE_PATTERNS:
        for path in ROOT.glob(pattern):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT).as_posix()
            matched.add(rel)
            if rel in covered or rel in EXEMPT:
                continue
            problems.append('未被目录收录：%s（登记进 data_catalog.py 或列入 EXEMPT 并写理由）' % rel)
    # EXEMPT 里的路径若已不存在，说明豁免失效，也要清掉
    for rel in EXEMPT:
        if not (ROOT / rel).exists() and not any((ROOT / rel).parent.glob(rel.rsplit('/', 1)[-1])):
            problems.append('EXEMPT 指向的路径已不存在：%s' % rel)
    return problems, sorted(matched)


def check():
    payload = build_catalog()
    problems = list(payload['problems'])
    on_disk = None
    if CATALOG_JSON.exists():
        try:
            on_disk = json.loads(CATALOG_JSON.read_text(encoding='utf-8'))
        except ValueError:
            problems.append('data/CATALOG.json 无法解析')
    else:
        problems.append('data/CATALOG.json 不存在（先跑 --write）')
    if on_disk and on_disk.get('catalog_sha256') != payload['catalog_sha256']:
        problems.append('目录已陈旧（路径/条目变化后未重跑 --write）')
    if not CATALOG_DOC.exists():
        problems.append('docs/DATA-CATALOG.md 不存在（先跑 --write）')
    coverage, matched = coverage_problems(payload['entries'])
    problems.extend(coverage)
    kinds_rows, kinds_problems = kinds_registry()
    problems.extend(kinds_problems)
    if not KINDS_DOC.exists():
        problems.append('docs/DATA-KINDS.md 不存在（先跑 --write）')
    return {'result': 'PASS' if not problems else 'FAIL',
            'coverage_checked': len(matched),
            'entries': len(payload['entries']),
            'by_authority': payload['counts']['by_authority'],
            'problems': problems}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--query', default='')
    args = parser.parse_args(argv)
    if args.query:
        hits = query(args.query)
        print(json.dumps([{'id': entry['id'], 'what': entry['what'], 'authority': entry['authority'],
                           'paths': entry['paths'], 'read': entry['read'],
                           'regenerate': entry['regenerate'], 'answer_if': entry['answer_if']}
                          for entry in hits], ensure_ascii=False, indent=1))
        return 0 if hits else 2
    if args.write:
        payload = build_catalog()
        CATALOG_JSON.write_bytes((json.dumps(payload, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))
        CATALOG_DOC.write_bytes(render_doc(payload).encode('utf-8'))
        kinds_rows, kinds_problems = kinds_registry()
        KINDS_DOC.write_bytes(render_kinds_doc(kinds_rows).encode('utf-8'))
        print(json.dumps({'written': True, 'entries': len(payload['entries']),
                          'kinds': len(kinds_rows),
                          'problems': payload['problems'] + kinds_problems}, ensure_ascii=False, indent=1))
        return 0 if not (payload['problems'] + kinds_problems) else 1
    result = check()
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
