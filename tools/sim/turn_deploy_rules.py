# -*- coding: utf-8 -*-
"""**本回合型部署规则**（轮 292）：「本回合，友方（德国）单位部署时，<效果>」。

真实卡：
  · `provence_landing`「本回合，友方单位部署时，移至前线。」
  · `rush_production`「本回合，友方德国单位部署时，使其获得 +2-1。」

口径：
  · 打出时登记到 `gs.turn_deploy_rules`（`{'side','turn','kind'}`），**按回合号到期**（与 `temporary_buffs` 同口径）；
  · 生效点＝部署成功的公共位置（`Actions.deploy` 记录完部署后），对**刚部署的单位**执行一次；
  · `move_to_frontline`：仅在**前线有空位**时移动（不挤掉既有单位；无空位 ⇒ 零改动并记日志）；
  · `buff`：直接写 `attack_delta/defense_delta`（本回合结束时由 `temporary_buffs` 回收）。
"""
PROVENCE_TEXT = '本回合，友方单位部署时，移至前线。'
RUSH_TEXT = '本回合，友方德国单位部署时，使其获得 +2-1。'

ASSUMPTION = ('本回合型部署规则按回合号到期；"移至前线"仅在前线有空位时移动（不挤掉既有单位）；'
              '增益登记 `temporary_buffs`，回合结束回收。')


def plan(text):
    body = (text or '').strip()
    if body == PROVENCE_TEXT:
        return {'kind': 'move_to_frontline', 'filter': {}}
    if body == RUSH_TEXT:
        return {'kind': 'buff', 'filter': {'factions': ('Germany',)}, 'attack': 2, 'defense': -1}
    return None


def register(gs, side, spec):
    ledger = getattr(gs, 'turn_deploy_rules', None)
    if ledger is None:
        ledger = []
        gs.turn_deploy_rules = ledger
    ledger.append({'side': side, 'turn': gs.turn, 'spec': spec})
    gs.log.append(('turn_deploy_rule_registered', side, spec['kind']))


def _active_rules(gs, side):
    return [row['spec'] for row in (getattr(gs, 'turn_deploy_rules', None) or [])
            if row.get('turn') == gs.turn and row.get('side') == side]


def _match(gs, deployed, spec):
    filter_spec = spec.get('filter') or {}
    factions = filter_spec.get('factions')
    if factions and gs.facts.get(deployed.card_id).get('faction') not in factions:
        return False
    return True


def on_deploy(actions, side, deployed):
    """部署成功后调用：对刚部署的单位应用本回合规则（幂等：同单位同规则只应用一次）。"""
    gs = actions.gs
    applied = []
    rules = _active_rules(gs, side)
    if not rules:
        return applied
    seen = getattr(gs, 'turn_deploy_rules_applied', None)
    if seen is None:
        seen = set()
        gs.turn_deploy_rules_applied = seen
    player = gs.players[side]
    for spec in rules:
        if not _match(gs, deployed, spec):
            continue
        key = (getattr(deployed, 'inst', None), spec['kind'], gs.turn)
        if key in seen:
            continue
        seen.add(key)
        if spec['kind'] == 'move_to_frontline':
            if getattr(deployed, 'zone', None) == 'frontline':
                applied.append({'kind': 'already_frontline'})
                continue
            if player.free_slots('frontline') <= 0:
                gs.log.append(('turn_deploy_rule_no_space', getattr(deployed, 'inst', None)))
                applied.append({'kind': 'no_frontline_space'})
                continue
            player.remove_from_board(deployed)
            player.place(deployed, 'frontline')
            actions.mutations.append(__import__('actions').Mutation('move', deployed, to='frontline'))
            gs.log.append(('turn_deploy_rule_moved_frontline', getattr(deployed, 'inst', None)))
            applied.append({'kind': 'moved_frontline'})
        elif spec['kind'] == 'deploy_random_damage':
            # `wx_blue_sky_2c`：本回合友方单位部署时，随机对 1 个敌方目标造成等同于其攻击力的伤害。
            import random_ops
            from damage import damage_unit, damage_hq
            gs_ = gs
            rng = random_ops.effect_rng(actions)
            enemy = 'opp' if side == 'self' else 'self'
            pool = [u for u in gs_.players[enemy].units_on_board() if u is not None] + ['HQ']
            if pool:
                victim = rng.choose(pool)
                attack = deployed.current_stats(gs_.facts, gs_)['attack']
                if victim == 'HQ':
                    damage_hq(actions, enemy, attack, source='weather')
                else:
                    damage_unit(actions, victim, attack, source='weather')
                gs_.log.append(('weather_deploy_damage', getattr(deployed, 'inst', None),
                                'HQ' if victim == 'HQ' else getattr(victim, 'inst', None), attack))
            applied.append({'kind': 'deploy_random_damage'})
        elif spec['kind'] == 'deploy_blitz_stats':
            # `wx_blue_sky_4b`：本回合友方单位部署/加入时 +2 攻击力并获得闪击。
            deployed.attack_delta += spec['attack']
            deployed.temporary_buffs.append((gs.turn, spec['attack'], 0))
            deployed.granted_keywords.add('blitz')
            deployed.temporary_keywords.append((gs.turn, 'blitz'))
            gs.log.append(('weather_deploy_blitz', getattr(deployed, 'inst', None), spec['attack']))
            applied.append({'kind': 'deploy_blitz_stats'})
        elif spec['kind'] == 'buff':
            deployed.attack_delta = (getattr(deployed, 'attack_delta', 0) or 0) + spec['attack']
            deployed.defense_delta = (getattr(deployed, 'defense_delta', 0) or 0) + spec['defense']
            deployed.temporary_buffs.append((gs.turn, spec['attack'], spec['defense']))
            gs.log.append(('turn_deploy_rule_buff', getattr(deployed, 'inst', None),
                           spec['attack'], spec['defense']))
            applied.append({'kind': 'buffed'})
    return applied
