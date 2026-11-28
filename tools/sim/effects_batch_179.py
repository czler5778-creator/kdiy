r"""**轮 179 批：3 张卡**（ITEM-0091；机制族＝"面板改写"＋"限时部署限制"＋"同名群伤"）。

  · `synthetic_rubber`「使 1 个单位获得 +4 防御力，使其攻击力等同于其防御力。」
    —— 指令·使用时选靶（R41）；先 +4 防御，再按**当前**防御力把攻击力补齐（写 delta，可逆性由验收测试核）。
  · `u48`「下个敌方回合中，敌方无法部署单位。」—— 限时限制 `no_deploy`（复用 `timed_restriction` 任意 flags 机制；
    消费点＝`Actions.deploy` 新守卫）。
  · `through_the_ice`「对 1 个单位和其他同名单位造成 2 点伤害。」
    —— 指令·选靶；先打目标 2 点，再对**同一 card_id 的其它场上单位**（双方）各打 2 点；"同名"按 `card_id` 判
    （同卡名不同印制版本未合并，写进 ASSUMPTION）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('synthetic_rubber_attack_equals_defense', 'timed_no_deploy', 'damage_target_and_same_name'))
declare_priority(('synthetic_rubber_attack_equals_defense', 'timed_no_deploy', 'damage_target_and_same_name'))

RUBBER_RE = re.compile(r'^使 *1 *个单位获得 *\+4 *防御力 *[，,]\s*使其攻击力等同于其防御力 *。?$')
NO_DEPLOY_RE = re.compile(r'^下个敌方回合中 *[，,]\s*敌方无法部署单位 *。?$')
SAME_NAME_RE = re.compile(r'^对 *1 *个单位和其他同名单位造成 *2 *点伤害 *。?$')

ASSUMPTION = ('`synthetic_rubber`：先 +4 防御再令攻击力＝**当前**防御力（写实例 delta）；'
              '`u48`：窗口沿用 `timed_restriction` 既有口径；`through_the_ice`："同名"按 `card_id` 判（不合并印制版本）')


@pattern('synthetic_rubber_attack_equals_defense')
def _synthetic_rubber(actions, side, text, card_id):
    if RUBBER_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个单位（未给 target）'}
        target.defense_delta += 4
        defense = int(target.current_stats(gs.facts, gs)['defense'])
        attack = int(target.current_stats(gs.facts, gs)['attack'])
        target.attack_delta += defense - attack
        gs.log.append(('synthetic_rubber', side_, getattr(target, 'inst', None), defense))
        return {'ok': True, 'target': getattr(target, 'inst', None),
                'defense': defense, 'attack': defense, 'assumption': ASSUMPTION}

    return {'name': 'synthetic_rubber_attack_equals_defense', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('timed_no_deploy')
def _timed_no_deploy(actions, side, text, card_id):
    if NO_DEPLOY_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import timed_restriction
        timed_restriction.add(actions_, side_, {'no_deploy': True})
        return {'ok': True, 'flags': {'no_deploy': True}, 'assumption': ASSUMPTION}

    return {'name': 'timed_no_deploy', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('damage_target_and_same_name')
def _damage_target_and_same_name(actions, side, text, card_id):
    if SAME_NAME_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_unit
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个单位（未给 target）'}
        hits = [{'inst': target.inst, 'result': damage_unit(actions_, target, 2, source='同名群伤')}]
        for player_side in ('self', 'opp'):
            for inst in list(gs.players[player_side].units_on_board()):
                if inst.inst == target.inst:
                    continue
                if inst.card_id != target.card_id:
                    continue
                hits.append({'inst': inst.inst,
                             'result': damage_unit(actions_, inst, 2, source='同名群伤')})
        gs.log.append(('damage_target_and_same_name', side_, target.card_id, len(hits)))
        return {'ok': True, 'card_id': target.card_id, 'hits': hits,
                'assumption': ASSUMPTION}

    return {'name': 'damage_target_and_same_name', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
