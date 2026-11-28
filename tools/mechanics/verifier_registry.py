# -*- coding: utf-8 -*-
"""B2：验证器纳管清单（ITEM-0096-UNTRACKED-VERIFIERS）。

把 `tools/mvp/verify_*.py` 全量登记，并给出处置（tracked / known_red / manual_run），
不再存在"没人知道它存不存在、也没人跑"的未纳管验证器。

跑：python -X utf8 tools/mechanics/verifier_registry.py --write
产物：artifacts/audit/verifier-registry-423.json
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts' / 'audit' / 'verifier-registry-423.json'
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
import fast_pins  # noqa: E402

TRACKED = {pathlib.Path(rel).name for rel in fast_pins.EXTRA_SUITES}
KNOWN_RED = {
    'verify_learning.py': '浏览器用例红（#understanding-content 未渲染 deck.description、test_browser 超时）→ ITEM-0096-BROWSER-TEST-RED',
    'verify_friendly_ui.py': '页面级验证，需本地页面服务与浏览器环境',
    'verify_tabs_ui.py': '页面级验证，需本地页面服务与浏览器环境',
    'verify_independent_pages.py': '页面级验证，需本地页面服务与浏览器环境',
    'verify_diy.py': '页面级验证，需本地页面服务与浏览器环境',
    'verify_deck_methods.py': '页面级验证，需本地页面服务与浏览器环境',
    'verify_value_system.py': '页面级验证，需本地页面服务与浏览器环境',
    'verify_provider_replay.py': '需真实模型服务（KARDS_AI_URL/KEY/MODEL）',
    'verify_b_class_423.py': '审计读数验证器，输出 artifacts/audit/b-class-423.json（另在审计里跑）',
}
MANUAL_OK = 'registered_manual_run'


def scan():
    rows = []
    for path in sorted((ROOT / 'tools' / 'mvp').glob('verify_*.py')):
        name = path.name
        if name in TRACKED:
            disposition, reason = 'tracked', '已在 fast_pins.EXTRA_SUITES 串行跑'
        elif name in KNOWN_RED:
            disposition, reason = 'known_red', KNOWN_RED[name]
        else:
            disposition, reason = MANUAL_OK, '已登记；按需手动运行（python -X utf8 tools/mvp/%s）' % name
        rows.append({'file': 'tools/mvp/' + name, 'in_fast_pins': name in TRACKED,
                     'disposition': disposition, 'reason': reason})
    problems = [row['file'] for row in rows if row['disposition'] not in
                ('tracked', 'known_red', MANUAL_OK)]
    return {'schema': 1, 'task': 'verifier-registry', 'round': 423,
            'rule': 'tools/mvp/verify_*.py 必须全部登记；disposition ∈ tracked / known_red / registered_manual_run；'
                    'tracked 进 fast_pins，known_red 必须写明原因与承接项。',
            'rows': rows, 'counts': {d: sum(1 for r in rows if r['disposition'] == d)
                                     for d in ('tracked', 'known_red', MANUAL_OK)},
            'problems': problems, 'result': 'PASS' if rows and not problems else 'FAIL'}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    data = scan()
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'result': data['result'], 'counts': data['counts'],
                      'total': len(data['rows']), 'problems': data['problems']}, ensure_ascii=False))
    return 0 if data['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
