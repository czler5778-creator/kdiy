"""「对 1 个敌方陆军或总部造成 N 点伤害，对其相邻目标造成 M 点伤害」整句模板（W-01 余量，轮 149）。

实测卡：`aerosani`「对 1 个敌方陆军或总部造成 2 点伤害，对其相邻目标造成 2 点伤害。」

**修掉的半执行**：此前该卡被 `adjacent_damage`（只匹配后半个"对其相邻…"从句）认领 ⇒ **主目标伤害整段丢失**、
而 receipt 仍记为「打出即结算」（半执行 + 认账偏乐观）。本模板接管整句：

  · 主目标：`'HQ'` 哨兵 → 敌方总部受 N（总部没有"相邻目标"，后半个从句不结算）；
  · 单位目标：必须是**敌方陆军**（infantry/tank/artillery；空军不算）→ 受 N，且其**同阵线左右相邻**单位各受 M
    （相邻口径与 `adjacent_damage` 相同：同 lane index ±1）；
  · 未给目标 ⇒ 如实拒绝、零状态改动。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('damage_ground_or_hq_then_adjacent',)
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)   # 整句已被完整解释：丢弃后半个从句被 adjacent_damage 认领的命中

RE = re.compile(r'^对\s*1\s*个敌方陆军或总部造成\s*(?P<n>\d+)\s*点伤害\s*[，,]\s*'
                r'对其相邻目标造成\s*(?P<m>\d+)\s*点伤害。?$')

GROUND_TYPES = ('infantry', 'tank', 'artillery')

ASSUMPTION = ('HQ 目标沿用引擎既有 HQ 哨兵；单位目标必须是敌方陆军；相邻＝同阵线 index ±1（与 adjacent_damage 同口径）；'
              '总部作为主目标时没有"相邻目标"，后半个从句不结算；无目标⇒拒绝且零改动')


@pattern('damage_ground_or_hq_then_adjacent')
def _damage_ground_or_hq_then_adjacent(actions, side, text, card_id):
    match = RE.match((text or '').strip())
    if match is None:
        return None
    primary, splash = int(match.group('n')), int(match.group('m'))

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_hq, damage_unit
        gs = actions_.gs
        opponent = 'opp' if side_ == 'self' else 'self'
        if target == 'HQ':
            actual = damage_hq(actions_, opponent, primary)
            return {'ok': True, 'target': 'HQ', 'damage': actual,
                    'adjacent': [], 'note': '总部没有相邻目标', 'assumption': ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（敌方陆军或 HQ）',
                    'assumption': ASSUMPTION}
        if getattr(target, 'zone', None) not in ('support', 'frontline'):
            return {'ok': False, 'reason': '目标不是场上单位'}
        if getattr(target, 'owner', None) == side_:
            return {'ok': False, 'reason': '目标必须是敌方单位'}
        if (gs.facts.get(target.card_id).get('type') or '') not in GROUND_TYPES:
            return {'ok': False, 'reason': '目标不是陆军（空军不算）'}
        actual = damage_unit(actions_, target, primary)
        lane = gs.players[target.owner].lane(target.zone)
        index = lane.index(target) if target in lane else None
        hits, damage = [], {}
        if index is not None:
            for pos in (index - 1, index + 1):
                if 0 <= pos < len(lane) and lane[pos] is not None:
                    neighbor = lane[pos]
                    damage[neighbor.inst] = damage_unit(actions_, neighbor, splash)
                    hits.append(neighbor.inst)
        return {'ok': True, 'target': target.inst, 'damage': actual,
                'adjacent': hits, 'adjacent_damage': damage, 'assumption': ASSUMPTION}
    return {'name': 'damage_ground_or_hq_then_adjacent', 'run': run,
            'requires_target': True, 'assumption': ASSUMPTION}
