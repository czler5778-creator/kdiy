# -*- coding: utf-8 -*-
"""W-17：卡牌衍生关系图谱（veteran / can_create / 生成 / 转化 / 复制 / 晋升）。

数据来源：
  · `data/mechanics/library-v<当前版本>.sqlite3` 的 `relations` 表（官方关系：can_create、BecomesVeteran、VeteranOf）；
  · 卡池属性 `BecomesVeteran:<id>` / `VeteranOf:<base>`（与晋升实现同源）；
  · 牌文引号具名引用（“X”）：按上下文分类为 生成/转化/复制/晋升，并解析到卡池 id；
    授予能力整句引用（引号内是完整句子）不算卡牌引用。

一致性问题如实记录：未解析名称、别名（官方名与牌文名不一致）、悬空引用（target 不在卡池）。
"""
import json
import pathlib
import re
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

OUT = ROOT / "data" / "mechanics" / ("derived-relations-v%s.json" % _layout.game_version())
QUOTED = re.compile(r'[“"]([^”"]{1,24})[”"]')

# 牌文名与卡池名的已知别名（官方 EN/中文差异／历史拼写；逐条在别名表里可审计）
ALIASES = {
    '主动声纳': 'active_sonar',          # 冻结牌文写“声纳”，官方卡名“主动声呐”
    'D3A 九九舰爆': 'aichi_d3a2',        # 牌文简称，卡池名带 “D3A2”
}


def _name_index(facts):
    names = {}
    for cid in facts.catalog.cards:
        name = (facts.get(cid).get('name') or '').strip()
        if name:
            names.setdefault(name, []).append(cid)
    try:
        import weather_cards
        for row in weather_cards.all_weather_cards():
            names.setdefault(row['name'], []).append(row['id'])
    except Exception:                                    # noqa: BLE001
        pass
    return names


def _looks_like_sentence(name):
    return ('。' in name or '，' in name or '时，' in name or len(name) > 16
            or name.startswith(('移至', '本回合', '友方', '敌方', '抽', '造成', '使',
                                '无法', '不能', '每', '若')))


def classify_quote(text, start, end):
    """按引号前后文判定引用种类。"""
    before = text[max(0, start - 14):start]
    after = text[end:end + 14]
    window = before + after
    if '转化为' in window or '转换为' in window:
        return 'transforms'
    if '复制' in window:
        return 'copies'
    if '升为老兵' in window:
        return 'promotes'
    if '加入' in after or '加入' in before or '将' in before and '个' in before:
        return 'generates'
    if '获得' in before or '具有' in before:
        return 'grants'
    return 'mentions'


def build(facts=None):
    from facts import CardFacts
    facts = facts or CardFacts()
    names = _name_index(facts)
    rows = []
    # ① 官方 relations 表
    import sqlite3
    db = _layout.library_db_path()
    try:
        con = sqlite3.connect(str(db))
        cur = con.cursor()
        cur.execute("select json from relations")
        for (blob,) in cur.fetchall():
            rel = json.loads(blob)
            rows.append({
                'kind': rel.get('kind'),
                'source': rel.get('card_id'),
                'target_name': '',
                'target': rel.get('target'),
                'fragment': '',
                'source_of_truth': 'library-v%s.relations' % _layout.game_version(),
                'status': ('resolved' if rel.get('target') in facts.catalog.cards
                           else 'dangling'),
            })
        con.close()
    except Exception as exc:                             # noqa: BLE001
        rows.append({'kind': 'library_error', 'source': '', 'target_name': '',
                     'target': None, 'fragment': str(exc),
                     'source_of_truth': 'library-v%s.relations' % _layout.game_version(), 'status': 'error'})
    # ② 属性层 veteran（与晋升实现同源）
    for cid in facts.catalog.cards:
        for attr in facts.raw_attributes.get(cid, []) or []:
            if not isinstance(attr, str):
                continue
            if attr.startswith('BecomesVeteran:'):
                target = attr.split(':', 1)[1]
                rows.append({'kind': 'BecomesVeteran', 'source': cid, 'target_name': '',
                             'target': target, 'fragment': attr,
                             'source_of_truth': 'facts.raw_attributes',
                             'status': 'resolved' if target in facts.catalog.cards else 'dangling'})
            elif attr.startswith('VeteranOf:'):
                target = attr.split(':', 1)[1]
                rows.append({'kind': 'VeteranOf', 'source': cid, 'target_name': '',
                             'target': target, 'fragment': attr,
                             'source_of_truth': 'facts.raw_attributes',
                             'status': 'resolved' if target in facts.catalog.cards else 'dangling'})
    # ③ 牌文引号引用
    for cid in sorted(facts.catalog.cards):
        text = facts.get(cid).get('effect') or ''
        for match in QUOTED.finditer(text):
            name = match.group(1).strip()
            if _looks_like_sentence(name):
                rows.append({'kind': 'ability_quote', 'source': cid, 'target_name': name,
                             'target': None, 'fragment': text[max(0, match.start() - 8):match.end() + 4],
                             'source_of_truth': 'card_text', 'status': 'not_a_card_reference'})
                continue
            kind = classify_quote(text, match.start(), match.end())
            target = None
            status = 'unresolved'
            candidates = list(names.get(name, []))
            if len(candidates) == 1:
                target, status = candidates[0], 'resolved'
            elif candidates:
                # 同名多版本（老兵与基础版同名／同名不同卡）：优先**基础版**（无 VeteranOf），
                # 再按 id 排序取第一个——确定性，并保留 candidates 供审计。
                def _rank(cid):
                    attrs = facts.raw_attributes.get(cid, []) or []
                    is_vet = any(isinstance(a, str) and a.startswith('VeteranOf:')
                                 for a in attrs)
                    return (1 if is_vet else 0, cid)
                ordered = sorted(candidates, key=_rank)
                target, status = ordered[0], 'resolved_multi'
            elif name in ALIASES and ALIASES[name] in facts.catalog.cards:
                target, status = ALIASES[name], 'alias'
            rows.append({'kind': kind, 'source': cid, 'target_name': name,
                         'target': target, 'fragment': text[max(0, match.start() - 8):match.end() + 4],
                         'candidates': candidates if len(candidates) > 1 else [],
                         'source_of_truth': 'card_text', 'status': status})
    status = Counter(row['status'] for row in rows)
    kinds = Counter(row['kind'] for row in rows)
    payload = {
        'schema': 1,
        'item': 'ITEM-0091',
        'task': 'W-17',
        'relations': rows,
        'by_kind': dict(kinds),
        'by_status': dict(status),
        'unresolved': [row for row in rows if row['status'] == 'unresolved'],
        'aliases': ALIASES,
        'assumption': ('衍生关系＝官方 relations 表＋属性层 veteran＋牌文引号引用（按上下文分类）。'
                       '引号内是完整句子的按"授予能力"排除（不是卡牌引用）；'
                       '未解析名称如实列出，不猜。'),
    }
    # 来源绑定（ITEM-0097-DERIVED-HASH-BINDING）：产物写明由哪份机制库生成、其字节哈希是多少，
    # 这样"派生文件是否与主库一致"可以被机器核对，而不是靠人记。
    import hashlib
    source_path = pathlib.Path(_layout.library_db_path())
    if not source_path.is_absolute():
        source_path = ROOT / source_path
    source_rel = source_path.relative_to(ROOT).as_posix()
    payload['generated_from'] = ('tools/sim/derived_relations.py（读 %s 的 relations 表 '
                                 '+ CardFacts 属性层 + 牌文引号引用）' % source_rel)
    payload['source_sha256'] = {source_rel: hashlib.sha256(source_path.read_bytes()).hexdigest()}
    payload['library_version'] = getattr(facts, 'library_version', None)
    return payload


def write(payload=None):
    payload = payload or build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return OUT


def main():
    payload = build()
    path = write(payload)
    print('已写', path.relative_to(ROOT))
    print('关系数:', len(payload['relations']), '| by_kind:', payload['by_kind'])
    print('by_status:', payload['by_status'])
    print('未解析:', [(r['source'], r['target_name']) for r in payload['unresolved']][:10])
    return 0


if __name__ == '__main__':
    sys.exit(main())
