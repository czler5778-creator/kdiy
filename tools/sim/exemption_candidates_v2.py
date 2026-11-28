"""轮 273：**豁免候选清单（可签认版）生成器**（只读）。

与 `exemption_candidates.py`（草案版）的区别：本工具按**真实原因**分档，而不是按牌文关键词猜：
  · `plan`  ：`effects_trigger_dispatch.plan_trigger_head(text)` 是否有计划（触发头是否被认）；
  · `templates`：编译尺命中的模板名；
  · `static1/static2`：静态批1／静态批2 是否 `parse` 命中；
  · `refuse`：计划里声明的拒绝原因（conditional_body 等）；
  · 裁定族关键词（R53/R55–R60）单独标注。
输出：
  · `artifacts/sim/full-pool-20261016/exemption-candidates-v2.json`
  · `docs/tasks/ITEM-0091-豁免候选清单-可签认.md`

用法：python -X utf8 tools/sim/exemption_candidates_v2.py
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))

import effect_lang                             # noqa: E402
import effects_static_batch as sb1            # noqa: E402
import effects_static_batch2 as sb2           # noqa: E402
import effects_trigger_dispatch as td         # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402
from facts import CardFacts                    # noqa: E402

OUT_JSON = ROOT / 'artifacts' / 'sim' / 'full-pool-20261016' / 'exemption-candidates-v2.json'
OUT_DOC = ROOT / 'docs' / 'tasks' / 'ITEM-0091-豁免候选清单-可签认.md'

RULING_TAGS = (
    ('R53 预报（天气子系统未建）', ('预报',)),
    ('R59/R60 转换为单位', ('转换为 1 个单位', '转换为1个单位', '转换为此单位')),
    ('R57 复制/落点', ('复制', '加入你的手牌')),
    ('R55 构筑之外', ('构筑之外', '卡组之外')),
    ('R56 唯一/并列', ('唯一',)),
    ('R58 算作/兵种并集', ('算作',)),
)


def ruling_tag(text):
    for label, tokens in RULING_TAGS:
        if any(token in text for token in tokens):
            return label
    return None


def classify(card_id, card, text):
    """返回 (档位, 证据 dict)。档位是"为什么还没接"的直接原因。"""
    try:
        templates = [item.get('name') for item in effect_lang.compile_all(text)]
    except Exception:                             # noqa: BLE001
        templates = []
    try:
        plan = td.plan_trigger_head(text)
    except Exception:                             # noqa: BLE001
        plan = None
    try:
        s1 = sb1.parse(text)
    except Exception:                             # noqa: BLE001
        s1 = None
    try:
        s2 = sb2.parse(text)
    except Exception:                             # noqa: BLE001
        s2 = None
    evidence = {'templates': templates,
                'plan_head': plan[0] if plan else None,
                'plan_refuse': (plan[2].get('refuse') if plan else None),
                'static_batch1': (s1.get('class') if s1 else None),
                'static_batch2': (s2.get('class') if s2 else None),
                'ruling': ruling_tag(text)}
    if evidence['ruling']:
        return evidence['ruling'], evidence
    if evidence['static_batch1'] or evidence['static_batch2']:
        return '静态解析器已命中（接线即可）', evidence
    if plan is not None:
        if evidence['plan_refuse']:
            return '触发头已认但正文拒绝（%s）' % evidence['plan_refuse'], evidence
        return '触发头已认（producer/白名单未覆盖）', evidence
    if templates:
        return '模板已编译（执行派发点缺失）', evidence
    return '无触发头且无模板（需新机制）', evidence


def recommendation(bucket):
    if bucket.startswith('R5'):
        return '按对应裁定实现该机制族（逐族一批，可批量验收）'
    if bucket.startswith('静态解析器'):
        return '接现有静态桥（auras/deploy_effects）后逐卡复测'
    if bucket.startswith('触发头已认'):
        return '补 producer 派发点或进 dispatch 白名单（逐卡真实流程复测）'
    if bucket.startswith('模板已编译'):
        return '补执行派发点（指令/部署/回合等），属接线工作'
    return '需要新机制或裁定；**建议列入豁免候选**（附证据）'


def main():
    facts = CardFacts()
    report = receipt.audit(facts)
    rows = [row for row in report['rows'] if row['state'] == '触发已归类但未接线']
    buckets = {}
    records = []
    for row in rows:
        card_id = row['card_id']
        card = facts.get(card_id)
        text = (card.get('effect') or '').strip()
        bucket, evidence = classify(card_id, card, text)
        records.append({'card_id': card_id, 'name': card.get('name'),
                        'type': card.get('type'), 'text': text,
                        'bucket': bucket, 'evidence': evidence,
                        'recommendation': recommendation(bucket)})
        buckets.setdefault(bucket, []).append(card_id)

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps({'total': len(records), 'buckets': buckets,
                                    'records': records}, ensure_ascii=False, indent=1),
                        encoding='utf-8')

    lines = []
    lines.append('# ITEM-0091 豁免候选清单（可签认版）')
    lines.append('')
    lines.append('> 生成：`python -X utf8 tools/sim/exemption_candidates_v2.py`（只读）｜数据：'
                 '`artifacts/sim/full-pool-20261016/exemption-candidates-v2.json`')
    lines.append('> 基准：执行尺「触发已归类但未接线」**%d 张**；编译尺 **unmatched %s / partial %s**。'
                 % (len(records), report.get('compile_unmatched'), report.get('compile_partial')))
    lines.append('')
    lines.append('分档规则（按**直接原因**，不是按牌文关键词猜）：')
    lines.append('')
    lines.append('| 档位 | 张数 | 处置建议 |')
    lines.append('|---|---|---|')
    order = sorted(buckets.items(), key=lambda item: -len(item[1]))
    for bucket, cards in order:
        lines.append('| %s | %d | %s |' % (bucket, len(cards), recommendation(bucket)))
    lines.append('')
    for bucket, cards in order:
        lines.append('## %s（%d 张）' % (bucket, len(cards)))
        lines.append('')
        lines.append(recommendation(bucket))
        lines.append('')
        lines.append('| 卡号 | 名称 | 类别 | 牌文 | 证据（模板/头/解析） |')
        lines.append('|---|---|---|---|---|')
        by_id = {row['card_id']: row for row in records}
        for card_id in sorted(cards):
            row = by_id[card_id]
            ev = row['evidence']
            evidence_text = '模板=%s；头=%s；静态批1=%s；静态批2=%s' % (
                ','.join(ev['templates']) or '-', ev['plan_head'] or '-',
                ev['static_batch1'] or '-', ev['static_batch2'] or '-')
            text = row['text'].replace('|', '｜')
            lines.append('| `%s` | %s | %s | %s | %s |'
                         % (card_id, row['name'], row['type'],
                            text[:80], evidence_text))
        lines.append('')
    lines.append('## 签认方式（建议）')
    lines.append('')
    lines.append('1. 对「需新机制或裁定」档：逐卡勾选"同意豁免"或"要求实现"；')
    lines.append('2. 对其它档：按处置建议排入后续批次（本清单同时是待办来源）；')
    lines.append('3. 签认后把勾选结果写入 `docs/tasks/2026-10-21-ITEM-0091-豁免签认.md`（待建），'
                 '执行尺终局口径按"归零，仅签认清单除外"计算。')
    OUT_DOC.write_text('\n'.join(lines) + '\n', encoding='utf-8')

    print('未接线：%d 张' % len(records))
    for bucket, cards in order:
        print('  %-38s %3d 张' % (bucket, len(cards)))
    print('JSON →', OUT_JSON)
    print('文档 →', OUT_DOC)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
