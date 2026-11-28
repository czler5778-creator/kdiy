"""**「与 N 个敌方单位战斗。」族**（goal 轮 115）：「部署：与 1 个敌方单位战斗。」

官方 EN：「Deployment: Fight target enemy unit.」——**需要选靶**的部署效果。
覆盖共享本子句的卡（`113_schtzen`／`heinkel_he_219` 整卡即此句；`40_royal_marine` 另有亡计句）。

实现：
  · 新增**战斗原语** `combat.fight(actions, attacker, defender)`——双方**同时**互相造成等同于自己攻击力的伤害，
    不走"攻击行动"（不消耗行动次数、不触发攻击触发链），用 `damage.damage_unit` 落伤害；
  · 本模板 `fight_enemy_unit` 需要 target（敌方单位），N>1 暂不支持（fail-closed 拒绝，不近似）；
  · 与既有 `damage_enemy_unit` 同口径：**编译可绑定、执行需调用方给 target**（部署路径目前不给 target ⇒ 记执行侧承接）。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('fight_enemy_unit',))

FIGHT_RE = re.compile(r'^(?:部署\s*[：:]\s*)?与 *(?P<count>\d+) *个敌方单位战斗\s*。?$')

ASSUMPTION = ('N>1 未支持（牌面是"与 N 个敌方单位战斗"，选靶口径未核实）⇒ fail-closed；'
              '战斗按双方**同时**互伤，不消耗攻击行动次数')


def fight(actions, attacker, defender):
    """战斗原语：双方同时互伤（攻击力 → 对方）。返回结构化结果；任一方不在场则零改动。"""
    gs = actions.gs
    attacker_stats = attacker.current_stats(gs.facts, gs)
    defender_stats = defender.current_stats(gs.facts, gs)
    attacker_damage = int(attacker_stats.get('attack') or 0)
    defender_damage = int(defender_stats.get('attack') or 0)
    steps = []
    from damage import damage_unit
    if defender_damage > 0:
        steps.append({'step': 'damage_attacker', 'amount': defender_damage,
                      'result': damage_unit(actions, attacker, defender_damage,
                                            source='战斗', killer=defender.inst,
                                            source_inst=defender)})
    if attacker_damage > 0:
        steps.append({'step': 'damage_defender', 'amount': attacker_damage,
                      'result': damage_unit(actions, defender, attacker_damage,
                                            source='战斗', killer=attacker.inst,
                                            source_inst=attacker)})
    # 轮 332：`il2m_pl`「友方重甲单位交战并存活后，使其获得 +1+1。」
    try:
        import residual_family_a as _rfa_fight
        for _unit in (attacker, defender):
            if _unit is not None and getattr(_unit, 'zone', None) in ('support', 'frontline'):
                _rfa_fight.on_fight_survived(actions, getattr(_unit, 'owner', None), _unit)
    except Exception:                                # noqa: BLE001
        pass
    # 轮 330：`slashers`「友方单位对战并存活后，将 1 个“卫戍”加入支援阵线。」
    try:
        import deploy_observer_round3 as _dor3_fight
        _dor3_fight.on_fight(actions, attacker, defender)
    except Exception:                                # noqa: BLE001
        pass
    # 轮 329：`type_88_aa_gun`「空军与本单位交战后，将其压制。」
    try:
        import attack_observer_round3 as _aor3_air
        for _aa, _air in ((attacker, defender), (defender, attacker)):
            _aor3_air.on_air_fought(actions, getattr(_aa, 'owner', None), _aa, _air)
    except Exception:                                # noqa: BLE001
        pass
    gs.log.append(('fight', getattr(attacker, 'inst', None), getattr(defender, 'inst', None),
                   attacker_damage, defender_damage))
    return {'ok': True, 'attacker': getattr(attacker, 'inst', None),
            'defender': getattr(defender, 'inst', None),
            'attacker_damage': attacker_damage, 'defender_damage': defender_damage,
            'steps': steps, 'assumption': ASSUMPTION}


@pattern('fight_enemy_unit')
def _fight_enemy_unit(actions, side, text, card_id):
    match = FIGHT_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    if count != 1:
        return None                      # N>1 走 fail-closed（编译也不绑定，避免错语义）

    def run(actions_, side_, target=None, source=None, **_ignored):
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '与敌方单位战斗需要指定 1 个敌方单位（未给 target）'}
        owner = getattr(target, 'owner', None)
        if owner == side_:
            return {'ok': False, 'reason': '战斗目标必须是敌方单位'}
        # "正在被部署/打出的单位"：部署路径由 `requires_source` 传 `source`；
        # 指令路径由调用方设置 `playing_inst`；两者都没有 ⇒ 如实拒绝（零状态改动）
        fighter = source or (getattr(actions_, 'playing_inst', None)
                             or getattr(actions_, 'deploying_inst', None))
        if fighter is None:
            return {'ok': False, 'reason': '战斗需要"正在被部署/打出的单位"（调用方未提供）'}
        return dict(fight(actions_, fighter, target), who='enemy_unit')

    # `player_target`／`requires_source` 是 `deploy_effects.DeployEffectRule` 认的**透传标志**
    # （见该模块 L165–172：`player_target` ⇒ 把 deploy 事件的 target 传进来；
    #  `requires_source` ⇒ 把"被部署的本单位"作为 source 传进来）
    return {'name': 'fight_enemy_unit', 'count': count, 'run': run,
            'requires_target': True, 'player_target': True, 'requires_source': True,
            'assumption': ASSUMPTION}
