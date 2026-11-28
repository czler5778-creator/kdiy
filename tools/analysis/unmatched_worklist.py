"""**unmatched 剩余工作清单**（goal 轮 107）：把编译尺 unmatched 的卡按**官方 EN 形状**分类，
产出"下一步施工序"（哪条通道实现：主动模板／静态光环／触发观察者／机制缺口）。

分类依据（只用官方 EN 字段，不猜）：
  · `Deployment:` / `Destruction:` / `Order` 前缀 ⇒ 触发面（主动模板或观察者）；
  · `when|whenever|after|while` ⇒ 触发观察者；
  · `cannot|can't|ignores|cost less|counts as` ⇒ **静态规则/光环**；
  · `Forecast` ⇒ **机制缺口**（已知未建模）；
  · `if|unless` ⇒ 条件槽；
  · 其余 ⇒ 主动效果（补模板）。
产物：`artifacts/sim/full-pool-20261016/unmatched-worklist.json`
用法：`python -X utf8 tools/analysis/unmatched_worklist.py`
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

from facts import CardFacts                       # noqa: E402
from effect_lang import compile_effect            # noqa: E402

OUT = ROOT / 'artifacts/sim/full-pool-20261016/unmatched-worklist.json'
def _current_library_path():
    """当前机制库路径：按 tools/provenance/layout.py 的 library_path() 派生，不再写死版本号。"""
    try:
        sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
        import layout
        path = pathlib.Path(layout.library_path())
        return path if path.is_absolute() else ROOT / path
    except Exception:
        # 兜底：按 data/mechanics/library-v<N>.json 的最大版本号派生（不写死 N）
        found = sorted((ROOT / 'data' / 'mechanics').glob('library-v*.json'),
                       key=lambda p: int(''.join(c for c in p.stem if c.isdigit()) or 0))
        if not found:
            raise
        return found[-1]


EN_PATH = _current_library_path()

TRIGGER_RE = re.compile(r'^(Deployment|Destruction|Order|Pincer|Ambush)', re.I)
OBSERVER_RE = re.compile(r'\b(when|whenever|after|while|each time)\b', re.I)
STATIC_RE = re.compile(r'\b(cannot|can\'t|ignores|cost less|counts as|also counts)\b', re.I)
MECHANISM_RE = re.compile(r'\bForecast\b', re.I)
CONDITION_RE = re.compile(r'\b(if|unless)\b', re.I)


def classify(en_text):
    text = (en_text or '').strip()
    if not text:
        return 'no_english_text'
    if MECHANISM_RE.search(text):
        return 'mechanism_gap:forecast'
    if STATIC_RE.search(text):
        return 'static_rule_or_aura'
    if TRIGGER_RE.search(text):
        return 'trigger_face'
    if OBSERVER_RE.search(text):
        return 'trigger_observer'
    if CONDITION_RE.search(text):
        return 'condition_slot'
    return 'active_effect_template'


def main():
    facts = CardFacts()
    library = json.loads(EN_PATH.read_text(encoding='utf-8'))
    rows = []
    for cid in facts.catalog.cards:
        card = facts.get(cid)
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        if compile_effect(text, card.get('type')) is not None:
            continue
        raw = library['cards'].get(cid) or {}
        en = ((raw.get('text') or {}).get('en-EN') or '').strip()
        route = classify(en)
        rows.append({'card_id': cid, 'type': card.get('type'), 'route': route,
                     'zh': text[:70], 'en': en[:90]})
    counts = {}
    for row in rows:
        counts[row['route']] = counts.get(row['route'], 0) + 1
    by_route = {}
    for row in rows:
        by_route.setdefault(row['route'], []).append(row['card_id'])
    payload = {
        'total_unmatched': len(rows),
        'counts_by_route': dict(sorted(counts.items(), key=lambda kv: -kv[1])),
        'cards_by_route': {k: sorted(v) for k, v in sorted(by_route.items())},
        'rows': rows,
        'basis': ('按官方 EN 形状分类（Deployment/Destruction 前缀→触发面；when/after→观察者；'
                  'cannot/ignores/cost less→静态规则或光环；Forecast→机制缺口；if/unless→条件槽；其余→主动效果）'),
        'next_step_order': ['active_effect_template', 'static_rule_or_aura', 'trigger_observer',
                            'condition_slot', 'trigger_face', 'mechanism_gap:forecast'],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print('unmatched 总数:', len(rows))
    print('按通道分类:')
    for route, count in payload['counts_by_route'].items():
        print('  %-26s %3d' % (route, count))
    print('产物:', OUT.name)


if __name__ == '__main__':
    main()
