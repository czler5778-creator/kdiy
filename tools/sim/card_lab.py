"""card_lab（轮 261 建）：**批量验证台** —— 对「触发头已支持」的未接线卡，按事件契约构造真实事件，
逐个调用 `effects_trigger_dispatch.fire_trigger`，观察是否有可观察状态变化；输出通过/失败清单。

用途：批量认账（10–40 张/批）的自动证据来源——只在**真实引擎**里跑，不通过不算覆盖。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(r'D:\项目\kards DIY')
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

import effect_lang as el                       # noqa: F401  初始化注册表
import effects_trigger_dispatch as dispatch
import receipt_execution_coverage as receipt
from actions import Actions
from facts import CardFacts, SUPPORT, HAND, FRONTLINE
from scenario import build_state

BASE = '102nd_rifles'


def _mk(spec):
    gs = build_state(FACTS, spec)
    gs.active = 'self'
    return gs, Actions(gs, __import__('triggers').RuleRegistry().as_actions_rules())


def _snapshot(gs):
    out = {'self_hq': gs.players['self'].hq, 'opp_hq': gs.players['opp'].hq,
           'self_hand': len(gs.players['self'].hand),
           'self_slots': gs.players['self'].slots,
           'self_cp': gs.players['self'].command_points,
           'units': {}}
    for side in ('self', 'opp'):
        for unit in gs.players[side].units_on_board():
            out['units'][unit.inst] = (unit.attack_delta, unit.defense_delta, unit.damage,
                                       bool(getattr(unit, 'suppressed', False)),
                                       bool(getattr(unit, 'lost_smokescreen', False)))
    return out


def _diff(before, after):
    changes = []
    for key in ('self_hq', 'opp_hq', 'self_hand', 'self_slots', 'self_cp'):
        if before[key] != after[key]:
            changes.append('%s:%s→%s' % (key, before[key], after[key]))
    for inst, value in after['units'].items():
        old = before['units'].get(inst)
        if old is not None and old != value:
            changes.append('%s:%s→%s' % (inst, old, value))
    return changes


def probe(card_id, head, kind):
    """构造该头的最小合法事件并在真实引擎里派发；返回 (fired, changes, receipts)。"""
    spec = {'self': {'cp': 20, 'slots': 12, 'support': [card_id], 'hand': [BASE],
                     'deck': [BASE] * 6, 'frontline': [BASE]},
            'opp': {'cp': 10, 'slots': 12, 'support': [BASE], 'hq': 20,
                    'deck': [BASE] * 6}}
    gs, actions = _mk(spec)
    observer = next(u for u in gs.players['self'].units_on_board() if u.card_id == card_id)
    # 事件主体用**另一个单位**（「其他友方单位…」要排除观察者自身）。
    dummy = next((u for u in gs.players['self'].units_on_board() if u.inst != observer.inst), observer)
    event = None
    if head in ('deploy_trigger', 'first_deploy_this_turn'):
        event = {'kind': 'unit_deployed', 'side': 'self', 'inst': dummy, 'order_in_turn': 1}
    elif head == 'moved_to_frontline':
        event = {'kind': 'unit_moved_to_frontline', 'side': 'self', 'inst': dummy}
    elif head == 'attacked_enemy_hq':
        event = {'kind': 'attacked_enemy_hq', 'inst': observer, 'data': {'phase': 'when'}}
    elif head == 'unit_attacked':
        event = {'kind': 'unit_attacked', 'inst': observer, 'data': {}}
    elif head == 'cp_slot_lost':
        event = {'kind': 'cp_slot_lost', 'side': 'self', 'data': {'side': 'self', 'count': 1}}
    elif head == 'counter_triggered':
        event = {'kind': 'counter_triggered', 'inst': observer, 'data': {'by_side': 'self'}}
    elif head == 'deck_shuffled':
        event = {'kind': 'deck_shuffled', 'side': 'self',
                 'data': {'side': 'self', 'ordinal': 1, 'first': True}}
    elif head == 'card_discarded':
        event = {'kind': 'card_discarded', 'inst': observer, 'data': {'by_side': 'opp'}}
    elif head == 'unit_targeted_by_enemy':
        event = {'kind': 'unit_targeted_by_enemy', 'inst': observer,
                 'data': {'by_side': 'opp', 'by_kind': '指令'}}
    elif head == 'smokescreen_lost':
        event = {'kind': 'smokescreen_lost', 'side': 'self', 'inst': observer}
    elif head == 'combat_damage':
        event = {'kind': 'combat_damage', 'inst': observer, 'data': {'amount': 1}}
    elif head == 'card_drawn':
        event = {'kind': 'card_drawn', 'inst': observer, 'data': {'card_id': observer.card_id}}
    if event is None:
        return None
    before = _snapshot(gs)
    receipts = []
    for side in ('self', 'opp'):
        receipts.extend(dispatch.fire_trigger(actions, side, event, kind=kind))
    after = _snapshot(gs)
    fired = any(r.get('fired') for r in receipts)
    return fired, _diff(before, after), receipts


def main():
    global FACTS
    # 验证台绕过 `dispatch_verified` 白名单：白名单只控制**正式**派发；这里要探测所有候选。
    try:
        import dispatch_verified as _dv_lab
        _dv_lab.verified = lambda text: True
    except Exception:                                        # noqa: BLE001
        pass
    FACTS = CardFacts()
    rows = receipt.audit(FACTS)['rows']
    unwired = [row['card_id'] for row in rows if row['state'] == '触发已归类但未接线']
    results = {'pass': [], 'fired_no_observable': [], 'skipped': [], 'no_plan': []}
    for card_id in unwired:
        text = (FACTS.get(card_id).get('effect') or '')
        plan = dispatch.plan_trigger_head(text)
        if plan is None:
            results['no_plan'].append(card_id)
            continue
        head, kind, params = plan
        outcome = probe(card_id, head, kind)
        if outcome is None:
            results['no_plan'].append(card_id)
            continue
        fired, changes, receipts = outcome
        if fired and changes:
            results['pass'].append({'card_id': card_id, 'head': head,
                                    'changes': changes[:4]})
        elif fired:
            results['fired_no_observable'].append({'card_id': card_id, 'head': head,
                                                   'receipts': len(receipts)})
        else:
            results['skipped'].append({'card_id': card_id, 'head': head,
                                       'skipped': [r.get('skipped') for r in receipts][:3]})
    out = ROOT / 'artifacts/sim/full-pool-20261016/card-lab-261.json'
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding='utf-8')
    print('通过 %d ｜ 触发无观察 %d ｜ 跳过 %d ｜ 无计划 %d' %
          (len(results['pass']), len(results['fired_no_observable']),
           len(results['skipped']), len(results['no_plan'])))
    for row in results['pass'][:40]:
        print('  PASS %-26s %-18s %s' % (row['card_id'], row['head'], row['changes']))
    for row in results['fired_no_observable'][:12]:
        print('  NOOBS %-25s %s' % (row['card_id'], row['head']))
    for row in results['skipped'][:12]:
        print('  SKIP  %-25s %-16s %s' % (row['card_id'], row['head'], row['skipped']))
    print('报告 →', out.relative_to(ROOT))


if __name__ == '__main__':
    main()
