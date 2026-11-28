"""只读扫描：①「已实现但没认账」的卡 ②未接线按触发头分族 ③两把尺缺口摘要。

用途（每轮开工第 0 步，约 5–15 秒）：
    python -X utf8 tools/sim/audit_uncredited.py

设计原则：**只读**，不写任何台账、不碰 pin、不改状态；发现候选后仍需按族层规则做**逐卡运行验证**。
"""
import collections
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import card_rule_channels as channels
import effect_lang as el
import receipt_execution_coverage as receipt
from facts import CardFacts


def main():
    facts = CardFacts()
    report = receipt.audit(facts)
    states = {row['card_id']: row['state'] for row in report['rows']}
    cov = el.coverage_multi(facts)
    print('=' * 78)
    print('两把尺：编译 complete=%s partial=%s unmatched=%s ｜ 执行 未接线=%s（total=%s）'
          % (cov['complete'], cov['partial'], cov['unmatched'],
             len([1 for s in states.values() if s == '触发已归类但未接线']),
             report.get('ruler_total') or cov['cards_with_text']))
    print('=' * 78)

    # ① 已实现通道但没认账
    uncredited = []
    for cid, state in states.items():
        if state != '触发已归类但未接线':
            continue
        text = (facts.get(cid).get('effect') or '').replace('\r', ' ').strip()
        hit = channels.recognized(text, facts.get(cid).get('type'))
        if hit is not None:
            uncredited.append((cid, hit['channel'], text[:46]))
    print('\n① 已实现通道但未认账：%d 张（先逐卡运行验证，再进兜底白名单）' % len(uncredited))
    for cid, ch, text in uncredited[:40]:
        print('   %-24s %-24s %s' % (cid, ch, text))

    # ② 未接线按触发头分族
    groups = collections.defaultdict(list)
    for cid, state in states.items():
        if state != '触发已归类但未接线':
            continue
        text = (facts.get(cid).get('effect') or '').replace('\r', ' ').strip()
        m = re.match(r'^(?:一回合一次[，,]\s*|每回合[，,]\s*)?(.{1,16}?时)[，,]', text)
        key = re.sub(r'\d+', 'N', m.group(1)) if m else '（静态/无触发头）'
        groups[key].append(cid)
    print('\n② 未接线按触发头分族（挑 4–6 张同形＝一轮族批）：')
    for key, ids in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:20]:
        print('   %3d  %-22s 例: %s' % (len(ids), key, ', '.join(ids[:3])))

    # ③ 编译尺 unmatched 的文本形状（前 15 条最短的，便于挑模板批）
    unmatched = []
    for cid in facts.catalog.cards:
        text = (facts.get(cid).get('effect') or '').replace('\r', ' ').strip()
        if not text:
            continue
        found = el.compile_all(text)
        if (not found or all(i['name'] == 'choice' and not i['branches'] for i in found)) \
                and channels.recognized(text, facts.get(cid).get('type')) is None:
            unmatched.append((len(text), cid, text))
    unmatched.sort()
    print('\n③ 编译尺 unmatched 最短 %d 张（模板批候选）：' % min(15, len(unmatched)))
    for _, cid, text in unmatched[:15]:
        print('   %-24s %s' % (cid, text[:56]))


if __name__ == '__main__':
    main()
