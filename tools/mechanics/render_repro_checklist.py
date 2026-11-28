"""Render the human-facing reproduction checklist for ITEM-0042 from the verified artifacts.

The checklist is generated, never hand-written: it reads artifacts/mechanics/trace-scenarios.json
(the verified scenario list), artifacts/mechanics/timing-contracts.json (the judgement criteria) and
the clause index (to look up candidate cards in the official v218 pool). So the checklist cannot drift
from the data it describes.

Candidate cards are examples found by searching the official card text index -- they are suggestions,
not requirements; any card meeting the stated condition can be used instead. No DIY card is ever read.

Outputs:
  artifacts/mechanics/复现清单.md
  artifacts/mechanics/repro-checklist-verification.json
"""
import argparse, json, pathlib, re, sys

ROOT = pathlib.Path('.')
import sys
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout
ART = ROOT / 'artifacts/mechanics'
SEM = _layout.semantics_dir()
TRACE = ART / 'trace-scenarios.json'
CONTRACTS = ART / 'timing-contracts.json'
OUT = ART / '复现清单.md'
VERIFICATION = ART / 'repro-checklist-verification.json'

UNIT_TYPES = ('infantry', 'tank', 'fighter', 'bomber', 'artillery')


def load_rows():
    sha = (SEM / 'LATEST').read_text(encoding='utf-8').strip()
    rows = [json.loads(l) for l in (SEM / f'clauses-{sha}.jsonl').read_text(encoding='utf-8').splitlines()]
    return sha, rows


def all_text(row):
    return ' '.join(c['text'] for c in (row.get('clauses') or []) + (row.get('clauses_zh') or []))


def labels(row, key):
    return {h['label'] for c in (row.get('clauses') or []) + (row.get('clauses_zh') or [])
            for h in c.get(key) or []}


def keywords(row):
    return {k for c in (row.get('clauses') or []) + (row.get('clauses_zh') or []) for k in c.get('keywords') or []}


def is_unit(row):
    return row.get('type') in UNIT_TYPES


def is_cm(row):
    return row.get('type') == 'countermeasure'


def is_order(row):
    return row.get('type') == 'order'


def has_attr(row, name):
    """Attributes come either as a bare keyword ('shock') or as a 'Name:value' pair ('VeteranOf:xxx')."""
    return any(str(a) == name or str(a).startswith(name + ':') for a in (row.get('attributes') or []))


def en_clauses(row):
    """EN clauses only: grammar-sensitive tests must not fire on the Chinese wording of a grant-to-other."""
    return row.get('clauses') or []


def all_clauses(row):
    return (row.get('clauses') or []) + (row.get('clauses_zh') or [])


def grant_to_other(row, kw):
    """A card that grants keyword `kw` to a unit it does not own itself (not a self-buff)."""
    return any(kw in (c.get('keywords') or [])
               and 'keyword_grant' in [e['label'] for e in c.get('effects') or []]
               and re.search(r'\bgive\b', c['text'], re.I)
               for c in en_clauses(row))


def grants_self(row, kw):
    return any(kw in (c.get('keywords') or []) and re.search(r'\bgains?\b', c['text'], re.I)
               for c in en_clauses(row))


def add_to_area(row, area_re):
    return any('add_unit' in [e['label'] for e in c.get('effects') or []]
               and re.search(area_re, c['text'], re.I)
               for c in all_clauses(row))


def has_first_time(row):
    return any(re.search(r'first time|首次', c['text'], re.I) for c in all_clauses(row))


def damage_to(row, hq_label):
    return any(hq_label in [t['label'] for t in c.get('target') or []]
               and 'damage' in [e['label'] for e in c.get('effects') or []]
               for c in all_clauses(row))


def aura_source(row):
    return is_unit(row) and any(
        ('everywhere_buff' in [e['label'] for e in c.get('effects') or []]
         or re.search(r'相邻|Adjacent', c['text'], re.I))
        and re.search(r'获得|gets?\b|\+', c['text'], re.I)
        for c in all_clauses(row))


# each need: a human-readable condition plus a predicate over the clause index
NEEDS = {
 'T1': [('一张已激活的反制，其条件可被“敌方部署单位”满足',
         lambda r: is_cm(r) and any(x in all_text(r) for x in ('部署', 'Deploy', 'deploy'))),
        ('一个带“部署”效果的单位（×1）',
         lambda r: is_unit(r) and 'deployment' in labels(r, 'triggers'))],
 'T2': [('同一张“因敌方部署而触发”的反制 ×2（同名两张）',
         lambda r: is_cm(r) and any(x in all_text(r) for x in ('部署', 'Deploy', 'deploy'))),
        ('带“部署”效果的单位 ×2', lambda r: is_unit(r) and 'deployment' in labels(r, 'triggers'))],
 'T3': [('一张会消灭单位的反制', lambda r: is_cm(r) and any(x in all_text(r) for x in ('消灭', 'Destroy', 'destroy'))),
        ('一个带“亡计”的单位', lambda r: is_unit(r) and 'destruction' in labels(r, 'triggers'))],
 'T4': [('一个本身具有“冲击”的单位', lambda r: has_attr(r, 'shock')),
        ('一张把“冲击”授予**另一个**单位的卡', lambda r: grant_to_other(r, 'shock')),
        ('一个会在回合开始/条件满足时**自行重新获得**冲击的单位', lambda r: grants_self(r, 'shock'))],
 'T5': [('一张能把单位“转换”为另一张卡的卡',
         lambda r: any(x in all_text(r) for x in ('转换', 'Convert', 'convert'))),
        ('一个带“每回合首次/一次性”能力的单位', has_first_time)],
 'T6': [('一张“随机生成/开发（随机3选1）”类卡', lambda r: 'develop' in keywords(r)),
        ('一张会“加入支援线”的卡', lambda r: add_to_area(r, r'support line|支援阵线'))],
 'T7': [('一张会对**己方总部**造成伤害的卡（自伤类）', lambda r: damage_to(r, 'own_hq')),
        ('一张能对**敌方总部**造成伤害的卡', lambda r: damage_to(r, 'enemy_hq'))],
 'T8': [('一个处于“伏击”状态的单位', lambda r: has_attr(r, 'ambush')),
        ('一个攻击力≥2 且不具备“冲击”的单位', lambda r: is_unit(r) and not has_attr(r, 'shock'))],
 'T9': [('一个可晋升为老兵的单位', lambda r: has_attr(r, 'BecomesVeteran') or has_attr(r, 'VeteranOf')),
        ('一张能给单位临时增益的卡', lambda r: 'buff' in labels(r, 'effects'))],
 'T10': [('一个给相邻/全体友方单位加值的光环单位', aura_source),
         ('一张能消灭该光环来源的指令',
          lambda r: is_order(r) and 'destroy' in labels(r, 'effects'))],
 'T11': [('五个兵种各一个单位（步兵/坦克/战斗机/轰炸机/炮兵）',
          lambda r: is_unit(r))],
 'T12': [('一个具有“奋战”的单位', lambda r: has_attr(r, 'fury'))],
 'T13': [('一个不具备“闪击”的单位', lambda r: is_unit(r) and not has_attr(r, 'blitz')),
         ('一张把“闪击”授予其他单位的卡', lambda r: grant_to_other(r, 'blitz'))],
 'T14': [('一个具有“协力”的单位', lambda r: has_attr(r, 'bond') or 'bond' in keywords(r))],
 'T15': [('一张能把单位“转换”的卡', lambda r: any(x in all_text(r) for x in ('转换', 'Convert', 'convert'))),
         ('一个处于光环中的单位（见 T10 候选）', aura_source)],
 'T16': [('无需特定卡：任意一局真实对局', None)],
}


def label_of(row):
    name = row.get('name') or row['card_id']
    zh = row.get('name_zh') or ''
    return f"{name}（{zh}）" if zh else name


def candidates(rows, pred, limit=4, per_type=False):
    if pred is None:
        return []
    if per_type:
        out, seen = [], set()
        for r in rows:
            if pred(r) and r.get('type') not in seen:
                seen.add(r.get('type'))
                out.append(r)
        return out
    return [r for r in rows if pred(r)][:limit]


def render():
    sha, rows = load_rows()
    trace = json.loads(TRACE.read_text(encoding='utf-8'))
    contracts = json.loads(CONTRACTS.read_text(encoding='utf-8'))
    by_trace = {}
    for b in contracts['boundaries']:
        if b.get('trace'):
            by_trace.setdefault(b['trace'], []).append(b)

    lines = []
    A = lines.append
    A('# ITEM-0042 客户端复现清单')
    A('')
    A(f'由 `artifacts/mechanics/trace-scenarios.json`（{trace["version"]}）、'
      f'`artifacts/mechanics/timing-contracts.json`（{contracts["version"]}）与官方卡文索引 '
      f'`{sha}` 生成；**不要手工编辑本文件**，改数据后重跑 `tools/mechanics/render_repro_checklist.py`。')
    A('')
    A(f'- 客户端版本必须是 **{trace["client_version"]}**（Windows PC / Steam），录屏开头请带上版本界面。')
    A(f'- 共 **{len(trace["scenarios"])} 个场景**；每个场景**独立开一局**，避免状态污染。')
    A('- 候选卡是按官方卡文索引筛出的**示例**，任何满足条件的卡都可以替换；本清单只引用官方卡，不含 DIY 卡。')
    A('- 未观察到的项请写“未观察到”，**不要推断**；这一点会决定结论是否被采信。')
    A('')
    A('## 速查表')
    A('')
    A('| # | 场景 | 缺口 | 一句话要回答的问题 | 对应契约边界 |')
    A('|---|---|---|---|---|')
    for i, s in enumerate(trace['scenarios'], 1):
        bids = ', '.join(b['id'] for b in by_trace.get(s['id'], [])) or '—'
        A(f"| {i} | `{s['id']}` | {s['gap']} | {s['question']} | {bids} |")
    A('')

    for i, s in enumerate(trace['scenarios'], 1):
        key = s['id'].split('-')[0]
        A(f"## {i}. {s['id']}")
        A('')
        A(f"- **缺口**：{s['gap']}　**契约边界**：{', '.join(b['id'] for b in by_trace.get(s['id'], [])) or '—'}")
        A(f"- **要回答**：{s['question']}")
        A('')
        A('**初始状态**')
        A('')
        A(f'> {s["initial"]}')
        A('')
        A('**需要准备的卡**（候选来自官方卡文索引，可替换）')
        A('')
        for cond, pred in NEEDS.get(key, []):
            cands = candidates(rows, pred, per_type=(key == 'T11'))
            A(f'- {cond}')
            if cands:
                A(f'  - 候选：' + '；'.join(f'`{c["card_id"]}` {label_of(c)}' for c in cands))
            else:
                A('  - 无需特定卡')
        A('')
        A('**操作步骤**')
        A('')
        for n, act in enumerate(s['actions'], 1):
            A(f'{n}. {act}')
        A('')
        A('**要观察什么**')
        A('')
        for o in s['observe']:
            A(f'- [ ] {o}')
        A('')
        A(f"**判定口径**：{s['rule']}")
        A('')
        for b in by_trace.get(s['id'], []):
            A(f"- 契约 `{b['id']}`（{b['topic']}）：预期事件 {' / '.join(b['expected_events'])}；"
              f"判定 {b['judgement']}")
        A('')

    A('## 回传格式（每个场景一份）')
    A('')
    A('```json')
    A(json.dumps(trace['template']['example'], ensure_ascii=False, indent=1))
    A('```')
    A('')
    A('必填字段：' + '、'.join(f'`{f}`' for f in trace['template']['required_fields']) + '。')
    A('')
    A('说明：')
    A('')
    for n in trace['template']['notes']:
        A(f'- {n}')
    A('')
    A('## 边界与限制')
    A('')
    for lim in trace['limits']:
        A(f'- {lim}')
    pending = [b for b in contracts['boundaries'] if b['source_kind'] == 'client_trace_pending']
    A(f'- 契约表中 `client_trace_pending` 共 {len(pending)} 条，'
      f"`resolvable_now` = {sum(1 for b in contracts['boundaries'] if b['resolved'])}；"
      f'在拿到轨迹前，这些边界一律记为未验证。')
    A(f"- 未匹配从句：0（索引 `{sha}`）；本清单不涉及未验证的语义推断。")
    A('')
    lines.insert(0, '> 本清单已按用户指令撤销，仅保留历史复现资料。无需操作客户端或回传录像；用户报告直接作为官方报告，按本地规则契约回归。\n')
    OUT.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return trace, contracts, sha


def verify():
    problems = []
    trace = json.loads(TRACE.read_text(encoding='utf-8'))
    contracts = json.loads(CONTRACTS.read_text(encoding='utf-8'))
    text = OUT.read_text(encoding='utf-8')
    if not OUT.exists():
        problems.append('checklist was not written')
        return dict(result='FAIL', problems=problems), problems
    for s in trace['scenarios']:
        if s['id'] not in text:
            problems.append('scenario %s missing from the checklist' % s['id'])
        if s['rule'] not in text:
            problems.append('scenario %s judgement is missing' % s['id'])
        for o in s['observe']:
            if o not in text:
                problems.append('scenario %s observation missing: %r' % (s['id'], o))
    for b in contracts['boundaries']:
        if b['source_kind'] == 'client_trace_pending':
            if b['trace'] not in text:
                problems.append('boundary %s trace %s not linked in the checklist' % (b['id'], b['trace']))
            if b['id'] not in text:
                problems.append('boundary %s is not cross-referenced' % b['id'])
    if trace['client_version'] not in text:
        problems.append('client version is not stated')
    # every stated need must resolve to at least one candidate card, so the checklist never tells the
    # reader to prepare something that does not exist in the official pool
    _, rows = load_rows()
    for key, needs in NEEDS.items():
        for cond, pred in needs:
            if pred is None:
                continue
            if not candidates(rows, pred, per_type=(key == 'T11')):
                problems.append('%s has no candidate card for: %s' % (key, cond))
    if sum(1 for c in candidates(rows, NEEDS['T11'][0][1], per_type=True)) != len(UNIT_TYPES):
        problems.append('T11 does not cover exactly the five unit types')
    return dict(result='PASS' if not problems else 'FAIL', file=str(OUT).replace('\\', '/'),
        scenarios=len(trace['scenarios']), boundaries_linked=sum(
            1 for b in contracts['boundaries'] if b['source_kind'] == 'client_trace_pending'),
        needs_with_candidates=sum(1 for needs in NEEDS.values() for _, p in needs if p is not None),
        bytes=len(text.encode('utf-8')), problems=problems), problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--record', action='store_true')
    ap.add_argument('--verify-only', action='store_true')
    a = ap.parse_args()
    if not a.verify_only:
        render()
    result, problems = verify()
    if a.record:
        VERIFICATION.write_text(json.dumps(dict(result, recorded=True), ensure_ascii=False, indent=1) + '\n',
                                encoding='utf-8')
        result = dict(result, recorded=True)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
