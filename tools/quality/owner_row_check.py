"""等待所有者的行（review kind = owner）两栏分工检查 —— RULE-KARDS-0005 / 协作台账 §6.7（2026-10-11）。

只读，不改登记册。所有者三次指正后的口径：
  · 「你要做什么」（acceptance 第一个圈号之前）＝要所有者本人动手、给判断的事；
  · 「需要你补充的信息与资料」＝只有所有者拿得出的信息；
  · 本行要改动的东西另起一段「本行要改动的（执行方改…）：（一）…」；
  · 圈号条目只写**检查验收**的判据，不写「把…改成…」这类操作。

本脚本逐行检查三件事，并把不合规行点名：
  ① 前置说明非空；
  ② 前置说明同时含两个标签段；
  ③ 勾选栏没有以操作动词开头的条目（启发式，与 core.owner_imperative_points() 同源）。

用法：python -B tools/quality/owner_row_check.py [--json]
退出码：0 ＝ 全部合规；1 ＝ 有不合规行。
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
import core  # noqa: E402


def owner_rows():
    out = []
    for item in core.registry():
        if core.review_kind(item) != 'owner':
            continue
        lead = core.user_instruction(item)
        parsed = core.acceptance_points(core.acceptance_of(item))
        missing = [label for label in core.OWNER_INSTRUCTION_LABELS if label not in lead]
        out.append({
            'id': item['id'],
            'status': item['status'],
            'owner_role': item['owner_role'],
            'mode': parsed['mode'],
            'points': len(parsed['points']),
            'lead_chars': len(lead),
            'lead_parts': len([part for part in lead.split('｜') if part.strip()]),
            'missing_labels': missing,
            'empty_lead': not lead,
            'imperative_points': core.owner_imperative_points(item),
        })
    return out


def main():
    parser = argparse.ArgumentParser(description='等待所有者的行：两栏分工检查（只读）')
    parser.add_argument('--json', action='store_true', help='输出 JSON')
    args = parser.parse_args()

    rows = owner_rows()
    bad = [row for row in rows
           if row['empty_lead'] or row['missing_labels'] or row['imperative_points']]

    if args.json:
        print(json.dumps({'rows': rows, 'noncompliant': [row['id'] for row in bad]},
                         ensure_ascii=False, indent=1))
        return 1 if bad else 0

    print('等待所有者的行：%d 行' % len(rows))
    print('%-11s %-8s %-7s %3s %4s %4s %4s %s'
          % ('id', 'status', 'owner', '段', '待勾', '做什么', '资料', '说明'))
    for row in rows:
        print('%-11s %-8s %-7s %3d %4d %4s %5s %s' % (
            row['id'], row['status'], row['owner_role'], row['lead_parts'], row['points'],
            '缺' if '你要做什么' in row['missing_labels'] else 'Y',
            '缺' if '需要你补充的信息与资料' in row['missing_labels'] else 'Y',
            ('第 ' + '、'.join(str(hit['index']) for hit in row['imperative_points']) + ' 条是操作')
            if row['imperative_points'] else '无'))
    if bad:
        print('OWNER_ROW_CHECK FAILED rows=%d noncompliant=%s' % (len(rows), ','.join(row['id'] for row in bad)))
        for row in bad:
            if row['empty_lead']:
                print('  %s：前置说明为空——把「你要做什么 ＋ 需要你补充的信息与资料」写在 acceptance 第一个圈号之前' % row['id'])
            if row['missing_labels']:
                print('  %s：前置说明缺少「%s」段' % (row['id'], '」「'.join(row['missing_labels'])))
            for hit in row['imperative_points']:
                print('  %s：勾选栏第 %d 条以「%s」开头（%s…），应写检查验收判据；操作内容放前置说明的「本行要改动的」段'
                      % (row['id'], hit['index'], hit['verb'], hit['text']))
        return 1
    print('OWNER_ROW_CHECK OK rows=%d' % len(rows))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
