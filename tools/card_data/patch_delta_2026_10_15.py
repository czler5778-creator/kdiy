"""KARDS 2026 年 10 月平衡性调整的**数据增量**与影响预览（只读，ITEM-0091）。

来源（外部数据，仅本地对照，不重发布）：
  · 补丁说明：https://www.bilibili.com/opus/1259014725952339990 （第三方转载官方补丁说明，2026-10-15 上线）
  · 归档：artifacts/mechanics/sources/kards-patch-2026-10-15/（opus 正文 + 12 张前后对比图 + manifest 逐图 sha256）
  · 若正文没写数值，数值以图中前后对比为准（本工具把"依据"逐字段记下来）

本工具做三件事，都不改任何卡池/发布：
  1. **对账**：把 12 张卡在本地 218 基准里的旧值/旧牌文与补丁表逐字段核对（旧值不符即报错，防止张冠李戴）；
  2. **增量**：写出机器可读 `delta.json`（每张卡：字段 → (旧, 新)、依据、公告原句）；
  3. **影响预览**：用 effect_lang 对新旧牌文各跑一遍编译，给出每张卡的编译类别变化（不写任何回执）。

为什么只做预览不直接改数据：模拟器的 `engine.Catalog` **硬绑定 release 218**
（`data/provenance/consumer.json`，DB 与绑定快照不一致会直接 InputError），
换数据＝建 219 release ＋迁移规则/模式/导入映射 ＋版本升级回归；那是独立批次，见 L2 记录与承接。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))
import effect_lang  # noqa: E402

SRC_DIR = ROOT / 'artifacts' / 'mechanics' / 'sources' / 'kards-patch-2026-10-15'
API_DIR = ROOT / 'artifacts' / 'sim' / 'kards-api'
BASELINE = API_DIR / 'official-cards.json'
ANNOUNCEMENT = 'https://www.bilibili.com/opus/1259014725952339990'

# 补丁表：字段 → (旧, 新)；`text` 为整句替换（旧句必须能在当前牌文里找到）。
# 依据：announcement＝补丁说明原句；image＝前后对比图（数值只出现在图里）。
PATCH = {
    '2nd_west_africa': {
        'name': '第 2 西非旅',
        'kredits': (1, 2), 'defense': (2, 3),
        'evidence': 'image', 'note': '花费（和防御）将有所增加',
    },
    '3_panzergrenadier': {
        'name': '第 3 装甲掷弹兵团',
        'text_find': '友方德国单位行动后，本单位获得 +1+1。',
        'text_new': '其他友方德国单位行动后，本单位获得 +1+1。',
        'evidence': 'announcement',
        'quote': '旧：闪击。友方德国单位行动后，本单位获得 +1+1。／新：闪击。其他友方德国单位行动后，本单位获得 +1+1。',
    },
    '238th_regiment': {
        'name': '步兵第二百三十八联队',
        'defense': (3, 2),
        'evidence': 'image', 'note': '下调防御',
    },
    'yokosuka_e14y': {
        'name': 'E14Y 零式小型水侦',
        'text_find': '部署：预报。若指挥点数为 0，抽 1 张牌。',
        'text_new': '部署：预报。',
        'evidence': 'announcement',
        'quote': '旧：闪击，情报 2。部署：预报。若指挥点数为 0，抽 1 张牌。／新：闪击，情报 2。部署：预报。',
    },
    'cruiser_scouts': {
        'name': '巡洋舰侦察机',
        'kredits': (2, 3),
        'text_find': '压制 1 个单位并预报。若指挥点数为 0，具有情报 3。',
        'text_new': '情报 3。压制 1 个单位并预报。',
        'evidence': 'announcement',
        'quote': '旧：压制 1 个单位并预报。若指挥点数为 0，具有情报 3。／新：情报 3。压制 1 个单位并预报。／费用将增加至 3 点。',
    },
    'special_attack': {
        'name': '特攻',
        'kredits': (2, 3),
        'evidence': 'announcement', 'quote': '将它的费用提高到 3。',
    },
    'tactical_retreat': {
        'name': '暂避锋芒',
        'type': ('countermeasure', 'order'),
        'text_find': '友方单位被攻击时，在伤害造成前将其返回手中。',
        'text_new': '使 1 个花费不大于 4 的友方德国单位撤退。将 1 张复制加入手中。',
        'evidence': 'announcement',
        'quote': '旧：友方单位被攻击时，在伤害造成前将其返回手中。／新：使 1 个花费不大于 4 的友方德国单位撤退。将 1 张复制加入手中。／现在，它是指令，而非反制。',
    },
    '16th_rifles': {
        'name': '步兵第 16 团',
        'attributes_add': 'shock',
        'evidence': 'announcement', 'quote': '旧：烟幕。友方回合开始时，获得 +1+1。／新：烟幕，冲击。友方回合开始时，获得 +1+1。',
    },
    'tupolev_tu2': {
        'name': '图-2',
        'kredits': (4, 3), 'defense': (4, 3),
        'evidence': 'image', 'note': '更便宜（且更小）',
    },
    'surprise_engagement': {
        'name': '突发交战',
        'text_find': '若本回合使用过降雨牌，具有 -2 花费。',
        'text_new': '若本回合使用过降雨牌，具有 -3 花费。',
        'evidence': 'announcement',
        'quote': '旧：若本回合使用过降雨牌，具有 -2 花费。随机消灭 1 个敌方单位。抽 1 张卡组顶的单位。'
                 '／新：若本回合使用过降雨牌，具有 -3 花费。随机消灭 1 个敌方单位。抽 1 张卡组顶的单位。',
    },
    '3rd_carpathian': {
        'name': '喀尔巴阡第 3 步兵营',
        'attack': (4, 2),
        'text_find': '部署：将 1 个友方单位转换为“第 24 乌兰骑兵团”。',
        'text_new': '部署：将 1 个友方单位转换为“钢铁师”。',
        'evidence': 'announcement',
        'quote': '旧：守护。部署：将 1 个友方单位转换为“第 24 乌兰骑兵团”。／新：守护。部署：将 1 个友方单位转换为“钢铁师”。／攻击力会略有下调',
    },
    'raaf_lightning_f4': {
        'name': 'RAAF 闪电 F-4',
        'defense': (4, 5),
        'evidence': 'announcement', 'quote': '防御力一度从 5 削到 4。现在…又回到了 5。',
    },
}


def local_cards():
    data = json.loads(BASELINE.read_text(encoding='utf-8'))
    return {row['cardId']: row for row in data['cards']}


def compile_class(text, card_type=None):
    if not text:
        return None
    items = effect_lang.compile_all(text)
    chosen = (items or [{}])[0].get('name') if items else None
    return {'templates': [i.get('name') for i in (items or [])], 'chosen': chosen}


def build_delta():
    cards = local_cards()
    rows, problems = [], []
    for cid, spec in PATCH.items():
        if cid not in cards:
            problems.append({'cardId': cid, 'why': '本地基准里没有这张卡'})
            continue
        node = cards[cid]
        card = node['json']
        old = {'kredits': card.get('kredits'), 'attack': card.get('attack'), 'defense': card.get('defense'),
               'type': card.get('type'), 'attributes': list(card.get('attributes') or []),
               'text': (card.get('text') or {}).get('zh-Hans')}
        # 旧值对账（防止张冠李戴）
        for field in ('kredits', 'attack', 'defense', 'type'):
            if field in spec and old[field] != spec[field][0]:
                problems.append({'cardId': cid, 'field': field, 'local': old[field], 'expected_old': spec[field][0]})
        if 'text_find' in spec and spec['text_find'] not in (old['text'] or ''):
            problems.append({'cardId': cid, 'field': 'text', 'local': old['text'], 'expected_old_sentence': spec['text_find']})
        if 'attributes_add' in spec and spec['attributes_add'] in old['attributes']:
            problems.append({'cardId': cid, 'field': 'attributes', 'why': '该词条已存在'})
        new = dict(old)
        for field in ('kredits', 'attack', 'defense', 'type'):
            if field in spec:
                new[field] = spec[field][1]
        if 'text_find' in spec:
            new['text'] = (old['text'] or '').replace(spec['text_find'], spec['text_new'])
        if 'attributes_add' in spec:
            new['attributes'] = old['attributes'] + [spec['attributes_add']]
        rows.append({
            'cardId': cid, 'name': spec.get('name') or card.get('title', {}).get('zh-Hans'),
            'evidence': spec['evidence'], 'evidence_quote': spec.get('quote') or spec.get('note'),
            'old': old, 'new': new,
            'changed_fields': [f for f in ('kredits', 'attack', 'defense', 'type', 'attributes', 'text')
                               if old[f] != new[f]],
            'compile_old': compile_class(old['text'], old['type']),
            'compile_new': compile_class(new['text'], new['type']),
        })
    return rows, problems


def render_readme(rows, problems, api_lag):
    lines = [
        '# KARDS 2026 年 10 月平衡性调整 · 数据增量与影响预览',
        '',
        '- 来源（外部数据，仅本地对照，不重发布）：%s' % ANNOUNCEMENT,
        '- 归档：本目录（opus 正文 `opus-1259014725952339990.txt` ＋ 12 张前后对比图 ＋ `manifest.json` 逐图 sha256）',
        '- 本地基准：`artifacts/sim/kards-api/official-cards.json`（218，2026-10-07 抓取）',
        '- 结论：**只做增量与预览，不切换卡池**——模拟器硬绑定 release 218，换数据＝建 219 release 的独立批次。',
        '',
        '## 官方端点状态（抓到的事实）',
        '',
        api_lag,
        '',
        '## 12 张卡的增量（每张都带依据）',
        '',
        '| 卡 | 改动字段 | 旧 → 新 | 依据 | 编译：旧 → 新 |',
        '| --- | --- | --- | --- | --- |',
    ]
    for row in rows:
        changes = []
        for field in row['changed_fields']:
            changes.append('%s: %s → %s' % (field, row['old'][field], row['new'][field]))
        lines.append('| %s（`%s`） | %s | %s | %s | %s → %s |' % (
            row['name'], row['cardId'], '、'.join(row['changed_fields']),
            '；'.join(changes).replace('\n', ' ')[:220], row['evidence'],
            (row['compile_old'] or {}).get('chosen'), (row['compile_new'] or {}).get('chosen')))
    lines += ['', '## 对账问题（应为空）', '']
    lines += ['- 无。' if not problems else json.dumps(problems, ensure_ascii=False, indent=2)]
    return '\n'.join(lines) + '\n'


def api_lag_note():
    old_manifest = json.loads((API_DIR / 'official-graphql-2026-10-07' / 'manifest.json').read_text(encoding='utf-8'))
    new_dir = API_DIR / 'official-graphql-2026-10-15'
    if (new_dir / 'manifest.json').exists():
        new_manifest = json.loads((new_dir / 'manifest.json').read_text(encoding='utf-8'))
        old_pages = {r['file']: r['sha256'] for r in old_manifest['records']}
        new_pages = {r['file']: r['sha256'] for r in new_manifest['records']}
        same = sum(1 for f in old_pages if old_pages.get(f) == new_pages.get(f))
        return ('- 2026-10-15 重抓官方 GraphQL：共 %d 页，**%d/%d 页与 2026-10-07 逐字节相同**，'
                '总数仍 %s ⇒ 补丁尚未反映到公开端点（或端点有缓存）；'
                '因此本轮**不能用官方重抓**来替换基准，只能用补丁说明/图做增量。'
                % (len(new_pages), same, len(old_pages), new_manifest.get('total')))
    return '- 尚未在 2026-10-15 重抓官方 GraphQL（重抓脚本：tools/card_data/fetch_official.py）。'


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-dir', default=str(SRC_DIR))
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows, problems = build_delta()
    (out / 'delta.json').write_text(json.dumps({
        'source': ANNOUNCEMENT, 'baseline': str(BASELINE.relative_to(ROOT)),
        'cards': rows, 'problems': problems,
        'note': '旧值取自本地 218 基准；新值取自补丁说明原句或前后对比图；本文件不改卡池。',
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    (out / 'README.md').write_text(render_readme(rows, problems, api_lag_note()), encoding='utf-8')
    print('cards=%d problems=%d' % (len(rows), len(problems)))
    for row in rows:
        print('  %-22s %-28s %s -> %s' % (row['cardId'], '、'.join(row['changed_fields']),
                                          (row['compile_old'] or {}).get('chosen'),
                                          (row['compile_new'] or {}).get('chosen')))
    if problems:
        print('PROBLEMS:', json.dumps(problems, ensure_ascii=False, indent=2))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
