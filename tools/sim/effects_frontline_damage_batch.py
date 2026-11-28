"""**「对前线 1 个敌方单位造成 N 点伤害。」族**（ITEM-0091，goal 轮 152，半执行纠正）。

官方 EN：
  · `awoken_giant`「Deal 2 damage to target enemy unit in the frontline. If this destroys it, draw a card.」
    中：「对前线 1 个敌方单位造成 2 点伤害。若将其消灭，抽 1 张牌。」
  · `gunboat_raid`「Deal 3 damage to target enemy unit in the frontline. Add a GUNBOAT HIT to your hand.」
    中：「对前线 1 个敌方单位造成 3 点伤害。将 1 张“炮艇命中”加入手牌。」

**缺陷（半执行）**：此前整卡被**第二句**模板认领——`awoken_giant` → `draw`、`gunboat_raid` → `add_named_to_hand`，
首句「对前线…造成 N 点伤害」**静默丢失**（玩家打出只抽牌/加牌，不掉血），而 receipt 仍记已接线。
本层用 `declare_combined` 做**整句锚定**独家结算：先对前线敌方目标造成伤害，再执行尾句；
尾句条件「若将其消灭」按"目标已离场（进弃牌堆）"判定。

未核实（写进 ASSUMPTION）：尾句的"若将其消灭"按**本次伤害造成离场**判定（同一 apply 内读目标 zone）；
若目标被同时其它效果救活则不复抽（本实现不追溯）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import effect_lang

declare_priority(('frontline_damage_then_draw', 'frontline_damage_then_add_named'))
declare_combined(('frontline_damage_then_draw', 'frontline_damage_then_add_named'))

FULL_DRAW_RE = re.compile(
    r'^对前线 *(?P<count>\d+) *个敌方单位造成 *(?P<amount>\d+) *点伤害 *[。，,]\s*'
    # 条件句会被 `mask_trigger_clauses` 掩成「〇〇〇〇〇」⇒ 两种形态都接受（goal 轮 152 实测）
    r'(?:若将其消灭|〇+)\s*[，,]\s*抽 *(?P<draw>\d+) *张牌 *。?$')
FULL_ADD_RE = re.compile(
    r'^对前线 *(?P<count>\d+) *个敌方单位造成 *(?P<amount>\d+) *点伤害 *[。，,]\s*'
    r'将 *(?P<add_count>\d+) *张 *[“"](?P<name>[^”"]+)[”"] *加入手牌 *。?$')

ASSUMPTION = ('「若将其消灭」按本次伤害后目标是否离场判定（读 zone，不追溯其它救活效果）；'
              '目标必须是**前线**的敌方单位，否则如实拒绝、零状态改动')


def _damage_frontline_target(actions, side, target, amount):
    """对前线敌方单位造成伤害；返回 (结果, 是否离场)。非法目标返回 (拒绝, False)。"""
    from damage import damage_unit
    from facts import FRONTLINE, DISCARD
    if target is None or not hasattr(target, 'card_id'):
        return {'ok': False, 'reason': '需要指定 1 个前线敌方单位（未给 target）'}, False
    owner = getattr(target, 'owner', None)
    if owner == side:
        return {'ok': False, 'reason': '目标必须是敌方单位'}, False
    zone = getattr(target, 'zone', None)
    if zone != FRONTLINE:
        return {'ok': False, 'reason': '目标必须在前线（当前在 %s）' % zone}, False
    result = damage_unit(actions, target, amount, source='效果')
    left = getattr(target, 'zone', None) == DISCARD
    return ({'ok': True, 'target': getattr(target, 'inst', None), 'amount': amount,
             'damage': result, 'destroyed': left}, left)


@pattern('frontline_damage_then_draw')
def _frontline_damage_then_draw(actions, side, text, card_id):
    match = FULL_DRAW_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None                                   # 多目标口径未核实 ⇒ 不绑定
    amount = int(match.group('amount'))
    draws = int(match.group('draw'))
    draw_effect = effect_lang.compile_effect('抽 %d 张牌。' % draws)

    def run(actions_, side_, target=None, **_ignored):
        hit, destroyed = _damage_frontline_target(actions_, side_, target, amount)
        if not hit['ok']:
            return hit
        steps = [{'step': 'damage_frontline', 'result': hit}]
        if destroyed and draw_effect is not None:
            steps.append({'step': 'draw', 'result': draw_effect['run'](actions_, side_)})
        return {'ok': True, 'steps': steps, 'destroyed': destroyed,
                'assumption': ASSUMPTION}

    return {'name': 'frontline_damage_then_draw', 'amount': amount, 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('frontline_damage_then_add_named')
def _frontline_damage_then_add_named(actions, side, text, card_id):
    match = FULL_ADD_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None
    amount = int(match.group('amount'))
    name = match.group('name').strip()
    add_effect = effect_lang.compile_effect('将 1 张“%s”加入手牌。' % name)

    def run(actions_, side_, target=None, **_ignored):
        hit, destroyed = _damage_frontline_target(actions_, side_, target, amount)
        if not hit['ok']:
            return hit
        steps = [{'step': 'damage_frontline', 'result': hit}]
        if add_effect is not None:
            steps.append({'step': 'add_named', 'name': name,
                          'result': add_effect['run'](actions_, side_)})
        return {'ok': True, 'steps': steps, 'destroyed': destroyed,
                'assumption': ASSUMPTION}

    return {'name': 'frontline_damage_then_add_named', 'amount': amount, 'named': name,
            'run': run, 'requires_target': True, 'player_target': True,
            'assumption': ASSUMPTION}
