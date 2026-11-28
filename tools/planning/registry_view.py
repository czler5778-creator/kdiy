"""从权威登记册生成整理视图：docs/tasks/2026-10-06-工作项整理.md

重跑：python -X utf8 tools/planning/registry_view.py
登记册（docs/工作项登记册.md）是唯一权威；本脚本只做分组、状态盘点与阻塞归因，**不改登记册**。
"""
import pathlib
from collections import Counter, defaultdict

ROOT = pathlib.Path('.')
src = ROOT / 'docs/工作项登记册.md'
lines = src.read_text(encoding='utf-8').splitlines()
cols = [c.strip() for c in next(l for l in lines if l.startswith('| id |')).split('|')[1:-1]]
rows = [dict(zip(cols, [c.strip() for c in l.split('|')[1:-1]]))
        for l in lines if l.startswith('| ITEM-')]

THEMES = [
    ('① AI 与卡组分析', {'deck-analysis', 'ai', 'analysis', 'learning', 'value-system', 'value-engine',
                     'deck-methods', 'corrections', 'deck-radar'}),
    ('② 模拟器／机制执行器', {'simulation', 'mechanics', 'engine', 'effects', 'rules'}),
    ('③ 平台／协作／门禁', {'platform', 'qa', 'quality', 'workitem-audit', 'data'}),
    ('④ 产品／界面', {'product', 'ui', 'tabs-ui', 'friendly-ui', 'independent-pages'}),
    ('⑤ 构筑／收藏／DIY', {'build', 'deck', 'collection', 'diy', 'analytics'}),
]
L2_PREFIX = ('ITEM-0019', 'ITEM-0020', 'ITEM-0021', 'ITEM-0022', 'ITEM-0023', 'ITEM-0024', 'ITEM-0025',
             'ITEM-0026', 'ITEM-0027', 'ITEM-0028', 'ITEM-0029', 'ITEM-0030', 'ITEM-0031')
OWNER_BLOCKED = {'ITEM-0030': '需要官方客户端对照（必须所有者提供或授权采集）',
                 'ITEM-0042': '需要客户端对局轨迹采集（必须所有者提供或授权）',
                 'ITEM-0035': '官方数据许可 + 在线兼容验证（外部条件）',
                 'ITEM-0016': '实战反馈数据的采集授权与来源',
                 'ITEM-0043': '官方无条文、所有者未覆盖的时序边界（需要所有者实测口径）',
                 'ITEM-0013': '推荐评价闭环需要真实使用反馈',
                 'ITEM-0033': '盟国/核心轴自动选择需先定产品口径',
                 'ITEM-0039': '错误因果回归集需所有者提供判断样本',
                 'ITEM-0040': '真实 AI 端到端验证需要模型额度与所有者授权'}

out = ['# 工作项整理（截至 2026-10-06，共 %d 项）' % len(rows), '',
       '> 本文件由 `tools/` 脚本从 **`docs/工作项登记册.md`**（权威）机械生成，不手工转录。',
       '> 登记册是唯一权威；本文件只做**分组、状态盘点与阻塞归因**。', '',
       '## 一、总览', '',
       '| 状态 | 条数 | 含义 |', '|---|---|---|']
meaning = {'完成': '已交付', '已完成待验证': '本轮已交付、等所有者抽验', '待验证': '有证据、等验收',
           '待开工': '已登记、可直接开工', '待评估': '尚未排期',
           '已取代（L2）': '旧方向（L2 完整对局模拟）已被 L1 机制执行器取代，非活跃工作项',
           '待所有者审阅': '等所有者给意见', '已登记': '结构性登记'}
for status, n in Counter(r['status'] for r in rows).most_common():
    out.append('| %s | %d | %s |' % (status, n, meaning.get(status, '')))
out += ['', '**按主题**：', '']
assigned = set()
for theme, modules in THEMES:
    members = [r for r in rows if r['module'] in modules]
    assigned |= {r['id'] for r in members}
    done = sum(1 for r in members if r['status'] in ('完成', '已完成待验证'))
    out.append('- %s：%d 项（已交付 %d）' % (theme, len(members), done))
other = [r for r in rows if r['id'] not in assigned]
if other:
    out.append('- 未归类：%s' % '、'.join('%s(%s)' % (r['id'], r['module']) for r in other))
out += ['', '## 二、按主题明细', '']
for theme, modules in THEMES:
    members = [r for r in rows if r['module'] in modules]
    if not members:
        continue
    out += ['### %s（%d 项）' % (theme, len(members)), '',
            '| id | 标题 | 类型 | 状态 | 阻塞 | 下一步 |', '|---|---|---|---|---|---|']
    for r in sorted(members, key=lambda r: r['id']):
        if r['status'] == '完成':
            nxt = '已交付'
        elif r['status'] == '已完成待验证':
            nxt = '等抽验'
        elif r['status'] in ('待验证',):
            nxt = '等验收'
        elif r['id'] in OWNER_BLOCKED:
            nxt = '**等所有者／外部条件**'
        elif r['id'] in L2_PREFIX or r['id'] in ('ITEM-0042',):
            nxt = 'L1 之后（依赖客户端采集）'
        elif r['status'] == '已取代（L2）':
            nxt = '**已取代**，不再开工'
        elif r['status'] in ('待开工', '待评估'):
            nxt = '可直接开工'
        else:
            nxt = '—'
        out.append('| %s | %s | %s | %s | %s | %s |'
                   % (r['id'], r['title'][:44], r['type'], r['status'],
                      r['blocks_acceptance'], nxt))
    out.append('')

out += ['## 三、阻塞归因（关键改动）', '',
        '### 1. L2（完整对局模拟）不再是 L1 的开工前提', '',
        'ITEM-0018 原先以"全 1646 卡＋衍生卡均有可执行语义且未决为 0"为前提，`blocks_acceptance=是`，'
        '长期停在"待评估"。2026-10-06 已改为 **机制执行器（L1）**、`blocks_acceptance=否`；'
        '下列 L2 子项**取消对 ITEM-0018 的阻塞**，转为 L1 之后：', '',
        '`' + '`、`'.join(L2_PREFIX) + '`', '',
        '> 注意：这 13 项自身的 `blocks_acceptance` 字段仍为"是"，表示"**其自身验收被阻塞**"'
        '（缺客户端采集）——这是真实依赖，不是错误。', '',
        '### 2. 真正需要所有者或外部条件的条目', '',
        '| id | 阻塞原因 |', '|---|---|']
for ident, reason in OWNER_BLOCKED.items():
    row = next((r for r in rows if r['id'] == ident), None)
    if row:
        out.append('| %s | %s（%s） |' % (ident, reason, row['title'][:34]))
out += ['', '### 3. 需要先做一致性修整的三处', '',
        '| 问题 | 条目 | 处理 |', '|---|---|---|',
        '| **疑重复**：同一纠错出现两条 | ITEM-0057（标注"链路验证"）／ITEM-0058 | 两项都保留内容，'
        '但应在登记册注明二者关系；不改内容前先请你确认是否合并 |',
        '| **L2 阻塞字段**：13 项的 `blocks_acceptance=是` 仍指向旧口径 | ITEM-0019～0031 | '
        '已在本文件说明其真实含义（被客户端采集阻塞）；是否逐条改写字段等你确认 |',
        '| **与本轮机制执行器重叠** | ITEM-0043「时序边界核实专项」 | 其"反制与部署/摧毁触发先后"'
        '正是 L1 触发层要回答的问题；建议作为 L1 的规则问题来源，不另开工作 |',
        '', '## 四、可直接开工（我的建议顺序）', '',
        '剔除"等所有者/外部条件"与"L2（依赖客户端采集）"之后，**真正可直接开工**的是：', '',
        '| 顺序 | 条目 | 为什么排这里 |', '|---|---|---|',
        '| 1 | **ITEM-0079→0083（L1 机制执行器）** | 已授权、直接增强 AI 能力，是当前最大能力缺口；'
        '本轮"别4 OTK"连续四类错判都出在缺这五层 |',
        '| 2 | **ITEM-0044（机制库事实单一来源与重复守卫）** | 结构性加固，成本低、防止后续再出现"同一事实两处写" |',
        '| 3 | **ITEM-0033（盟国与核心轴自动选择）** | 属构筑能力，需先定产品口径（见等所有者栏） |',
        '| 4 | **ITEM-0077（知识案例 21 条送审）** | 等你逐条回；不阻塞其他工作 |', '',
        '其余 23 条"待评估"里，13 条是 L2（依赖客户端采集）、4 条等所有者、少数需产品口径——'
        '**不是可以无脑开工的积压**。', '',
        '## 五、下一步', '',
        '本文件只做整理。接下来按 L1 的 M0 开工（事实层＋状态层骨架、行为规格、规则问题表）；'
        '上面第三节的三处一致性修整**等你一句话**即可执行。']
target = ROOT / 'docs/tasks/2026-10-06-工作项整理.md'
target.write_text('\n'.join(out) + '\n', encoding='utf-8')
print('已写', target, '｜总条目', len(rows))
print('主题分布：', {t: sum(1 for r in rows if r['module'] in m) for t, m in THEMES})
