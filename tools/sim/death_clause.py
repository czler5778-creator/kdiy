"""亡计（死亡子句）分发层：把**本单位自身**的亡计正文逐句编译成可执行步骤。

为什么需要（ITEM-0091 第十八批）：牌池 85 张提及亡计，此前只逐牌硬编码 5 张
（`death_rules` 的冻结表）。逐牌扩充不可行，但亡计正文的句式与普通效果句式高度
重复，可以复用 `effect_lang` 的模板——前提是**只执行能证明自洽的子句**。

来源分层（`sources.py`）：本层只用**牌文原文**（CARD_TEXT）＋显式拒绝规则，
不引入任何未查证的口径；带未说明项的模板各自在返回值里写 `assumption`，
并由回执标 `officially_verified=false`。

拒绝优先（宁可拒绝也不近似）。出现下列任一情况即整张牌退回"未接入"，并记下
具体子句与原因：
  · 句首是条件／延迟从句（若／如果／当／每／直到／下个…时）；
  · 含外部先行词（其／该／此／目标／指定／所有者），例如"使其获得 +1+1"
    ——指向的是部署时指定的单位，亡计结算时没有这个先行词；
  · 命中的模板不在亡计白名单（需要指定目标、或被更窄的语义改写），
    例如"随机对 1 个敌方目标造成 2 点伤害"命中的是需要目标的单体伤害；
  · 白名单守门函数不通过（宽模板命中了语义不同的句子）。这一层是**纵深防御**：
    它当初抓到的真实例子是"敌方抽 1 张牌"被 `draw` 命中（抽牌方写反），
    该缺陷已在 `effect_lang._draw_subject_is_other` 修在模板层，所以**当前牌池里
    没有哪张牌依赖这一层**（回执里 fragment_guard_failed 计数为 0 即如实反映）；
    保留它是因为以后收窄／放宽模板时同类误命中会先在这里被拦住；
  · 正文里没有任何可执行子句（授予他方／观察者型牌文，如"使所有友方单位获得：
    “亡计：抽 1 张牌。”"——那是**授予**，不是本单位自身亡计）。

`support_report()` 给出逐卡回执，供 `receipt_death_clause.py` 使用；不接入的牌
保留原文与拒绝原因，不静默丢弃。
"""
import re

from effect_lang import compile_effect, strip_granted_abilities

DEATH_MARK = '亡计：'
# `effect_lang` 对"触发时机未知"的牌文会标 partial；亡计正文的触发就是死亡，
# 所以这一种 partial 在亡计语境下是可接受的，其它 partial（抉择分支未建模）不可接受。
FULL_TRIGGER_UNKNOWN = '触发时机未知'

# 句首触发／条件／延迟从句：亡计结算时没有这些前提，必须拒绝而不是忽略条件。
REFUSED_HEAD = re.compile(r'^(?:若|如果|当|每|直到|下个|本回合|从|在)')
# 死亡子句允许的**已建模条件**种类（goal 第 5/7 批）：其余条件仍整条拒绝。
MODELED_DEATH_CONDITIONS = frozenset({'side_is_active', 'self_killed_this_turn',
                                         # 轮 169：`7th_recon` 亡计条件（R44 明牌账本）
                                         'enemy_hand_has_revealed'})

# 外部先行词：亡计结算时没有"被指定的那个单位"这类上下文。
ANTECEDENTS = ('其', '该', '此', '目标', '指定', '所有者')


def _has(text, words):
    return any(word in text for word in words)


def _no_side_flip(text):
    return not _has(text, ('敌方', '对方', '随机', '所有', '使'))


# 亡计里允许执行的模板：键＝模板名，值＝对命中片段的语义守门函数。
DEATH_TEMPLATE_GUARDS = {
    'draw': _no_side_flip,
    # goal 第 28 批：亡计正文里的「使手牌和卡组中的所有<筛选>获得 ±N 花费/攻防」
    # （`175th_motorized`「亡计：使手牌和卡组中的所有苏联坦克获得 -1 花费。」）。
    # 守门：必须是手牌/卡组区位修饰，且不含本层不做的「随机／复制」。
    'zone_modifier_batch': lambda text: ('手牌' in text or '手中' in text or '卡组' in text)
                            and not _has(text, ('随机', '复制')),
    # goal 第 5 批：「将 1 张**本单位的**复制加入手牌」——自指复制，死亡路径把死亡实例当 target。
    'copy_self_to_hand': lambda text: '本单位的复制' in text,
    # goal 第 33 批：**被授予的**亡计内层「将 1 张复制加入所有者手牌。」
    # （`retribution_j`；守门＝句子必须写「所有者手牌」，与 `copy_self_to_hand` 的
    # 「本单位的复制」互不重叠）。
    'copy_self_to_owner_hand': lambda text: '所有者手牌' in text,
    # goal 第 38 批：亡计里「随机使 1 个友方单位获得等同于**本单位攻击力**的攻击力与防御力。」
    # （`1st_florida`；自指＝死亡实例，由死亡路径当 target 传入）。
    'deathrattle_random_friendly_scaled_buff': lambda text: '等同于本单位攻击力' in text,
    # goal 通道级（2026-10-17）：亡计里「消灭所有**友方**“X”」（`wakamatsu_regiment`）——
    # 友方具名消灭，与 `destroy_all_filtered`（敌方）互不重叠。
    'destroy_all_friendly_named': lambda text: '消灭所有友方' in text,
    'draw_opponent': lambda text: bool(re.fullmatch(r'敌方抽 *\d+ *张牌。?', text)),
    'draw_named': _no_side_flip,
    'damage_hq': lambda text: '敌方总部' in text,
    'damage_own_hq': lambda text: '友方总部' in text,
    'hq_defense': lambda text: '总部获得' in text,
    'aoe_damage_all': lambda text: '所有敌方' in text,
    'aoe_buff_friendly': lambda text: '使所有友方单位获得' in text,
    'random_destroy': lambda text: '随机消灭 1 个敌方单位' in text,
    'add_named_to_support': lambda text: not _has(text, ('敌方', '对方', '复制', '随机', '本单位的')),
    'add_named_to_hand': lambda text: not _has(text, ('敌方', '对方', '复制', '随机', '本单位的')),
    'shuffle_named_into_deck': lambda text: not _has(text, ('敌方', '对方', '复制', '随机')),
    'grant_cp_slot': lambda text: '指挥点槽' in text,
    # ── 第十九批（task-1 亡计族）：死亡路径**实测可安全执行**的形状 ──────────────
    # 证据文件：artifacts/sim/death-family-2026-10-08/inventory.json｜summary.json，
    #           行为断言：tools/sim/test_sim_death_clause_family.py（逐模板正例＋反例）。
    # 入选条件：牌文语义与模板一致；死亡路径 run(actions, side, None) 不需要目标、
    #           不需要部署时的外部先行词；真实 fixture 里消灭该单位后状态**确实按牌文变化**。
    # 可执行面 31 → 37；白名单模板 12 → 17。
    #   random_add_to_hand    13th_rifle_regiment／ki27_nate："随机将 1 张<限定>加入手牌"。
    #                        注意'随机'在这里是"随机取池中一张"（模板自带 assumption 落回执），
    #                        不是阵营翻转，所以**不能**沿用 add_named_to_hand 的守卫。
    #   draw_filtered         yak_9："抽 1 张苏联牌"＝从本方牌库检索，非敌方抽牌。
    #   enemy_discard         takasaki_regiment："敌方随机弃 1 张牌"。
    #   destroy_all_filtered  ki49_storm_dragon："消灭所有单位"（双方），按死亡批次级联已接入亡计。
    #   retreat_target        l640："使所有友方单位撤退"，去向与'无法撤退'由 actions.retreat 按官方规则处理。
    # 保持拒绝的同类形状（实测 run 仍失败／仍被挡，故不入选）见 inventory.json 的
    # refused 行：damage_scaled（缩放依据未建模）、self_buff／attack_delta（requires_target）。
    'random_add_to_hand': lambda text: not _has(text, ('敌方', '对方', '复制', '本单位的')),
    'draw_filtered': _no_side_flip,
    'enemy_discard': lambda text: '敌方随机弃' in text,
    'destroy_all_filtered': lambda text: '消灭所有单位' in text,
    'retreat_target': lambda text: '使所有友方单位撤退' in text,
    # 轮 212：`bryansk_irregulars`「对本回合所有对本单位造成过伤害的单位造成 3 点伤害。」
    #   —— 伤害来源账本 `gs.damaged_by_turn` 已在（轮 13）；守门要求出现「造成过伤害」。
    'death_damage_this_turn_damagers': lambda text: '对本单位造成过伤害' in text,
    # 轮 212：`ilyushin_il10`「将上 1 个被消灭的友方陆军加入支援阵线。」
    'death_add_last_destroyed_friendly_ground': lambda text: '被消灭的友方陆军' in text,
    # 轮 217：`kurume_regiment`「亡计：结束回合。」——排队到事件队列排空后消费（嵌套安全）。
    'deathrattle_end_turn': lambda text: text.strip().rstrip('。') == '结束回合',
    # 轮 221：`tsu_regiment`「亡计：消灭目标单位。」——目标＝部署时存下的 `inst.stored_target`。
    'death_destroy_stored_target': lambda text: text.strip().rstrip('。') == '消灭目标单位',
}

DEATH_TEMPLATES = tuple(sorted(DEATH_TEMPLATE_GUARDS))


def self_death_body(text):
    """本单位自身亡计正文；返回 (正文, None) 或 (None, 原因)。

    先剥离"授予他方"的引号能力：`使…获得：“亡计：抽 1 张牌。”` 是**授予**，
    不是这张牌自己的亡计。剥离后仍找不到 `亡计：` 就说明本牌没有自身亡计
    （观察者型／授予型／只在叙述里提到亡计）。
    """
    cleaned = strip_granted_abilities(text or '')
    index = cleaned.find(DEATH_MARK)
    if index < 0:
        return None, 'no_self_death_clause'
    body = cleaned[index + len(DEATH_MARK):].strip()
    if not body:
        return None, 'empty_death_clause'
    return body, None


def death_fragments(body):
    """把亡计正文拆成可执行片段：先按句号／分号断句，再按逗号断并列效果。

    真实牌文里一个亡计常含多个效果（"对敌方总部造成 2 点伤害，使友方总部获得
    +2 防御力。"／"将 1 张…洗入卡组。抽 3 张牌，对友方总部造成 3 点伤害。"），
    逐片段编译才能如实执行整句；任一 uncontrolled 片段都会让整张牌被拒绝。
    """
    out = []
    for sentence in re.split(r'(?<=[。；])', body or ''):
        if not sentence.strip():
            continue
        for part in re.split(r'[，,]', sentence):
            part = part.strip()
            if part:
                out.append(part)
    return out


def compile_death_body(body):
    """逐片段编译亡计正文；返回 (步骤列表, None) 或 (None, 拒绝明细)。

    检查顺序固定，保证回执里的拒绝原因**是真正的第一拦路原因**：
    句首从句 → 无模板 → 模板 partial → 外部先行词 → 亡计白名单 → 片段守门 →
    需要指定目标。

    goal 第 5 批（2026-10-16）：句首若是**已建模的回合归属条件**（「若是敌方回合，…」），
    先把它摘出来挂到步骤上（执行时刻求值），再照常编译其余正文——不再整条拒绝。
    其它句首从句（如果/当/每/直到/…）仍然拒绝。
    """
    body = (body or '').strip()
    condition = None
    if body.startswith('若'):
        import condition_slot
        split = condition_slot.split_conditional(body)
        # goal 第 5/7 批：只接受**已建模**的条件种类（当前＝回合归属／本单位本回合消灭过单位）。
        if split is not None and split[0] is not None and split[0].kind in MODELED_DEATH_CONDITIONS:
            condition, body = split[0], split[1]
    steps = []
    for fragment in death_fragments(body):
        if REFUSED_HEAD.match(fragment):
            return None, {'reason': 'conditional_or_delayed_clause', 'fragment': fragment}
        compiled = compile_effect(fragment)
        if compiled is None:
            return None, {'reason': 'no_template', 'fragment': fragment}
        if compiled.get('partial') and FULL_TRIGGER_UNKNOWN not in str(compiled.get('partial_reason', '')):
            return None, {'reason': 'partial_template', 'fragment': fragment,
                          'template': compiled['name']}
        words = [word for word in ANTECEDENTS if word in fragment]
        # 轮 221：`stored_target` 模板的目标来自实例状态（部署时存下），不是外部先行词。
        if words and not compiled.get('stored_target'):
            return None, {'reason': 'external_antecedent', 'fragment': fragment, 'words': words}
        name = compiled['name']
        guard = DEATH_TEMPLATE_GUARDS.get(name)
        if guard is None:
            return None, {'reason': 'template_not_allowed_in_death', 'fragment': fragment,
                          'template': name}
        if not guard(fragment):
            return None, {'reason': 'fragment_guard_failed', 'fragment': fragment,
                          'template': name}
        # goal 第 38 批：**自指模板放行**——死亡路径把死亡实例当 `target`（与 `copy_self_to_hand` 同口径），
        # 因此声明 `self_instance` 的模板虽然 `requires_target=True`，目标并不是"玩家选择"
        # （`1st_florida` 的 `deathrattle_random_friendly_scaled_buff` 属此类）。
        if compiled.get('requires_target') and not compiled.get('self_instance'):
            return None, {'reason': 'requires_target', 'fragment': fragment, 'template': name}
        steps.append({'fragment': fragment, 'template': name, 'run': compiled['run'],
                      'condition': condition,
                      'self_instance': bool(compiled.get('self_instance'))})
    if not steps:
        return None, {'reason': 'empty_body'}
    return steps, None


def executable_plan(card_id, text):
    """本单位自身亡计的可执行计划：返回 (步骤列表[含 run], None) 或 (None, 拒绝原因)。

    无自身亡计（授予型／观察者型）返回 (None, 'no_self_death_clause')。
    轮 350（W-01）：先问 `effects_deathrattle_batch` 的**逐卡精确计划**（18 张）。
    """
    try:
        import effects_deathrattle_batch as _edb_plan
        custom = _edb_plan.plan(card_id, text)
    except Exception:                                # noqa: BLE001
        custom = None
    if custom is not None:
        return custom
    body, reason = self_death_body(text)
    if body is None:
        return None, reason
    return compile_death_body(body)


def death_plan(card_id, text):
    """一张牌自身的亡计执行计划（只判定，不带可执行闭包）。

    返回值里的 `supported` 只表示**这条亡计子句**可执行，不代表整张牌的其它
    牌文（部署效果等）已实现。
    """
    body, reason = self_death_body(text)
    plan = {'card_id': card_id, 'self_body': body, 'supported': False,
            'refusal': reason, 'steps': [], 'no_self_clause': reason == 'no_self_death_clause'}
    if body is None:
        return plan
    steps, why = compile_death_body(body)
    if steps is None:
        # 轮 350（W-01）：通用白名单拒绝后，再问逐卡精确计划（18 张）。
        try:
            import effects_deathrattle_batch as _edb_plan
            custom = _edb_plan.plan(card_id, text)
        except Exception:                                # noqa: BLE001
            custom = None
        if custom is not None:
            steps, why = custom
        else:
            plan['refusal'] = why
            return plan
    plan['supported'] = True
    plan['refusal'] = None
    plan['steps'] = [{'fragment': step['fragment'], 'template': step['template'],
                      'condition': step.get('condition')} for step in steps]
    return plan


def support_report(facts):
    """牌池里所有提及亡计的牌的执行计划（逐卡回执，不静默丢弃任何一张）。"""
    rows = []
    for card_id, card in facts.catalog.cards.items():
        text = card.get('effect') or ''
        if '亡计' not in text:
            continue
        plan = death_plan(card_id, text)
        plan['name'] = card.get('name')
        plan['text'] = text
        rows.append(plan)
    return rows


def summary(facts):
    """按"自身亡计可执行／无自身亡计（授予或观察者）／拒绝"三档计数。"""
    rows = support_report(facts)
    supported = [row for row in rows if row['supported']]
    no_clause = [row for row in rows if row['no_self_clause']]
    refused = [row for row in rows if not row['supported'] and not row['no_self_clause']]
    reasons = {}
    for row in refused:
        reason = (row['refusal'] or {}).get('reason', 'unknown')
        reasons[reason] = reasons.get(reason, 0) + 1
    return {'cards_mentioning_death_keyword': len(rows),
            'self_death_body_executable': len(supported),
            'no_self_death_clause': len(no_clause),
            'self_death_body_refused': len(refused),
            'refusal_reasons': reasons,
            'supported_cards': [row['card_id'] for row in supported]}
