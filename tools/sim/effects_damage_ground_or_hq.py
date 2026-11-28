"""「部署：对 1 个敌方陆军**或总部**造成 N 点伤害」整句模板（W-01 余量，轮 148）。

实测卡：`p40_kittyhawk`「部署：对 1 个敌方陆军或总部造成 2 点伤害。」

选靶约定（跨层统一，assumption）：
  · 目标由玩家随 `deploy` 事件传入（`event.data['target']`，模板声明 `player_target=True`）；
  · **总部目标**沿用引擎既有 `'HQ'` 哨兵（与 `combat` 的 `target='HQ'` 同口径）——收到 `'HQ'` 时走
    `damage.damage_hq` 对敌方总部结算；
  · 单位目标必须是**敌方陆军**（infantry/tank/artillery；空军不算"陆军"）；
  · 未给目标 ⇒ 如实拒绝、零状态改动（不猜选哪个）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('damage_ground_or_hq',)
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

RE = re.compile(r'^(?:部署\s*[：:]\s*)?对\s*1\s*个敌方陆军或总部造成\s*(?P<n>\d+)\s*点伤害。?$')

GROUND_TYPES = ('infantry', 'tank', 'artillery')

ASSUMPTION = ('总部目标沿用引擎既有 HQ 哨兵（与 combat 的 target=HQ 同口径）；'
              '单位目标必须是敌方陆军（infantry/tank/artillery）；无目标⇒拒绝且零改动（需要玩家显式选择）')


@pattern('damage_ground_or_hq')
def _damage_ground_or_hq(actions, side, text, card_id):
    match = RE.match((text or '').strip())
    if match is None:
        return None
    value = int(match.group('n'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        opponent = 'opp' if side_ == 'self' else 'self'
        if target == 'HQ':
            from damage import damage_hq
            actual = damage_hq(actions_, opponent, value)
            return {'ok': True, 'target': 'HQ', 'damage': actual,
                    'assumption': ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该部署效果需要指定目标（敌方陆军或 HQ）',
                    'assumption': ASSUMPTION}
        if getattr(target, 'zone', None) not in ('support', 'frontline'):
            return {'ok': False, 'reason': '目标不是场上单位'}
        if getattr(target, 'owner', None) == side_:
            return {'ok': False, 'reason': '目标必须是敌方单位'}
        if (gs.facts.get(target.card_id).get('type') or '') not in GROUND_TYPES:
            return {'ok': False, 'reason': '目标不是陆军（空军不算）'}
        from damage import damage_unit
        actual = damage_unit(actions_, target, value)
        return {'ok': True, 'target': target.inst, 'damage': actual,
                'assumption': ASSUMPTION}
    return {'name': 'damage_ground_or_hq', 'value': value, 'run': run,
            'player_target': True, 'requires_target': True,
            'assumption': ASSUMPTION}
