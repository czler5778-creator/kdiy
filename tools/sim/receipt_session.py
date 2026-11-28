"""ITEM-0091逐牌动作证据：独立牌文预期、实际状态、选择日志及重放。"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from match_session import SimulationSession
from test_sim_session import GENERATED_CASES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    rows = []
    for cid in list(GENERATED_CASES) + ['call_to_the_colonies']:
        for choice in (0, 1):
            sim = SimulationSession({'self': {'hand': [cid], 'cp': 12,
                'deck': ['production_order', 'production_order']}}, seed=91)
            inst = sim.observe('self')['players']['self']['hand'][0]['inst']
            request = {'kind': 'play_order', 'inst': inst, 'choice': choice}
            result = sim.execute('self', request)
            after = sim.observe('self')
            cards = [c['card_id'] for c in after['players']['self']['hand']]
            if cid in GENERATED_CASES:
                expected_id, count = GENERATED_CASES[cid][choice]
                expected_cards, expected_hq = [expected_id] * count, 20
            else:
                expected_cards = [] if choice == 0 else ['production_order'] * 2
                expected_hq = 28 if choice == 0 else 20
            replay = sim.export_replay()
            rebuilt = SimulationSession.replay(json.loads(json.dumps(replay)))
            passed = result['ok'] and cards == expected_cards and after['players']['self']['hq'] == expected_hq
            passed = passed and rebuilt.observe('self') == after
            rows.append({'card_id': cid, 'choice': choice, 'request': request, 'result': result,
                'expected': {'hand': expected_cards, 'hq': expected_hq},
                'after': after, 'replay': replay, 'passed': passed})
    report = {'item': 'ITEM-0091', 'batch': 9, 'cases': len(rows),
        'cards': len(rows) // 2, 'passed': all(r['passed'] for r in rows),
        'officially_verified': False,
        'scope': '冻结牌文/生成ID关系预期，18张无单位场景的指令执行；不是官方客户端对照或全卡整局验收',
        'rows': rows}
    if args.write:
        target = pathlib.Path(__file__).resolve().parents[2] / 'artifacts/sim/session-choices.json'
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print({k: v for k, v in report.items() if k != 'rows'})
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
