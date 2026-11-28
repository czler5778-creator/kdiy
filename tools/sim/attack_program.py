"""「（本单位）攻击时／攻击后／被攻击时／被指向时」事件头规划器（ITEM-0091 口径 A 第②项）。

本模块**只出规划，不接线**：把牌文头部翻成显式 `AttackProgram`（event／who／timing／
scope／steps／conditions 建议名），广播点、载荷字段与守卫落点由调用方（Lead）在共享文件里定。
执行仍统一走 `event_program.execute_program`——本模块**不实现任何结算**，也**不改任何既有文件**。

纪律（与 `event_program.plan_deploy`／`played_card_program.plan_played_card` 同源）：
  · **正文整段交给 `event_program.plan_body`**：它逐子句 fullmatch，任一句落不到形状表或
    多一个子句 → 整条 None。本模块不补任何近似、**不执行前缀**（"宁缺勿错"）。
  · **条件句先拒绝**：子句以「若/如果/若是/当」开头，或含「不小于/不大于/大于/小于/等于」
    → 整条 None（条件后果未建模）。
  · **随机目标先拒绝**：全句含「随机」→ None。
  · **引号具名引用先拒绝**：含 “…”／"…" → None。引号里既可能是具名卡，也可能是**授予他方**
    的条款（`使所有友方单位获得：“本单位攻击敌方总部后，抽 1 张牌。”`），本层不拆引号内文本。
  · **复合结果头先拒绝**：「本单位攻击并消灭 N 个单位后」「本单位对战并消灭…后」需要
    "本次攻击是否消灭"的结果判定（`trigger_families` 判为 `unclear`），不得只按攻击事件触发。
  · **带前缀的头先拒绝**：「钳击：敌方指向或攻击本单位时，…」的 `钳击：` 是复合关键词头部，
    本层不剥前缀（剥了就变成无条件触发）。

形状（取自卡池真实牌文，逐条见 `artifacts/sim/attack-heads-20261008/inventory.json`）：
  · 本单位攻击时，…                      → event=attacked_by_self who=self_attacker  timing=on
  · 本单位攻击后，…                      → event=attacked_by_self who=self_attacker  timing=after
  · 本单位攻击敌方总部后，预报。          → event=attacked_by_self who=self_attacker  timing=after scope=hq
  · 本单位被攻击时，…                    → event=attacked          who=self_defender  timing=on
  · 本单位被指向时，…                    → event=attacked          who=self_defender  timing=on
  · 敌方指向或攻击本单位时，…             → event=attacked          who=self_defender  timing=on
                                          （also_events=('targeted',)：同一头接受两种广播）
  · 其他单位攻击本单位时，…               → event=attacked          who=self_defender  timing=on
  · 友方单位被攻击时，…                  → event=attacked          who=observer_friendly_defender
  · 友方单位攻击时，…                    → event=attacked_by_self who=observer_friendly_attacker
  · 敌方单位攻击时，…                    → event=attacked_by_self who=observer_enemy_attacker

**实测缺口（2026-10-08，本模块交付时的读数）**：上述 11 个头里，卡池中真实存在的 16 张
「缺模板」卡**没有一张**能通过正文关卡——`plan_body` 只认 16 条 BODY_SHAPES（抽牌／总部伤害／
群体伤害／消灭／回手／压制／弃牌／加牌／攻击力／+N+N／授予词条），而 E2／E3 的正文是
「+N 花费」「获得 +1 行动花费」「额外造成 0-1 点伤害」「预报」「伤害也会施加到敌方总部」
「将其变为 2/2」「在伤害造成前撤退」「溢出的伤害会转移到敌方总部」——全部在形状表之外。
所以本模块当前**可服务 0 张真实卡**，它交付的是"头形状＋守卫契约"；把任一张变成可服务，
需要先扩 `BODY_SHAPES`（或加新事件＋新原语），这属于 Lead 的共享文件写域。
"""
from dataclasses import dataclass
import re

try:                       # 直接跑（python -X utf8 tools/sim/test_sim_*.py）
    from event_program import Step, plan_body
    import effect_lang
except ImportError:        # 包内导入（tools.sim.attack_program）
    from .event_program import Step, plan_body
    from . import effect_lang

# goal 第 12 批：本 IR **不接**的形状——它们已有别的执行器（避免同一效果执行两次）。
ATTACK_PROGRAM_EXCLUDED = frozenset({'action_cost_delta'})


TIMING_ON = 'on'
TIMING_AFTER = 'after'

SCOPE_ANY = 'any'
SCOPE_HQ = 'hq'

# ── 事件种类（建议名；落点由调用方定）──────────────────────────
EVENT_ATTACKED_BY_SELF = 'attacked_by_self'   # 攻击方视角：inst=攻击者，side=攻击者所有者
EVENT_ATTACKED = 'attacked'                   # 受击方视角：inst=受击/被指向单位，side=其所有者
EVENT_TARGETED = 'targeted'                   # 可选替代：只标注"被指向"（指令/效果选靶）

# ── who：本牌持有者相对本次攻击的角色 ──────────────────────────
WHO_SELF_ATTACKER = 'self_attacker'                          # 本单位发起攻击
WHO_SELF_DEFENDER = 'self_defender'                          # 本单位被攻击/被指向
WHO_OBSERVER_FRIENDLY_ATTACKER = 'observer_friendly_attacker'  # 观察"友方单位发起攻击"
WHO_OBSERVER_ENEMY_ATTACKER = 'observer_enemy_attacker'        # 观察"敌方单位发起攻击"
WHO_OBSERVER_FRIENDLY_DEFENDER = 'observer_friendly_defender'  # 观察"友方单位被攻击"

WHO_VALUES = (WHO_SELF_ATTACKER, WHO_SELF_DEFENDER, WHO_OBSERVER_FRIENDLY_ATTACKER,
              WHO_OBSERVER_ENEMY_ATTACKER, WHO_OBSERVER_FRIENDLY_DEFENDER)

# 头部表：**具体在前**。`本单位攻击敌方总部后/时` 与 `本单位攻击后/时` 不重叠，顺序仍显式写明。
# (head_id, 正则, event, who, timing, scope, also_events)
_HEADS = (
    ('self_attack_hq_after',
     re.compile(r'^本单位攻击敌方总部后[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED_BY_SELF, WHO_SELF_ATTACKER, TIMING_AFTER, SCOPE_HQ, ()),
    ('self_attack_hq_on',
     re.compile(r'^本单位攻击敌方总部时[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED_BY_SELF, WHO_SELF_ATTACKER, TIMING_ON, SCOPE_HQ, ()),
    ('self_attack_after',
     re.compile(r'^本单位攻击后[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED_BY_SELF, WHO_SELF_ATTACKER, TIMING_AFTER, SCOPE_ANY, ()),
    ('self_attack_on',
     re.compile(r'^本单位攻击时[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED_BY_SELF, WHO_SELF_ATTACKER, TIMING_ON, SCOPE_ANY, ()),
    ('self_attacked',
     re.compile(r'^本单位被攻击时[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED, WHO_SELF_DEFENDER, TIMING_ON, SCOPE_ANY, ()),
    ('self_targeted',
     re.compile(r'^本单位被指向时[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED, WHO_SELF_DEFENDER, TIMING_ON, SCOPE_ANY, ()),
    ('self_targeted_or_attacked',
     re.compile(r'^敌方(?:指向或攻击|攻击或指向)本单位时[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED, WHO_SELF_DEFENDER, TIMING_ON, SCOPE_ANY, (EVENT_TARGETED,)),
    ('self_attacked_by_other',
     re.compile(r'^其他单位攻击本单位时[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED, WHO_SELF_DEFENDER, TIMING_ON, SCOPE_ANY, ()),
    ('friendly_unit_attacked',
     re.compile(r'^友方单位被攻击时[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED, WHO_OBSERVER_FRIENDLY_DEFENDER, TIMING_ON, SCOPE_ANY, ()),
    ('friendly_unit_attacks',
     re.compile(r'^友方单位攻击时[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED_BY_SELF, WHO_OBSERVER_FRIENDLY_ATTACKER, TIMING_ON, SCOPE_ANY, ()),
    ('enemy_unit_attacks',
     re.compile(r'^敌方单位攻击时[，,](?P<body>[\s\S]*)$'),
     EVENT_ATTACKED_BY_SELF, WHO_OBSERVER_ENEMY_ATTACKER, TIMING_ON, SCOPE_ANY, ()),
)
HEAD_IDS = tuple(head[0] for head in _HEADS)

# ── 先于头匹配的拒绝闸门 ──────────────────────────────────────
_QUOTED_RE = re.compile(r'[“"][^”"]*[”"]')
_FULL_CONDITION_RE = re.compile(r'若|如果|否则')
_CLAUSE_SPLIT_RE = re.compile(r'[。，]')
_CLAUSE_LEAD_RE = re.compile(r'^(?:然后|再|并|且|之后)')
_BODY_CONDITION_RE = re.compile(r'^(?:若|如果|若是|当)')
_BODY_COMPARISON_RE = re.compile(r'不小于|不大于|大于|小于|等于')
# 复合结果头：需要"本次是否消灭"的结果判定，本层不接（trigger_families: attacks_and_survives = unclear）
_KILL_HEAD_RE = re.compile(r'^本单位(?:攻击|对战|交战|冲击)并?消灭')
# 带前缀的头（复合关键词）：`钳击：`／`抉择：`／`亡计：`／`老兵：`
_HEAD_PREFIX_RE = re.compile(r'^(钳击|抉择|亡计|老兵|反制)[：:]')

# 现有 `event_program.execute_program` 已支持的守卫名（只读对照，用于把"今天就能跑"与
# "需要新增"分开；依据 tools/sim/event_program.py 的 execute_program 分支）。漂移由
# test_sim_attack_program.py:test_existing_guards_match_event_program 用源码断言钉住。
EXISTING_GUARDS = frozenset({
    'source_on_board', 'source_owner', 'source_actor', 'actor_owner', 'actor_on_board',
    'paid_cost', 'positive_damage', 'actor_friendly', 'actor_enemy', 'actor_other_friendly',
    'actor_matches_filter', 'source_own_turn_end', 'source_enemy_turn_end', 'turn_end_any',
})

# 本层建议的新守卫名（需要在调用方的事件派发层实现；未实现前不得声称已接线）。
# 能复用既有的就不新造：身份判定（source_on_board／source_owner／source_actor／actor_friendly／
# actor_enemy／actor_on_board）全部命中现有语义，新增的只有"相位／来源／总部作用域／他者攻击"。
NEW_GUARD_DETAIL = {
    'attacker_is_other_than_source': 'event.data["attacker"] is not source（「其他单位攻击本单位时」）',
    'timing_on_self_attack': 'event.data["phase"] == "on"（攻击正式成立、伤害结算之前）',
    'timing_after_self_attack': 'event.data["phase"] == "after"（伤害与反击结算之后）',
    'timing_on_targeted': 'event.data["phase"] == "on"（受击/被指向、伤害结算之前）',
    'attack_scope_hq': '本次攻击的目标是敌方总部（event.data["to_hq"] is True）',
    'attack_via_combat': 'event.data["via"] == "combat"（本单位被**攻击**）',
    'targeting_via_order_or_ability': 'event.data["via"] in ("order", "ability")（本单位被**指向**）',
}


@dataclass(frozen=True)
class AttackProgram:
    """一次「攻击/被攻击/被指向」事件头的显式计划（不可变）。

    `steps` 与 `event_program.Step` 同形，可直接喂 `execute_program`；`conditions` 是
    **建议名**（含 event_program 既有名与本层新建议名），落点由调用方决定。
    """
    event: str                    # attacked_by_self ｜ attacked ｜ targeted
    who: str                      # 见 WHO_* 常量
    timing: str                   # on ｜ after
    steps: tuple                  # (event_program.Step, ...)
    conditions: tuple             # 建议守卫名（既有名＋新建议名，顺序即建议判定顺序）
    head: str                     # 头 id（机读），见 HEAD_IDS
    head_text: str                # 命中的头原文（含结尾标点前的整段头）
    body: str                     # 正文原文（已剥规则澄清句）
    scope: str = SCOPE_ANY        # any ｜ hq
    also_events: tuple = ()       # 同一头还接受的广播种类（「指向或攻击」＝attacked/targeted）

    @property
    def events(self):
        """本计划接受的**全部**广播种类（接线按 `kind in plan.events` 匹配，不要只比 event）。"""
        return (self.event,) + tuple(self.also_events)

    @property
    def new_guards(self):
        """`conditions` 里尚未在 `event_program.execute_program` 实现的守卫名。"""
        return tuple(g for g in self.conditions if g not in EXISTING_GUARDS)


def _body_has_condition(body):
    """正文里是否有条件子句（子句开头「若/如果/当」或含比较式）——有 → 本层不接。"""
    for fragment in _CLAUSE_SPLIT_RE.split(body or ''):
        fragment = _CLAUSE_LEAD_RE.sub('', fragment).strip()
        if not fragment:
            continue
        if _BODY_CONDITION_RE.match(fragment) or _BODY_COMPARISON_RE.search(fragment):
            return True
    return False


def _strip_rule_clarifications(body):
    """剥掉不携带效果的规则澄清句（「可影响隐蔽单位。」），与 plan_deploy/plan_turn_end 同口径。"""
    return ''.join(
        part for part in re.split(r'(?<=。)', (body or '').strip())
        if part.strip() and not effect_lang.RULE_CLARIFICATION_RE.match(part.strip()))


def _conditions_for(who, timing, scope, head_id):
    """按角色/时机/作用域给出**建议守卫名**（既有名＋新建议名，顺序即建议判定顺序）。

    事件形状约定（接线必须遵守，否则既有守卫会判错）：
      · `attacked_by_self`：`inst` = **攻击者**，`side` = 攻击者所有者。
      · `attacked`：`inst` = **受击/被指向的单位**，`side` = 它的所有者；攻击者放
        `data["attacker"]`，来源放 `data["via"]`（combat｜order｜ability）。
    """
    conditions = ['source_on_board']
    if who == WHO_SELF_ATTACKER:
        # source 与 actor 同为攻击者 → source_on_board/source_owner 已覆盖身份，无需新造。
        conditions += ['source_owner']
        conditions.append('timing_after_self_attack' if timing == TIMING_AFTER
                          else 'timing_on_self_attack')
    elif who == WHO_SELF_DEFENDER:
        # inst 就是受击单位 → source_actor（source is event.inst）直接表达"target_is_source"。
        conditions += ['source_owner', 'source_actor', 'timing_on_targeted']
        if head_id == 'self_attacked':
            conditions.append('attack_via_combat')
        elif head_id == 'self_targeted':
            conditions.append('targeting_via_order_or_ability')
        if head_id == 'self_attacked_by_other':
            conditions.append('attacker_is_other_than_source')
    elif who == WHO_OBSERVER_FRIENDLY_ATTACKER:
        # actor＝发起攻击的友方单位（可能不是本牌）→ actor_friendly/actor_on_board 语义正好。
        conditions += ['source_owner', 'actor_friendly', 'actor_on_board',
                       'timing_on_self_attack']
    elif who == WHO_OBSERVER_ENEMY_ATTACKER:
        # 注意：**不含 source_owner**——event.side 是敌方攻击者那一方，与本牌持有者不同。
        conditions += ['actor_enemy', 'actor_on_board', 'timing_on_self_attack']
    elif who == WHO_OBSERVER_FRIENDLY_DEFENDER:
        # actor＝被攻击的友方单位（可能不是本牌）→ actor_friendly 表达"友方"，actor_on_board 表在场上。
        conditions += ['source_owner', 'actor_friendly', 'actor_on_board',
                       'timing_on_targeted', 'attack_via_combat']
    else:                                   # pragma: no cover - 头表写错时显式失败
        raise AssertionError('未支持的 who: %r' % (who,))
    if scope == SCOPE_HQ:
        conditions.append('attack_scope_hq')
    return tuple(conditions)


def match_head(text):
    """**只做头匹配**（不含先决拒绝闸门、不含正文映射）。

    返回 `(head_id, body, event, who, timing, scope, also_events)` 或 None。
    供逐卡清单把"头是否认得"与"正文能不能映射"分开读数（两者是不同缺口）。
    """
    stripped = (text or '').replace('\r', '').strip()
    for head_id, pattern, event, who, timing, scope, also_events in _HEADS:
        found = pattern.match(stripped)
        if found:
            return (head_id, _strip_rule_clarifications(found.group('body')), event, who,
                    timing, scope, tuple(also_events))
    return None


def _refusal(text):
    """头未命中时给出**具体原因**（供逐卡清单分类；不影响正常路径）。"""
    stripped = (text or '').replace('\r', '').strip()
    if not stripped:
        return 'empty_text'
    if _QUOTED_RE.search(stripped):
        return 'quoted_named'
    if _FULL_CONDITION_RE.search(stripped):
        return 'condition_clause'
    if '随机' in stripped:
        return 'random_target'
    if _KILL_HEAD_RE.match(stripped):
        return 'kill_result_required'
    if _HEAD_PREFIX_RE.match(stripped):
        return 'head_prefix_unmodeled'
    for head_id, pattern, *_ in _HEADS:
        if pattern.match(stripped):
            return 'unmapped_clause'
    return 'not_this_family'


def plan_attack_event_detailed(text):
    """带原因版本：返回 `(AttackProgram|None, reason|None)`。

    reason 取值：`empty_text` / `quoted_named` / `condition_clause` / `random_target` /
    `kill_result_required` / `head_prefix_unmodeled` / `empty_body` / `unmapped_clause` /
    `not_this_family`。
    """
    stripped = (text or '').replace('\r', '').strip()
    if not stripped:
        return None, 'empty_text'
    # ── 先于头匹配的拒绝闸门（任务口径：「条件句/随机目标/引号具名先拒绝」）──
    if _QUOTED_RE.search(stripped):
        return None, 'quoted_named'
    if _FULL_CONDITION_RE.search(stripped):
        return None, 'condition_clause'
    if '随机' in stripped:
        return None, 'random_target'
    if _KILL_HEAD_RE.match(stripped):
        return None, 'kill_result_required'
    if _HEAD_PREFIX_RE.match(stripped):
        return None, 'head_prefix_unmodeled'

    match = None
    head = None
    for candidate in _HEADS:
        found = candidate[1].match(stripped)
        if found:
            head, match = candidate, found
            break
    if match is None:
        return None, _refusal(stripped)

    head_id, _pattern, event, who, timing, scope, also_events = head
    body = _strip_rule_clarifications(match.group('body'))
    if not body:
        return None, 'empty_body'
    if _body_has_condition(body):
        return None, 'condition_clause'
    planned = plan_body(body)
    if not planned:
        # 任一句落不到形状表 → 整条 None（不执行前缀）
        return None, 'unmapped_clause'
    # goal 第 12 批（2026-10-16）：**攻击后**的「获得 ±N 行动花费」由 `event_hooks.on_unit_attacked`
    # 的执行器负责（那条路径已接线并有回归）；`plan_body` 是共享形状表，若本 IR 也认它，
    # 同一张牌会被两条路径各执行一次（+1 变 +2）⇒ 这里显式排除，保持"一处执行"。
    if any(template in ATTACK_PROGRAM_EXCLUDED for template, _fragment, _target in planned):
        return None, 'handled_by_event_hook'
    steps = tuple(Step(template, fragment, target) for template, fragment, target in planned)
    conditions = _conditions_for(who, timing, scope, head_id)
    program = AttackProgram(event=event, who=who, timing=timing, steps=steps,
                            conditions=conditions, head=head_id,
                            head_text=re.split(r'[，,]', match.group(0))[0].strip(),
                            body=body, scope=scope, also_events=tuple(also_events))
    return program, None


def plan_attack_event(text):
    """把「（本单位）攻击时/攻击后/被攻击时/被指向时，<正文>」翻成 `AttackProgram`。

    返回 None ＝ 本层不接（头形不匹配、先决拒绝闸门命中、或**任一句正文不可映射**）。
    """
    program, _ = plan_attack_event_detailed(text)
    return program


def describe():
    """给回执／清单用的自述（本层支持什么、明确不接什么）。"""
    return {
        'module': 'attack_program',
        'plans': '「（本单位）攻击时／攻击后／被攻击时／被指向时／敌方(单位)攻击时／'
                 '友方单位被攻击时，<正文>」',
        'heads': list(HEAD_IDS),
        'body_basis': 'event_program.plan_body（逐子句 fullmatch；任一句不落 → 整条 None）',
        'existing_condition_names': sorted(EXISTING_GUARDS),
        'new_condition_names': sorted(NEW_GUARD_DETAIL),
        'new_condition_detail': dict(NEW_GUARD_DETAIL),
        'refuses': {
            'quoted_named': '引号具名引用／引号授予条款（本层不拆引号内文本）',
            'condition_clause': '条件句（若/如果/否则，或子句含不小于/大于/等于…）',
            'random_target': '随机目标（「随机消灭/随机弃」细则未核实）',
            'kill_result_required': '复合结果头（「攻击并消灭…后」需要"本次是否消灭"判定）',
            'head_prefix_unmodeled': '带前缀的头（钳击：/抉择：/亡计：/老兵：/反制：）',
            'empty_body': '只有头、没有正文',
            'unmapped_clause': '正文里任一句落不到 plan_body 形状表',
            'not_this_family': '不是本族触发头（含空文本）',
        },
        'note': '只出规划；执行走 event_program.execute_program，conditions 是建议名，落点由调用方定。',
    }
