"""「对战词条」计数类效果的整句模板（W-05 收尾，轮 136）。

官方集合依据见 `combat_keywords.py`（7 个 Combat Keywords，逐条来源可核对）。

本批接通：`monastyr`「消灭所有对战词条数不大于 1 的单位。」
  · 「所有单位」＝**双方场上**全部单位（牌文没有"敌方/友方"限定）；
  · 词条数按 `combat_keywords.count`（有效词条集合，授予词条计入，heavyArmor1/2/3 各算 1）。
"""
import re

import combat_keywords

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('destroy_units_by_combat_keyword_count',)
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

RE = re.compile(r'^消灭所有对战词条数不大于\s*(?P<n>\d+)\s*的单位。?$')

# 轮 137（W-05）：`coastal_battalion_7`「友方单位部署时，其每具有 1 个对战词条，使其获得一次 +1+1。」
# 这是**部署观察者**形状（另一个在场单位观察友方部署），计划由本层给出、由 `deploy_observers`
# 的规则派发（与 `event_program.plan_deploy` 并列的第二种计划）。
DEPLOY_KEYWORD_BUFF_RE = re.compile(
    r'^友方单位部署时\s*[，,]\s*其每具有\s*1\s*个对战词条\s*[，,]\s*使其获得一次\s*\+1\+1。?$')


def plan_deploy_keyword_count_buff(text):
    """部署观察者：友方单位部署时按其**对战词条数**给被部署单位 +N/+N；不匹配返回 None。"""
    if DEPLOY_KEYWORD_BUFF_RE.match((text or '').strip()) is None:
        return None
    return {'kind': 'deploy_keyword_count_buff', 'scope': 'friendly',
            'template': 'deploy_keyword_count_buff',
            'assumption': '"每具有 1 个对战词条使其获得一次 +1+1"按词条数叠加（N 个词条 ⇒ +N/+N）；'
                          '只对**友方**部署生效（牌文限定）'}


def apply_deploy_keyword_count_buff(actions, source, actor):
    """给被部署的友方单位按其词条数加 +N/+N；返回可核对读数。"""
    gs = actions.gs
    if actor is None or getattr(actor, 'owner', None) != source.owner:
        return None
    if getattr(actor, 'zone', None) not in ('support', 'frontline'):
        return None
    count = combat_keywords.count(gs.facts, actor)
    if count <= 0:
        return {'ok': True, 'applied': 0, 'keywords': 0, 'actor': actor.inst}
    actor.attack_delta += count
    actor.defense_delta += count
    from actions import Mutation
    actions.mutations.append(Mutation('stat_delta', actor, attack=count, defense=count,
                                      source='对战中词条计数'))
    gs.log.append(('deploy_keyword_count_buff', getattr(source, 'inst', None),
                   actor.inst, count))
    return {'ok': True, 'applied': count, 'keywords': count, 'actor': actor.inst}

# 轮 139（W-05）：`132nd_omsk`「部署：每有 1 个对战词条数不小于 2 的友方单位，获得一次 +1+1。」
# **自己**的部署效果（部署钩子派发）：按当前友方场上"词条数 ≥N"的单位数给自身 +K/+K。
# 口径（assumption）：计数含**本次部署入场的自身**（它已在场），且按当前场上实数（非快照）。
DEPLOY_BUFF_BY_KEYWORD_UNITS_RE = re.compile(
    r'^(?:部署\s*[：:]\s*)?每有\s*1\s*个对战词条数不小于\s*(?P<min>\d+)\s*的友方单位'
    r'\s*[，,]\s*获得一次\s*\+1\+1。?$')


def plan_deploy_buff_by_keyword_count_units(text):
    match = DEPLOY_BUFF_BY_KEYWORD_UNITS_RE.match((text or '').strip())
    if match is None:
        return None
    return {'kind': 'deploy_buff_by_keyword_units', 'minimum': int(match.group('min')),
            'template': 'deploy_buff_by_keyword_units',
            'assumption': '「每有 1 个对战词条数不小于 N 的友方单位」按**当前友方场上**实数计数，'
                          '含本次部署入场的自身；每个满足条件的单位 +1/+1（叠加）'}


def apply_deploy_buff_by_keyword_count_units(actions, owner, inst):
    gs = actions.gs
    if inst is None or getattr(inst, 'owner', None) != owner:
        return None
    plan = plan_deploy_buff_by_keyword_count_units(gs.facts.effective_text(inst))
    if plan is None:
        return None
    minimum = plan['minimum']
    counted = [unit for unit in gs.players[owner].units_on_board()
               if combat_keywords.count(gs.facts, unit) >= minimum]
    if not counted:
        return {'ok': True, 'applied': 0, 'counted': []}
    inst.attack_delta += len(counted)
    inst.defense_delta += len(counted)
    from actions import Mutation
    actions.mutations.append(Mutation('stat_delta', inst, attack=len(counted),
                                      defense=len(counted),
                                      source='对战词条数达标单位计数'))
    gs.log.append(('deploy_buff_by_keyword_units', inst.inst, minimum,
                   [u.inst for u in counted], len(counted)))
    return {'ok': True, 'applied': len(counted), 'counted': [u.inst for u in counted]}


# 轮 195：`44th_silesia`「部署：每有 1 个对战词条数不小于 2 的友方单位，抽 1 张牌。」
# 与 `132nd_omsk` 的 buff 计划对称：按**达标单位数**抽牌（此前被通用模板编译成无条件抽 1 张＝半执行）。
DEPLOY_DRAW_BY_KEYWORD_UNITS_RE = re.compile(
    r'^(?:部署\s*[：:]\s*)?每有\s*1\s*个对战词条数不小于\s*(?P<min>\d+)\s*的友方单位'
    r'\s*[，,]\s*抽\s*1\s*张牌。?$')


def plan_deploy_draw_by_keyword_count_units(text):
    match = DEPLOY_DRAW_BY_KEYWORD_UNITS_RE.match((text or '').strip())
    if match is None:
        return None
    return {'kind': 'deploy_draw_by_keyword_units', 'minimum': int(match.group('min')),
            'template': 'deploy_draw_by_keyword_units',
            'assumption': '按**当前友方场上**词条数 ≥N 的单位**个数**抽等量牌；含本次部署入场的自身'
                          '（与 buff 计划同口径）；无达标单位则零抽牌'}


def apply_deploy_draw_by_keyword_count_units(actions, owner, inst):
    gs = actions.gs
    if inst is None or getattr(inst, 'owner', None) != owner:
        return None
    plan = plan_deploy_draw_by_keyword_count_units(gs.facts.effective_text(inst))
    if plan is None:
        return None
    minimum = plan['minimum']
    counted = [unit for unit in gs.players[owner].units_on_board()
               if combat_keywords.count(gs.facts, unit) >= minimum]
    if not counted:
        return {'ok': True, 'applied': 0, 'counted': []}
    deck = getattr(actions, 'deck', None)
    drawn = []
    if deck is not None:
        result = deck.draw(owner, len(counted), actions=actions)
        drawn = result.get('drawn') or []
    else:
        player = gs.players[owner]
        for _ in range(len(counted)):
            if not player.deck:
                break
            card = player.deck.pop(0)
            card.zone = 'hand'
            player.hand.append(card)
            drawn.append(card.inst)
    gs.log.append(('deploy_draw_by_keyword_units', inst.inst, minimum, len(counted), len(drawn)))
    return {'ok': True, 'applied': len(counted), 'counted': [u.inst for u in counted],
            'drawn': drawn}


# 轮 138（W-05）：`77th_guards`「其他友方单位部署或加入时，使其获得 1 个随机对战词条。」
# 第三种部署计划；随机源＝引擎种子化 RNG（`random_ops.effect_rng`，裁定 R2 同口径）。
DEPLOY_RANDOM_KEYWORD_RE = re.compile(
    r'^其他友方单位部署或加入时\s*[，,]\s*使其获得\s*(?P<n>\d+)\s*个随机对战词条。?$')


def plan_deploy_random_keyword(text):
    """部署观察者：其他友方单位部署/加入时，给被部署单位 N 个**随机对战词条**。"""
    match = DEPLOY_RANDOM_KEYWORD_RE.match((text or '').strip())
    if match is None:
        return None
    return {'kind': 'deploy_random_keyword', 'scope': 'other_friendly',
            'count': int(match.group('n')), 'template': 'deploy_random_keyword',
            'assumption': '随机词条从官方 7 个 Combat Keywords 中**均匀独立**抽取（可重复），'
                          '重复抽到已具有的词条时记为 duplicate 且不改变状态；'
                          '「加入」与「部署」共用既有 deploy 事件派发点（未核实是否有独立 joined 事件）'}


def apply_deploy_random_keyword(actions, source, actor):
    """给被部署的**其他友方**单位随机授予 N 个对战词条；返回可核对读数（含抽到的词条）。"""
    gs = actions.gs
    if actor is None or actor is source:
        return None
    if getattr(actor, 'owner', None) != source.owner:
        return None
    if getattr(actor, 'zone', None) not in ('support', 'frontline'):
        return None
    plan = plan_deploy_random_keyword(gs.facts.effective_text(source))
    count = (plan or {}).get('count', 1)
    import random_ops
    rng = random_ops.effect_rng(actions)
    picked = [rng.choose(list(combat_keywords.KEYWORDS)) for _ in range(count)]
    already = {combat_keywords.base_attribute(a) for a in gs.facts.effective_attributes(actor)}
    applied, duplicates = [], []
    for keyword in picked:
        if keyword in already:
            duplicates.append(keyword)
            continue
        actor.granted_keywords.add(keyword)
        already.add(keyword)
        applied.append(keyword)
    gs.log.append(('deploy_random_keyword', getattr(source, 'inst', None), actor.inst,
                   picked, applied, duplicates))
    return {'ok': True, 'picked': picked, 'applied': applied,
            'duplicates': duplicates, 'actor': actor.inst}

ASSUMPTION = ('"所有单位"＝双方场上全部单位；词条数按官方 7 个 Combat Keywords 计数'
              '（`combat_keywords.count`，授予词条计入、heavyArmor1/2/3 各算 1）')


@pattern('destroy_units_by_combat_keyword_count')
def _destroy_units_by_combat_keyword_count(actions, side, text, card_id):
    match = RE.match((text or '').strip())
    if match is None:
        return None
    limit = int(match.group('n'))

    def run(actions_, side_, **_ignored):
        gs = actions_.gs
        import combat_keywords
        from damage import destroy_unit
        victims = []
        for owner in ('self', 'opp'):
            for unit in list(gs.players[owner].units_on_board()):
                if combat_keywords.count(gs.facts, unit) <= limit:
                    victims.append(unit)
        destroyed = []
        for unit in victims:
            if getattr(unit, 'zone', None) in ('support', 'frontline'):
                destroy_unit(actions_, unit, reason='对战词条淘汰')
                destroyed.append(unit.inst)
        gs.log.append(('destroy_by_combat_keyword_count', side_, limit, destroyed))
        return {'ok': True, 'limit': limit, 'destroyed': destroyed,
                'counted': len(victims), 'assumption': ASSUMPTION}
    return {'name': 'destroy_units_by_combat_keyword_count', 'run': run,
            'assumption': ASSUMPTION}
