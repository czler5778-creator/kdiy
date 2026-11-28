"""Cross-check official Chinese card wording for the key mechanics against the archived rule texts.

For each mechanism keyword we list official zh-Hans occurrences with the card ids, so the
owner's glossary wording can be compared with the client/website API text verbatim.
"""
import json, pathlib, re

OUT = pathlib.Path('artifacts/client/online-cards')
KEYWORDS = ['伏击', '冲击', '压制', '抑制', '烟幕', '重甲', '老兵', '奋战', '闪击', '守护',
            '钳击', '收缴', '支援阵线', '前线', '士气伤害', '指挥点', '交战', '对战']

def load_zh():
    sha = (OUT / 'LATEST-ZH').read_text().strip()
    data = json.loads((OUT / f'online-cards-zh-{sha}.json').read_text(encoding='utf-8'))
    cards = []
    for item in data:
        card = item.get('json') if isinstance(item, dict) and isinstance(item.get('json'), dict) else item
        cards.append(card)
    return sha, cards

def main():
    sha, cards = load_zh()
    report = {}
    for kw in KEYWORDS:
        hits = []
        for c in cards:
            text = (c.get('text') or {}).get('zh-Hans') or ''
            title = (c.get('title') or {}).get('zh-Hans') or ''
            if kw in text or kw in title:
                hits.append(dict(id=c.get('id'), title=title, type=c.get('type'),
                    where='title' if kw in title else 'text',
                    snippet=(text[:160] if kw in text else title)))
        report[kw] = dict(cards=len(hits), examples=hits[:6])
    out = OUT / f'wording-crosscheck-{sha}.json'
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for kw, r in report.items():
        print(f"{kw}: {r['cards']} 张卡出现")
        for e in r['examples'][:3]:
            print(f"    {e['id']} [{e['type']}] {e['snippet'][:110]}")

if __name__ == '__main__':
    main()
