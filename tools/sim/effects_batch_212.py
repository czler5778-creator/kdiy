r"""**轮 212 批：亡计族 2 张**（ITEM-0091）。

  · `bryansk_irregulars`「亡计：对本回合所有对本单位造成过伤害的单位造成 3 点伤害。」
    —— 读 `gs.damaged_by_turn`（伤害来源账本，轮 13 建）找**本回合伤害过本单位**的来源实例。
  · `ilyushin_il10`「亡计：将上 1 个被消灭的友方陆军加入支援阵线。」
    —— 读 `gs.destroyed_log`（本轮新增：`damage.destroy_unit` 追加），取**最近一个**被消灭的友方陆军，
    以新实例加入支援阵线（阵线满则不加入）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('death_damage_this_turn_damagers', 'death_add_last_destroyed_friendly_ground'))
declare_priority(('death_damage_this_turn_damagers', 'death_add_last_destroyed_friendly_ground'))

DAMAGERS_RE = re.compile(r'^对本回合所有对本单位造成过伤害的单位造成 *(?P<n>\d+) *点伤害 *。?$')
LAST_GROUND_RE = re.compile(r'^将上 *1 *个被消灭的友方陆军加入支援阵线 *。?$')

GROUND_TYPES = ('infantry', 'tank', 'artillery')

ASSUMPTION = ('「本回合伤害过本单位的来源」按 gs.damaged_by_turn 判定（不在场来源跳过）；「上 1 个被消灭的友方陆军」按 gs.destroyed_log 最近一条友方陆军记录（新实例支援阵线，满则不加入）')


@pattern('death_damage_this_turn_damagers')
def _death_damage_this_turn_damagers(actions, side, text, card_id):
    match = DAMAGERS_RE.match((text or '').replace('\r', ' ').strip())
    if match is None:
        return None
    amount = int(match.group('n'))

    def run(actions_, side_, target=None, **_ignored):
        import damage
        gs = actions_.gs
        if target is None or not hasattr(target, 'inst'):
            return {'ok': False, 'reason': '亡计需要死亡实例（self_instance）'}
        ledger = (getattr(gs, 'damaged_by_turn', None) or {}).get(gs.turn, {}) or {}
        source_ids = [src for src, rows in ledger.items()
                      if any((row or {}).get('victim') == target.inst for row in (rows or []))]
        hit = []
        for unit in gs.all_instances():
            if getattr(unit, 'inst', None) in source_ids and getattr(unit, 'zone', None) in ('support', 'frontline'):
                damage.damage_unit(actions_, unit, amount, source='亡计:bryansk_irregulars')
                hit.append(unit.inst)
        gs.log.append(('deathrattle_damage_damagers', side_, getattr(target, 'inst', None), hit, amount))
        return {'ok': True, 'hit': hit, 'amount': amount, 'assumption': ASSUMPTION}

    return {'name': 'death_damage_this_turn_damagers', 'run': run, 'self_instance': True,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('death_add_last_destroyed_friendly_ground')
def _death_add_last_destroyed_friendly_ground(actions, side, text, card_id):
    if LAST_GROUND_RE.match((text or '').replace('\r', ' ').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        owner_side = side_ if side_ in gs.players else ('self' if side_ == 'self' else 'opp')
        def _type_of(row):
            try:
                return gs.facts.get(row.get('card_id')).get('type')
            except Exception:                                  # noqa: BLE001
                return None
        entries = [row for row in (getattr(gs, 'destroyed_log', None) or [])
                   if row.get('owner') == owner_side and _type_of(row) in GROUND_TYPES]
        if not entries:
            return {'ok': True, 'joined': None, 'reason': '没有被消灭的友方陆军', 'assumption': ASSUMPTION}
        last = entries[-1]
        player = gs.players[owner_side]
        if player.free_slots('support') <= 0:
            return {'ok': True, 'joined': None, 'reason': '支援阵线已满', 'assumption': ASSUMPTION}
        made = gs.new_instance(last['card_id'], owner_side, 'support')
        player.place(made, 'support')
        gs.log.append(('deathrattle_add_destroyed_ground', side_, last['card_id'], made.inst))
        return {'ok': True, 'joined': made.inst, 'card_id': last['card_id'], 'assumption': ASSUMPTION}

    return {'name': 'death_add_last_destroyed_friendly_ground', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
