"""「本单位攻击时，对**被攻击目标相邻的敌人**造成 N 点伤害」（W-01 余量，轮 151）。

实测卡：`75mm_field_artillery`——官方 EN：「Enemies adjacent to target attacked by 75MM FIELD ARTILLERY
are dealt 1 damage.」⇒ 结算对象＝**被攻击目标的同阵线左右相邻敌人**（不是攻击者相邻）。
中文卡面「对相邻敌方目标造成 1 点伤害」省略了"被攻击目标的"，以**官方 EN 原文**为准（记录在 SOURCE）。

修复的半执行：此前该卡被 `adjacent_damage` 认领、在 `event_hooks.on_unit_attacks` 上以"无目标"调用 ⇒
`{'ok': False, 'reason': '该效果需要指定目标'}`，**运行时零效果**而 receipt 记为「攻击时已接线」（认账偏乐观）。
本层在 `combat.attack` 的**攻击时结算点**直接以 `target` 结算相邻敌人。
"""
import re

from sources import CARD_TEXT, Sourced

SOURCE = Sourced('75mm_field_artillery 官方 EN：「Enemies adjacent to target attacked by 75MM FIELD ARTILLERY '
                 'are dealt 1 damage.」（中文卡面省略"被攻击目标的"）',
                 CARD_TEXT, 'data/mechanics/library-v218.json raw.text.en-EN')

RE = re.compile(r'^本单位攻击时\s*[，,]\s*对相邻敌方目标造成\s*(?P<n>\d+)\s*点伤害。?$')

ASSUMPTION = ('结算对象＝**被攻击目标**的同阵线左右相邻敌人（官方 EN 原文；中文卡面省略了这一限定）；'
              '攻击总部时没有"目标相邻单位"⇒不结算；目标已被本次攻击消灭时按结算时盘面取相邻')


def plan(text):
    match = RE.match((text or '').strip())
    if match is None:
        return None
    return {'kind': 'attack_adjacent_to_target', 'damage': int(match.group('n')),
            'source': SOURCE, 'assumption': ASSUMPTION}


def apply(actions, attacker, target):
    """在攻击时结算：对被攻击目标相邻的敌人造成 N 点伤害；返回可核对读数。"""
    gs = actions.gs
    plan_ = plan(gs.facts.effective_text(attacker))
    if plan_ is None or target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
        return None
    player = gs.players[getattr(target, 'owner', None)]
    if player is None or target not in player.lane(target.zone):
        return None
    lane = player.lane(target.zone)
    index = lane.index(target)
    from damage import damage_unit
    hits, damage = [], {}
    for pos in (index - 1, index + 1):
        if 0 <= pos < len(lane) and lane[pos] is not None:
            neighbor = lane[pos]
            damage[neighbor.inst] = damage_unit(actions, neighbor, plan_['damage'])
            hits.append(neighbor.inst)
        # 目标位置本身也可能因本次攻击离场：保持 index 附近判据一致即可
    gs.log.append(('attack_adjacent_to_target', getattr(attacker, 'inst', None),
                   getattr(target, 'inst', None), hits, damage))
    return {'ok': True, 'target': getattr(target, 'inst', None), 'hits': hits,
            'damage': damage, 'value': plan_['damage'], 'assumption': ASSUMPTION}
