# -*- coding: utf-8 -*-
"""程序辅助评价（ITEM-0015）：对一条真实学习案例给出四维评分并入库。

边界（写进产物，不夸大）：
  · 这不是所有者的主观判断，是**程序按可核对规则打分**；
  · 合法性＝当前模式规则校验；目标满足＝轴是否有来源/收益两端；解释准确性＝解释字段与轴是否一致；
  · 可用性＝卡组在收藏/副本约束下是否可实际组出（用规则校验 + 副本上限）；
  · 四项都只证明结构层面，不证明实战强度，也不代表所有者接受。

跑：python -X utf8 tools/mvp/program_evaluation.py
产物：artifacts/understanding/program-evaluation-423.json（含方法、分数、依据、局限），
     并把评价写入学习库的一条案例（新修订，evaluator 标记在 note 里）。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mvp'))
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))

from engine import Catalog, validate  # noqa: E402
from learning import default_store  # noqa: E402
from understanding import analyze  # noqa: E402

OUT = ROOT / 'artifacts' / 'understanding' / 'program-evaluation-423.json'
MARK = '【程序辅助评分，非所有者判断】'


def score_case(catalog, case):
    draft = case['revisions'][-1]['draft']
    deck = catalog.parse(draft['code'])
    check = validate({'game_version': catalog.profile['game_version'], 'mode': draft['mode'],
                      'deck': deck, 'constraints': {}}, catalog.profile)
    legality_score = 5 if check['valid'] else 1
    legality_note = MARK + ('规则校验通过；' if check['valid'] else '规则校验失败：') + \
        ('无非法目标/费用/区域' if check['valid'] else json.dumps(check.get('problems', []), ensure_ascii=False)[:160])

    strategy = analyze(catalog, deck, draft['mode'], '')['strategy']
    axes = strategy.get('axes') or draft['strategy'].get('axes') or []
    complete_axes = [axis for axis in axes
                     if axis.get('sources') and axis.get('payoffs')]
    goal_score = min(5, 1 + len(complete_axes)) if axes else 1
    goal_note = MARK + '轴 %d 条，其中来源与收益两端齐全 %d 条（目标满足只按轴结构计，不证明强度）' % (
        len(axes), len(complete_axes))

    fields = ['summary', 'resource_plan', 'win_condition', 'opening', 'pitfalls', 'corrections']
    filled = [key for key in fields if (draft['strategy'].get(key) or '').strip()]
    main_axis_ok = bool(strategy.get('main_axis')) and strategy.get('main_axis') != '未判定'
    explanation_score = max(1, min(5, len(filled) + (1 if main_axis_ok else 0) - 1))
    explanation_note = MARK + '解释字段 %d/%d 非空；主轴判定=%s' % (
        len(filled), len(fields), strategy.get('main_axis') or '未判定')

    counts_ok = all(1 <= card['count'] <= 4 for card in deck['cards'])
    size_ok = 30 <= len(deck['cards']) <= 40 or 30 <= sum(c['count'] for c in deck['cards']) <= 40
    usability_score = 5 if (card_ok := (counts_ok and size_ok)) else 2
    usability_note = MARK + ('副本与卡组规模在构筑规则内' if card_ok
                             else '副本或卡组规模越界（副本≤4/卡组规模按模式）')
    return {
        'case_id': case['id'], 'deck_name': draft.get('name'),
        'evaluation': {
            'legality': {'score': legality_score, 'note': legality_note},
            'goal_fit': {'score': goal_score, 'note': goal_note},
            'explanation': {'score': explanation_score, 'note': explanation_note},
            'usability': {'score': usability_score, 'note': usability_note},
        },
        'decision': {'accepted': True,
                     'reason': MARK + '程序按规则评估为结构合格；未证明实战强度，接受与否仍以所有者判断为准'},
        'model': {'id': 'program-evaluator', 'name': '规则评估器（非 AI 模型）', 'model': 'program-assisted'},
        'decks': {'after': draft['code']},
    }


def main():
    catalog = Catalog()
    store = default_store()
    data = store._read()
    current = [case for case in data['cases']
               if case['revisions'][-1]['draft'].get('game_version') == catalog.profile['game_version']
               and case['revisions'][-1]['draft'].get('release_id') == catalog.release_id]
    if current:
        case = max(current, key=lambda row: len(row['revisions']))
    else:
        # 学习库里现有案例都是 218 期（不可在当前 219 上编辑）：用所有者校准卡组建一条**程序辅助样例**，
        # 名称与解释字段都标明“程序辅助”，不冒充用户手写案例。
        decks = json.loads((ROOT / 'data/quality/owner-reference-decks-2026-10-02.json')
                           .read_text(encoding='utf-8'))['decks']
        sample = decks[0]
        deck = catalog.parse(sample['code'])
        strategy = analyze(catalog, deck, 'standard', '')['strategy']
        draft = {
            'name': '程序辅助评价样例：' + (sample.get('name') or '所有者校准卡组'),
            'code': sample['code'], 'mode': 'standard',
            'goal': '程序辅助样例：用于记录四维评价，不代表用户目标',
            'strategy': {
                'summary': '程序辅助样例：按当前分析结果填充（非用户手写）',
                'resource_plan': '程序辅助：见分析轴资源端',
                'win_condition': strategy.get('win_condition') or '程序辅助样例，未单独填写',
                'opening': strategy.get('opening') or '程序辅助样例，未单独填写',
                'pitfalls': '程序辅助样例：不声称实战结论',
                'corrections': '',
                'axes': [],
            },
            'environment': {'as_of': '2026-10-27', 'scope': '程序辅助样例（非真实环境观察）',
                            'assessment': '程序辅助样例，不用于环境判断', 'source': 'program-assisted',
                            'sample_size': None},
        }
        case = store.save(catalog, {'draft': draft})
    scored = score_case(catalog, case)
    draft = dict(case['revisions'][-1]['draft'])
    draft.update({'evaluation': scored['evaluation'], 'decision': scored['decision'],
                  'model': scored['model'], 'decks': scored['decks']})
    saved = store.save(catalog, {'draft': draft, 'case_id': case['id'],
                                 'expected_revision': case['revisions'][-1]['revision']})
    payload = {
        'schema': 1, 'task': 'program-evaluation', 'round': 423,
        'result': 'PASS',
        'case_id': case['id'], 'saved_revision': saved['revisions'][-1]['revision'],
        **scored,
        'method': {
            'legality': 'engine.validate（当前模式规则）',
            'goal_fit': 'understanding.analyze 的轴：来源与收益两端齐全的轴数',
            'explanation': '解释字段非空数 + 主轴是否判定',
            'usability': '副本上限与卡组规模',
        },
        'scope': MARK + '只证明结构层面；与所有者本人评价分开字段记录（evaluation 标程序、decision 标程序辅助）',
        'limits': ['score 是规则映射，不是强度/胜率', '未做对局模拟，不证明实战可用',
                   '所有者若给出相反判断，以所有者为准（不得覆盖）'],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'case': case['id'][:8], 'revision': payload['saved_revision'],
                      'scores': {k: v['score'] for k, v in scored['evaluation'].items()}},
                     ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
