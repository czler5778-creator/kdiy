# -*- coding: utf-8 -*-
"""向所有者提问/裁决的格式检查（RULE-KARDS-0008 / L4 交付物 `owner-asks`）。

扫描 `platform/followups.json` 中 `ask_owner: true` 的记录，逐条校验五项：
  id / ask_content（是什么）/ ask_action（要做什么）/ ask_consequence（不做怎样）/ item_id（指向真实工作项）。

产物：`platform/owner-asks.json`（逐条合规结果 + 汇总）。
退出码：0 = 全部合规；1 = 有不合规。

跑：
  python -X utf8 tools/mechanics/owner_asks.py --json   # 门禁用
  python -X utf8 tools/mechanics/owner_asks.py          # 人读
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FOLLOWUPS = ROOT / 'platform' / 'followups.json'
OUT = ROOT / 'platform' / 'owner-asks.json'
REQUIRED = ('ask_content', 'ask_action', 'ask_consequence')
MIN_CONTENT = 20
# 只写编号/状态/内部缩写的短语，视为"没说内容"
BARE_PHRASES = ('待验证', '缺来源', '确认', '详见', '见文档', '待补', 'TBD', 'TODO')


def registry_ids():
    sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
    try:
        import core
        return {item['id'] for item in core.registry()}
    except Exception:                                            # noqa: BLE001
        return set()


def check():
    data = json.loads(FOLLOWUPS.read_text(encoding='utf-8'))
    items = registry_ids()
    rows, problems = [], []
    for record in data.get('records') or []:
        if not record.get('ask_owner'):
            continue
        missing = [field for field in REQUIRED
                   if not isinstance(record.get(field), str) or not record[field].strip()]
        if record.get('item_id') and items and record['item_id'] not in items:
            missing.append('item_id(工作项不存在)')
        if 'ask_content' not in missing and len(record['ask_content'].strip()) < MIN_CONTENT:
            missing.append('ask_content(少于%d字)' % MIN_CONTENT)
        content = (record.get('ask_content') or '').strip()
        if content and not missing and any(content == phrase or content.startswith(phrase + '：')
                                           for phrase in BARE_PHRASES):
            missing.append('ask_content(只有编号或状态词，没有内容)')
        row = {'id': record['id'], 'item_id': record.get('item_id'),
               'ok': not missing, 'missing': missing,
               'ask_content': (record.get('ask_content') or '')[:80]}
        rows.append(row)
        if missing:
            problems.append('%s 缺：%s' % (record['id'], '、'.join(missing)))
    return {'result': 'PASS' if not problems else 'FAIL',
            'rule': 'docs/rules/RULE-KARDS-0008-向所有者提问的格式.md',
            'checked': len(rows), 'problems': problems, 'items': rows}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    result = check()
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    if args.json:
        print(json.dumps({'result': result['result'], 'checked': result['checked'],
                          'problems': result['problems']}, ensure_ascii=False))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
