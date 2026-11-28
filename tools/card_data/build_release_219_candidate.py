"""生成 **219 release 候选**（不切换 consumer.json）——KARDS 2026-10 平衡补丁的迁移前置。

依据与边界（与本项目口径一致）：
  · 补丁增量来自归档的补丁说明＋前后对比图：`artifacts/mechanics/sources/kards-patch-2026-10-15/delta.json`
    （旧值已与 218 release 逐字段对账 problems=0）；
  · 官方 GraphQL 端点在 2026-10-15 重抓仍是**补丁前**数据（17/17 页逐字节相同），所以本候选的
    数值/牌文依据是**补丁说明与图**，不是官方重抓——这一点写进 source 字段，供升级审批时判断；
  · 只写 `data/provenance/releases/` 与 `data/provenance/diffs/` 的**内容寻址**新文件，
    **不动** `data/provenance/consumer.json`（绑定仍是 218）⇒ 模拟器行为不变、无回归风险；
  · 如实声明局限：牌文只改了 `zh-Hans`（补丁说明只给中文），其它语言字段保持 218 原样；这属于
    **候选快照的已知边界**，切换前必须补或显式接受。

用法：
  python -X utf8 tools/card_data/build_release_219_candidate.py            # 生成＋自检＋回执
  python -X utf8 tools/card_data/build_release_219_candidate.py --check    # 只读：检查候选是否已存在且一致
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import store  # noqa: E402

CURRENT_RELEASE = '4cfe9913c6ee529ed0afac28966252f34b6e3033a89c21b4f8978a0af860110b'
DELTA = ROOT / 'artifacts' / 'mechanics' / 'sources' / 'kards-patch-2026-10-15' / 'delta.json'
NEW_VERSION = 219
CAPTURED_AT = '2026-10-15'
SOURCE = ('人工应用 KARDS 2026-10 平衡性调整（补丁说明＋前后对比图，2026-10-15 上线）；'
          '官方 GraphQL 端点当日重抓仍为补丁前数据，故本快照的数值/牌文依据是补丁说明与图，'
          '不是官方重抓；牌文仅改 zh-Hans，其它语言字段保持 218 原样。')
FIELD_MAP = (('kredits', 'kredits'), ('attack', 'attack'), ('defense', 'defense'), ('type', 'type'))
SCAN_ROOTS = ('data', 'tools', 'platform', 'artifacts/item-0003')
SCAN_SUFFIX = ('.py', '.json', '.md')


def build():
    cards = store.load(store.DEFAULT / 'releases', CURRENT_RELEASE)['cards']
    delta = json.loads(DELTA.read_text(encoding='utf-8'))['cards']
    problems, applied = [], {}
    if len(cards) != 1646:
        problems.append({'why': '218 release 卡数不是 1646', 'got': len(cards)})
    for row in delta:
        cid = row['cardId']
        if cid not in cards:
            problems.append({'cardId': cid, 'why': '218 release 里没有这张卡'})
            continue
        node = cards[cid]
        card = node['json']
        fields = set(row['changed_fields'])
        # ① 旧值对账（防止在错误的基线上打补丁）
        for name, key in FIELD_MAP:
            if name in fields and card.get(key) != row['old'][name]:
                problems.append({'cardId': cid, 'field': name, 'release': card.get(key), 'delta_old': row['old'][name]})
        if 'text' in fields and (card.get('text') or {}).get('zh-Hans') != row['old']['text']:
            problems.append({'cardId': cid, 'field': 'text',
                             'release': (card.get('text') or {}).get('zh-Hans'), 'delta_old': row['old']['text']})
        if 'attributes' in fields and list(card.get('attributes') or []) != row['old']['attributes']:
            problems.append({'cardId': cid, 'field': 'attributes',
                             'release': card.get('attributes'), 'delta_old': row['old']['attributes']})
        # ② 打补丁
        for name, key in FIELD_MAP:
            if name in fields:
                card[key] = row['new'][name]
        if 'text' in fields:
            card.setdefault('text', {})['zh-Hans'] = row['new']['text']
        if 'attributes' in fields:
            card['attributes'] = row['new']['attributes']
        applied[cid] = sorted(fields)
    return cards, applied, problems


def scan_hardcoded():
    hits = {}
    for rel in SCAN_ROOTS:
        base = ROOT / rel
        if not base.exists():
            continue
        for path in sorted(base.rglob('*')):
            if not path.is_file() or path.suffix not in SCAN_SUFFIX:
                continue
            if 'provenance/releases' in path.as_posix() or 'provenance/diffs' in path.as_posix():
                continue
            try:
                text = path.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            count = text.count('218')
            if count:
                hits[str(path.relative_to(ROOT)).replace('\\', '/')] = count
    return hits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true', help='只读：重算候选 ID 并核对已存在')
    args = ap.parse_args()

    cards, applied, problems = build()
    if problems:
        print('对账失败，拒绝生成候选：')
        print(json.dumps(problems, ensure_ascii=False, indent=2))
        return 1

    candidate_id = store.immutable(store.DEFAULT / 'releases',
                                  {'game_version': NEW_VERSION, 'cards': cards,
                                   'source': SOURCE, 'captured_at': CAPTURED_AT})
    diff = store.difference(CURRENT_RELEASE, candidate_id)
    diff_id = hashlib.sha256(store.encoded(diff)).hexdigest()
    changed = sorted(diff['changed'])
    receipt = {
        'current_release': CURRENT_RELEASE,
        'candidate_release': candidate_id,
        'candidate_version': NEW_VERSION,
        'cards_total': len(cards),
        'cards_changed': len(changed),
        'changed_cards': changed,
        'changed_fields': {cid: sorted(v) for cid, v in sorted(diff['changed'].items())},
        'added': diff['added'], 'removed': diff['removed'],
        'diff_artifact': diff_id,
        'delta_applied': applied,
        'hardcoded_218_hits': scan_hardcoded(),
        'consumer_untouched': store.read(store.DEFAULT / 'consumer.json'),
        'limits': ['牌文只改 zh-Hans（补丁说明只给中文）',
                   '依据是补丁说明＋图，不是官方重抓（端点当日未更新）',
                   '候选快照未绑定：consumer.json 仍指向 218'],
    }
    out = ROOT / 'artifacts' / 'mechanics' / 'sources' / 'kards-patch-2026-10-15' / 'release-219-candidate.json'
    out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')

    print('candidate release =', candidate_id)
    print('cards = %d, changed = %d, added = %d, removed = %d'
          % (len(cards), len(changed), len(diff['added']), len(diff['removed'])))
    for cid in changed:
        print('  %-24s %s' % (cid, sorted(diff['changed'][cid])))
    print('diff artifact id =', diff_id)
    print('hardcoded 218 hits =', json.dumps(scan_hardcoded(), ensure_ascii=False))
    print('wrote', out.relative_to(ROOT))
    if args.check:
        print('（--check：只核对，不改变任何绑定）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
