"""goal 第 30 批：`每有 1 个X，具有 ±N 攻击力/防御力` 的**计数型自指光环**（新层）。

这 16 张牌此前被平量 `attack_delta`／`cost_delta` 静态吃掉（数多少都恒给同一个值）。本轮：
  · 本层接**攻击/防御**子集（`112th`／`26th_infantry_regiment`／`3inch_m5`／`3rd_yokosuka`／`aichi_d3a2`／
    `78th_yongsan`）——模板只产出 `aura` 规格（`scaling=True`＋`count`＋`self_only`），
    由**既有** `auras.attack_delta/defense_delta` 在每次读取面板时按当前场面重算；
  · `花费` 子集（`122nd_korsun`／`a20b`／`cross_of_lorraine`／`daring_strike`／`screening_force`／`sea_patrol`）
    与需要"每关键字/每种类型"计数的（`kv1s`／`panzer_iiil`／`sdf`）本轮**如实拒绝**（见文件末 REFUSED）。

口径（如实写、不当作官方规则）：
  · 「相邻」＝同一阵线紧邻格、不跨空位（`position_rules`，所有者裁定 R11）；
  · 「其他友方」计数排除来源自身；「前线每有 1 个友方单位」数**本方前线**单位；
  · 「敌方每比友方多 1 个指挥点槽」＝`max(0, 敌方槽 − 友方槽)`；
  · 光环**每次读面板重算**（单位增减/离场/被抑制立刻正确）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

# 只接"每帧重算"的自指计数光环；`scaling=True` 让 `effect_lang` 的计数头守卫放行本层模板。
SCALING = ('self_attack_per_adjacent', 'self_attack_per_adjacent_faction',
           'self_attack_per_frontline_friendly', 'self_attack_per_other_named',
           'self_attack_per_cp_slot_lead',
           # goal 第 31 批：**费用**计数型（读取方＝auras.cost_delta → current_cost／deploy_cost）
           'self_cost_per_friendly', 'self_cost_per_friendly_faction',
           # goal 第 32 批：**多子句**计数减费指令（费用规格 ＋ 效果句，整句锚定）
           'order_damage_then_cost_per_friendly_air',
           'order_cost_per_enemy_hand_then_damage',
           'order_cost_per_named_then_add_two_blitz')
declare_priority(SCALING)
# 这三条**整句锚定**（同一张牌的两句都写进正则）⇒ 声明"整句形态"：命中即丢弃子句命中，
# 避免"只结算一句、另一句静默丢掉"（本仓库最常见的半编译）。
declare_combined(('order_damage_then_cost_per_friendly_air',
                  'order_cost_per_enemy_hand_then_damage',
                  'order_cost_per_named_then_add_two_blitz'))

ASSUMPTION = ('计数型常驻光环：按当前场面每帧重算；相邻＝同一阵线紧邻格、不跨空位（R11）；'
              '「其他友方」不计来源自身；「敌方每比友方多」＝max(0, 敌槽−友槽)')

FIELD_WORDS = {'攻击力': 'attack', '防御力': 'defense'}
# 「花费」字段在 aura 规格里叫 `cost`（费用读取方＝auras.cost_delta）
COST_FIELD = 'cost'
# 阵营词（牌文字面量）；映射在**调用时**惰性取 `effect_lang.FACTION_WORDS`
# （本层在 `effect_registry.discover()` 期间被导入 ⇒ 顶层 import effect_lang 会撞循环导入）。
FACTION_NAMES = '苏联|德国|英国|日本|美国|法国|意大利|波兰|芬兰|澳新军团|中立'

ADJACENT_RE = re.compile(r'^每有\s*1\s*个相邻单位[，,]具有\s*(?P<sign>[+-])?(?P<value>\d+)\s*'
                         r'(?P<field>攻击力|防御力)。?$')
ADJACENT_FACTION_RE = re.compile(r'^每有\s*1\s*个相邻(?P<faction>' + FACTION_NAMES + r')单位[，,]具有\s*'
                                 r'(?P<sign>[+-])?(?P<value>\d+)\s*(?P<field>攻击力|防御力)。?$')
FRONTLINE_RE = re.compile(r'^前线每有\s*1\s*个友方单位[，,]具有\s*(?P<sign>[+-])?(?P<value>\d+)\s*'
                          r'(?P<field>攻击力|防御力)。?$')
OTHER_NAMED_RE = re.compile(r'^每有\s*1\s*个其他友方[“"](?P<name>[^”"]+)[”"][，,]具有\s*'
                            r'(?P<sign>[+-])?(?P<value>\d+)\s*(?P<field>攻击力|防御力)。?$')
CP_LEAD_RE = re.compile(r'^敌方每比友方多\s*1\s*个指挥点槽[，,]具有\s*(?P<sign>[+-])?(?P<value>\d+)\s*'
                        r'(?P<field>攻击力|防御力)。?$')
# goal 第 31 批：`每有 1 个友方<筛选>，具有 -N 花费。`（`122nd_korsun`／`a20b`）
COST_PER_FRIENDLY_RE = re.compile(r'^每有\s*1\s*个友方单位[，,]具有\s*(?P<sign>[+-])?(?P<value>\d+)\s*花费。?$')
COST_PER_FRIENDLY_FACTION_RE = re.compile(r'^每有\s*1\s*个友方(?P<faction>' + FACTION_NAMES + r')单位[，,]具有\s*'
                                          r'(?P<sign>[+-])?(?P<value>\d+)\s*花费。?$')


def _faction_code(word):
    """阵营词 → 卡池 faction 码（惰性取，避免层模块与 effect_lang 循环导入）。"""
    from effect_lang import FACTION_WORDS
    return FACTION_WORDS[word]


def _aura(name, field, value, sign, count):
    amount = -value if sign == '-' else value
    spec = {'name': name,
            'run': lambda actions_, side_, target=None, **_ignored: {
                'ok': True, 'state_changed': False,
                'dispatch_ref': 'rules:auras.attack_delta/defense_delta（计数型，每帧重算）',
                'note': '计数型常驻光环：本模板只产出规格'},
            'requires_target': False, 'scaling': True, 'state_changed': False,
            'aura': {field: amount, 'count': count, 'self_only': True},
            'assumption': ASSUMPTION}
    return spec


@pattern('self_attack_per_adjacent')
def _self_attack_per_adjacent(actions, side, text, card_id):
    match = ADJACENT_RE.match((text or '').strip())
    if match is None:
        return None
    spec = _aura('self_attack_per_adjacent', FIELD_WORDS[match.group('field')],
                 int(match.group('value')), match.group('sign'), {'kind': 'adjacent'})
    spec['name'] = 'self_attack_per_adjacent'
    return spec


@pattern('self_attack_per_adjacent_faction')
def _self_attack_per_adjacent_faction(actions, side, text, card_id):
    match = ADJACENT_FACTION_RE.match((text or '').strip())
    if match is None:
        return None
    spec = _aura('self_attack_per_adjacent_faction', FIELD_WORDS[match.group('field')],
                 int(match.group('value')), match.group('sign'),
                 {'kind': 'adjacent',
                  'factions': (_faction_code(match.group('faction')),)})
    spec['name'] = 'self_attack_per_adjacent_faction'
    return spec


@pattern('self_attack_per_frontline_friendly')
def _self_attack_per_frontline_friendly(actions, side, text, card_id):
    match = FRONTLINE_RE.match((text or '').strip())
    if match is None:
        return None
    spec = _aura('self_attack_per_frontline_friendly', FIELD_WORDS[match.group('field')],
                 int(match.group('value')), match.group('sign'), {'kind': 'frontline_friendly'})
    spec['name'] = 'self_attack_per_frontline_friendly'
    return spec


@pattern('self_attack_per_other_named')
def _self_attack_per_other_named(actions, side, text, card_id):
    match = OTHER_NAMED_RE.match((text or '').strip())
    if match is None:
        return None
    spec = _aura('self_attack_per_other_named', FIELD_WORDS[match.group('field')],
                 int(match.group('value')), match.group('sign'),
                 {'kind': 'other_friendly_named', 'name': match.group('name')})
    spec['name'] = 'self_attack_per_other_named'
    return spec


@pattern('self_attack_per_cp_slot_lead')
def _self_attack_per_cp_slot_lead(actions, side, text, card_id):
    match = CP_LEAD_RE.match((text or '').strip())
    if match is None:
        return None
    spec = _aura('self_attack_per_cp_slot_lead', FIELD_WORDS[match.group('field')],
                 int(match.group('value')), match.group('sign'), {'kind': 'cp_slot_lead'})
    spec['name'] = 'self_attack_per_cp_slot_lead'
    return spec


@pattern('self_cost_per_friendly')
def _self_cost_per_friendly(actions, side, text, card_id):
    match = COST_PER_FRIENDLY_RE.match((text or '').strip())
    if match is None:
        return None
    spec = _aura('self_cost_per_friendly', COST_FIELD, int(match.group('value')),
                 match.group('sign'), {'kind': 'board_friendly'})
    spec['name'] = 'self_cost_per_friendly'
    return spec


@pattern('self_cost_per_friendly_faction')
def _self_cost_per_friendly_faction(actions, side, text, card_id):
    match = COST_PER_FRIENDLY_FACTION_RE.match((text or '').strip())
    if match is None:
        return None
    spec = _aura('self_cost_per_friendly_faction', COST_FIELD, int(match.group('value')),
                 match.group('sign'),
                 {'kind': 'board_friendly', 'factions': (_faction_code(match.group('faction')),)})
    spec['name'] = 'self_cost_per_friendly_faction'
    return spec


# ── 多子句计数减费指令（goal 第 32 批）────────────────────────────────────
AIR_TYPES = ('fighter', 'bomber')
DAMAGE_THEN_AIR_COST_RE = re.compile(
    r'^对\s*1\s*个敌方目标造成\s*(?P<damage>\d+)\s*点伤害。'
    r'每有\s*1\s*个友方空军[，,]具有\s*(?P<sign>[+-])?(?P<value>\d+)\s*花费。?$')
ENEMY_HAND_COST_THEN_DAMAGE_RE = re.compile(
    r'^敌方每有\s*1\s*张手牌[，,]具有\s*(?P<sign>[+-])?(?P<value>\d+)\s*花费。'
    r'对\s*1\s*个敌方目标造成\s*(?P<damage>\d+)\s*点伤害。?$')
NAMED_COST_THEN_ADD_RE = re.compile(
    r'^每有\s*1\s*个友方[“"](?P<count_name>[^”"]+)[”"][，,]具有\s*(?P<sign>[+-])?(?P<value>\d+)\s*花费。'
    r'将\s*(?P<add_count>\d+)\s*个[“"](?P<add_name>[^”"]+)[”"](?:加入支援阵线|置入支援阵线)'
    r'[，,]使其获得闪击。?$')

ORDER_COST_ASSUMPTION = ('指令自身的计数减费在**手牌**里读取（`actions.play_order`→`auras.cost_delta`）；'
                         '费用下限 0；同句效果句在同一次结算里执行（整句锚定 ⇒ 不会半编译）')


def _damage_target(actions_, target, amount, label):
    from damage import damage_unit
    return damage_unit(actions_, target, amount, source=label)


@pattern('order_damage_then_cost_per_friendly_air')
def _order_damage_then_cost_per_friendly_air(actions, side, text, card_id):
    match = DAMAGE_THEN_AIR_COST_RE.match((text or '').strip())
    if match is None:
        return None
    damage_value = int(match.group('damage'))

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        return {'ok': True, 'damage': damage_value,
                'result': _damage_target(actions_, target, damage_value, '同句效果句'),
                'assumption': ORDER_COST_ASSUMPTION}

    return {'name': 'order_damage_then_cost_per_friendly_air', 'run': run,
            'requires_target': True, 'player_target': True, 'scaling': True, 'combined': True,
            'aura': {COST_FIELD: -int(match.group('value')), 'count': {'kind': 'board_friendly',
                                                                       'types': AIR_TYPES},
                     'self_only': True},
            'assumption': ORDER_COST_ASSUMPTION}


@pattern('order_cost_per_enemy_hand_then_damage')
def _order_cost_per_enemy_hand_then_damage(actions, side, text, card_id):
    match = ENEMY_HAND_COST_THEN_DAMAGE_RE.match((text or '').strip())
    if match is None:
        return None
    damage_value = int(match.group('damage'))

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        return {'ok': True, 'damage': damage_value,
                'result': _damage_target(actions_, target, damage_value, '同句效果句'),
                'assumption': ORDER_COST_ASSUMPTION}

    return {'name': 'order_cost_per_enemy_hand_then_damage', 'run': run,
            'requires_target': True, 'player_target': True, 'scaling': True, 'combined': True,
            'aura': {COST_FIELD: -int(match.group('value')), 'count': {'kind': 'enemy_hand_size'},
                     'self_only': True},
            'assumption': ORDER_COST_ASSUMPTION}


@pattern('order_cost_per_named_then_add_two_blitz')
def _order_cost_per_named_then_add_two_blitz(actions, side, text, card_id):
    match = NAMED_COST_THEN_ADD_RE.match((text or '').strip())
    if match is None:
        return None
    add_count = int(match.group('add_count'))
    add_name = match.group('add_name')

    def run(actions_, side_, target=None, **_ignored):
        # 复用**真实入口**：编译既有「将 N 个“X”加入支援阵线。」模板并调它的 run
        # （不自己重写放置逻辑，避免与 `add_named_to_support` 的满场/日志/事件口径漂移）。
        from effect_lang import compile_effect
        clause = compile_effect('将 %d 个“%s”加入支援阵线。' % (add_count, add_name))
        if clause is None:
            return {'ok': False, 'reason': '卡池里没有“%s”的加入模板' % add_name}
        result = clause['run'](actions_, side_)
        return {'ok': bool(result and result.get('ok')), 'added': result,
                'granted': '闪击', 'assumption': ORDER_COST_ASSUMPTION}

    return {'name': 'order_cost_per_named_then_add_two_blitz', 'run': run,
            'requires_target': False, 'scaling': True, 'combined': True,
            'aura': {COST_FIELD: -int(match.group('value')),
                     'count': {'kind': 'board_friendly', 'name': match.group('count_name')},
                     'self_only': True},
            'assumption': ORDER_COST_ASSUMPTION}


# 本层**故意不接**的真实牌（每张都写明为什么；测试逐卡冻结"不许命中"）。
REFUSED = (
    # 花费缩放：需要**费用读取方**（`current_cost` 侧的计数型费用光环）——本轮未接
    # goal 第 31 批：`122nd_korsun`／`a20b` **已接通**（见上面两个费用模板），从拒绝清单移出
    # goal 第 32 批：`cross_of_lorraine` **已接通**（整句组合模板）
    # 轮 336：`daring_strike` 已由 `effects_static_trigger_compile` 补编译桥（scaling 标记），
    # 计数对象仍无卡池字段（桥只登记、不猜数值）⇒ 从本层拒绝清单移出。

    # goal 第 32 批：`screening_force` **已接通**（整句组合模板；按卡名计数）
    # goal 第 32 批：`sea_patrol` **已接通**（整句组合模板）
    # 计数源是"目标/其他单位自身的关键字或类型"——不是来源的场面计数，需要另一个计数入口
    ('kv1s', '其他友方单位每有 1 个对战词条，其具有 +1 攻击力。'),
    # 轮 189：`panzer_iiil` 已由 `effects_batch_189` 接通（新 count 种类 `distinct_friendly_types`）⇒ 移出拒绝清单。
    # 筛选词是**关键字**（守护）而本层计数只按 type/faction/name 过滤
    # 轮 336：`sdf` 已由 `effects_static_trigger_compile` 补编译桥（scaling 标记）⇒ 移出拒绝清单。
    # goal 轮 158：`220th_rifles` **已接通**——由新层 `effects_wounded_attack_aura_batch.py` 接
    # （aura 规格 count.kind='wounded_battlefield'，`auras._count` 新增该 kind），从拒绝清单移出。
)
