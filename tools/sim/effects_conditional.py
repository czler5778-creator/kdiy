"""条件型双倍伤害（ITEM-0091 第四十三批，Lead 写域）。

真实牌（实测 3 张同族，本轮接 2 张）：
  · 238th_regiment「若指挥点槽数不大于 3，造成双倍伤害。」
  · blenheim_mk_i「若前线没有单位，造成双倍伤害。」
（第 3 张 22nd_marines_vet「若卡组顶是海军牌，造成双倍伤害。」**不接**：卡池的阵营/标签口径
 尚未确认，"海军牌"判不出来，接了就是猜。）

与 `effect_lang.damage_multiplier_vs` 的分工：那个要求"**对<目标>**造成双倍伤害"（有目标限定）；
本模板处理**对一切目标**翻倍、但带**条件**的写法。

**未核实（写进返回值 assumption）**：
  1. 「指挥点槽数」按**本单位所有者**的槽数判定；
  2. 「前线没有单位」按**敌方前线为空**判定（轰炸机在前线空时打总部翻倍这一读法）。
   两条都没有官方条文支撑；条件判不出来时**不加倍**（宁可少加成，也不无条件翻倍）。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('double_damage_conditional',
                  'damage_target_if_friendly_air',
                  'damage_target_if_friendly_strong_bomber',
                  'damage_target_if_isolated',
                  'damage_then_retreat_if_veteran',
                  'damage_or_destroy_if_free_cost'))

# 整句锚定：原文形如「若<条件>，造成双倍伤害。」
CONDITIONAL_DOUBLE_RE = re.compile(r'^若(?P<cond>[^，。]{1,24})，造成双倍伤害。?$')
# 统一守卫的掩码形式：句首"若…"被掩成 〇。这一支**不携带条件**，只用于通过守卫检查；
# `_matches` 保留的是原文那次编译结果（带条件），所以不会变成"无条件翻倍"。
MASKED_FORM_RE = re.compile(r'^〇+[，,]? *造成双倍伤害。?$')

CONDITION_PATTERNS = (
    ('cp_slots_max', re.compile(r'^指挥点槽数不大于 *(?P<value>\d+)$')),
    ('frontline_empty', re.compile(r'^前线没有单位$')),
    # 轮 186：`22nd_marines_vet`「若卡组顶是海军牌，造成双倍伤害。」——
    # 判据已由 `naval_rules.deck_top_is_naval` 提供（场上海军授予源＋限时/常驻授予账），故不再是「猜」。
    ('deck_top_naval', re.compile(r'^卡组顶是海军牌$')),
)


def _parse_condition(text):
    """条件串 → spec；解析不了返回 None（整条拒绝，不近似）。"""
    for kind, rx in CONDITION_PATTERNS:
        match = rx.match(text.strip())
        if match:
            spec = {'kind': kind}
            if match.groupdict().get('value'):
                spec['value'] = int(match.group('value'))
            return spec
    return None


@pattern('double_damage_conditional')
def _double_damage_conditional(actions, side, text, card_id):
    """「若<条件>，造成双倍伤害。」——条件由战斗层用 gs 求值。"""
    stripped = (text or '').strip()
    match = CONDITIONAL_DOUBLE_RE.match(stripped)
    condition = None
    if match is not None:
        condition = _parse_condition(match.group('cond'))
        if condition is None:
            return None
    elif MASKED_FORM_RE.match(stripped) is None:
        return None

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'damage_multiplier_vs',
                'spec': {'condition': condition, 'multiplier': 2},
                'condition': condition, 'multiplier': 2,
                'assumption': '槽数按本方判定；"前线没有单位"按敌方前线为空判定（均未核实）',
                'note': '被动修正，由战斗层读取；本调用只登记'}
    return {'name': 'double_damage_conditional', 'condition': condition,
            'multiplier': 2, 'run': run, 'requires_target': False}


# ── 轮 225：**条件感知伤害** 3 条（整句锚定；条件在同一次 run 内求值）─────────────
AIR_UPGRADE_RE = re.compile(r'^对 *1 *个单位造成 *1 *点伤害。(?:若[^。]{0,20}|〇+)[，,]改为造成 *3 *点伤害。?$')
BOMBER_UPGRADE_RE = re.compile(r'^对 *1 *个单位造成 *2 *点伤害。(?:若[^。]{0,20}|〇+)[，,]改为造成 *5 *点伤害。?$')
ISOLATED_UPGRADE_RE = re.compile(r'^对 *1 *个单位造成 *1 *点伤害。(?:若[^。]{0,20}|〇+)[，,]改为造成 *2 *点伤害。?$')


def _friendly_of_type(gs, side, types):
    out = []
    for unit in gs.players[side].units_on_board():
        if gs.facts.get(unit.card_id).get('type') in types:
            out.append(unit)
    return out


def _adjacent_count(gs, unit):
    owner = gs.players.get(getattr(unit, 'owner', None))
    if owner is None:
        return 0
    lane = getattr(unit, 'zone', None)
    cells = owner.frontline if lane == 'frontline' else owner.support
    try:
        index = cells.index(unit)
    except ValueError:
        return 0
    count = 0
    for position in (index - 1, index + 1):
        if 0 <= position < len(cells) and cells[position] is not None:
            count += 1
    return count


@pattern('damage_target_if_friendly_air')
def _damage_target_if_friendly_air(actions, side, text, card_id):
    if AIR_UPGRADE_RE.fullmatch((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import damage
        gs = actions_.gs
        if target is None:
            return {'ok': False, 'reason': '需要目标'}
        amount = 3 if _friendly_of_type(gs, side_, ('fighter', 'bomber')) else 1
        damage.damage_unit(actions_, target, amount, source='指令:空优')
        return {'ok': True, 'amount': amount, 'target': getattr(target, 'inst', None),
                'condition': 'friendly_air'}

    return {'name': 'damage_target_if_friendly_air', 'run': run, 'requires_target': True,
            'condition_modeled': True, 'player_target': True}


@pattern('damage_target_if_friendly_strong_bomber')
def _damage_target_if_friendly_strong_bomber(actions, side, text, card_id):
    if BOMBER_UPGRADE_RE.fullmatch((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import damage
        gs = actions_.gs
        if target is None:
            return {'ok': False, 'reason': '需要目标'}
        strong = [unit for unit in _friendly_of_type(gs, side_, ('bomber',))
                  if int(unit.current_stats(gs.facts, gs).get('attack') or 0) >= 5]
        amount = 5 if strong else 2
        damage.damage_unit(actions_, target, amount, source='指令:轰炸机突袭')
        return {'ok': True, 'amount': amount, 'target': getattr(target, 'inst', None),
                'condition': 'friendly_strong_bomber'}

    return {'name': 'damage_target_if_friendly_strong_bomber', 'run': run,
            'requires_target': True, 'condition_modeled': True, 'player_target': True}


@pattern('damage_target_if_isolated')
def _damage_target_if_isolated(actions, side, text, card_id):
    if ISOLATED_UPGRADE_RE.fullmatch((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import damage
        gs = actions_.gs
        if target is None:
            return {'ok': False, 'reason': '需要目标'}
        amount = 2 if _adjacent_count(gs, target) == 0 else 1
        damage.damage_unit(actions_, target, amount, source='指令:致命一击')
        return {'ok': True, 'amount': amount, 'target': getattr(target, 'inst', None),
                'condition': 'target_isolated'}

    return {'name': 'damage_target_if_isolated', 'run': run, 'requires_target': True,
            'condition_modeled': True, 'player_target': True}



# ── 轮 226：条件伤害续（整句锚定；条件在同一次 run 内求值）────────────────────
ATTRITION_RE = re.compile(r'^对 *1 *个单位造成 *2 *点伤害。(?:若是老兵|〇+)[，,]使其撤退。?$')
DIRECT_HIT_RE = re.compile(r'^对 *1 *个单位造成 *1 *点伤害。(?:若其行动花费为 *0|〇+)[，,]改为将其消灭。?$')


def _is_veteran(gs, unit):
    """R15：原始属性里含 `VeteranOf:` ⇒ 老兵（晋升）卡。"""
    try:
        attrs = gs.facts.raw_attributes.get(unit.card_id) or []
    except Exception:                                        # noqa: BLE001
        return False
    return any(str(item).startswith('VeteranOf:') for item in attrs)


@pattern('damage_then_retreat_if_veteran')
def _damage_then_retreat_if_veteran(actions, side, text, card_id):
    if ATTRITION_RE.fullmatch((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import damage
        gs = actions_.gs
        if target is None:
            return {'ok': False, 'reason': '需要目标'}
        veteran = _is_veteran(gs, target)
        if veteran:
            retreated = actions_.retreat(getattr(target, 'owner', side_), target)
            return {'ok': True, 'veteran': True, 'retreated': retreated,
                    'condition': 'target_is_veteran'}
        damage.damage_unit(actions_, target, 2, source='指令:消耗战')
        return {'ok': True, 'veteran': False, 'amount': 2,
                'condition': 'target_is_veteran'}

    return {'name': 'damage_then_retreat_if_veteran', 'run': run,
            'requires_target': True, 'condition_modeled': True, 'player_target': True}


@pattern('damage_or_destroy_if_free_cost')
def _damage_or_destroy_if_free_cost(actions, side, text, card_id):
    if DIRECT_HIT_RE.fullmatch((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import damage
        gs = actions_.gs
        if target is None:
            return {'ok': False, 'reason': '需要目标'}
        stats = target.current_stats(gs.facts, gs)
        cost = stats.get('operation_cost')
        if cost is None:
            cost = gs.facts.get(target.card_id).get('operation_cost')
        free = int(cost or 0) == 0
        if free:
            damage.destroy_unit(actions_, target, reason='指令:直接命中')
            return {'ok': True, 'destroyed': getattr(target, 'inst', None),
                    'condition': 'operation_cost_is_zero'}
        damage.damage_unit(actions_, target, 1, source='指令:直接命中')
        return {'ok': True, 'amount': 1, 'condition': 'operation_cost_is_zero'}

    return {'name': 'damage_or_destroy_if_free_cost', 'run': run,
            'requires_target': True, 'condition_modeled': True, 'player_target': True}
