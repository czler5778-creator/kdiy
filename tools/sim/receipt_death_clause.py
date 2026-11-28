"""亡计子句分发层回执（ITEM-0091 第十八批）。

跑：python -X utf8 tools/sim/receipt_death_clause.py --write

回执回答三个问题，且都能被机器核对：
  1. 85 张提及亡计的牌，每张的**自身亡计**是可执行还是被拒绝，拒绝原因是什么；
  2. 可执行集合与测试里冻结的逐牌清单**是否一致**（同源，不各写一份）；
  3. "友方亡计触发两次"已实现，但它的**结算顺序**仍无客户端轨迹 —— 明确写未核实项，
     不把可执行的亡计子句说成"死亡触发队列已完整"。
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import death_clause  # noqa: E402
from facts import CardFacts  # noqa: E402
from test_sim_death_clause import SUPPORTED_DEATH_CARDS as PINNED_SUPPORTED  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]

# 上一批（第十七批）的诚实读数：只有 5 张冻结逐牌亡计
PREVIOUS = {'self_death_body_executable': 5,
            'supported_cards': ['1st_taipei_regiment', '61st_infantry_regiment',
                                'ki43_hayabusa', 'mito_regiment', 'shoge_detachment']}

KNOWN_REASONS = ('no_self_death_clause', 'empty_death_clause', 'conditional_or_delayed_clause',
                 'no_template', 'partial_template', 'external_antecedent',
                 'template_not_allowed_in_death', 'fragment_guard_failed', 'requires_target',
                 'empty_body')

UNVERIFIED = (
    '额外触发（"友方亡计触发两次"）与其它死亡观察者之间的先后：无客户端轨迹（ITEM-0030）',
    '同批来源计入及额外触发次数已按PLAYER-015/既有A1读数接入，仍缺对应版本的原始客户端轨迹',
    '嵌套死亡批次边界、多个来源叠加及与其他观察者的排序无客户端轨迹',
    'duty_is_a_mountain 授予标记已接入；授予型多来源与自身亡计的组合仍缺客户端证据',
    '观察者型牌文（ita_regiment／matsumoto_regiment"亡计触发时…"）的触发范围无依据，未接入',
    '数值缩放型亡计（tsuruga 攻击力／144th 失去槽数）需按牌补缩放依据，未接入',
    '敌方抽牌型亡计（388th）未建模正确抽牌方，模板层已拒绝编译而不是抽错人',
    '"洗入卡组"的洗切细节（整副重洗还是只随机插入、同名多张取哪张）无官方条文，'
    '现按"加入后用本局 seed 洗切整副牌库"实现并在返回值写 assumption（独立审查 P2-1）',
    '具名生成／洗入遇同名不同卡（如"T-34 1942"）取卡池迭代第一张，未核实消歧规则（P3-2）',
)


def build_receipt():
    facts = CardFacts()
    summary = death_clause.summary(facts)
    rows = death_clause.support_report(facts)
    supported = list(summary['supported_cards'])
    receipt = {
        'item': 'ITEM-0091',
        'batch': 18,
        'scope': '亡计**自身子句**逐句编译与执行；不等于整卡实现，'
                 '也不等于死亡触发队列/观察者语义完整',
        'previous': PREVIOUS,
        'current': {
            'cards_mentioning_death_keyword': summary['cards_mentioning_death_keyword'],
            'self_death_body_executable': summary['self_death_body_executable'],
            'no_self_death_clause': summary['no_self_death_clause'],
            'self_death_body_refused': summary['self_death_body_refused'],
            'refusal_reasons': summary['refusal_reasons'],
            'supported_cards': supported,
        },
        'delta': {
            'self_death_body_executable': summary['self_death_body_executable']
                                           - PREVIOUS['self_death_body_executable'],
            'newly_supported': sorted(set(supported) - set(PREVIOUS['supported_cards'])),
        },
        'death_templates_allowed': list(death_clause.DEATH_TEMPLATES),
        'multiplier': {
            'text': '友方亡计触发两次',
            'implemented': True,
            'cards': [cid for cid, card in facts.catalog.cards.items()
                      if '友方亡计触发两次' in (card.get('effect') or '')],
            'semantics': '在场友方单位各使友方亡计多结算一次（多个来源叠加）；'
                         '死亡单位已离场，不计入自身',
            'unverified': '触发顺序与观察者先后未核实（见 unverified 列表）',
        },
        'unverified': list(UNVERIFIED),
        'officially_verified': False,
        'full_card_implementation_proven': False,
        'rows': rows,
        'verification': {
            'suites': 'python -X utf8 tools/sim/test_sim_death_clause.py',
            'gates': 'python -X utf8 tools/mechanics/gates.py',
        },
    }
    reasons = {row['refusal'] if isinstance(row['refusal'], str)
               else (row['refusal'] or {}).get('reason')
               for row in rows if not row['supported']}
    receipt['checks'] = {
        'every_mentioning_card_has_verdict': all(
            row['supported'] or row['refusal'] for row in rows),
        'supported_set_matches_test_pin': set(supported) == set(PINNED_SUPPORTED),
        'no_silent_grant_or_observer_as_self': all(
            row['no_self_clause'] for row in rows
            if row['card_id'] in ('greater_purpose', 'ijn_yamato', 'victory_garden',
                                  'special_attack', 'duty_is_a_mountain', 'ita_regiment',
                                  'matsumoto_regiment', '114th_infantry_regiment')),
        'refusal_reasons_are_classified': all(reason in KNOWN_REASONS for reason in reasons),
        'strictly_more_than_previous': summary['self_death_body_executable']
                                       > PREVIOUS['self_death_body_executable'],
    }
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    receipt = build_receipt()
    current = receipt['current']
    print('提及亡计的牌：%d' % current['cards_mentioning_death_keyword'])
    print('自身亡计可执行：%d（上一批 %d，净 +%d）'
          % (current['self_death_body_executable'], PREVIOUS['self_death_body_executable'],
             receipt['delta']['self_death_body_executable']))
    print('无自身亡计（授予／观察者）：%d；自身亡计被拒绝：%d'
          % (current['no_self_death_clause'], current['self_death_body_refused']))
    print('拒绝原因分布：', json.dumps(current['refusal_reasons'], ensure_ascii=False))
    print('新接入：%s' % ', '.join(receipt['delta']['newly_supported']))
    print('自检：', json.dumps(receipt['checks'], ensure_ascii=False))
    if not all(receipt['checks'].values()):
        print('自检失败：有牌没有结论、支持集合与测试冻结不一致，或拒绝原因未分类')
        return 1
    if args.write:
        target = ROOT / 'artifacts/sim/death-clause.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
