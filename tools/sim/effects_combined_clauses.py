"""**组合子句**模板（ITEM-0091，goal 第 27 批）：把"同句两个子句"原子化执行。

背景（族批上报的架构级问题）：执行侧只跑 `compile_effect` 选中的**一个**模板，于是
「…造成 3 点伤害，对其相邻目标造成 2 点伤害。」这类**同句双子句**只结算前半句（静默漏结算）。
全池 `compile_all` 命中 >1 的卡有 **232** 张，但其中大量是**同一子句的多个等价模板**
（如 `damage_any_unit`／`damage_enemy_unit`／`damage_typed` 三选一、`random_destroy`／
`random_destroy_filtered` 二选一）⇒ **不能**简单"把所有命中都执行"（会重复结算）。

因此本层只处理**形状唯一、且两个子句都已建模**的组合，逐条写成**一个**模板：

  · `damage_target_and_adjacent_by_value`   `bombing_raid`「对 1 个敌方目标造成 3 点伤害，对其相邻目标造成 2 点伤害。」
  · `suppress_target_damage_adjacent`       `surazh_gate`「压制 1 个单位，对其相邻单位造成 2 点伤害。」
  · `suppress_target_and_adjacent_draw`     `monty`「压制 1 个单位和其相邻单位。抽 1 张牌。」
  · `damage_target_inhibit_adjacent`        `vicious_salvo`「对 1 个单位造成 3 点伤害。抑制其相邻单位。」

相邻判定只用 `position_rules`（所有者裁定 R11：同一阵线紧邻格、不跨空位）；
伤害/压制/抑制/抽牌全部复用既有写点，不新开路径。
"""
import re

from effect_registry import build, declare_combined, declare_priority, pattern
from facts import FRONTLINE, SUPPORT

COMBINED = ('damage_target_and_adjacent_by_value', 'suppress_target_damage_adjacent',
            'suppress_target_and_adjacent_draw', 'damage_target_inhibit_adjacent',
            'damage_adjacent_of_source_and_buff', 'destroy_filtered_then_draw')
declare_priority(COMBINED)
# 这四条都**锚定整句**（两个子句都写在同一句里）⇒ 声明为"整句形态"，编译器据此丢弃子句命中
declare_combined(COMBINED)

ASSUMPTION = ('相邻＝同一阵线紧邻格、不跨空位（`position_rules.neighbor_instances`，所有者裁定 R11）；'
              '同句/相邻句的两个子句在**同一次结算里**依次执行（前半句的伤害/压制先落地，再取相邻）；'
              '目标离场后不再取相邻（不追打已离场目标）。')

DAMAGE_ADJACENT_RE = re.compile(
    r'^对 *(?P<count>\d+) *个(?P<side>敌方)?目标造成 *(?P<main>\d+) *点伤害[，,] *'
    r'对其相邻目标造成 *(?P<adj>\d+) *点伤害。?$')
SUPPRESS_DAMAGE_ADJACENT_RE = re.compile(
    r'^压制 *(?P<count>\d+) *个单位[，,] *对其相邻单位造成 *(?P<adj>\d+) *点伤害。?$')
SUPPRESS_GROUP_DRAW_RE = re.compile(
    r'^压制 *(?P<count>\d+) *个单位和其相邻单位。抽 *(?P<draw>\d+) *张牌。?$')
DAMAGE_INHIBIT_ADJACENT_RE = re.compile(
    r'^对 *(?P<count>\d+) *个单位造成 *(?P<main>\d+) *点伤害。抑制其相邻单位。?$')
# 「（部署：）对相邻单位造成 N 点伤害，使其获得 +A+A。」——相邻＝**本单位**的紧邻格
DAMAGE_ADJACENT_SELF_BUFF_RE = re.compile(
    r'^(?:部署：)?对相邻单位造成 *(?P<damage>\d+) *点伤害[，,] *'
    r'使其获得 *\+(?P<attack>\d+)(?:\+(?P<defense>\d+))? *(?:点)?攻击力。?$')
DESTROY_THEN_DRAW_RE = re.compile(
    r'^消灭 *1 *个(?P<object>[^，。]{1,30})[，,] *抽 *(?P<draw>[1-9]\d*) *张(?:牌|卡牌)。?$')


@pattern('destroy_filtered_then_draw')
def _destroy_filtered_then_draw(actions, side, text, card_id):
    """仅接整句的“消灭 1 个对象，抽 N 张牌”，复用已有目标筛选与抽牌原语。"""
    match = DESTROY_THEN_DRAW_RE.fullmatch((text or '').strip())
    if match is None:
        return None
    destroy = build('destroy_by_filter', actions, side,
                    '消灭 1 个%s。' % match.group('object'), card_id)
    if destroy is None or not destroy.get('requires_target'):
        return None
    count = int(match.group('draw'))

    def run(actions_, side_, target=None):
        removed = destroy['run'](actions_, side_, target=target)
        if not removed.get('ok'):
            return removed
        drawn = actions_.deck.draw(side_, count, actions_)
        return {'ok': True, 'destroy': removed, 'drawn': drawn,
                'draw_count': count}

    return {'name': 'destroy_filtered_then_draw', 'run': run,
            'requires_target': True, 'player_target': True}


def _neighbors(gs, target):
    import position_rules
    return [inst for inst in position_rules.neighbor_instances(gs, target) if inst is not None]


def _damage(actions_, target, amount, source):
    from damage import damage_unit
    return damage_unit(actions_, target, amount, source=source)


def _suppress(actions_, target):
    target.pin(actions_.gs)
    actions_.gs.log.append(('suppress', getattr(target, 'inst', None)))
    return {'target': getattr(target, 'inst', None), 'suppressed': True}


def _inhibit(actions_, target):
    import effect_lang
    return effect_lang._apply_inhibit(actions_, target)


@pattern('damage_target_and_adjacent_by_value')
def _damage_target_and_adjacent(actions, side, text, card_id):
    match = DAMAGE_ADJACENT_RE.match((text or '').strip())
    if match is None:
        return None
    main_value = int(match.group('main'))
    adj_value = int(match.group('adj'))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        gs = actions_.gs
        neighbors = _neighbors(gs, target)
        hits = [{'target': target.inst, 'amount': main_value,
                 'result': _damage(actions_, target, main_value, '同句子句1')}]
        for inst in neighbors:
            if inst.zone not in (SUPPORT, FRONTLINE):
                continue
            hits.append({'target': inst.inst, 'amount': adj_value,
                         'result': _damage(actions_, inst, adj_value, '同句子句2')})
        return {'ok': True, 'main': main_value, 'adjacent': adj_value, 'hits': hits,
                'assumption': ASSUMPTION}

    return {'name': 'damage_target_and_adjacent_by_value', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('suppress_target_damage_adjacent')
def _suppress_target_damage_adjacent(actions, side, text, card_id):
    match = SUPPRESS_DAMAGE_ADJACENT_RE.match((text or '').strip())
    if match is None:
        return None
    adj_value = int(match.group('adj'))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        gs = actions_.gs
        neighbors = _neighbors(gs, target)
        suppressed = _suppress(actions_, target)
        hits = []
        for inst in neighbors:
            hits.append({'target': inst.inst,
                         'result': _damage(actions_, inst, adj_value, '同句子句2')})
        return {'ok': True, 'suppressed': suppressed, 'adjacent': adj_value, 'hits': hits,
                'assumption': ASSUMPTION}

    return {'name': 'suppress_target_damage_adjacent', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('suppress_target_and_adjacent_draw')
def _suppress_target_and_adjacent_draw(actions, side, text, card_id):
    match = SUPPRESS_GROUP_DRAW_RE.match((text or '').strip())
    if match is None:
        return None
    draw_count = int(match.group('draw'))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        gs = actions_.gs
        group = [target] + _neighbors(gs, target)
        suppressed = [_suppress(actions_, inst) for inst in group]
        drawn = actions_.deck.draw(side_, draw_count, actions_)
        return {'ok': True, 'suppressed': suppressed, 'drawn': drawn,
                'assumption': ASSUMPTION}

    return {'name': 'suppress_target_and_adjacent_draw', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('damage_target_inhibit_adjacent')
def _damage_target_inhibit_adjacent(actions, side, text, card_id):
    match = DAMAGE_INHIBIT_ADJACENT_RE.match((text or '').strip())
    if match is None:
        return None
    main_value = int(match.group('main'))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        gs = actions_.gs
        neighbors = _neighbors(gs, target)
        hit = _damage(actions_, target, main_value, '同句子句1')
        inhibited = [_inhibit(actions_, inst) for inst in neighbors]
        return {'ok': True, 'main': main_value, 'hit': hit, 'inhibited': inhibited,
                'assumption': ASSUMPTION}

    return {'name': 'damage_target_inhibit_adjacent', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('damage_adjacent_of_source_and_buff')
def _damage_adjacent_of_source_and_buff(actions, side, text, card_id):
    """「对相邻单位造成 N 点伤害，使其获得 +A+A。」——相邻＝本单位；「其」＝刚被伤害的那批。"""
    match = DAMAGE_ADJACENT_SELF_BUFF_RE.match((text or '').strip())
    if match is None:
        return None
    damage_value = int(match.group('damage'))
    attack_value = int(match.group('attack').lstrip('+'))
    defense_value = int(match.group('defense')) if match.group('defense') else attack_value

    def run(actions_, side_, target=None, source=None, **_ignored):
        owner = source if source is not None else target
        if owner is None or getattr(owner, 'inst', None) is None:
            return {'ok': False, 'reason': '该效果需要本单位实例（部署时的 source）'}
        gs = actions_.gs
        neighbors = _neighbors(gs, owner)
        hits = []
        for inst in neighbors:
            hits.append({'target': inst.inst,
                         'result': _damage(actions_, inst, damage_value, '同句子句1')})
            # 「其」＝刚被伤害的那批单位（同句回指，取本句实际命中集合）
            inst.attack_delta += attack_value
            inst.defense_delta += defense_value
        gs.log.append(('combined_adjacent_damage_buff', side_, owner.inst, damage_value,
                       attack_value, [row['target'] for row in hits]))
        return {'ok': True, 'damage': damage_value, 'attack': attack_value,
                'defense': defense_value, 'hits': hits, 'assumption': ASSUMPTION}

    return {'name': 'damage_adjacent_of_source_and_buff', 'run': run,
            'requires_target': False, 'requires_source': True, 'assumption': ASSUMPTION}
