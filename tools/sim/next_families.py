"""把"下一批做什么"自动化：扫描未命中卡，按**族**排序并直接产出可派的工单。

为什么要这个工具（ITEM-0091 第四十五批）：
  前十几批里，每轮开头我都要**手工**跑一次"第一失败句聚类"来决定做什么，既慢又不可复现；
  而且手工聚类看不出"离现有模板只差一个 token"的族（例如 ot34 只差"和总部"）。
  本工具把这一步固定下来：一次运行给出**按产量排序的族清单**＋每族的样例卡＋可直接派给
  队友的任务描述骨架。它只做测量与排序，**不修改任何东西**。

跑：python -X utf8 tools/sim/next_families.py [--top 15] [--json artifacts/sim/next-families.json]

判定口径（写清楚，避免"看着像就派"）：
  · 只统计 `compile_all` 为空的卡（未命中）；
  · "第一失败句"＝该卡第一句既没被任何模板命中、也不在触发/澄清白名单里的句子；
  · 族键＝把句子里的数字统一成 N、去掉标点后取前 14 字；
  · `yield`＝该族**只差这一句**的卡数（真正能靠一族解锁的上限）。
"""
import argparse
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from facts import CardFacts  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _first_failing_sentence(text):
    """第一句"没被任何模板命中"的效果句（跳过触发/澄清句）。"""
    for sentence in effect_lang._sentences(text):
        stripped = sentence.strip()
        if not stripped:
            continue
        if effect_lang.RULE_CLARIFICATION_RE.match(stripped):
            continue
        # 引号/标点残片不是效果句（`。` 断句会把结尾的 `”` 留成"一句"）；
        # 不排除它们，族排序会被噪声族顶到榜首（本工具第一版的真实教训）。
        if not re.search(r'[0-9A-Za-z\u4e00-\u9fff]', stripped):
            continue
        if effect_lang.compile_effect(stripped) is not None:
            continue
        return stripped
    return None


def _family_key(sentence):
    key = re.sub(r'\d+', 'N', sentence)
    key = re.sub(r'[，。、；：""''（）()]', '', key)
    return key[:14]


def scan(facts):
    unmatched = []
    for card_id, card in facts.catalog.cards.items():
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        found = effect_lang.compile_all(text)
        if found and not all(item['name'] == 'choice' and not item['branches']
                             for item in found):
            continue
        row = facts.get(card_id)
        sentence = _first_failing_sentence(text)
        unmatched.append({'card_id': card_id, 'name': row['name'], 'type': row.get('type'),
                          'text': text, 'failing': sentence,
                          'trigger_known': effect_lang.trigger_known(text, row.get('type'))[0]})

    groups = defaultdict(list)
    for row in unmatched:
        if row['failing']:
            groups[_family_key(row['failing'])].append(row)

    families = []
    for key, rows in groups.items():
        sole = [r for r in rows if _sole_failing(r['text'], r['failing'])]
        families.append({
            'family': key,
            'cards': len(rows),
            'yield': len(sole),                    # 只差这一句 → 可解锁上限
            'trigger_known': sum(1 for r in rows if r['trigger_known']),
            'examples': [{'card_id': r['card_id'], 'name': r['name'],
                          'failing': r['failing'][:70]} for r in (sole or rows)[:3]],
        })
    families.sort(key=lambda f: (-f['yield'], -f['cards']))
    return {'unmatched_total': len(unmatched),
            'with_failing_sentence': sum(1 for r in unmatched if r['failing']),
            'trigger_known': sum(1 for r in unmatched if r['trigger_known']),
            'families': families,
            'unmatched_cards': unmatched}


def _sole_failing(text, failing):
    """这张牌是不是**只差这一句**（其余句子都能编译/被跳过）。"""
    fails = [s.strip() for s in effect_lang._sentences(text)
             if s.strip() and effect_lang.compile_effect(s.strip()) is None
             and not effect_lang.RULE_CLARIFICATION_RE.match(s.strip())]
    return len(fails) == 1 and fails[0] == failing


def task_prompt(family):
    ex = '；'.join('%s「%s」' % (e['name'], e['failing']) for e in family['examples'])
    return ('族「%s」：可解锁 ≤%d 张，样例：%s。'
            '要求：模板整句锚定（说不清就拒绝）；真实牌正例≥1、反例≥1；'
            '若效果依赖事件上下文（伤害量/抽牌张数/事件计数），run 必须要求显式参数并在缺失时拒绝；'
            '测试只写自建文件，不改核心与台账。' % (family['family'], family['yield'], ex))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--top', type=int, default=15)
    parser.add_argument('--json', default='')
    args = parser.parse_args()
    report = scan(CardFacts())
    print('未命中 %d 张（其中 %d 张能定位到第一失败句、%d 张触发已知）'
          % (report['unmatched_total'], report['with_failing_sentence'],
             report['trigger_known']))
    print('按可解锁数排序的族（top %d）：' % args.top)
    for family in report['families'][:args.top]:
        print('  ≤%-2d 张 | 族共 %-3d | 触发已知 %-3d | %s'
              % (family['yield'], family['cards'], family['trigger_known'], family['family']))
        for example in family['examples'][:2]:
            print('        · %s %s' % (example['card_id'], example['failing']))
    if args.json:
        target = ROOT / args.json
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
