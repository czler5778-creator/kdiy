"""卡池级轴登记文档生成器（列出当前整理的全部轴与实际覆盖面）。

运行：python -X utf8 tools/mvp/axes_registry.py --write
输出：docs/tasks/2026-10-06-轴登记.md
"""
import argparse
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]
for sub in ('mvp', 'deck_rules', 'provenance'):
    sys.path.insert(0, str(ROOT / 'tools' / sub))

from engine import Catalog  # noqa: E402
from understanding import _roles  # noqa: E402
import axis_features as af  # noqa: E402
import archetype  # noqa: E402


def collect(catalog):
    roles = _roles(catalog.cards)
    raw = {i: catalog.official_details(i) for i in catalog.cards}
    indexed = af.index_features(catalog.cards, raw)
    import pool_dual_analysis as pda
    rows = pda.analyse(catalog)
    total = len(rows)
    axis_cards = Counter()
    axis_roles = defaultdict(Counter)
    for row in rows:
        for axis, labels in (row['as_axis']['axes'] or {}).items():
            axis_cards[axis] += 1
            axis_roles[axis].update(labels)
    sub_cards = Counter()
    sub_samples = defaultdict(list)
    for ident in catalog.cards:
        for label in archetype.card_sub_axes(catalog, ident):
            sub_cards[label] += 1
            if len(sub_samples[label]) < 5:
                sub_samples[label].append(catalog.cards[ident]['name'])
        if 'denial' in roles.get(ident, ()):
            sub_cards['资源压制（断水）'] += 1
            if len(sub_samples['资源压制（断水）']) < 5:
                sub_samples['资源压制（断水）'].append(catalog.cards[ident]['name'])
    return {'total': total, 'axis_cards': axis_cards, 'axis_roles': axis_roles,
            'sub_cards': sub_cards, 'sub_samples': sub_samples}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    catalog = Catalog()
    data = collect(catalog)
    total = data['total']
    lines = ['# 轴登记：当前整理的全部轴（卡池视角）', '',
             '数据来源：`axis_features` %s（卡池级轴引擎）＋ `archetype.card_sub_axes`（卡组级子轴线索）。'
             % af.VERSION,
             '覆盖数＝在绑定卡池 %d 张里有多少张带该轴的有效角色（广口径角色不计入）。' % total, '',
             '## 1. 卡池级真实轴（%d 条）' % len(af.AXES), '',
             '| 轴名 | 覆盖 | 占比 | 判据（引擎说明） | 主要角色 |',
             '|---|---|---|---|---|']
    for key, (name, desc) in sorted(af.AXES.items(), key=lambda kv: -data['axis_cards'][kv[1][0]]):
        count = data['axis_cards'].get(name, 0)
        roles = '、'.join('%s×%d' % (r, n) for r, n in data['axis_roles'][name].most_common(4)) or '—'
        flag = '**★广口径**' if count >= total * 0.3 else ''
        lines.append('| %s %s | %d | %.1f%% | %s | %s |' % (name, flag, count, 100 * count / total, desc, roles))
    lines += ['', '★广口径＝覆盖 ≥30% 牌池，**单独命中不足以证明轴参与**；输出里已显式标注。', '',
              '## 2. 卡组级子轴线索（%d 条）' % len(data['sub_cards']), '',
              '子轴与卡池级轴**不同层**：轴写的是"来源→收益"的关系，子轴写的是这类牌扎堆出现的方向；'
              '子轴的作用是提示"这套牌还有哪条线没被主标签覆盖"，不参与虚轴计分。', '',
              '| 子轴 | 覆盖 | 占比 | 代表卡 |', '|---|---|---|---|']
    for label, count in data['sub_cards'].most_common():
        lines.append('| %s | %d | %.1f%% | %s |' % (label, count, 100 * count / total,
                                                    '、'.join(data['sub_samples'][label])))
    lines += ['', '## 3. 三层关系', '',
              '- **卡池级轴**（%d 条）：任意卡都能按角色归入其中若干条，是"作为轴的一部分"的判据。' % len(af.AXES),
              '- **卡组级子轴**（%d 条）：只在某一副牌里判断"这条线有没有被覆盖"，用于解释原型与缺口。'
              % len(data['sub_cards']),
              '- **虚轴原型**（%d 类）：整组打法标签，由分量与轴共同推出。' % len(archetype.TEMPLATES), '',
              '## 4. 已知口径与限制', '',
              '- `使用指令轴` 覆盖 42% 牌池（其中 `指令来源` 636 张几乎是"是张指令"），广口径、区分度低。',
              '- `buff（含原"贴膜"）` 子轴与角色表 `buff` 属同一族（本轮起已把"贴膜"并入 buff，不再单列）。',
              '- 子轴判据是**牌文正则**，覆盖面会随判据调整而变化（本轮"走路"从 5 → 28 张）；'
              '每次调整都会同步测试与本文档。',
              '- 全部覆盖数是"带该信号"的卡数，**不是强度或优先级**。']
    text = '\n'.join(lines) + '\n'
    if args.write:
        target = ROOT / 'docs/tasks/2026-10-06-轴登记.md'
        target.write_text(text, encoding='utf-8')
        print('已写', target)
    print('卡池级轴 %d 条；子轴 %d 条；卡池 %d 张' % (len(af.AXES), len(data['sub_cards']), total))
    print(text[:600])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
