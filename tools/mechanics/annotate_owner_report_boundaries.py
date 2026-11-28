"""Annotate PLAYER-027 with the boundary of what it does and does not cover.

An owner reply is not a complete rule. PLAYER-027 was archived before the contract table started
enforcing an `unstated` declaration, so a later reader could widen "按激活顺序触发" into a general
ordering rule for every countermeasure interaction. This script adds only the coverage annotation --
`original_answer` and `statement` are never touched -- and records who added it and why.

Idempotent: re-running rewrites the same annotation.
"""
import json, pathlib

ROOT = pathlib.Path('.')
REPORTS = ROOT / 'data/mechanics/player-reports.json'
ID = 'PLAYER-027'

ANNOTATION = dict(
 scope_note=('仅覆盖“同一事件同时满足两张反制”时的先后（按激活顺序）。'
             '不覆盖：部署事件内反制按类别的先后（见 PLAYER-031）、'
             '“激活顺序”的确切含义、“其他反制”内部的顺序，以及第一张改变局面后第二张条件是否重判。'),
 unstated=['“激活顺序”指反制被激活的先后、被使用的先后还是槽位顺序，未说明',
           '两张反制不属于同一类别时（例如一张针对部署、一张不是）是否仍只看激活顺序，未说明',
           '第一张改变局面后第二张的条件是否重新判定，未说明'],
 boundary_annotation=dict(added='2026-10-04', by='tools/mechanics/annotate_owner_report_boundaries.py',
   reason='契约表要求引用所有者答复的行必须声明该答复未覆盖什么；本条归档时尚未强制该字段。'
          '只新增边界注释，owner 原话（original_answer/statement）未改动。'),
)


def main():
    data = json.loads(REPORTS.read_text(encoding='utf-8'))
    for r in data['reports']:
        if r['id'] == ID:
            for k, v in ANNOTATION.items():
                r[k] = v
            print('annotated', ID, '| original_answer untouched:',
                  r['original_answer'] == '按激活顺序触发')
            break
    else:
        raise SystemExit('report %s not found' % ID)
    REPORTS.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
