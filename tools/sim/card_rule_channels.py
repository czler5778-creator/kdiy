import pathlib

SIM_DIR = pathlib.Path(__file__).resolve().parent
"""**非模板卡片规则通道**（goal 轮 104；轮 125 追加 move_observer）：让覆盖率口径承认"已接线的兜底通道"。

为什么需要：有些卡的规则**不经过模板**（典型＝`compile_effect` 会 `strip_granted_abilities` 的授句族，
以及「（被）移至前线时，<从句>」这种**从句执行**形状），它们在 `Actions.play_order` 的编译失败分支或
`event_hooks.on_unit_moved` 的从句 fallback 里执行 ⇒ 运行时已接线，但 `compile_effect` 返回 `None`
⇒ 编译尺把它们记成 unmatched（**通道差异，不是功能缺口**）。

本层只做**认账**：`recognized(text, card_type)` → `{'channel','planner'}` 或 `None`。
只认"**全部子句都有消费者/实现**"的形状；任何拿不准的一律返回 `None`（调用方据此仍计 unmatched，**不猜**）。
"""
import pathlib

_HERE = pathlib.Path(__file__).resolve().parent
_COMBAT_SOURCE_CACHE = []


def _combat_source():
    """`combat.py` 源码（**缓存**：recognized 在全池扫描时会被调用上千次，不能每次读盘）。"""
    if not _COMBAT_SOURCE_CACHE:
        _COMBAT_SOURCE_CACHE.append((_HERE / 'combat.py').read_text(encoding='utf-8'))
    return _COMBAT_SOURCE_CACHE[0]


_ACTIONS_SOURCE_CACHE = []


def _actions_source():
    """`actions.py` 源码（同上，缓存一次）。"""
    if not _ACTIONS_SOURCE_CACHE:
        _ACTIONS_SOURCE_CACHE.append((_HERE / 'actions.py').read_text(encoding='utf-8'))
    return _ACTIONS_SOURCE_CACHE[0]


_TURN_FLOW_SOURCE_CACHE = []


def _turn_flow_source():
    """`turn_flow.py` 源码（同上，缓存一次）。"""
    if not _TURN_FLOW_SOURCE_CACHE:
        _TURN_FLOW_SOURCE_CACHE.append((_HERE / 'turn_flow.py').read_text(encoding='utf-8'))
    return _TURN_FLOW_SOURCE_CACHE[0]
ASSUMPTION = ('只认已接线兜底通道的 planner 返回非 None 的形状（＝该通道自己也认为"整条可执行"）；'
              '认到的计入 complete 并单列 `by_channel`，不改 `compile_all`（模板集合不变）')
MOVE_ASSUMPTION = ('「（被）移至前线时，<从句>」自指形状：从句由 `move_observer._self_trigger` 执行'
                   '（时限限制层优先，否则从句单独编译）；生产入口＝`event_hooks.on_unit_moved` 的 fallback')
HQ_ASSUMPTION = ('总部受伤反制 5 张：反制需先激活（付 2 指挥点），触发点＝damage.damage_hq 的 '
                 'HQ_DAMAGE_COUNTER_TEXT 分支（sisu/retaliation/hms_talbot/heartland_defense 直接消费；'
                 'national_fire_service 由本回合伤害上限消费）')
ATTACK_ASSUMPTION = ('攻击时反制 14 张：反制需先激活（付 2 指挥点），触发点＝Combat.attack 的'
                     'active_attack_counters 循环；每张的消费者证据串见 combat.ATTACK_COUNTER_EVIDENCE'
                     '（证据串必须仍在该文件里，否则不认账——防止"硬编码消费点被删但计数还在"）')
DEPLOY_ASSUMPTION = ('部署反制 11 张：反制需先激活（付 2 指挥点），触发点＝Actions.deploy 事件携带的 '
                     'post_deploy_counters 在 drain 时逐张结算；消费者证据串见 '
                     'actions.POST_DEPLOY_COUNTER_EVIDENCE（证据串必须仍在该文件里）')
COUNTER_FAMILY_ASSUMPTION = ('剩余反制四族：指令反制 8（play_order 反制链，须先激活）／友方死亡 4／抽牌 1／'
                             '回合结束 2（TurnFlow.end 反制循环）；每张的消费者证据串见对应 *_EVIDENCE 表，'
                             '证据串必须仍在该源文件里，否则不认账')



# 轮 178：**静态改兵种通道**（`savoia_cavalleria`「也算作是坦克。」）。
# 语义由 `static_type_rewrite` 提供，消费点＝`auras` 的兵种过滤与 `effect_lang` 的伤害类型判定；
# 本卡**没有模板**（也没有触发面）⇒ 走通道认账，不计 unmatched。
STATIC_TYPE_REWRITE_TEXT = '也算作是坦克。'
STATIC_TYPE_ASSUMPTION = ('静态改兵种：语义在 static_type_rewrite，消费点＝auras/effect_lang 的类型过滤；'
                          '本卡无触发面、无模板，属通道差异')


def _static_type_rewrite_source():
    body = (_HERE / 'static_type_rewrite.py').read_text(encoding='utf-8')
    auras = (_HERE / 'auras.py').read_text(encoding='utf-8')
    langs = (_HERE / 'effect_lang.py').read_text(encoding='utf-8')
    return body, auras, langs


def _recognized_static_type_rewrite(text):
    if (text or '').strip() != STATIC_TYPE_REWRITE_TEXT:
        return None
    body, auras, langs = _static_type_rewrite_source()
    if 'def ' not in body or 'static_type_rewrite' not in auras or 'static_type_rewrite' not in langs:
        return None
    return {'channel': 'static_type_rewrite', 'planner': 'static_type_rewrite(消费者: auras/effect_lang)',
            'assumption': STATIC_TYPE_ASSUMPTION}


# 轮 206：**部署条件分支**（「部署：若…。如果…改为…／否则…」）——整卡模板自行求值两个分支
# （`condition_modeled=True`），故整卡编译成功即可认账；两句都含条件词 ⇒ 触发归类的继承守卫会拦，
# 这里按「模板已建模分支」认账（不造空模板）。
CONDITION_BRANCH_WORDS = ('如果', '否则')


def _conditional_branch_covered(text, card_type):
    raw = (text or '').replace('\r', ' ').strip()
    if not raw.startswith('部署'):
        return None
    if not any(word in raw for word in CONDITION_BRANCH_WORDS):
        return None
    try:
        import card_rules as _cr
        import effects_batch_206 as _b206
        names = {type(rule).__name__ for rule in _cr.rules_for_variant()['deploy']}
        if 'DeployConditionalBranchRule' not in names:
            return None
        plan = _b206.plan_deploy_branch(raw)
        if plan is None:
            return None
        return {'channel': 'conditional_branch_template', 'template': plan['name'],
                'assumption': '整卡两分支由窄部署规则在部署事件里求值（分支模板 condition_modeled=True）'}
    except Exception:                                        # noqa: BLE001
        return None


# 轮 207：**敌方回合结束反制分支**（`a_bridge_too_far`「敌方回合结束时，若可能，将…。否则，消灭前线所有单位。」）
# ——两分支运行时均已实现（`TurnFlow.end` 的 counter 循环：`counter_add_unit`／`counter_destroy_frontline`），
# 整卡编译不出（否则段无模板）⇒ 按通道认账。
TURN_END_COUNTER_BRANCH_MARKERS = ('敌方回合结束时', '否则', '消灭前线所有单位')


def _turn_end_counter_branch_covered(text):
    raw = (text or '').replace('\r', ' ')
    if not all(marker in raw for marker in TURN_END_COUNTER_BRANCH_MARKERS):
        return None
    try:
        import turn_flow as _tf
        source = pathlib.Path(_tf.__file__).read_text(encoding='utf-8')
    except Exception:                                    # noqa: BLE001
        return None
    if 'counter_destroy_frontline' not in source or 'counter_add_unit' not in source:
        return None
    return {'channel': 'turn_end_counter_branch',
            'planner': 'TurnFlow.end 的 counter 循环（counter_add_unit／counter_destroy_frontline）',
            'assumption': '若可能加入⇒放三号坦克 J 型；否则消灭前线所有单位——两分支已在 TurnFlow.end 实现'}


# 轮 231：**源文件文本缓存**——通道判定按卡调用，逐卡 read_text 会让 receipt.audit 超时
# （实测 20.13s > 20s 上限）。文件在单进程内不变，故按文件名缓存即可。
_SIM_SOURCE_CACHE = {}


def _sim_source(name):
    cached = _SIM_SOURCE_CACHE.get(name)
    if cached is None:
        cached = (SIM_DIR / name).read_text(encoding='utf-8')
        _SIM_SOURCE_CACHE[name] = cached
    return cached


# 轮 251：回合结束观察者（专用计划 7 张）——turn_end_observers.plan_special/run_special，
# 派发点＝turn_flow.end 的 drain_events(Event(turn_end))。
TURN_END_FACE_RE = r'^友方回合结束时[，,]'


def _turn_end_face_covered(text):
    import re as _re
    if _re.match(TURN_END_FACE_RE, (text or '').strip()) is None:
        return None
    try:
        teo_src = _sim_source('turn_end_observers.py')
        flow_src = _sim_source('turn_flow.py')
    except Exception:                                     # noqa: BLE001
        return None
    if 'def plan_special' not in teo_src or 'def run_special' not in teo_src:
        return None
    if "Event('turn_end'" not in flow_src:
        return None
    # 只认**专用计划可解析**的形状（避免把其它回合结束卡提前认账）。
    try:
        import turn_end_observers as _teo
        if _teo.plan_special(text) is None:
            return None
    except Exception:                                     # noqa: BLE001
        return None
    return {'channel': 'turn_end_face_channel', 'templates': ['turn_end_special'],
            'planner': 'turn_end_observers.plan_special/run_special（turn_flow.end 派发）',
            'assumption': '条件按盘面谓词求值；随机目标＝种子化 RNG；前提不成立 ⇒ 零改动'}


# 轮 249：总部事件观察者——「友方总部获得防御力时，…」/「友方总部受到伤害时，…」。
# 证据：event_hooks._hq_event_observers + on_hq_damaged，且 damage.damage_hq 有派发调用。
HQ_EVENT_FACE_RE = r'^(?:一回合一次[，,]\s*)?友方总部(?:获得防御力|受到伤害)时[，,]'


def _hq_event_face_covered(text):
    import re as _re
    if _re.match(HQ_EVENT_FACE_RE, (text or '').strip()) is None:
        return None
    # 轮 249/250：含「若」的正文默认只执行首句 ⇒ 不认账（防半执行虚增）；
    # 但**精确建模**的「获得 +N 攻击力，然后若攻击力不小于 M，升为老兵。」已按加后值求值 ⇒ 放行。
    _modeled_buff_promote = (
        '然后若攻击力不小于' in (text or '') and '升为老兵' in (text or '')
        and '获得 +' in (text or ''))
    if '若' in (text or '') and not _modeled_buff_promote:
        return None
    try:
        hooks_src = _sim_source('event_hooks.py')
        dmg_src = _sim_source('damage.py')
    except Exception:                                     # noqa: BLE001
        return None
    if '_hq_event_observers' not in hooks_src or 'def on_hq_damaged' not in hooks_src:
        return None
    if 'on_hq_damaged' not in dmg_src:
        return None
    return {'channel': 'hq_event_face_channel', 'templates': ['hq_event_face'],
            'planner': 'event_hooks._hq_event_observers（正文按「，」拆分逐句执行）',
            'assumption': 'R41 被动不选靶；随机目标＝种子化 RNG（敌方/友方单位）'}


# 轮 248：晋升触发面——「（一回合一次，）友方单位升为老兵时，…」由 promote_deploy_face.fire_promote
# 在 promotion.promote 唯一出口执行；证据＝层内 def fire_promote ＋ 生产点 promoted=inst。
PROMOTE_FACE_RE = r'^(?:一回合一次[，,]\s*)?友方单位升为老兵时[，,]'


def _promote_face_covered(text):
    import re as _re
    if _re.match(PROMOTE_FACE_RE, (text or '').strip()) is None:
        return None
    try:
        face_src = _sim_source('promote_deploy_face.py')
        prom_src = _sim_source('promotion.py')
    except Exception:                                     # noqa: BLE001
        return None
    if 'def fire_promote' not in face_src or 'promoted=inst' not in prom_src:
        return None
    return {'channel': 'promote_face_channel', 'templates': ['promote_deploy_face'],
            'planner': 'promote_deploy_face.fire_promote（promotion.promote 唯一出口）',
            'assumption': 'R41 被动不选靶；随机敌方目标＝种子化 RNG；正文按「，」拆分逐句执行'}


# 轮 246：**移动观察者·本体从句**——「（其他友方|敌方|友方）单位移至前线时，本单位撤退。」
# 运行时证据：`event_hooks.on_unit_moved_observers` 的 self_body fallback ＋ `effects_zone_move.retreat_self`。
MOVE_OBSERVER_SELF_BODY_RE = (
    r'^(?:其他友方|敌方|友方)单位移至前线时[，,]\s*(?:本单位|本卡)撤退。?$')


def _move_observer_self_body_covered(text):
    import re as _re
    if _re.fullmatch(MOVE_OBSERVER_SELF_BODY_RE, (text or '').strip()) is None:
        return None
    try:
        hooks_src = _sim_source('event_hooks.py')
        move_src = _sim_source('effects_zone_move.py')
    except Exception:                                     # noqa: BLE001
        return None
    if 'self_body' not in hooks_src or "pattern('retreat_self')" not in move_src:
        return None
    return {'channel': 'move_observer_self_body', 'templates': ['retreat_self'],
            'planner': 'event_hooks.on_unit_moved_observers（整卡编译不出时退回本体从句；自指 target＝观察者）',
            'assumption': 'R41 被动触发不选靶；撤退去向沿用 Actions.retreat'}


# 轮 237（R51）：**对抗条件攻击加成通道**——整卡单句、匹配「对抗<条件>时，具有 +N 攻击力。」，
# 且运行时证据在场（`conditional_attack_bonus.bonus` 被 `combat.attack` 攻/守两处调用）。
CONDITIONAL_ATTACK_RE = (
    r'^对抗[^，。]{1,16}(?:时|单位时)，具有 *\+\d+ *点?攻击力。?$')


def _conditional_attack_covered(text):
    raw = _normalize_card_text(text)
    if not raw or len([s for s in raw.split('。') if s.strip()]) != 1:
        return None
    import re as _re
    if _re.match(CONDITIONAL_ATTACK_RE, raw) is None:
        return None
    try:
        combat_src = _sim_source('combat.py')
        module_src = _sim_source('conditional_attack_bonus.py')
    except Exception:                                     # noqa: BLE001
        return None
    if 'conditional_attack_bonus' not in combat_src or 'def bonus' not in module_src:
        return None
    if combat_src.count('conditional_attack_bonus') < 2:
        return None
    return {'channel': 'conditional_attack_channel', 'templates': ['attack_delta'],
            'planner': 'conditional_attack_bonus.bonus（combat 攻/守双向、不打总部、取当前值）',
            'assumption': 'R51：攻/守双向、不打总部、当前值；特效伤害加成未接（承接）'}


# 轮 234：**相位自光环通道**——整卡单句、模板 `phase_self_attack_aura`，auras 已求值 condition.phase。
def _phase_aura_covered(text):
    raw = _normalize_card_text(text)
    if not raw:
        return None
    if len([s for s in raw.split('。') if s.strip()]) != 1:
        return None
    import effect_lang as _el
    names = [item['name'] for item in _el.compile_all(raw)]
    if names != ['phase_self_attack_aura']:
        return None
    try:
        auras_src = _sim_source('auras.py')
    except Exception:                                     # noqa: BLE001
        return None
    if "phase == 'friendly'" not in auras_src:
        return None
    return {'channel': 'phase_aura_channel', 'templates': names,
            'planner': 'auras.attack_delta（相位条件求值）',
            'assumption': '整卡只有这一句相位光环，且 auras 相位求值在场 ⇒ 无半执行风险'}


# 轮 231：**相邻光环通道**——整卡单句、模板 `adjacent_filter_attack_aura`，且 `auras` 已有相邻槽
# （`adjacent_of_source`）＋匹配实现 ⇒ 运行时经面板读取生效。
def _adjacent_aura_covered(text):
    raw = _normalize_card_text(text)
    if not raw:
        return None
    if len([s for s in raw.split('。') if s.strip()]) != 1:
        return None
    import effect_lang as _el
    names = [item['name'] for item in _el.compile_all(raw)]
    if names != ['adjacent_filter_attack_aura']:
        return None
    try:
        auras_src = _sim_source('auras.py')
    except Exception:                                     # noqa: BLE001
        return None
    if 'adjacent_of_source' not in auras_src:
        return None
    return {'channel': 'adjacent_aura_channel', 'templates': names,
            'planner': 'auras.attack_delta（相邻格作用域）',
            'assumption': '整卡只有这一句相邻光环，且 auras 相邻槽在场 ⇒ 无半执行风险'}


# 轮 228：**伤害事件→总部防御通道**——整卡单句、模板 `hq_defense_from_event`，且消费链证据在场
# （`triggers` 调 `event_hooks.on_unit_dealt_damage`，后者逐段编译并执行）。
def _hq_defense_event_covered(text):
    raw = _normalize_card_text(text)
    if not raw:
        return None
    if len([s for s in raw.split('。') if s.strip()]) != 1:
        return None
    import effect_lang as _el
    names = [item['name'] for item in _el.compile_all(raw)]
    if names != ['hq_defense_from_event']:
        return None
    try:
        hooks_src = _sim_source('event_hooks.py')
        triggers_src = _sim_source('triggers.py')
    except Exception:                                     # noqa: BLE001
        return None
    if 'def on_unit_dealt_damage' not in hooks_src:
        return None
    if 'on_unit_dealt_damage' not in triggers_src:
        return None
    if "'hq_defense_from_event'" not in hooks_src:
        return None
    return {'channel': 'hq_defense_event_channel', 'templates': names,
            'planner': 'triggers.on_unit_dealt_damage → event_hooks（逐段编译执行）',
            'assumption': '整卡只有这一句伤害事件触发，且消费链证据在场 ⇒ 无半执行风险'}


# 轮 227：**持续静态光环通道**——整卡单句、模板 `static_stat_aura`，且消费点证据在场
# （`auras.board_auras` 由 `combat.py`／单位属性统计读取）⇒ 运行时已生效，只需认账。
def _static_stat_aura_covered(text):
    raw = _normalize_card_text(text)
    if not raw:
        return None
    if len([s for s in raw.split('。') if s.strip()]) != 1:
        return None
    import effect_lang as _el
    names = [item['name'] for item in _el.compile_all(raw)]
    if names != ['static_stat_aura']:
        return None
    try:
        auras_src = _sim_source('auras.py')
        combat_src = _sim_source('combat.py')
    except Exception:                                     # noqa: BLE001
        return None
    if 'def board_auras' not in auras_src or 'board_auras(' not in combat_src:
        return None
    return {'channel': 'static_stat_aura_channel', 'templates': names,
            'planner': 'auras.board_auras（combat.py 与单位属性统计消费）',
            'assumption': '整卡只有这一句静态光环，且消费点证据在场 ⇒ 无半执行风险'}


# 轮 224：**抉择运行时通道**——`choice_program.runtime_choice_branches` 判定「两支都可执行」
# （它直接复用 `effect_lang.compile_effect` 的 `choice` 结果），且 `actions.play_order` 确实把 choice
# 传给模板 run（证据串 `choice=choice`）⇒ 认账。
def _choice_runtime_covered(text):
    try:
        import choice_program as _cp
        branches = _cp.runtime_choice_branches(text)
    except Exception:                                     # noqa: BLE001
        return None
    if not branches:
        return None
    try:
        actions_src = _actions_source()
    except Exception:                                     # noqa: BLE001
        return None
    if 'choice=choice' not in actions_src or 'play_order' not in actions_src:
        return None
    return {'channel': 'choice_runtime', 'branches': branches,
            'planner': 'actions.play_order（choice 传入模板 run）＋ effects_choice 分支表',
            'assumption': '两支均可编译且 play_order 支持 choice ⇒ 无半执行风险'}


# 轮 223：**内置限制族通道**——整卡只有一句、模板属「内置限制」且**消费者证据串在场**时认账。
BUILTIN_RESTRICTION_TEMPLATES = ('cannot_be_targeted_by_order', 'cannot_attack_hq')


def _builtin_restriction_covered(text):
    raw = _normalize_card_text(text)
    if not raw:
        return None
    if len([s for s in raw.split('。') if s.strip()]) != 1:
        return None  # 多句卡可能还有别的未建模句 ⇒ 不认
    import effect_lang as _el
    found = _el.compile_all(raw)
    names = [item['name'] for item in found]
    if not names or not all(name in BUILTIN_RESTRICTION_TEMPLATES for name in names):
        return None
    try:
        actions_src = _actions_source()
        import pathlib as _pl
        combat_src = _sim_source('combat.py')
        restriction_src = _sim_source('effects_restriction_conjunction.py')
    except Exception:                                     # noqa: BLE001
        return None
    if 'cannot_be_targeted_by_order' in names:
        if "'blocked_by': 'cannot_be_targeted_by_order'" not in actions_src:
            return None
    if 'cannot_attack_hq' in names:
        if ('无法攻击敌方总部' not in combat_src or 'has_restriction' not in restriction_src):
            return None
    return {'channel': 'builtin_restriction', 'templates': names,
            'planner': 'actions.play_order（无法被指令指定）／combat.attack（无法攻击敌方总部）',
            'assumption': '整卡只有这一句内置限制，且消费者证据串在场 ⇒ 无半执行风险'}


# 轮 221：**部署句＋亡计句双段通道**——整卡每句要么是可编译的「部署：…」，要么是
# `death_clause` 可执行的「亡计：…」，两段都有真实执行器时认账（防半执行）。
def _normalize_card_text(text):
    """归一化卡文：真实 CR/LF 与**字面** `\\r`／`\\n` 序列都转成空格（卡池数据里两种都有）。"""
    raw = (text or '')
    for token in ('\r', '\n', '\\r', '\\n'):
        raw = raw.replace(token, ' ')
    return raw.strip()


def _deploy_and_death_plan_covered(text, card_type=None):
    raw = _normalize_card_text(text)
    if '部署' not in raw or '亡计' not in raw:
        return None
    import effect_lang as _el
    import death_clause
    deploy_parts = []
    death_parts = []
    for sentence in [s.strip() for s in raw.split('。') if s.strip()]:
        clause = sentence + '。'
        if sentence.startswith('亡计'):
            steps, refusal = death_clause.executable_plan(None, clause)
            if not steps:
                return None
            death_parts.append(sentence)
            continue
        if _el.compile_effect(clause, card_type) is None:
            return None
        deploy_parts.append(sentence)
    if not deploy_parts or not death_parts:
        return None
    return {'channel': 'deploy_and_death_plan',
            'planner': '部署模板（DeployEffectRule）＋ death_clause.executable_plan',
            'assumption': '部署句可编译、亡计句可执行（各有真实执行器）⇒ 无半执行风险'}


# 轮 212：**亡计计划通道**——整卡**只有一句「亡计：…」**且 `death_clause.compile_death_body`（模板＋守卫）
# 给出可执行步骤时认账（多句牌不认，防「其它句未建模」的半执行）。
def _deathrattle_plan_covered(text):
    raw = _normalize_card_text(text)
    if not raw.startswith('亡计'):
        return None
    if len([s for s in raw.split('。') if s.strip()]) != 1:
        return None
    try:
        import death_clause
        plan = death_clause.death_plan(None, raw)
    except Exception:                                    # noqa: BLE001
        return None
    if not plan.get('supported'):
        return None
    return {'channel': 'deathrattle_plan', 'steps': plan.get('steps'),
            'planner': 'death_clause.compile_death_body（亡计正文模板+守卫）',
            'assumption': '整卡只有一句亡计且正文各片段均可编译/守卫通过 ⇒ 无半执行风险'}


# 轮 209：**静态规则面通道**——整卡每句都「可编译 **或** 命中 `static_rule_faces` 已实现面」时认账
# （这些面各有真实消费者；避免"编译不出但运行时已接线"的卡被误记为未匹配）。
STATIC_FACE_ASSUMPTION = ('每个面在 `static_rule_faces` 里都有消费者（movement/combat/deploy/费用闸门等），'
                          '整卡每句均可编译或命中面 ⇒ 无半执行风险')


_STATIC_FACE_BUSY = False
# 轮 210：**text→结果 memo**（`trigger_known`/`coverage_multi` 对同一牌文多次调用；每次重算很贵）。
_STATIC_FACE_CACHE = {}


def _static_rule_face_covered(text, card_type=None):
    global _STATIC_FACE_BUSY
    raw = (text or '').replace('\r', ' ').strip()
    if not raw:
        return None
    cache_key = (raw, card_type)
    if cache_key in _STATIC_FACE_CACHE:
        faces = _STATIC_FACE_CACHE[cache_key]
        return None if faces is None else {
            'channel': 'static_rule_face', 'faces': list(faces),
            'planner': 'static_rule_faces 的消费者（movement/combat/deploy/费用闸门等）',
            'assumption': STATIC_FACE_ASSUMPTION}
    # 防重入：`compile_effect` 的某些分支会回头触发通道识别（`10th_recon` 实测卡死）⇒ 递归入口一律返回 None。
    if _STATIC_FACE_BUSY:
        return None
    # `抉择`／`选择`型牌走 choice 构建器（构建过程会长链重算）——静态面通道不承担这类形状。
    if '抉择' in raw or '选择' in raw:
        _STATIC_FACE_CACHE[cache_key] = None
        return None
    _STATIC_FACE_BUSY = True
    try:
        result = _static_rule_face_covered_inner(raw, card_type)
    finally:
        _STATIC_FACE_BUSY = False
    _STATIC_FACE_CACHE[cache_key] = tuple(result['faces']) if result is not None else None
    return result


def _static_rule_face_covered_inner(raw, card_type=None):
    import effect_lang as _el
    import static_rule_faces as _srf
    faces = []
    pending = []
    sentences = [s.strip() for s in raw.split('。') if s.strip()]
    # 轮 210（性能回归修复）：**先只做 regex 面扫描**（便宜）；只有整卡至少命中一个面时，
    # 才对"剩余句子"做 `compile_effect`（昂贵）。此前对每张卡的每句都编译 ⇒ 热路径约 2× 变慢。
    for sentence in sentences:
        clause = sentence + '。'
        try:
            hit = _srf.recognized(clause)
        except Exception:                                # noqa: BLE001
            hit = []
        if hit:
            faces.extend(hit)
        else:
            pending.append(clause)
    if not faces:
        return None
    for clause in pending:
        if _el.compile_effect(clause, card_type) is None:
            return None
    return {'channel': 'static_rule_face', 'faces': faces,
            'planner': 'static_rule_faces 的消费者（movement/combat/deploy/费用闸门等）',
            'assumption': STATIC_FACE_ASSUMPTION}


def _recognized_core(text, card_type=None):
    """该牌文是否被某个**已接线通道**完整识别 ⇒ `{'channel','planner'}`；否则 None。"""
    if not text or not text.strip():
        return None
    try:
        _branch = _conditional_branch_covered(text, card_type)
    except Exception:                                # noqa: BLE001
        _branch = None
    if _branch is not None:
        return _branch
    static_hit = _recognized_static_type_rewrite(text)
    if static_hit is not None:
        return static_hit
    # 轮 195：**部署特殊计划器**——`DeployEffectRule.apply` 在通用编译失败时还有几条专项计划
    # （`effects_combat_keywords.plan_deploy_buff_by_keyword_count_units` 等）。
    # 这些卡在部署时**确实执行**（回执已记「部署计数自增益已接线」），只是整句编译不出 ⇒ 编译尺缺口。
    try:
        import effects_combat_keywords as _eck_ch
        # 轮 196：四种专项计划器（均为「编译不出但派发已接线」的合法通道）：
        #   · plan_deploy_buff_by_keyword_count_units → deploy_effects.DeployEffectRule.apply
        #   · plan_deploy_draw_by_keyword_count_units → deploy_effects.DeployEffectRule.apply
        #   · plan_deploy_random_keyword / plan_deploy_keyword_count_buff → deploy_observers.DeployObserverProgramRule
        for _planner_name in ('plan_deploy_buff_by_keyword_count_units',
                              'plan_deploy_draw_by_keyword_count_units',
                              'plan_deploy_random_keyword',
                              'plan_deploy_keyword_count_buff'):
            _fn = getattr(_eck_ch, _planner_name, None)
            if _fn is None:
                continue
            if _fn(text) is None:
                continue
            _consumer = ('deploy_effects.DeployEffectRule.apply'
                         if 'keyword_count_unit' in _planner_name
                         else 'deploy_observers.DeployObserverProgramRule')
            return {'channel': 'deploy_special_plan',
                    'planner': 'effects_combat_keywords.%s（消费者：%s）' % (_planner_name, _consumer),
                    'assumption': '部署专项计划在 %s 里派发；整句编译不出属通道差异' % _consumer}
    except Exception:                                    # noqa: BLE001
        pass
    # 轮 343（W-02）：`1081st_smolensk`「友方使用“爆破”时，造成 2 点伤害，随机分配…」。
    try:
        import named_use_observer as _nuo_ch
        _nuo_hit = _nuo_ch.recognized(text)
        if _nuo_hit is not None:
            return _nuo_hit
    except Exception:                            # noqa: BLE001
        pass
    # 轮 342（T02）：`national_fire_service`「本回合，每次友方总部受到的伤害至多为 1。」
    try:
        import counter_damage_cap as _cdc_ch
        _cdc_hit = _cdc_ch.recognized(text)
        if _cdc_hit is not None:
            return _cdc_hit
    except Exception:                                # noqa: BLE001
        pass
    # 轮 340：`infantry_regiment_2`／`c6n_saiun`（实现见 c6n_and_seized_kill）。
    try:
        import c6n_and_seized_kill as _c6n_ch
        _c6n_hit = _c6n_ch.recognized(text)
        if _c6n_hit is not None:
            return _c6n_hit
    except Exception:                                # noqa: BLE001
        pass
    # 轮 339：`t19_howitzer`「被本单位攻击的单位失去守护，直到回合结束」——
    # 语义在 `t19_guard_strip`，消费点＝`combat.attack`（剥词条）/`turn_flow.end`（恢复）。
    try:
        import t19_guard_strip as _t19_ch
        _t19_hit = _t19_ch.recognized(text)
        if _t19_hit is not None:
            return _t19_hit
    except Exception:                                # noqa: BLE001
        pass
    # 轮 190：**按目标自身对战词条数加成**（`kv1s`）——语义在 `keyword_scaling_aura`，
    # 消费点＝`auras.attack_delta`。
    try:
        import keyword_scaling_aura as _kw_ch
        kw_hit = _kw_ch.recognized(text)
        if kw_hit is not None:
            return kw_hit
    except Exception:                                    # noqa: BLE001
        pass
    # 轮 188：**静态战斗保护/反制**（`f1m2_pete`／`1st_grenadier_regiment`）——
    # 语义在 `static_protection`，消费点＝`combat.attack`／`damage.damage_unit`。
    try:
        import static_protection as _sprot_ch
        sprot_hit = _sprot_ch.recognized(text)
        if sprot_hit is not None:
            return sprot_hit
    except Exception:                                    # noqa: BLE001
        pass
    # 轮 186：**静态海军授予**（`lovat_scouts`「友方卡组顶的牌算作是海军。」）——
    # 语义在 `naval_rules.static_grant_sources／deck_top_is_naval`，消费点＝
    # `passives._condition_ok(deck_top_naval)`（22nd_marines_vet 的双倍伤害条件）。
    try:
        import naval_rules as _naval_ch
        if _naval_ch.STATIC_GRANT_TEXT in ((text or '').strip()):
            naval_source = (_HERE / 'naval_rules.py').read_text(encoding='utf-8')
            passives_source = (_HERE / 'passives.py').read_text(encoding='utf-8')
            if 'is_naval_instance' in naval_source and 'is_naval_instance' in passives_source:
                return {'channel': 'deck_top_naval_grant',
                        'planner': 'naval_rules.is_naval_instance（消费点：passives._condition_ok）',
                        'assumption': _naval_ch.ASSUMPTION}
    except Exception:                                    # noqa: BLE001
        pass
    # 轮 185：**伤害结算修正**（110_panzergrenadier／the_rangers／kv2）——语义在 `damage_modifiers`，
    # 消费者＝`damage.damage_unit` 的钩子。
    try:
        import damage_modifiers as _dmod_ch
        dmod_hit = _dmod_ch.recognized(text)
        if dmod_hit is not None:
            return dmod_hit
    except Exception:                                # noqa: BLE001
        pass
    # 轮 183：**静态部署门**（`13e_dragons`／`152e_rgiment`）——语义在 `deploy_gate`，
    # 消费者＝`Actions.deploy` 入口守卫。
    try:
        import deploy_gate as _dgate_ch
        gate_hit = _dgate_ch.recognized(text)
        if gate_hit is not None:
            return gate_hit
    except Exception:                                # noqa: BLE001
        pass
    # ① 授予通道（grant_ability 的 planners）
    try:
        import grant_ability
    except Exception:                                     # noqa: BLE001
        grant_ability = None
    if grant_ability is not None:
        planners = (
            ('plan_grant', 'grant_ability.plan_grant'),
            ('plan_hq_grant', 'grant_ability.plan_hq_grant'),
            # 轮 140（W-02 余量）：主句＋总部部署触发能力授予（feigned_retreat）
            ('plan_hq_deploy_grant', 'grant_ability.plan_hq_deploy_grant'),
            # 轮 143（W-02 余量）：总部开发触发能力（yank）
            ('plan_hq_develop_grant', 'grant_ability.plan_hq_develop_grant'),
            # 轮 144（W-02 余量）：总部回合开始能力（front_formation）
            ('plan_hq_turn_start_grant', 'grant_ability.plan_hq_turn_start_grant'),
            ('plan_grant_tail', 'grant_ability.plan_grant_tail'),
            ('plan_instance_grant', 'grant_ability.plan_instance_grant'),
            ('plan_grant_named_scope', 'grant_ability.plan_grant_named_scope'),
            ('plan_embedded_grant', 'grant_ability.plan_embedded_grant'),
        )
        for attr, label in planners:
            planner = getattr(grant_ability, attr, None)
            if planner is None:
                continue
            try:
                planned = planner(text)
            except Exception:                             # noqa: BLE001
                planned = None
            if planned is None:
                continue
            # 与 grant_ability 的整条口径一致：形状必须能给出可执行计划
            if isinstance(planned, dict) and planned.get('kind'):
                return {'channel': 'grant_ability', 'planner': label,
                        'kind': planned.get('kind'), 'assumption': ASSUMPTION}
    # ② 移动观察者通道（轮 125）：整卡编译不出，但从句可执行
    try:
        import move_observer
        clause = move_observer.self_clause(text)
        if move_observer.pure_move_trigger(text) and clause:
            import timed_restriction
            planned = timed_restriction.plan(clause) is not None
            if not planned:
                import effect_lang
                planned = effect_lang.compile_effect(clause) is not None
            if planned:
                return {'channel': 'move_observer',
                        'planner': 'event_hooks.on_unit_moved(fallback)',
                        'clause': clause, 'assumption': MOVE_ASSUMPTION}
    except Exception:                                     # noqa: BLE001
        pass
    # ③ 总部受伤反制通道（轮 128）：5 张卡在 `damage.damage_hq` 的 HQ_DAMAGE_COUNTER_TEXT 里硬编码消费
    # （`sisu`／`retaliation`／`hms_talbot`／`heartland_defense`／`national_fire_service`）。
    try:
        from actions import HQ_DAMAGE_COUNTER_TEXT
        key = (text or '').strip()
        for counter_id, counter_text in HQ_DAMAGE_COUNTER_TEXT.items():
            if key == counter_text:
                return {'channel': 'hq_damage_counter',
                        'planner': 'damage_hq(HQ_DAMAGE_COUNTER_TEXT)',
                        'counter_id': counter_id, 'assumption': HQ_ASSUMPTION}
    except Exception:                                     # noqa: BLE001
        pass
    # ④ 攻击时反制通道（轮 129）：`combat.ATTACK_COUNTER_TEXT` 的 14 张反制在 `Combat.attack` 的
    # 激活反制循环里**逐张硬编码消费**（每张都需要各自的消费者证据串，见 combat.ATTACK_COUNTER_EVIDENCE）。
    try:
        from combat import ATTACK_COUNTER_TEXT, ATTACK_COUNTER_EVIDENCE
        key = (text or '').strip()
        combat_source = _combat_source()
        for counter_id, counter_text in ATTACK_COUNTER_TEXT.items():
            if key != counter_text:
                continue
            evidence = ATTACK_COUNTER_EVIDENCE.get(counter_id)
            if evidence and evidence in combat_source:
                return {'channel': 'attack_counter',
                        'planner': 'combat.Combat.attack(ATTACK_COUNTER_TEXT)',
                        'counter_id': counter_id, 'evidence': evidence,
                        'assumption': ATTACK_ASSUMPTION}
    except Exception:                                     # noqa: BLE001
        pass
    # ⑤ 部署反制通道（轮 130）：`actions.POST_DEPLOY_COUNTER_TEXT` 的 11 张在 `_resolve_post_deploy_counter`
    # 里逐张硬编码消费（证据串见 actions.POST_DEPLOY_COUNTER_EVIDENCE）。
    try:
        from actions import POST_DEPLOY_COUNTER_TEXT, POST_DEPLOY_COUNTER_EVIDENCE
        key = (text or '').strip()
        actions_source = _actions_source()
        for counter_id, counter_text in POST_DEPLOY_COUNTER_TEXT.items():
            if key != counter_text:
                continue
            evidence = POST_DEPLOY_COUNTER_EVIDENCE.get(counter_id)
            if evidence and evidence in actions_source:
                return {'channel': 'deploy_counter',
                        'planner': 'actions._resolve_post_deploy_counter(POST_DEPLOY_COUNTER_TEXT)',
                        'counter_id': counter_id, 'evidence': evidence,
                        'assumption': DEPLOY_ASSUMPTION}
    except Exception:                                     # noqa: BLE001
        pass
    # ⑥ 剩余反制族统一通道（轮 131）：ORDER（指令反制 8）／FRIENDLY_DEATH（4）／DRAW（1）在 actions.py、
    # TURN_END（2）在 turn_flow.py 里逐张硬编码消费；各卡证据串见对应 `*_EVIDENCE` 表。
    try:
        from actions import (ORDER_COUNTER_TEXT, ORDER_COUNTER_EVIDENCE,
                             FRIENDLY_DEATH_COUNTER_TEXT, FRIENDLY_DEATH_COUNTER_EVIDENCE,
                             DRAW_COUNTER_TEXT, DRAW_COUNTER_EVIDENCE)
        from turn_flow import TURN_END_COUNTER_TEXT, TURN_END_COUNTER_EVIDENCE
        key = (text or '').strip()
        actions_source = _actions_source()
        turn_flow_source = _turn_flow_source()
        families = (
            ('order_counter', ORDER_COUNTER_TEXT, ORDER_COUNTER_EVIDENCE, actions_source,
             '使用指令反制已接线', 'actions.play_order 反制链'),
            ('friendly_death_counter', FRIENDLY_DEATH_COUNTER_TEXT,
             FRIENDLY_DEATH_COUNTER_EVIDENCE, actions_source,
             '友方死亡反制已接线', 'actions.resolve_friendly_death_counters'),
            ('draw_counter', DRAW_COUNTER_TEXT, DRAW_COUNTER_EVIDENCE, actions_source,
             '抽牌反制已接线', 'actions.resolve_extra_draw_counters'),
            ('turn_end_counter', TURN_END_COUNTER_TEXT, TURN_END_COUNTER_EVIDENCE,
             turn_flow_source, '回合结束反制已接线', 'turn_flow.TurnFlow.end 反制循环'),
        )
        for channel, mapping, evidence_map, source, state, planner in families:
            for counter_id, counter_text in mapping.items():
                if key != counter_text:
                    continue
                evidence = evidence_map.get(counter_id)
                if evidence and evidence in source:
                    return {'channel': 'counter_family', 'family': channel,
                            'state': state, 'planner': planner,
                            'counter_id': counter_id, 'evidence': evidence,
                            'assumption': COUNTER_FAMILY_ASSUMPTION}
    except Exception:                                     # noqa: BLE001
        pass
    # 轮 209：**静态规则面通道**（放最后，不遮蔽任何既有通道）
    try:
        _static_face = _static_rule_face_covered(text, card_type)
    except Exception:                                 # noqa: BLE001
        _static_face = None
    if _static_face is not None:
        return _static_face
    try:
        _death_plan = _deathrattle_plan_covered(text)
    except Exception:                                 # noqa: BLE001
        _death_plan = None
    if _death_plan is not None:
        return _death_plan
    try:
        _dd_plan = _deploy_and_death_plan_covered(text, card_type)
    except Exception:                                 # noqa: BLE001
        _dd_plan = None
    if _dd_plan is not None:
        return _dd_plan
    try:
        _br_hit = _builtin_restriction_covered(text)
    except Exception:                                 # noqa: BLE001
        _br_hit = None
    if _br_hit is not None:
        return _br_hit
    try:
        _ch_hit = _choice_runtime_covered(text)
    except Exception:                                 # noqa: BLE001
        _ch_hit = None
    if _ch_hit is not None:
        return _ch_hit
    try:
        _aura_hit = _static_stat_aura_covered(text)
    except Exception:                                 # noqa: BLE001
        _aura_hit = None
    if _aura_hit is not None:
        return _aura_hit
    try:
        _hqd_hit = _hq_defense_event_covered(text)
    except Exception:                                 # noqa: BLE001
        _hqd_hit = None
    if _hqd_hit is not None:
        return _hqd_hit
    try:
        _adj_hit = _adjacent_aura_covered(text)
    except Exception:                                 # noqa: BLE001
        _adj_hit = None
    if _adj_hit is not None:
        return _adj_hit
    try:
        _ph_hit = _phase_aura_covered(text)
    except Exception:                                 # noqa: BLE001
        _ph_hit = None
    if _ph_hit is not None:
        return _ph_hit
    try:
        _te_hit = _turn_end_face_covered(text)
    except Exception:                                 # noqa: BLE001
        _te_hit = None
    if _te_hit is not None:
        return _te_hit
    try:
        _hq_hit = _hq_event_face_covered(text)
    except Exception:                                 # noqa: BLE001
        _hq_hit = None
    if _hq_hit is not None:
        return _hq_hit
    try:
        _pf_hit = _promote_face_covered(text)
    except Exception:                                 # noqa: BLE001
        _pf_hit = None
    if _pf_hit is not None:
        return _pf_hit
    try:
        _mo_hit = _move_observer_self_body_covered(text)
    except Exception:                                 # noqa: BLE001
        _mo_hit = None
    if _mo_hit is not None:
        return _mo_hit
    try:
        _ca_hit = _conditional_attack_covered(text)
    except Exception:                                 # noqa: BLE001
        _ca_hit = None
    if _ca_hit is not None:
        return _ca_hit
    # 轮 207：**敌方回合结束反制分支**（`a_bridge_too_far`）——放在既有族通道**之后**，
    # 不遮蔽 `counter_family`（族测试要求 a_bridge 仍报 `counter_family`）。
    # 触发归类/回执另按**文本标记**判定（见 effect_lang.trigger_known 与回执 helper）。
    return None


# 轮 231：**通道判定记忆化**——回执对同一张卡会分别问"静态光环/伤害事件/相邻光环/抉择"等
# 多处通道，每次都重跑 compile_all 会让 receipt.audit 超过 20s 上限（实测 21.25s）。
_RECOGNIZED_CACHE = {}


def recognized(text, card_type=None):
    key = (text or '', card_type)
    if key in _RECOGNIZED_CACHE:
        return _RECOGNIZED_CACHE[key]
    out = _recognized_core(text, card_type)
    _RECOGNIZED_CACHE[key] = out
    return out
