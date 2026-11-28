"""「授予他方引号内限制」的卡片规则层（第三十三批，ITEM-0091）。

**为什么不在 effect_lang 里做模板**：`compile_effect` 的第一步是 `strip_granted_abilities(text)`，
把「使…获得：…」整句剥掉，模板**永远收不到**该句（实测 no_retreat／firewall 编译为 None）。
因此本层提供 **plan(text)**：由 `Actions.play_order` 在编译失败时对 **raw 文本**调用。

**只接有消费者的限制**（整条拒绝，不做半授予）：
  · 无法撤退        → protect_flags，消费者 Actions.retreat（所有者 Q2：挡一切撤退）
  · 无法被抑制      → protect_flags，消费者 effect_lang 的抑制模板
  · 无法攻击敌方总部 → protect_flags，消费者 combat.attack（本批新增的 face 校验）
"""
import re

# goal 第 33 批：也接受「使 1 个**友方**单位获得：」（`retribution_j`）。
GRANT_RE = re.compile(r'^使\s*1\s*个(?:友方)?单位获得\s*[：:]\s*[“"](?P<ability>[^”"]+)[”"]\s*。?\s*$')
SPLIT_RE = re.compile(r'[或、和]')
CLAUSE_FLAGS = (
    ('无法撤退', '无法撤退'),
    ('无法被抑制', '无法被抑制'),
    ('被抑制', '无法被抑制'),          # 牌文写作「无法撤退或被抑制。」——分句里没有"无法"
    ('无法攻击敌方总部', '无法攻击敌方总部'),
)
CONSUMERS = {
    '无法撤退': 'Actions.retreat（actions.py）',
    '无法被抑制': 'effect_lang 的抑制模板（_apply_inhibit）',
    '无法攻击敌方总部': 'combat.attack 的 face 分支（本批新增）',
}


# goal 轮 47：**授予尾句**——「<主句>，且：“<能力>”」（`maginot_line`／`on_the_horizon`／`hel`）
GRANT_TAIL_RE = re.compile(
    r'^(?P<main>.+?)[，,]\s*且\s*[：:]\s*[“"](?P<ability>[^”"]+)[”"]\s*。?\s*$')
BOARD_SCOPE_RE = re.compile(r'所有|全部|全体')


# goal 轮 51：**已注册触发头 → 执行体模板**（与 `event_hooks.TRIGGERS_ON_DAMAGE` 同源口径；
# 不从 `event_hooks` import 以免环形依赖，这里显式列出并注明来源）。
_TRIGGER_TEMPLATES = ('hq_defense_from_event', 'enemy_discard', 'hq_self_damage_from_event',
                      'add_cost_faction_unit_to_support')
_TRIGGER_HEADS = ('本单位造成伤害时', '本单位受到伤害时', '被敌方指向或攻击时',
                  '友方回合开始时')


def plan_grant_tail(text):
    """把「…，且：“…”」拆成 `(主句, 尾句计划)`；只接**有已核对消费者**的限制分句。

    返回 `(main_text, plan)` 或 `None`；`plan = {'kind','flags','scope','consumers','ability'}`。
    `scope`：主句写「所有/全部/全体」⇒ `'board'`（作用于每个友方单位），否则 `'one'`（作用于指令目标）。
    """
    match = GRANT_TAIL_RE.match((text or '').strip())
    if match is None:
        return None
    ability = match.group('ability').strip().rstrip('。')
    clauses = [c.strip() for c in SPLIT_RE.split(ability) if c.strip()]
    # goal 轮 51：**触发型授予**——内层命中已注册的触发头（本批＝伤害触发的两个头）且能编译时，
    # 作为"单元能力片段"授予（消费者＝`event_hooks._compiled` 的逐片编译 + `_dispatch`）。
    for head in _TRIGGER_HEADS:
        if head in ability:
            import effect_lang as _lang
            # **编译整段**（含触发头）：本仓库既有的触发体模板**自己吃触发头**
            # （`HQ_DEFENSE_LINK_RE` 写 `^(?:〇+|本单位(?:造成|受到)伤害时)[，,]…`；轮 59 的回合起始型同形）。
            # 曾试过"编译去掉头之后的正文"⇒ 立刻把 `vanguard`／`reckless_assault` 打成 None（实测），故恢复。
            compiled = _lang.compile_effect(ability)
            if compiled is not None and compiled['name'] in _TRIGGER_TEMPLATES:
                return match.group('main').strip(), {
                    'kind': 'unit_ability', 'inner': ability, 'trigger_head': head,
                    'scope': 'board' if BOARD_SCOPE_RE.search(match.group('main')) else 'one',
                    'consumers': ['event_hooks.on_unit_dealt_damage（逐段编译）'],
                    'assumption': '授予片段参与伤害触发；触发头＝%s' % head}
            return None                      # 触发头在但没有可编译的执行体 ⇒ 如实不接
    flags = []
    for clause in clauses:
        hit = next((flag for label, flag in CLAUSE_FLAGS if label == clause), None)
        if hit is None:
            return None                      # 有分句没有消费者 ⇒ 如实不接尾句
        flags.append(hit)
    return match.group('main').strip(), {
        'kind': 'restriction', 'ability': ability, 'flags': flags,
        'scope': 'board' if BOARD_SCOPE_RE.search(match.group('main')) else 'one',
        'consumers': [CONSUMERS[f] for f in flags],
        'assumption': '尾句在主句结算后挂载；限制以 `protect_flags` 表达（`has_restriction` 的既有读取口径）',
    }


# goal 轮 50：**具名作用域**授予——「使所有友方“X”获得：“…”」（`order_of_the_day`）
GRANT_NAMED_SCOPE_RE = re.compile(
    r'^使(?:所有|全部)友方\s*[“"](?P<name>[^”"]+)[”"]\s*获得\s*[：:]\s*'
    r'[“"](?P<ability>[^”"]+)[”"]\s*。?\s*$')


def plan_instance_grant(text):
    """「…，获得：“<能力>”」——授予**主句刚创建的那些实例**（`7075_aluminium` 的加手牌 + 亡计授予）。

    返回 `{'kind','inner','ability','assumption'}` 或 `None`。识别的形状：逗号 + 「获得：」 + 引号能力。
    挂载由调用方完成（`actions.play_order` 读主句结果里的实例清单）。
    """
    match = re.search(r'[，,]\s*获得\s*[：:]\s*[“"](?P<ability>[^”"]+)[”"]', (text or '').strip())
    if match is None:
        return None
    ability = match.group('ability').strip().rstrip('。')
    if ability.startswith('亡计：'):
        return {'kind': 'deathrattle', 'ability': ability,
                'inner': ability[len('亡计：'):].strip(),
                'assumption': '授予挂到"主句刚创建的实例"上（手牌实例）；死亡时由 granted_deathrattles 执行'}
    return None                     # 其它授予形状（光环/被动/触发）不走本通道


def plan_grant_named_scope(text):
    """具名作用域授予 → `plan` 或 `None`（**只接有已核对消费者的内层**）。

    消费者判定（不猜）：内层能匹配指向加费形状（`targeting_surcharge.SURCHARGE_RE`），
    或按 goal 第 34 批的规则能编译成**光环／被动**形状。其余（触发型等）如实拒绝。
    """
    # 具名授予常见于**第二句**（`order_of_the_day`）⇒ 在原文里搜，不要求整段匹配
    loose = re.compile(GRANT_NAMED_SCOPE_RE.pattern.replace('^', '', 1).rstrip('$'))
    match = loose.search((text or '').strip())
    if match is None:
        return None
    inner = match.group('ability').strip().rstrip('。')
    import targeting_surcharge
    if targeting_surcharge.SURCHARGE_RE.match(inner):
        return {'kind': 'unit_ability', 'inner': inner, 'name_filter': match.group('name').strip(),
                'consumers': ['targeting_surcharge.surcharge_for（读授予文本）']}
    import effect_lang as _lang
    compiled = _lang.compile_effect(inner)
    if compiled is None:
        return None
    if compiled.get('aura') or compiled.get('passive'):
        return {'kind': 'unit_ability', 'inner': inner, 'name_filter': match.group('name').strip(),
                'consumers': ['auras／suppress_passives（读授予文本）']}
    return None


def plan_embedded_grant(text):
    """**主句之后的授予句**（不限于「，且：“…”」）：返回 `(segment, plan, targets)` 或 `None`。

    实现要点：**不要按「。」切句**——引号内的能力本身含「。」（`special_attack` 的亡计内层），
    切分会把它撕开。改为在**原文**里用**去掉锚点**的既有形状做 `search`，并要求 `found.start() > 0`
    （句首那一句是"整句授予"，走既有 `plan_grant`／`plan_hq_grant`）。匹配不上任何既有形状 ⇒ `None`。
    """
    raw = (text or '').strip()
    for pattern, targets in ((GRANT_BOARD_RE, 'all_friendly'),
                             (GRANT_SINGLE_FRIENDLY_RE, 'one_friendly'),
                             (GRANT_RE, 'one')):
        loose = re.compile(pattern.pattern.replace('^', '', 1).rstrip('$'))
        for found in loose.finditer(raw):
            if found.start() == 0:
                continue
            segment = found.group(0).strip()
            planned = plan_grant(segment if segment.endswith('。') else segment + '。')
            if planned is not None:
                return segment, planned, targets
    return None


def plan(text):
    """返回 {'ability','flags','consumers'} 或 None（形状不符／有分句无消费者）。"""
    match = GRANT_RE.match((text or '').strip())
    if not match:
        return None
    ability = match.group('ability').strip().rstrip('。')
    clauses = [c.strip() for c in SPLIT_RE.split(ability) if c.strip()]
    flags = []
    for clause in clauses:
        hit = next((flag for label, flag in CLAUSE_FLAGS if label == clause), None)
        if hit is None:
            return None                      # 有分句没有消费者 → 整条拒绝
        flags.append(hit)
    return {'ability': ability, 'flags': flags,
            'consumers': [CONSUMERS[f] for f in flags]}

# ── 亡计类授予（第三十四批，第二片）──────────────────────────
# 只接**可执行**的两种：①「使所有友方单位获得：亡计：<可编译效果>」→ 给每个友方单位挂一条亡计；
# ②「使所有友方单位获得：本单位的亡计额外触发一次。」→ 给每个友方单位挂"亡计翻倍"标记。
# 其余亡计类（触发所有友方苏联单位亡计／将复制加入手牌／随机目标／手牌与卡组授予）**如实不做**。
# 轮 189：`long_range_desert_group`「使友方单位获得：“消灭受到本单位伤害的单位。”」——牌文省略「所有」，
# 语义同为全体友方（EN：Your units get: …），故「所有|全部」改为可选；锚定在「…友方单位获得：“…”」形状，
# 不会误吃「使 1 个友方单位获得」（那里是「1 个」断开）。
GRANT_BOARD_RE = re.compile(r'^使(?:所有|全部)?友方单位获得\s*[：:]\s*[“"](?P<ability>[^”"]+)[”"]\s*。?\s*$')
DEATHRATTLE_PREFIX = '亡计：'
# goal 第 33 批：「使 1 个友方单位获得：“…”」＝**单体**友方授予（授予挂到玩家指定的那个单位）
GRANT_SINGLE_FRIENDLY_RE = re.compile(
    r'^使\s*1\s*个友方单位获得\s*[：:]\s*[“"](?P<ability>[^”"]+)[”"]\s*。?\s*$')
# 轮 142（W-02 余量）：`support_column`「使 1 个单位获得：…」——目标可以是任意单位（不限友方）。
GRANT_ANY_UNIT_RE = re.compile(
    r'^使\s*1\s*个单位获得\s*[：:]\s*[“"](?P<ability>[^”"]+)[”"]\s*。?\s*$')
MULTIPLIER_ABILITY = '本单位的亡计额外触发一次'
# 轮 134（W-02 余量）：**触发型授予**的触发头 → 已逐片化的消费者。只登记"消费者会按授予片段
# 单独编译派发"的形状（证据串写清），其余触发头继续如实拒绝。
TRIGGER_GRANT_CONSUMERS = {
    '本单位攻击敌方总部后': ('event_hooks.on_unit_attacked（按授予片段逐片派发·打总部）',),
    '本单位对敌方总部造成伤害时': ('event_hooks._dispatch_hq_damage_clause（按授予片段逐片派发）',),
    # 轮 135（W-02 余量）：回合时序执行器也逐片化——begin 的 ⑤ 段本就逐片读，end 新增 ④-b 段。
    '友方回合开始时': ('turn_flow.TurnFlow.begin ⑤ 段（印刷＋授予片段逐片派发）',),
    '友方回合结束时': ('turn_flow.TurnFlow.end ④-b 段（授予片段逐片派发）',),
}


def plan_grant(text):
    """扩展计划：限制（单目标）／亡计授予（全体友方）／亡计翻倍（全体友方）。"""
    base = plan(text)
    if base is not None:
        return dict(base, kind='restriction', targets='one')
    match = GRANT_BOARD_RE.match((text or '').strip())
    targets = 'all_friendly'
    if not match:
        # goal 第 33 批：**单体友方**授予（「使 1 个友方单位获得：“…”」）——`retribution_j`
        single = GRANT_SINGLE_FRIENDLY_RE.match((text or '').strip())
        if single is None:
            # 轮 142（W-02 余量）：任意单位（`support_column`）——目标由调用方显式给出
            any_unit = GRANT_ANY_UNIT_RE.match((text or '').strip())
            if any_unit is None:
                return None
            single = any_unit
            match = any_unit
            targets = 'one_friendly'
        else:
            match = single
            targets = 'one_friendly'
    ability = match.group('ability').strip().rstrip('。')
    if ability == MULTIPLIER_ABILITY and targets == 'all_friendly':
        return {'kind': 'deathrattle_multiplier', 'ability': ability, 'targets': 'all_friendly',
                'flag': MULTIPLIER_ABILITY,
                'consumers': ['death_rules.death_multiplier_sources（本批新增读授予标记）']}
    if not ability.startswith(DEATHRATTLE_PREFIX):
        # 轮 142（W-02 余量）：**相邻光环**（`support_column`）——被授予后由 `auras` 读取时累加。
        import effects_adjacent_grant as _eag
        _adjacent_plan = _eag.plan_inner(ability)
        if _adjacent_plan is not None:
            return {'kind': 'unit_ability', 'ability': ability, 'targets': targets,
                    'inner': ability, 'shape': 'adjacent_aura',
                    'adjacent_plan': _adjacent_plan,
                    'assumption': _adjacent_plan['assumption'],
                    'consumers': _adjacent_plan['consumers']}
        # goal 第 34 批：**常驻/被动能力**授予（「使（1 个友方|所有友方）单位获得：“…”」）。
        # 只有"内容能编译"才接（编译不出 ⇒ 如实拒绝，不产生永不触发的死挂载）；
        # 消费者的可见性由 `CardFacts.grant_aware_text` 控制（本批＝光环 `auras` 与被动
        # `suppress_passives` 两处，其余按批切换）。
        import effect_lang as _lang
        compiled = _lang.compile_effect(ability)
        if compiled is None:
            return None
        # **只接有已核对消费者的形状**（goal 第 34 批实测：触发型消费者入口未打通）：
        #   · 光环形状：编译结果带 `aura` 规格 ⇒ 消费者 `auras._source_text`（已切 grant-aware）；
        #   · 被动形状：模板名在 `passives.PASSIVE_TEMPLATES` ⇒ 消费者 `suppress_passives._source_text`。
        # 其余（攻击后抽牌／回合结束群体伤害等触发型）**如实拒绝**，等消费者入口打通再接。
        import passives as _passives
        name = compiled.get('name')
        is_aura = bool(compiled.get('aura'))
        is_passive = name in getattr(_passives, 'PASSIVE_TEMPLATES', ()) or bool(compiled.get('passive'))
        if not (is_aura or is_passive):
            # 轮 134（W-02 余量）：**触发型授予**——只接"触发头已有逐片消费者"的两种形状：
            #   · 「本单位攻击敌方总部后，…」→ `event_hooks.on_unit_attacked`（已改逐片派发）
            #   · 「本单位对敌方总部造成伤害时，…」→ `event_hooks._dispatch_hq_damage_clause`（同上）
            # 其它触发头（回合开始/结束、开发事件等）消费者尚未逐片化 ⇒ 继续如实拒绝。
            for head, consumers in TRIGGER_GRANT_CONSUMERS.items():
                if not ability.startswith(head):
                    continue
                body = ability[len(head):].lstrip('，, ')
                body_compiled = _lang.compile_effect(body)
                if body_compiled is None:
                    return None
                return {'kind': 'unit_ability', 'ability': ability, 'targets': targets,
                        'inner': ability, 'template': body_compiled['name'],
                        'trigger_head': head, 'shape': 'trigger',
                        'assumption': '触发型授予：内层触发句写进目标 granted_ability_text，'
                                      '消费者按**逐片**编译派发（不拼接到印刷文本上）',
                        'consumers': list(consumers)}
            return None
        return {'kind': 'unit_ability', 'ability': ability, 'targets': targets,
                'template': (_lang.compile_effect(ability) or {}).get('name'),
                'inner': ability,
                'assumption': '被授予的能力对**持有该能力的单位**生效（消费者只看 grant-aware 文本）；'
                              '未核实官方是否另有作用域限制',
                'shape': 'aura' if is_aura else 'passive',
                'consumers': ['auras._source_text（授予光环）',
                              'suppress_passives._source_text（授予被动）']}
    inner = ability[len(DEATHRATTLE_PREFIX):].strip()
    import effect_lang
    compiled = effect_lang.compile_effect(inner)
    if compiled is None:
        return None                       # 亡计内容本身编译不出 → 整条拒绝
    return {'kind': 'deathrattle', 'ability': ability, 'targets': targets,
            'template': compiled['name'], 'inner': inner,
            'consumers': ['death_rules.resolve_death（本批新增读授予亡计）']}

# ── 总部类授予：每回合累计伤害阈值（第三十五批，第三片 A 类）────────
# 「使（敌方|友方）总部获得：“每回合，累计受到的伤害不小于 N 时，<效果>。”」
# 需要三层：存储（gs.hq_abilities）／消费者（damage.damage_hq 累加并触发）／重置（turn_flow.begin）。
HQ_GRANT_RE = re.compile(r'^使(?P<who>敌方|友方)总部获得\s*[：:]\s*[“"](?P<ability>[^”"]+)[”"]\s*。?\s*$')
THRESHOLD_RE = re.compile(r'^每回合，累计受到的伤害不小于\s*(?P<threshold>\d+)\s*时[，,](?P<inner>.+)$')


def plan_hq_grant(text):
    """总部阈值授予计划；**效果必须能编译且能无目标执行**，否则整条拒绝（不做半授予）。

    goal 轮 121（W-02 运行时核对）：阈值触发时**没有玩家目标可选**（`damage_hq` 直接
    `compiled['run'](actions, side)`）⇒ 若内层模板要求选靶（`requires_target` 或属
    `SINGLE_TARGET_TEMPLATES`），它永远不会执行。`island_hopping` 的
    「随机使 1 个友方单位获得 +2+2」就是这种形状（被 `self_buff` 半编译、运行时零效果）——
    本轮按"宁缺勿错"**降级为未接线**（编译尺相应 −1，如实记入 strictness），
    等"随机友方增益执行器"接好后再恢复。
    """
    match = HQ_GRANT_RE.match((text or '').strip())
    if not match:
        return None
    ability = match.group('ability').strip().rstrip('。')
    inner_match = THRESHOLD_RE.match(ability)
    if not inner_match:
        return None                      # 总部类其它形状（部署/回合开始/开发触发）本层不做
    inner = inner_match.group('inner').strip()
    if inner.endswith('。'):
        inner = inner[:-1]
    # 轮 141（W-02 余量）：**随机友方增益**内层（island_hopping）——阈值触发没有目标槽，
    # 但“随机选靶”可由随机执行器在触发时自己解决 ⇒ 用 body_plan 走执行器，不再整体拒绝。
    import effects_random_friendly_buff as _rf
    _random_plan = _rf.plan_inner(inner)
    import effect_lang
    compiled = effect_lang.compile_effect(inner)
    if compiled is None:
        return None
    if _random_plan is not None:
        return {'kind': 'hq_damage_threshold', 'who': match.group('who'),
                'threshold': int(inner_match.group('threshold')), 'inner': inner,
                'body_plan': _random_plan, 'targets': 'hq',
                'assumption': '累计口径＝该总部本回合实际受到的伤害之和；触发后本回合不再触发；'
                              '随机友方增益由持有方执行器选靶（' + _rf.ASSUMPTION + '）',
                'consumers': ['damage.damage_hq（累加并触发）', 'turn_flow.begin（回合开始重置）',
                              'effects_random_friendly_buff.apply（随机选靶增益）']}
    # 阈值触发没有玩家目标槽 ⇒ 需要选靶的内层无法执行，必须如实拒绝（否则是"永不触发的空头"）
    if (compiled.get('requires_target')
            or compiled.get('name') in effect_lang.SINGLE_TARGET_TEMPLATES):
        return None
    return {'kind': 'hq_damage_threshold', 'who': match.group('who'),
            'threshold': int(inner_match.group('threshold')), 'inner': inner,
            'targets': 'hq',
            'assumption': '累计口径＝该总部本回合**实际**受到的伤害之和；触发后本回合不再触发；'
                          '效果以**持有该能力的一方**为视角（未核实，属必要解释）',
            'consumers': ['damage.damage_hq（累加并触发）', 'turn_flow.begin（回合开始重置）']}

# ── 总部类授予：**友方部署触发**（轮 140，W-02 余量）──────────────
# 「[主句。]使友方总部获得：“友方(坦克)单位部署时，<效果>。”」
#   · `contest_doctrine`：主句「开发 1 张德国中型或重型坦克。」＋「友方坦克部署时，使其获得 +1+1。」
#   · `feigned_retreat`：主句「弃掉全部手牌。」＋「友方单位部署时，抽 1 张牌。」
# 存储沿用 `gs.hq_abilities`（trigger=friendly_deploy），消费者＝`deploy_observers` 的部署规则
# （对**持有该能力一方**的部署事件生效）。
HQ_DEPLOY_GRANT_TAIL_RE = re.compile(
    r'^(?P<main>.*?)[。]?\s*使(?P<who>敌方|友方)总部获得\s*[：:]\s*[“"](?P<ability>[^”"]+)[”"]\s*。?\s*$')
HQ_DEPLOY_BUFF_RE = re.compile(
    r'^友方(?P<filter>坦克)?(?:单位)?部署时\s*[，,]\s*使其获得\s*\+\s*(?P<n>\d+)\s*[+/]\s*\+?\s*'
    r'(?P<m>\d+)$')
HQ_DEPLOY_DRAW_RE = re.compile(r'^友方单位部署时\s*[，,]\s*抽\s*(?P<n>\d+)\s*张牌$')


def plan_hq_deploy_grant(text):
    """总部**部署触发**能力授予计划（可带一个主句）；形状不符或效果判不出 ⇒ 整条拒绝。"""
    match = HQ_DEPLOY_GRANT_TAIL_RE.match((text or '').strip())
    if not match:
        return None
    ability = match.group('ability').strip().rstrip('。')
    buff = HQ_DEPLOY_BUFF_RE.match(ability)
    draw = HQ_DEPLOY_DRAW_RE.match(ability)
    if buff is not None:
        entry = {'trigger': 'friendly_deploy',
                 'filter': 'tank' if buff.group('filter') else None,
                 'attack': int(buff.group('n')), 'defense': int(buff.group('m')),
                 'inner': ability, 'template': 'hq_deploy_buff'}
    elif draw is not None:
        entry = {'trigger': 'friendly_deploy', 'filter': None,
                 'draw': int(draw.group('n')), 'inner': ability,
                 'template': 'hq_deploy_draw'}
    else:
        return None
    main = (match.group('main') or '').strip().rstrip('。')
    # 主句必须**逐句可编译**——否则整条计划不成立（避免编译尺把运行时拒绝的卡认账成已接线）。
    if main:
        import effect_lang as _lang_main
        for sentence in [part.strip() for part in main.split('。') if part.strip()]:
            if _lang_main.compile_effect(sentence) is None:
                return None
    return {'kind': 'hq_deploy_ability', 'who': match.group('who'), 'main': main,
            'entry': entry, 'template': 'grant_' + entry['template'],
            'assumption': '部署触发以**持有该能力的一方**为视角（友方部署）；'
                          'filter=tank 时只对坦克生效；「使其获得」＝被部署单位自身',
            'consumers': ['deploy_observers.DeployObserverProgramRule（部署事件读 gs.hq_abilities）']}


# ── 总部类授予：**友方开发触发**（轮 143，W-02 余量）────────────
# 「[主句。]使友方总部获得：“每回合，友方首次开发时，再开发 1 张“X”。”」（yank）
HQ_DEVELOP_RE = re.compile(r'^每回合，友方首次开发时\s*[，,]\s*再开发\s*1\s*张'
                           r'[“"](?P<name>[^”"]+)[”"]$')


HQ_DEVELOP_GRANT_RE = re.compile(
    r'^使(?P<who>敌方|友方)总部获得\s*[：:]\s*[“"](?P<ability>.+)[”"]\s*。?\s*$')


def plan_hq_develop_grant(text):
    # 内层可能**再嵌套引号**（“惩戒”）⇒ 用贪婪匹配到最后一个右引号（阈值形状无嵌套、不受影响）
    match = HQ_DEVELOP_GRANT_RE.match((text or '').strip())
    if not match:
        return None
    ability = match.group('ability').strip().rstrip('。')
    inner = HQ_DEVELOP_RE.match(ability)
    if inner is None:
        return None
    return {'kind': 'hq_develop_ability', 'who': match.group('who'),
            'card_name': inner.group('name'), 'inner': ability,
            'template': 'grant_hq_develop',
            'assumption': '「每回合，友方首次开发时」＝该方本回合**第一次**成功开发后触发一次；'
                          '触发时把指定卡名的 1 张加入手牌（开发语义复用既有 develop 口径，未核实是否揭示候选）',
            'consumers': ['effects_develop_event.after_resolve（开发成功后读 gs.hq_abilities）',
                          'turn_flow.begin（每回合重置 fired_this_turn）']}


# ── 总部类授予：**友方回合开始**（轮 144，W-02 余量）──────────────
def plan_hq_turn_start_grant(text):
    match = HQ_GRANT_RE.match((text or '').strip())
    if not match:
        return None
    ability = match.group('ability').strip().rstrip('。')
    import effects_hq_turn_start as _eht
    plan = _eht.plan_inner(ability)
    if plan is None:
        return None
    return {'kind': 'hq_turn_start_ability', 'who': match.group('who'),
            'damage': plan['damage'], 'card_name': plan['card_name'],
            'inner': ability, 'template': 'grant_hq_turn_start',
            'assumption': plan['assumption'], 'consumers': plan['consumers']}
