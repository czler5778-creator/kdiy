# -*- coding: utf-8 -*-
"""**临时行动花费**（轮 289）：「…获得 ±N 行动花费，直到回合结束」的唯一机制。

为什么需要：`temporary_buffs` 账只有攻/防两个槽（`effects_group_temporary` 因此**明确拒绝**了
`for_the_emperor` 这类"同句还改行动花费"的卡，理由写在它 docstring 里）。本层补行动花费槽，
并且**用同一个"回合结束到期"口径**（按回合号比较，不需要显式清理）。

覆盖的真实卡（逐卡真实流程实测见 test_sim_batch_289）：
  · `for_the_emperor`「使所有友方日本单位具有 +1 攻击力和 -1 行动花费，直到回合结束。」
  · `campaign_trail`「本回合，所有友方单位具有 -2 行动花费，回合结束时，将其完全修复。」
  · `out_of_the_sun`「使所有友方空军获得 -1 行动花费。若本回合使用过晴天牌，使其获得 +2 攻击力。」
  · `blitzkrieg`「使前线所有友方单位获得 +3 攻击力和 -1 行动花费，直到回合结束。」

口径：
  · 行动花费修正存 `gs.temp_op_costs`（列表：`{'inst':.., 'turn':.., 'value':..}`），**只对当回合**生效；
  · 攻/防走既有 `temporary_buffs` 机制（在本层直接写 `attack_delta/defense_delta` 并登记）；
  · `campaign_trail` 的"回合结束时，将其完全修复"登记到 `gs.end_turn_repair`（`{'side':..,'turn':..}`），
    由 `turn_flow.end` 消费（完全修复＝`damage=0`）。
"""
import re

ASSUMPTION = ('行动花费的临时修正按**回合号**到期（`gs.temp_op_costs`，与 `temporary_buffs` 同口径）；'
              '完全修复＝damage 归零；筛选词复用 `effect_lang._parse_unit_filter` 口径（判不出则整卡拒绝）。')

KATZMANN_TEXT = '友方使用卡牌时，获得 +1 行动花费，直到回合结束。'
MARINE_TEXT = '若本回合使用过晴天牌或降雨牌，具有闪击，行动花费为 0。'
OP_COST_RE = re.compile(r'(?P<sign>[+-])(?P<value>\d+)\s*行动花费')
ATTACK_RE = re.compile(r'(?P<sign>[+-])(?P<value>\d+)\s*攻击力')

# 精确牌文 → 执行计划（不猜；不匹配一律拒绝）
PLANS = {
    '使所有友方日本单位具有 +1 攻击力和 -1 行动花费，直到回合结束。': {
        'filter': {'factions': ('Japan',)}, 'attack': 1, 'op_cost': -1, 'mode': 'all'},
    '本回合，所有友方单位具有 -2 行动花费，回合结束时，将其完全修复。': {
        'filter': {}, 'attack': 0, 'op_cost': -2, 'mode': 'all', 'end_turn_repair': True},
    '使所有友方空军获得 -1 行动花费。若本回合使用过晴天牌，使其获得 +2 攻击力。': {
        'filter': {'types': ('fighter', 'bomber')}, 'attack': 0, 'op_cost': -1,
        'mode': 'all', 'attack_if_weather': 2},
    '使前线所有友方单位获得 +3 攻击力和 -1 行动花费，直到回合结束。': {
        'filter': {'zone': 'frontline'}, 'attack': 3, 'op_cost': -1, 'mode': 'frontline'},
}


SELF_OP_COST_RE = re.compile(r'^具有 *(?P<value>[+-]?\d+) *行动花费，直到回合结束。?$')

def plan_self_op_cost(text):
    match = SELF_OP_COST_RE.match((text or '').strip())
    if match is None:
        return None
    return {'value': int(match.group('value'))}

def run_self_op_cost(actions, inst, text):
    spec = plan_self_op_cost(text)
    if spec is None:
        return None
    _add_op_cost(actions.gs, inst, spec['value'])
    actions.gs.log.append(('self_temp_op_cost', getattr(inst, 'inst', None), spec['value']))
    return {'ok': True, 'value': spec['value'], 'assumption': ASSUMPTION}

GROUP_OP_COST_RE = re.compile(
    r'^使(?P<scope>所有|全体|全部)友方(?P<filter>[^，。]{0,12}?)具有 *(?P<value>[+-]?\d+) *行动花费，直到回合结束。?$')

def plan_group_op_cost(text):
    match = GROUP_OP_COST_RE.match((text or '').strip())
    if match is None:
        return None
    return {'value': int(match.group('value')), 'filter': match.group('filter').strip()}

def run_group_op_cost(actions, side, text):
    spec = plan_group_op_cost(text)
    if spec is None:
        return None
    gs = actions.gs
    try:
        import effect_lang as _el_g
        parsed = _el_g._parse_unit_filter(spec['filter']) if spec['filter'] else {}
    except Exception:                                # noqa: BLE001
        parsed = None
    if parsed is None:
        return {'ok': False, 'reason': '筛选词判不出（不猜）'}
    touched = []
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        if parsed.get('types') and gs.facts.get(unit.card_id).get('type') not in parsed['types']:
            continue
        factions = parsed.get('factions') or ((parsed['faction'],) if parsed.get('faction') else None)
        if factions and gs.facts.get(unit.card_id).get('faction') not in factions:
            continue
        _add_op_cost(gs, unit, spec['value'])
        touched.append(getattr(unit, 'inst', None))
    gs.log.append(('group_temp_op_cost', side, len(touched), spec['value']))
    return {'ok': True, 'touched': touched, 'value': spec['value'], 'assumption': ASSUMPTION}

def plan(text):
    return PLANS.get((text or '').strip())


def _matches(gs, side, unit, spec):
    filter_spec = spec.get('filter') or {}
    if filter_spec.get('zone') == 'frontline':
        if getattr(unit, 'zone', None) != 'frontline':
            return False
    types = filter_spec.get('types')
    if types:
        if gs.facts.get(unit.card_id).get('type') not in types:
            return False
    factions = filter_spec.get('factions')
    if factions:
        if gs.facts.get(unit.card_id).get('faction') not in factions:
            return False
    return True


def _add_op_cost(gs, inst, value):
    ledger = getattr(gs, 'temp_op_costs', None)
    if ledger is None:
        ledger = []
        gs.temp_op_costs = ledger
    ledger.append({'inst': getattr(inst, 'inst', None), 'turn': gs.turn, 'value': value})


def total_op_cost(gs, inst):
    """该实例当前回合的临时行动花费修正合计（消费点：`Actions.act` 的 op_cost 计算）。"""
    total = 0
    for row in getattr(gs, 'temp_op_costs', None) or []:
        if row.get('turn') == getattr(gs, 'turn', None) and row.get('inst') == getattr(inst, 'inst', None):
            total += row.get('value', 0)
    return total


def _weather_used(gs, side):
    weather_texts = ('将是晴天。', '即将降雨。', '风暴将至。')
    for entry in getattr(gs, 'log', []):
        if not isinstance(entry, (list, tuple)) or len(entry) < 4 or entry[0] != 'play_order':
            continue
        if entry[1] != side:
            continue
        try:
            if (gs.facts.get(entry[3]).get('effect') or '').strip() in weather_texts:
                return True
        except Exception:                                # noqa: BLE001
            continue
    return False


def run(actions, side, text):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    player = gs.players[side]
    touched = []
    for unit in player.units_on_board():
        if unit is None or not _matches(gs, side, unit, spec):
            continue
        attack = spec.get('attack') or 0
        if spec.get('attack_if_weather') and _weather_used(gs, side):
            attack += spec['attack_if_weather']
        if attack:
            unit.attack_delta = (getattr(unit, 'attack_delta', 0) or 0) + attack
            # 与 `temporary_buffs` 同口径登记（回合结束由 `expire_temporary_buffs` 回收）。
            unit.temporary_buffs.append((gs.turn, attack, 0))
        if spec.get('op_cost'):
            _add_op_cost(gs, unit, spec['op_cost'])
        touched.append({'inst': getattr(unit, 'inst', None), 'attack': attack,
                        'op_cost': spec.get('op_cost', 0)})
    if spec.get('end_turn_repair'):
        ledger = getattr(gs, 'end_turn_repair', None)
        if ledger is None:
            ledger = []
            gs.end_turn_repair = ledger
        ledger.append({'side': side, 'turn': gs.turn})
    gs.log.append(('temporary_op_cost_effect', side, len(touched)))
    return {'ok': True, 'touched': touched, 'assumption': ASSUMPTION}


def note_card_used(gs, side):
    """`katzmann_regiment`：该方使用**任意卡牌**后，观察者获得临时 +1 行动花费（当回合）。"""
    touched = []
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        if (gs.facts.effective_text(unit) or '').strip() != KATZMANN_TEXT:
            continue
        _add_op_cost(gs, unit, 1)
        touched.append(getattr(unit, 'inst', None))
    if touched:
        gs.log.append(('katzmann_temp_op_cost', side, touched))
    return touched

def op_cost_is_zero(gs, inst):
    """条件型「行动花费为 0」：读 `auras` 里带 `op_cost_zero` 的规格并求值（每帧）。"""
    text = (gs.facts.effective_text(inst) or '').strip()
    if text == MARINE_TEXT:
        return _weather_used(gs, getattr(inst, 'owner', None))
    try:
        import auras as _auras_zero
        for spec in _auras_zero._compiled_auras(text):
            if not spec.get('op_cost_zero'):
                continue
            aura = dict(spec)
            aura['source'] = inst
            if _auras_zero._matches(gs, inst, aura):
                return True
    except Exception:                                    # noqa: BLE001
        return False
    return False

def on_turn_end(actions, side):
    """`campaign_trail` 的"回合结束时，将其完全修复"（该方回合结束时结算）。"""
    gs = getattr(actions, 'gs', None) if actions is not None else None
    if gs is None:
        return []
    ledger = getattr(gs, 'end_turn_repair', None) or []
    hits = [row for row in ledger if row.get('turn') == gs.turn and row.get('side') == side]
    if not hits:
        return []
    healed = []
    for unit in gs.players[side].units_on_board():
        if unit is None or not getattr(unit, 'damage', 0):
            continue
        healed.append({'inst': unit.inst, 'damage_before': unit.damage})
        unit.damage = 0
        actions.mutations.append(__import__('actions').Mutation('repair', unit, value='full'))
    gs.log.append(('end_turn_full_repair', side, len(healed)))
    return healed
