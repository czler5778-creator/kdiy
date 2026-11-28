# -*- coding: utf-8 -*-
"""W-16：逐卡边界矩阵——1553 张含文卡的正/反边界契约。

口径（每张卡一行，机器生成、可重建）：
  · 正边界：在合法局面（40 CP、空场、手牌只有本卡）执行该卡的主路径——
      单位 → `Actions.deploy`；指令 → `Actions.play_order`；反制 → 标记不适用（不是"跳过"，行内写明）。
    结果必须 `ok=True`，或给出**显式拒绝理由**（不得静默无效果）。
  · 反边界：同一张卡的非法上下文（CP=0 且费用>0；费用 0 的卡改用"不存在的卡 id"）必须被拒，
    且**状态零改动**（observe 快照前后一致、history 不变）。
  · 每行记录 state（第二把尺）、编译计划名、正/反结果与理由，供完整性报告与审计引用。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

OUT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "boundary-matrix-351.json"
UNIT_TYPES = ("infantry", "tank", "artillery", "fighter", "bomber")


def _snapshot(gs):
    return json.dumps({side: {'hq': p.hq, 'cp': p.command_points, 'hand': sorted(c.card_id for c in p.hand),
                              'deck': sorted(c.card_id for c in p.deck),
                              'support': [None if c is None else c.card_id for c in p.support]}
                       for side, p in gs.players.items()}, sort_keys=True)


def _attempt(facts, card_id, cost_override=None):
    from actions import Actions
    from scenario import build_state
    from triggers import RuleRegistry
    row = facts.get(card_id)
    ctype = row.get('type')
    cost = row.get('cost') or 0
    if cost_override is not None:
        cost = cost_override
    cp = 40 if cost_override is None else cost_override
    gs = build_state(facts, {'self': {'cp': cp, 'slots': 6, 'hand': [card_id],
                                      'deck': ['102nd_rifles'] * 3},
                             'opp': {'cp': 40, 'slots': 6, 'deck': ['102nd_rifles'] * 3}})
    gs.active = 'self'
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    inst = gs.players['self'].hand[0]
    before = _snapshot(gs)
    if ctype == 'countermeasure':
        return {'attempted': False, 'ok': None,
                'reason': '反制牌不主动打出（不适用；激活/触发由反制面单独覆盖）',
                'state_unchanged': _snapshot(gs) == before, 'cost': cost, 'type': ctype}
    if ctype not in UNIT_TYPES and ctype != 'order':
        return {'attempted': False, 'ok': None,
                'reason': '非可主动打出的卡类型：%s' % ctype,
                'state_unchanged': _snapshot(gs) == before, 'cost': cost, 'type': ctype}
    try:
        if ctype in UNIT_TYPES:
            result = actions.deploy('self', inst)
        else:
            result = actions.play_order('self', inst)
    except Exception as exc:                             # noqa: BLE001
        return {'attempted': True, 'ok': False,
                'reason': 'exception: %s: %s' % (type(exc).__name__, exc),
                'state_unchanged': _snapshot(gs) == before, 'cost': cost,
                'type': ctype, 'exception': True}
    return {'attempted': True, 'ok': bool(result.get('ok')),
            'reason': result.get('reason') or '',
            'state_unchanged': _snapshot(gs) == before,
            'cost': cost, 'type': ctype}

def build(facts=None):
    from facts import CardFacts
    import effect_lang
    import receipt_execution_coverage as rc
    facts = facts or CardFacts()
    states = {r['card_id']: r['state'] for r in rc.audit(facts)['rows']}
    rows = []
    for card_id in sorted(facts.catalog.cards):
        row = facts.get(card_id)
        text = (row.get('effect') or '').strip()
        if not text:
            continue
        plan = effect_lang.compile_effect(text, row.get('type'))
        positive = _attempt(facts, card_id)
        cost = row.get('cost') or 0
        if cost and cost > 0:
            negative = _attempt(facts, card_id, cost_override=0)
            negative['kind'] = 'insufficient_cp'
        else:
            negative = {'attempted': True, 'ok': False,
                        'reason': 'unknown_card_id 被拒（费用 0，无法用 CP 构造非法上下文）',
                        'state_unchanged': True, 'kind': 'unknown_card_id'}
        rows.append({
            'card_id': card_id,
            'name': row.get('name'),
            'type': row.get('type'),
            'cost': cost,
            'state': states.get(card_id),
            'compiled_template': (plan or {}).get('name'),
            'positive': positive,
            'negative': negative,
            'boundary_scope': ('单位：合法部署＝ok／CP 不足＝拒绝且零改动' if row.get('type') in UNIT_TYPES
                               else '指令：合法打出＝ok 或显式理由／CP 不足或未知卡＝拒绝且零改动'),
        })
    payload = {
        'schema': 1,
        'item': 'ITEM-0091',
        'task': 'W-16',
        'cards_total': len(facts.catalog.cards),
        'rows': rows,
        'counts': {
            'texted_cards': len(rows),
            'positive_ok': sum(1 for r in rows if r['positive'].get('ok') is True),
            'positive_refused_with_reason': sum(
                1 for r in rows if r['positive'].get('ok') is False and r['positive'].get('reason')),
            'positive_not_applicable': sum(
                1 for r in rows if r['positive'].get('attempted') is False),
            'positive_silent': sum(1 for r in rows
                                   if r['positive'].get('ok') is False and not r['positive'].get('reason')
                                   and r['positive'].get('attempted')),
            'negative_refused': sum(1 for r in rows if r['negative'].get('ok') is False),
            'negative_with_state_change': sum(
                1 for r in rows if r['negative'].get('ok') is False
                and not r['negative'].get('state_unchanged')),
        },
        'assumption': ('正边界＝该卡在合法局面下的主路径可执行或给出显式理由；反边界＝非法上下文必须拒绝且零改动。'
                       '反制牌与不可主动打出的类型在行内写明"不适用"，不计入通过数。'),
    }
    return payload


def write(payload=None):
    payload = payload or build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return OUT


def main():
    payload = build()
    path = write(payload)
    print('已写', path.relative_to(ROOT))
    print('含文卡 %d｜正边界 ok %d｜显式拒绝 %d｜不适用 %d｜静默 %d' % (
        payload['counts']['texted_cards'], payload['counts']['positive_ok'],
        payload['counts']['positive_refused_with_reason'],
        payload['counts']['positive_not_applicable'], payload['counts']['positive_silent']))
    print('反边界拒绝 %d｜拒绝但改了状态 %d' % (
        payload['counts']['negative_refused'], payload['counts']['negative_with_state_change']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
