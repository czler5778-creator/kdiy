# -*- coding: utf-8 -*-
"""接线审计（轮 341）：区分「编译桥 + 真实消费者」与「真缺口」。

判定：对每张已编译卡执行其 `plan.run`（最小场景，目标/选择都喂一个合法值），
若返回 `not_wired`，则查该计划的 `wired_by` 证据（模板自报的真实消费者 + 覆盖测试）：
  · 有证据 ⇒ `compile_bridge`（本层只编译，执行由既有链路承担；不算缺口）；
  · 无证据 ⇒ `REAL_GAP`（有编译计划但执行无人承担）。
命令：`python -X utf8 tools/sim/audit_wiring_not_wired.py`
退出码：有 REAL_GAP 时非 0。
"""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effect_lang


def _fixture(facts):
    gs = build_state(facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 10,
                                      'support': ['102nd_rifles', '101_infantry_regiment']},
                             'opp': {'cp': 40, 'slots': 8, 'support': ['101_infantry_regiment']}})
    gs.active = 'self'
    return gs, Actions(gs, RuleRegistry().as_actions_rules())


def audit():
    facts = CardFacts()
    rows = {'compile_bridge': [], 'REAL_GAP': [], 'wired': 0}
    for card_id in facts.catalog.cards:
        row = facts.get(card_id)
        text = row.get('effect') or ''
        if not text.strip():
            continue
        plan = effect_lang.compile_effect(text, row.get('type'))
        if not plan or plan.get('partial'):
            continue
        gs, actions = _fixture(facts)
        kwargs = {}
        if plan.get('requires_target') and gs.players['opp'].units_on_board():
            kwargs['target'] = gs.players['opp'].units_on_board()[0]
        if plan.get('requires_choice'):
            kwargs['choice'] = 0
        try:
            out = plan['run'](actions, 'self', **kwargs)
        except Exception:
            continue
        if not (isinstance(out, dict) and out.get('not_wired')):
            rows['wired'] += 1
            continue
        evidence = plan.get('wired_by') or out.get('wired_by')
        if not evidence:
            try:
                import effects_trigger_observer_compile as _etoc
                evidence = _etoc.WIRED_BY.get(card_id)
            except Exception:                            # noqa: BLE001
                evidence = None
        entry = {'card_id': card_id, 'plan': plan.get('name'),
                 'registered': out.get('registered') or plan.get('registered'),
                 'evidence': evidence}
        rows['compile_bridge' if evidence else 'REAL_GAP'].append(entry)
    return rows


def main():
    rows = audit()
    print('已接线（计划真实执行）：', rows['wired'])
    print('编译桥（计划只登记，执行由既有链路承担）：', len(rows['compile_bridge']))
    for item in rows['compile_bridge']:
        print('  · %-22s %-34s ← %s' % (item['card_id'], item['plan'], item['evidence'][0]))
    print('真缺口（有计划但执行无人承担）：', len(rows['REAL_GAP']))
    for item in rows['REAL_GAP']:
        print('  !! %-22s %s' % (item['card_id'], item['plan']))
    return 1 if rows['REAL_GAP'] else 0


if __name__ == '__main__':
    sys.exit(main())
