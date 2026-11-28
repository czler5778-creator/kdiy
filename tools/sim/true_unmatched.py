"""**真·未匹配清单（现算）**（ITEM-0091，goal 轮 180；轮 179 教训固化）。

背景：`artifacts/sim/full-pool-20261016/unmatched-worklist.json` 是**旧分析**——它的
`route=trigger_observer/active_effect_template` 列表里多数卡其实**已由非模板通道认账**
（例：5 张总部阈值卡 `ats`/`island_hopping`/`ride_of_the_valkyries`/`road_to_berlin`/`rule_the_skies`
都已被 `grant_ability` 通道记为 complete）。轮 179 按旧清单选型白费约 10 分钟。

本工具**现算**，与编译尺同口径：
  · 真·未匹配 ＝ `compile_all(text) == []` **且** `card_rule_channels.recognized(text, type) is None`；
  · 额外标 `simple`（牌文无触发/条件词：时/后/若/如果/否则/直到/每/亡计/揭示）——这些通常是"模板缺形状"，
    批量实现最划算；
  · 输出 JSON 供选题与台账引用。

用法：`python -X utf8 tools/sim/true_unmatched.py [--json PATH] [--simple]`
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

TRIGGER_WORDS_RE = re.compile(r'(时|后|若|如果|否则|直到|每|亡计|揭示)')
DEFAULT_JSON = ROOT / 'artifacts' / 'sim' / 'full-pool-20261016' / 'true-unmatched.json'


def compute():
    from facts import CardFacts
    import card_rule_channels
    import effect_lang

    facts = CardFacts()
    rows = []
    for card_id in sorted(facts.catalog.cards):
        card = facts.get(card_id)
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        if effect_lang.compile_all(text):
            continue
        if card_rule_channels.recognized(text, card.get('type')):
            continue
        rows.append({'card_id': card_id, 'type': card.get('type'),
                     'simple': not bool(TRIGGER_WORDS_RE.search(text)),
                     'text': text.replace('\r', ' ').replace('\n', ' ')})
    return {'total': len(rows), 'simple_total': sum(1 for row in rows if row['simple']),
            'rows': rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description='真·未匹配清单（现算）')
    parser.add_argument('--json', default=str(DEFAULT_JSON))
    parser.add_argument('--simple', action='store_true', help='只列出无触发/条件的卡')
    args = parser.parse_args(argv)
    data = compute()
    print('真·未匹配: %d（其中无触发/条件: %d）' % (data['total'], data['simple_total']))
    for row in data['rows']:
        if args.simple and not row['simple']:
            continue
        print('%-24s %-9s %s' % (row['card_id'], row['type'], row['text'][:76]))
    path = pathlib.Path(args.json)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print('明细 →', path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
