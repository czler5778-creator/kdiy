"""轮 262 突破批：**对全部未接线指令卡做真实 play_order 探针**（批量证据，不靠合成事件）。"""
import json
import pathlib
import sys

ROOT = pathlib.Path(r'D:\项目\kards DIY')
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt
import effect_lang as el

FACTS = CardFacts()


def snapshot(gs):
    out = {'self_hq': gs.players['self'].hq, 'opp_hq': gs.players['opp'].hq,
           'self_hand': tuple(sorted(c.card_id for c in gs.players['self'].hand)),
           'self_deck': len(gs.players['self'].deck),
           'self_cp': gs.players['self'].command_points,
           'self_slots': gs.players['self'].slots,
           'self_discard': len(gs.players['self'].discard),
           'units': {}}
    # 轮 266：把**账本/日志**纳入可观察面（临时增益、延迟效果等不直接改面板的效果）。
    out['log_kinds'] = tuple(sorted({entry[0] for entry in gs.log
                                     if isinstance(entry, (list, tuple)) and entry}))
    ledgers = {}
    for key, value in getattr(gs, '__dict__', {}).items():
        if key in ('players', 'facts', 'log', 'all_instances', 'initial_deck_ids'):
            continue
        if isinstance(value, dict):
            ledgers['d:' + key] = len(value)
        elif isinstance(value, (list, tuple)):
            ledgers['l:' + key] = len(value)
    out['ledgers'] = ledgers
    for side in ('self', 'opp'):
        for unit in gs.players[side].units_on_board():
            out['units'][unit.inst] = (unit.attack_delta, unit.defense_delta, unit.damage,
                                       bool(getattr(unit, 'suppressed', False)),
                                       bool(getattr(unit, 'inhibited', False)))
    return out


def diff(before, after):
    changes = []
    for key in ('self_hq', 'opp_hq', 'self_hand', 'self_deck', 'self_cp', 'self_slots',
                'self_discard'):
        if before[key] != after[key]:
            changes.append('%s:%s→%s' % (key, before[key], after[key]))
    for inst, value in after['units'].items():
        old = before['units'].get(inst)
        if old is not None and old != value:
            changes.append('%s:%s→%s' % (inst, old, value))
    if len(after['units']) != len(before['units']):
        changes.append('units:%d→%d' % (len(before['units']), len(after['units'])))
    new_kinds = set(after.get('log_kinds', ())) - set(before.get('log_kinds', ()))
    if new_kinds:
        changes.append('logs:%s' % ','.join(sorted(new_kinds))[:60])
    for key, value in (after.get('ledgers') or {}).items():
        old_value = (before.get('ledgers') or {}).get(key, 0)
        if value != old_value:
            changes.append('%s:%s→%s' % (key, old_value, value))
    return changes


def probe_order(card_id):
    rows = receipt.audit(FACTS)['rows']
    card = FACTS.get(card_id)
    text = (card.get('effect') or '')
    compiled = el.compile_effect(text, card.get('type'))
    requires_target = bool(compiled and compiled.get('requires_target'))
    gs = build_state(FACTS, {'self': {'cp': 60, 'slots': 12, 'hand': [card_id],
                                      'deck': ['102nd_rifles'] * 12,
                                      'frontline': ['102nd_rifles']},
                             'opp': {'cp': 10, 'slots': 12, 'hq': 20,
                                     'support': ['102nd_rifles'], 'frontline': ['102nd_rifles']}})
    gs.active = 'self'
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    target = None
    if requires_target:
        target = gs.players['opp'].units_on_board()[0]
    before = snapshot(gs)
    try:
        result = actions.play_order('self', gs.players['self'].hand[0],
                                    target=target, choice=0)
    except Exception as exc:                                     # noqa: BLE001
        return {'card_id': card_id, 'ok': False, 'error': repr(exc)[:120]}
    after = snapshot(gs)
    return {'card_id': card_id, 'ok': bool(result.get('ok')),
            'reason': result.get('reason'), 'changes': diff(before, after),
            'templates': [i.get('name') for i in el.compile_all(text)]}


def probe_order_combo(card_id):
    """轮 266：尝试多种 target/choice 组合；只把**效果可观察**（非仅消耗变化）算通过。"""
    card = FACTS.get(card_id)
    text = (card.get('effect') or '')
    compiled = el.compile_effect(text, card.get('type'))
    requires_target = bool(compiled and compiled.get('requires_target'))
    attempts = [(None, None), (None, 0), (None, 1), (None, 2)]
    if requires_target:
        attempts = [(None, 0)]
        for mode in ('enemy_frontline', 'enemy_support',
                     'friendly_frontline', 'friendly_support'):
            for choice in (0, 1, 2):
                attempts.append((mode, choice))
    best = {'card_id': card_id, 'ok': False, 'changes': []}
    for mode, choice in attempts:
        # 条件抽牌必须在满足牌文前提的场景下点验；默认苏联单位不满足“友方日本单位”。
        friendly_frontline = '10th_recon' if '前线有友方日本单位' in text else '102nd_rifles'
        gs = build_state(FACTS, {'self': {'cp': 60, 'slots': 12, 'hand': [card_id],
                                          'deck': ['102nd_rifles'] * 12,
                                          'frontline': [friendly_frontline],
                                          'support': ['102nd_rifles']},
                                 'opp': {'cp': 10, 'slots': 12, 'hq': 20,
                                         'support': ['102nd_rifles'], 'frontline': ['102nd_rifles']}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        target = None
        if mode in ('enemy_frontline', 'enemy_support', 'friendly_frontline',
                    'friendly_support'):
            side, zone = mode.split('_', 1)
            side = 'opp' if side == 'enemy' else 'self'
            lane = gs.players[side].lane(zone)
            if not lane:
                continue
            candidates = [unit for unit in lane if unit is not None]
            if 'enemy' in mode:
                candidates.sort(key=lambda u: -(u.damage or 0))
            target = candidates[0]
        before = snapshot(gs)
        try:
            result = actions.play_order('self', gs.players['self'].hand[0],
                                        target=target, choice=choice)
        except Exception:                                        # noqa: BLE001
            continue
        changes = diff(before, snapshot(gs))
        GENERIC_LOGS = {'event', 'play_order'}
        GENERIC_LEDGERS = ('d:deploy_context', 'd:orders_played_turn',
                    'd:cards_played_turn', 'd:action_counts')
        def _meaningful(change):
            if change.startswith(('self_hand:', 'self_discard:', 'self_cp:')):
                return False
            if change.startswith('logs:'):
                kinds = set(change[len('logs:'):].split(','))
                return bool(kinds - GENERIC_LOGS)
            if change.startswith(GENERIC_LEDGERS):
                return False
            return True
        meaningful = [c for c in changes if _meaningful(c)]
        if result.get('ok') and meaningful:
            return {'card_id': card_id, 'ok': True, 'changes': meaningful,
                    'mode': mode, 'choice': choice}
        if result.get('ok') and changes and not best.get('changes'):
            best = {'card_id': card_id, 'ok': True, 'changes': changes,
                    'mode': mode, 'choice': choice, 'consumption_only': True}
    return best


def main():
    rows = receipt.audit(FACTS)['rows']
    orders = [row['card_id'] for row in rows
              if row['state'] == '触发已归类但未接线'
              and FACTS.get(row['card_id']).get('type') == 'order']
    passed, failed = [], []
    for card_id in orders:
        outcome = probe_order_combo(card_id)
        if outcome.get('ok') and outcome.get('changes') and not outcome.get('consumption_only'):
            passed.append(outcome)
        else:
            failed.append(outcome)
    report = {'orders': len(orders), 'passed': passed, 'failed_count': len(failed),
              'refusals': [f for f in failed if not f.get('ok')][:60]}
    out = ROOT / 'artifacts/sim/full-pool-20261016/order-lab-262.json'
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print('指令探针：共 %d ｜ 通过 %d ｜ 未通过 %d' % (len(orders), len(passed), len(failed)))
    for row in passed:
        print('  PASS %-28s %s' % (row['card_id'], row['changes'][:3]))
    print('报告 →', out.relative_to(ROOT))


if __name__ == '__main__':
    main()
