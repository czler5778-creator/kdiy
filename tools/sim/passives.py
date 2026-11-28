"""被动伤害修正的**消费者**：把场上单位牌文里的 passive spec 真正算进伤害。

背景（ITEM-0091 第二十一批）：`effects_aura`／`effect_lang` 的若干模板只**登记**
passive spec（返回 `{'passive': ..., 'spec': {...}}`），此前没有任何模块读取它们——
"登记了"被当成了"生效了"。本模块是唯一的读取方：

  · `unit_specs(gs, inst)`：该实例牌文编译出的被动 spec（抑制后为空）；
  · `combat_damage(gs, victim, amount, attacker)`：对战伤害的减伤／上限／翻倍；
  · `hq_damage(gs, side, amount)`：该方总部的减伤。

**未核实口径（写在这里，不当作官方规则）**：
  1. 多种修正同时存在时的**结算顺序**：按所有者指令确定为「先倍率 → 再减伤 → 最后上限」（2026-10-09 指令；设计决策，非官方条文核实，officially_verified 仍为 false）。本实现按
     `先倍率 → 再减伤 → 最后上限`，并把每一步写进返回值的 `steps` 以便复核；
  2. `unit_combat_damage_reduction` 的"对抗<兵种>时"只在攻击者兵种匹配时生效，
     兵种取自卡池 `type`；
  3. 只读取**场上单位自己**的牌文；来源离场后不生效（与"有效在场来源"同口径）。
"""
import effect_lang

# 只允许"只登记不改状态"的模板被本模块消费（effects_aura 的测试已断言它们不改板面）
PASSIVE_TEMPLATES = frozenset({
    'unit_combat_damage_reduction',
    'unit_combat_damage_cap',
    'unit_combat_damage_multiplier',
    'hq_damage_reduction',
    'damage_multiplier_vs',
    'damage_bonus_vs',
    'double_damage_vs_type',
    'double_damage_conditional',
    # goal 第 13 批：被伤害/被攻击时的压制/抑制被动（消费点在 `suppress_passives`，
    # 由 `damage.damage_unit` 与 `combat._record_attacked` 调用）
    'suppress_damaged_by_self',
    'inhibit_attacked_by_self',
    # goal 第 29 批：「消灭受到本单位对战伤害的单位。」（`2nd_para_c`，钳击门控）
    'destroy_damaged_by_self',
    # goal 第 24 批：族批 `effects_damage_mods_batch` 的 4 条被动（计数型减伤／相邻减伤／
    # 总部每回合累计上限／群体对战伤害倍率）。规格里没有 `value` 键时既有消费点读到 0＝安全失败。
    'passive_hq_reduction_per_unit',
    'passive_unit_reduction_per_neighbor',
    'passive_hq_cumulative_damage_cap',
    'passive_group_combat_multiplier',
})


def _compiled(gs, inst):
    if getattr(inst, 'inhibited', False):
        return None
    # goal 第 17 批：**抉择授予的常驻被动**（`inst.granted_passives`）优先——
    # 这类牌的牌文是「部署：抉择：…」，直接编译得到的是 `choice`，不是被动模板。
    granted = getattr(inst, 'granted_passives', None) or {}
    if granted:
        name, spec = next(iter(granted.items()))
        if name in PASSIVE_TEMPLATES:
            return dict(spec, name=name)
    compiled = effect_lang.compile_effect(gs.facts.effective_text(inst),
                                          gs.facts.get(inst.card_id).get('type'))
    if not compiled or compiled['name'] not in PASSIVE_TEMPLATES:
        return None
    return compiled


def unit_specs(gs, inst):
    """该实例的被动 spec 列表（目前每个模板只产出一条）。"""
    compiled = _compiled(gs, inst)
    if compiled is None:
        return []
    result = compiled['run'](None, inst.owner, None)
    spec = result.get('spec') if isinstance(result, dict) else None
    if not spec and isinstance(result, dict):
        # 兼容**只在顶层给字段**的历史被动（damage_multiplier_vs／double_damage_vs）：
        # 第四十一批实测，这类被动此前拿不到规格 → 攻击方被动对它们完全无效。
        spec = {key: result[key] for key in
                ('types', 'target_types', 'multiplier', 'type_key', 'value')
                if key in result}
    return [dict(spec, template=compiled['name'], owner=inst.inst)] if spec else []


def board_specs(gs, side):
    """某方场上所有单位的被动 spec（来源必须在场）。"""
    out = []
    for inst in gs.players[side].units_on_board():
        out.extend(unit_specs(gs, inst))
    return out


def combat_damage(gs, victim, amount, attacker=None):
    """把对战伤害过一遍受害方的自身被动。返回 (实际值, 明细)。

    与 `effects_aura` 的 spec 约定对齐：`value` **带符号**（减伤为负数），
    兵种限定键是 `versus_types`（攻击者 `type` 不在其中即跳过）。
    """
    steps = []
    value = amount
    attacker_type = gs.facts.get(attacker.card_id)['type'] if attacker is not None else None
    # 独立验证 IND-B48-003／IND-0091-011：受害者三段的顺序**必须由实现强制**，
    # 不能随 spec 列表顺序变化（验证方实测：反转 spec 顺序得 10 而非 8）。
    # 顺序＝所有者指令：倍率 → 固定减伤 → 上限。
    _ORDER = {'unit_combat_damage_multiplier': 0, 'unit_combat_damage_reduction': 1,
              'unit_combat_damage_cap': 2}
    for spec in sorted(unit_specs(gs, victim),
                       key=lambda sp: _ORDER.get(sp.get('template'), 3)):
        if spec.get('scope') not in ('self_combat', 'self_all_damage'):
            continue
        if spec.get('template') == 'unit_combat_damage_multiplier':
            value = value * int(spec.get('multiplier', 1))
            steps.append({'template': spec['template'], 'multiplier': spec.get('multiplier', 1),
                          'after': value})
        elif spec.get('template') in ('unit_combat_damage_reduction',
                                      'passive_unit_reduction_per_neighbor'):
            versus = spec.get('versus_types')
            if versus and attacker_type is not None and attacker_type not in versus:
                steps.append({'template': spec['template'], 'skipped': 'versus mismatch',
                              'versus_types': versus, 'attacker_type': attacker_type})
                continue
            # goal 第 24 批：计数型减伤（「每有 1 个相邻单位，受到的伤害 -2」）用族层的
            # `spec_delta` 解析（它负责计数与逐计数取值）；普通减伤走同一条路（`value`）。
            import effects_damage_mods_batch as _dmg
            delta, _step = _dmg.spec_delta(gs, spec, 'self', source=victim)
            value = max(0, value + int(delta))
            steps.append({'template': spec['template'], 'value': delta, 'after': value})
        elif spec.get('template') == 'unit_combat_damage_cap':
            cap = int(spec.get('cap', value))
            value = min(value, cap)
            steps.append({'template': spec['template'], 'cap': cap, 'after': value})
    return value, steps


def hq_damage(gs, side, amount):
    """把总部受到的伤害过一遍该方场上来源的减伤。返回 (实际值, 明细)。

    `hq_damage_reduction` 的 spec 里 `side='self'` 是**来源方视角**；只扫描
    受伤方自己场上的单位，因此扫描范围与"友方总部"一致。
    """
    steps = []
    value = amount
    import effects_damage_mods_batch as _dmg
    specs = board_specs(gs, side)
    for spec in specs:
        if spec.get('template') not in ('hq_damage_reduction',
                                        'passive_hq_reduction_per_unit'):
            continue
        if spec.get('scope') != 'hq':
            continue
        delta, _step = _dmg.spec_delta(gs, spec, side, source=None)
        value = max(0, value + int(delta))
        steps.append({'template': spec['template'], 'owner': spec.get('owner'),
                      'value': delta, 'after': value})
    # goal 第 24 批：**总部累计上限只在 `damage.damage_hq` 消费一次**（族批实测：
    # 两处都调 `cap_hq_damage` 会把同一笔伤害的额度扣两次 ⇒ 3 点伤害只结算 1 点）。
    # 这里只做减伤，不再动上限账本。
    return value, steps


def attacker_bonus(gs, attacker, target_types):
    """**攻击方**自身「对X造成的伤害 +N」——按目标兵种/总部匹配，返回 (加值, 明细)。

    第四十批：`damage_bonus_vs` 一直是"只登记、没人消费"的被动（aura 层当初就报过）。
    这里只消费**按目标兵种**限定的那种（spec 带 `target_types`，如"对总部造成的伤害 +3"、
    "对空军造成的伤害 +2"）；带 `actor`（友方指令／敌方卡牌）的那类语义不同，仍未消费。
    """
    steps = []
    total = 0
    wanted = set(target_types or ())
    if not wanted:
        return total, steps
    for spec in unit_specs(gs, attacker):
        if spec.get('template') != 'damage_bonus_vs':
            continue
        types = spec.get('target_types')
        if not types:
            continue
        matched = wanted & set(types)
        if not matched:
            continue
        total += int(spec.get('value') or 0)
        steps.append({'template': 'damage_bonus_vs', 'value': spec.get('value'),
                      'matched': sorted(matched)})
    return total, steps


def _condition_ok(gs, attacker, condition):
    """条件型被动的条件求值；**判不出来一律 False**（宁可少加成，也不无条件生效）。

    未核实（写在 effects_conditional 的 assumption 里）：
      · cp_slots_max —— 按**本单位所有者**的指挥点槽数判定
      · frontline_empty —— ①b 已按归档词条修正为双方共享前线为空；尚无客户端轨迹
    """
    kind = (condition or {}).get('kind')
    owner = getattr(attacker, 'owner', None)
    player = gs.players.get(owner) if owner else None
    if player is None:
        return False
    if kind == 'cp_slots_max':
        return int(getattr(player, 'slots', 0)) <= int(condition.get('value', 0))
    if kind == 'deck_top_naval':
        # 轮 186：**卡组顶那张牌是否是海军牌**——静态前缀／lovat 型授予／限时授予统一由
        # `naval_rules.is_naval_instance` 判定（含卡组顶标记）。
        import naval_rules
        deck = getattr(player, 'deck', None) or []
        if not deck:
            return False
        return bool(naval_rules.is_naval_instance(gs, deck[0]))
    if kind == 'frontline_empty':
        # 独立取证 task-25（①b，**否证原实现**）：官方英文 "if **the** frontline is empty"，
        # 且所有者词条写明"前线是双方之间单一战线，同一时间只允许一方占领"——
        # 因此**任一方**占线即非空；原实现只看**对方**前线，本方占线时会错误翻倍。
        for side_key in ('self', 'opp'):
            player_side = gs.players.get(side_key)
            if player_side is None:
                continue
            if [inst for inst in player_side.units_on_board() if inst.zone == 'frontline']:
                return False
        return True
    return False


def attacker_multiplier(gs, attacker, target_types):
    """**攻击方**「对X造成双倍伤害」——返回 (倍率, 明细)。未命中返回 (1, [])。

    与 attacker_bonus 同口径（按目标兵种/总部匹配）。**顺序已由所有者客户端观测确定**：
    ① 观测给出 2(A+N) → **先加固定加成、再乘倍率**（第十九批修正；此前误为先乘后加）。
    """
    steps = []
    multiplier = 1
    # goal 第 24 批：**群体对战伤害倍率**（「友方伏击单位造成的对战伤害翻倍。」）——
    # 来源是**友方场上其它单位**的被动 spec，因此单独扫一遍（与自身 spec 不同来源）。
    import effects_damage_mods_batch as _dmg
    group_mult, group_steps = _dmg.group_multiplier(gs, attacker, board_specs(gs, attacker.owner))
    if group_mult != 1:
        multiplier *= group_mult
        steps.extend(group_steps)
    wanted = set(target_types or ())
    if not wanted:
        return multiplier, steps
    for spec in unit_specs(gs, attacker):
        if spec.get('template') == 'double_damage_conditional':
            # 条件型：条件缺失或判不出来 → **不翻倍**（绝不无条件生效）
            if not _condition_ok(gs, attacker, spec.get('condition')):
                continue
            multiplier *= int(spec.get('multiplier') or 2)
            steps.append({'template': spec['template'], 'multiplier': 2,
                          'condition': spec.get('condition')})
            continue
        if spec.get('template') not in ('damage_multiplier_vs', 'double_damage_vs_type'):
            continue
        types = spec.get('target_types') or spec.get('types')
        if not types:
            continue
        matched = wanted & set(types)
        if not matched:
            continue
        factor = int(spec.get('multiplier') or 2)
        multiplier *= factor
        steps.append({'template': spec.get('template'), 'matched': sorted(matched),
                      'multiplier': factor})
    return multiplier, steps
