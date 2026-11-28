"""**`bypass`**（ITEM-0091，goal 轮 156）：「对 1 个总部造成等同于前线所有友方德国坦克花费之和的伤害。」

官方 EN：「Deal damage to an HQ equal to the sum of the costs of all your German tanks in the frontline.」

此前整卡 unmatched（"对 1 个总部…"没有任何模板接）。
本层整句锚定：
  · 目标＝**总部**（引擎既有契约：HQ 目标用 `'HQ'` 哨兵，见 `combat.py`），requires_target + player_target；
  · 伤害＝**前线**里 **faction=Germany 且 type=tank** 的友方单位**印刷费用**之和（`facts.get(cost)`，不含修正）；
  · 对敌方总部造成该数值伤害（走 `damage.damage_hq`，自动经过既有总部伤害守卫/上限）。

未核实（写进 ASSUMPTION）："花费"读**印刷费用**（不含静态减费/临时修正，与既有多数"花费之和"模板同口径）；
"德国坦克"按 `faction`＋`type` 判；只统计**前线的友方单位**（不是支援阵线）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_priority(('hq_damage_by_frontline_faction_tank_cost',))
declare_combined(('hq_damage_by_frontline_faction_tank_cost',))

BYPASS_RE = re.compile(
    r'^对 *(?P<hq>\d+) *个总部造成等同于前线所有友方(?P<faction>[^，。]{1,6})坦克花费之和的伤害 *。?$')

FACTION_MAP = {'德国': 'Germany'}

ASSUMPTION = ('"花费"读**印刷费用**（不含静态减费/临时修正）；"德国坦克"按 faction＋type 判；'
              '只统计**前线**的友方单位；HQ 目标用引擎既有 `HQ` 哨兵')


def _frontline_tank_cost_sum(gs, side, faction):
    total = 0
    sources = []
    for unit in gs.players[side].lane('frontline'):
        if unit is None:
            continue
        card = gs.facts.get(unit.card_id)
        if card.get('type') != 'tank':
            continue
        if card.get('faction') != faction:
            continue
        cost = int(card.get('cost') or 0)
        total += cost
        sources.append({'inst': getattr(unit, 'inst', None), 'cost': cost})
    return total, sources


@pattern('hq_damage_by_frontline_faction_tank_cost')
def _bypass(actions, side, text, card_id):
    match = BYPASS_RE.match((text or '').strip())
    if match is None:
        return None
    faction = FACTION_MAP.get(match.group('faction').strip())
    if faction is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_hq
        gs = actions_.gs
        if target != 'HQ':
            return {'ok': False, 'reason': '该效果只能对总部使用（需要 HQ 目标）'}
        enemy = 'opp' if side_ == 'self' else 'self'
        total, sources = _frontline_tank_cost_sum(gs, side_, faction)
        result = damage_hq(actions_, enemy, total, source='bypass')
        gs.log.append(('bypass_hq_damage', side_, total, len(sources)))
        return {'ok': True, 'damage': total, 'sources': sources, 'result': result,
                'assumption': ASSUMPTION}

    return {'name': 'hq_damage_by_frontline_faction_tank_cost', 'faction': faction,
            'run': run, 'requires_target': True, 'player_target': True,
            'assumption': ASSUMPTION}
