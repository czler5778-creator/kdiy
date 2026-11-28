"""**「群体/过滤效果 + 失去指挥点槽」两张**（ITEM-0091，goal 轮 155，半执行纠正）。

官方 EN：
  · `strategic_bombing`「Deal 3 damage to all targets in the enemy support line. The enemy loses a kredit slot.」
    中：「对敌方支援阵线所有目标造成 3 点伤害。敌方失去 1 个指挥点槽。」
  · `commit_the_reserves`「Destroy target unit with attack equal or less than your kredit slots. Lose a kredit slot.」
    中：「消灭 1 个攻击力不大于友方指挥点槽数的单位。失去 1 个指挥点槽。」

**缺陷（半执行）**：两张此前整卡都被**第二句** `lose_cp_slot` 认领 ⇒ 打出只失去指挥点槽，
**首句的群体伤害／过滤消灭静默丢失**（receipt 仍记已接线）。

本层 `declare_combined` 整句锚定独家结算：
  ① 群体伤害：对**敌方支援阵线**每个单位各造成 N 点；② 过滤消灭：目标攻击力 ≤ 己方指挥点槽数才消灭；
  随后按牌面执行「（敌方/己方）失去 N 个指挥点槽」（复用现成 `lose_cp_slot` 模板的 run）。

未核实（写进 ASSUMPTION）：群体伤害按"支援阵线内的单位"逐个结算（不含总部；牌文写"目标"，
本实现按"敌方支援阵线的单位"读，与既有 `aoe_damage_zone` 同口径）；过滤消灭的"攻击力"读**当前**攻击力。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import effect_lang

declare_priority(('aoe_enemy_support_then_enemy_lose_slot', 'destroy_by_attack_slots_then_lose_slot'))
declare_combined(('aoe_enemy_support_then_enemy_lose_slot', 'destroy_by_attack_slots_then_lose_slot'))

AOE_RE = re.compile(
    r'^对敌方支援阵线所有目标造成 *(?P<amount>\d+) *点伤害 *[。，,]\s*'
    r'敌方失去 *(?P<slots>\d+) *个指挥点槽 *。?$')
DESTROY_RE = re.compile(
    r'^消灭 *(?P<count>\d+) *个攻击力不大于友方指挥点槽数的单位 *[。，,]\s*'
    r'失去 *(?P<slots>\d+) *个指挥点槽 *。?$')

ASSUMPTION = ('群体伤害按"敌方支援阵线内的单位"逐个结算（不含总部；与既有 aoe_damage_zone 同口径）；'
              '过滤消灭读**当前**攻击力；指挥点槽沿用 lose_cp_slot 模板的 run')


def _lose_slots(actions, side, count, enemy=False):
    text = ('敌方失去 %d 个指挥点槽。' if enemy else '失去 %d 个指挥点槽。') % count
    compiled = effect_lang.compile_effect(text)
    if compiled is None:
        return {'ok': False, 'reason': '失去指挥点槽模板缺失'}
    return compiled['run'](actions, side)


@pattern('aoe_enemy_support_then_enemy_lose_slot')
def _aoe_support_then_enemy_slot(actions, side, text, card_id):
    match = AOE_RE.match((text or '').strip())
    if match is None:
        return None
    amount = int(match.group('amount'))
    slots = int(match.group('slots'))

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_unit
        gs = actions_.gs
        enemy = 'opp' if side_ == 'self' else 'self'
        hits = []
        for unit in list(gs.players[enemy].support):
            if unit is None:
                continue
            hits.append({'target': getattr(unit, 'inst', None),
                         'result': damage_unit(actions_, unit, amount, source='效果')})
        gs.log.append(('aoe_enemy_support', side_, sum(1 for _ in hits), amount))
        lost = _lose_slots(actions_, side_, slots, enemy=True)
        return {'ok': True, 'steps': [
            {'step': 'damage_enemy_support', 'amount': amount, 'hits': hits},
            {'step': 'enemy_lose_cp_slots', 'count': slots, 'result': lost}],
            'assumption': ASSUMPTION}

    return {'name': 'aoe_enemy_support_then_enemy_lose_slot', 'amount': amount,
            'slots': slots, 'run': run, 'requires_target': False, 'assumption': ASSUMPTION}


@pattern('destroy_by_attack_slots_then_lose_slot')
def _destroy_by_slots_then_lose_slot(actions, side, text, card_id):
    match = DESTROY_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None                                    # 多目标口径未核实 ⇒ 不绑定
    slots = int(match.group('slots'))

    def run(actions_, side_, target=None, **_ignored):
        from damage import destroy_unit
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个单位目标（未给 target）'}
        stats = target.current_stats(gs.facts, gs)
        attack = int(stats.get('attack') or 0)
        limit = int(getattr(gs.players[side_], 'slots', 0) or 0)
        if attack > limit:
            return {'ok': False,
                    'reason': '目标攻击力 %d 大于友方指挥点槽数 %d' % (attack, limit)}
        destroyed = destroy_unit(actions_, target, reason='效果')
        lost = _lose_slots(actions_, side_, slots)
        return {'ok': True, 'steps': [
            {'step': 'destroy_unit', 'attack': attack, 'slots_limit': limit,
             'result': destroyed},
            {'step': 'lose_cp_slots', 'count': slots, 'result': lost}],
            'assumption': ASSUMPTION}

    return {'name': 'destroy_by_attack_slots_then_lose_slot', 'slots': slots, 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
