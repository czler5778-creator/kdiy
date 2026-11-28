"""效果编译器的**全池快照**：拆分/重构 effect_lang 时用它证明"零行为漂移"。

跑：
  python -X utf8 tools/sim/effect_snapshot.py --write artifacts/sim/effect-lang-baseline.json
  python -X utf8 tools/sim/effect_snapshot.py --compare artifacts/sim/effect-lang-baseline.json

快照内容（全部来自真实卡池，不手抄）：
  · 每张牌 `compile_all()` 的模板名序列（顺序敏感）；
  · 每张牌 `compile_effect()` 选中模板名与 partial 标记；
  · 覆盖率读数（complete/partial/unmatched/templates）与逐模板命中数；
  · 注册表里模板名与其**优先级顺序**。

比较是**逐卡**的：差一张就失败并打印差异明细。--compare 退出码非 0 表示漂移。
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from effect_registry import effect_order  # noqa: E402
from facts import CardFacts  # noqa: E402


def snapshot():
    facts = CardFacts()
    cards = {}
    for card_id, card in facts.catalog.cards.items():
        text = card.get('effect') or ''
        if not text.strip():
            continue
        compiled = effect_lang.compile_effect(text, facts.get(card_id).get('type'))
        found = effect_lang.compile_all(text)
        # 逐卡分类与 `coverage_multi` **同一口径**（第二十一批统一）：
        # 没有模板命中、或只命中"没有分支的抉择"→ unmatched；否则看触发是否已知。
        if not found or all(item['name'] == 'choice' and not item['branches'] for item in found):
            # goal 轮 104：**非模板通道**认账（授句族等经 `grant_ability` 兜底执行）——与
            # `coverage_multi` 逐字同口径，避免两处分类漂移
            try:
                import card_rule_channels as _channels
                _channel = _channels.recognized(text, facts.get(card_id).get('type'))
            except Exception:                            # noqa: BLE001
                _channel = None
            klass = 'complete' if _channel is not None else 'unmatched'
        elif effect_lang.semantics_complete(text, facts.get(card_id).get('type')):
            klass = 'complete'
        else:
            klass = 'partial'
        cards[card_id] = {
            'all': [item['name'] for item in found],
            'chosen': compiled['name'] if compiled else None,
            'partial': bool(compiled.get('partial')) if compiled else None,
            'coverage_class': klass,
        }
    coverage = effect_lang.coverage_multi(facts)
    return {
        'item': 'ITEM-0091',
        'scope': 'effect_lang 全池编译快照；拆分/重构的行为等价守卫',
        'cards': cards,
        'coverage': {key: value for key, value in coverage.items() if key != 'by_template'},
        'by_template': coverage['by_template'],
        'templates': [name for name, _ in effect_lang.PATTERNS],
        'template_order': list(effect_order()),
    }


def compare(baseline, current):
    problems = []
    if baseline['coverage'] != current['coverage']:
        problems.append({'kind': 'coverage', 'baseline': baseline['coverage'],
                         'current': current['coverage']})
    if baseline['by_template'] != current['by_template']:
        problems.append({'kind': 'by_template', 'baseline': baseline['by_template'],
                         'current': current['by_template']})
    if baseline['template_order'] != current['template_order']:
        problems.append({'kind': 'template_order',
                         'baseline': baseline['template_order'],
                         'current': current['template_order']})
    base_cards, now_cards = baseline['cards'], current['cards']
    for card_id in sorted(set(base_cards) | set(now_cards)):
        before, after = base_cards.get(card_id), now_cards.get(card_id)
        if before != after:
            problems.append({'kind': 'card', 'card_id': card_id,
                             'baseline': before, 'current': after})
    return problems


def class_counts(data):
    """逐卡 `coverage_class` 的分布，用来与 `coverage_multi` 的总数对账。"""
    counts = {'complete': 0, 'partial': 0, 'unmatched': 0}
    for row in data['cards'].values():
        counts[row['coverage_class']] += 1
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', metavar='PATH')
    parser.add_argument('--compare', metavar='PATH')
    parser.add_argument('--diff-out', metavar='PATH',
                        help='把 --compare 的**全部**差异写成 JSON（不截断），供回执引用')
    args = parser.parse_args()
    data = snapshot()
    if args.write:
        target = pathlib.Path(args.write)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', target)
    if args.compare:
        baseline = json.loads(pathlib.Path(args.compare).read_text(encoding='utf-8'))
        problems = compare(baseline, data)
        card_rows = [row for row in problems if row['kind'] == 'card']
        counts = class_counts(data)
        coverage = data['coverage']
        aligned = (counts['complete'] == coverage['complete']
                   and counts['partial'] == coverage['partial']
                   and counts['unmatched'] == coverage['unmatched'])
        print('逐卡比较：%d 张；差异 %d 处（其中逐卡 %d 张）'
              % (len(data['cards']), len(problems), len(card_rows)))
        print('口径对账：逐卡分类 %s vs 覆盖率 %s → %s'
              % (counts, {k: coverage[k] for k in ('complete', 'partial', 'unmatched')},
                 '一致' if aligned else '不一致'))
        for row in problems[:20]:
            print('  ', json.dumps(row, ensure_ascii=False)[:400])
        if args.diff_out:
            diff = {'item': 'ITEM-0091', 'baseline': args.compare,
                    'current_coverage': data['coverage'],
                    'class_counts': counts, 'definitions_aligned': aligned,
                    'changed_cards': [row['card_id'] for row in card_rows],
                    'problems': problems}
            pathlib.Path(args.diff_out).write_text(
                json.dumps(diff, ensure_ascii=False, indent=2), encoding='utf-8')
            print('全部差异已写', args.diff_out)
        if problems or not aligned:
            print('行为漂移或口径不一致：失败')
            return 1
        print('行为等价：通过（覆盖率与逐卡模板序列完全一致；逐卡分类与覆盖率同口径）')
        return 0
    print(json.dumps({k: v for k, v in data.items() if k not in ('cards', 'template_order')},
                     ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
