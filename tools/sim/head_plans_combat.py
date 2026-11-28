# -*- coding: utf-8 -*-
"""P2 head 族 F：**战斗／受伤类触发头**计划器（轮 262 worker F，共享任务 task-6）。

本模块与 `effects_trigger_dispatch`（14 头通用派发器）**同一个契约**，只补**本族的变体形状**；
执行**完全复用**既有运行时：正文交 `promote_deploy_face.run_face_body`（拆句编译／目标绑定／
种子化随机／每实例每回合限频），回执与 `effects_trigger_dispatch` 同一个账本
（`gs.trigger_dispatch_triggers`）。本模块**不注册、不打补丁、不改任何既有文件**：
既有头（`attacked_enemy_hq` 等）通过 `effects_trigger_dispatch.plan_trigger_head` / `run_trigger`
**直接委派**，合并口径见下。

## 公开接口

  · `plan_head(text)` → `(head, kind, params) | None`
      `text`＝卡面牌文原文（多句逐句扫描；`一回合一次，` 前缀记 `params['once']`）。
      先扫**本族新头**（`HEADS`），都不中再回退到 `effects_trigger_dispatch.plan_trigger_head`
      ——但只接受 `kind ∈ FAMILY_KINDS` 的结果（本族边界内的既有头，如「攻击敌方总部时/后」）。
      `params` 至少含 `body`（送给 `run_face_body` 的正文）；另有 `refuse`（见下，非 None ⇒
      **不执行**）与各头自己的判据字段。
  · `run_head(actions, source, plan, event=None)` → receipt dict
      既有头（名字在 `effects_trigger_dispatch.HEADS_BY_NAME`）⇒ **直接委派** `run_trigger`；
      本族新头 ⇒ 同一套守卫顺序（事件守卫 → refuse → 条件词 → 正文执行 → 回执 append）。
  · `fire_head(actions, side, event, kind=None, require_verified=False)` → receipt 列表
      便捷入口（producer 用）：候选＝该方场上单位＋手牌/弃牌堆里的卡（与 `fire_trigger` 同口径），
      `kind` 过滤同口径。**`require_verified` 默认 False**：`dispatch_verified` 白名单是**合并后**
      的接入开关（本族 5 张成功卡尚未进白名单），合并时置 True 即与既有派发器一致。

## 本族新头（6 条，逐条窄 regex `fullmatch`）

  | head | kind（producer 事件） | 形状 | 真实卡（实测） |
  | ---- | -------------------- | ---- | -------------- |
  | `friendly_unit_attacks` | `unit_attacks` | 友方<筛选>攻击**时/后** | `su85`（苏联坦克→友方总部 +3 防御力）／`avro_anson`（喷火→抽 1 张牌） |
  | `self_attacks` | `unit_attacks` | 本单位攻击**时/后** | （简单正文已由既有「攻击时/后」执行器认账；本头只做计划覆盖：`meteor` 等因后续句/正文不可执行被拒） |
  | `self_attacks_suppressed_target` | `unit_attacks`（需 `data.target`） | 本单位攻击**被压制单位**时 | `ki51_sonia`（将其消灭） |
  | `other_unit_attacks_self` | `unit_attacked`（需 `data.attacker`） | 其他单位攻击本单位时（「先」） | `beaufighter_tf_mk_x`（先对其造成 3 点伤害） |
  | `friendly_unit_killed` | `unit_killed` | 友方<筛选>被消灭时 | `p40_k`（友方轰炸机被消灭→随机消灭 1 个敌方单位） |
  | `self_combat_damage` | `combat_damage` | 本单位造成[N 点]对战伤害时 | `stz5_katyusha`（等量绑定⇒正文不可执行，如实拒绝） |

  既有头（本模块**不重写**，`plan_head` 回退接受）：`attacked_enemy_hq`（本单位攻击敌方总部**时/后**，
  kind `attacked_enemy_hq`）／`friendly_combat_damage`（友方单位造成 N 点对战伤害时，kind
  `combat_damage`）／`unit_attacked`（本单位/友方单位被攻击时，kind `unit_attacked`）。

## producer 契约（合并时由 Lead 决定；本模块只声明）

  · **已存在**（`combat.Combat.attack`，本轮只读核对）：
    - `unit_attacked`：伤害造成**前**、`{'kind':'unit_attacked','inst':被攻击单位}`（缺 `attacker` 字段）；
    - `combat_damage`：伤害落定**后**、`{'kind':'combat_damage','inst':攻击方,'data':{'amount':实际伤害}}`；
    - `attacked_enemy_hq`：总部伤害**前/后**各一次、`data:{'phase':'when'|'after'}`。
  · **本族新增（Lead 加 producer）**：
    - `unit_attacks`：攻击行动成立后、**伤害结算前**（`when`）与**全部结算后**（`after`）各派发一次，
      `{'kind':'unit_attacks','inst':攻击方,'data':{'phase':…,'target':被攻击单位或 None}}`
      ——`target` 是 `self_attacks_suppressed_target` 的判据来源；总部面 `target=None`、用 `face=True`。
    - `unit_killed`：单位进入弃牌堆（被消灭）时派发，`{'kind':'unit_killed','inst':被消灭实例}`
      ——放在 `death_rules.resolve_death`／`damage.destroy_unit` 的**唯一死亡出口**之后。
    - `unit_attacked` 事件**补 `data.attacker`**（`other_unit_attacks_self` 的「对其」绑定需要）。
  · **合并动作**：把 `HEADS` 并入 `effects_trigger_dispatch.HEADS`（重建 `HEADS_BY_NAME`／
    `HEADS_BY_KIND`），或让 `plan_trigger_head`／`run_trigger` 在本族 kind 上先问本模块；
    再把 5 张成功卡的文本加进 `dispatch_verified` 白名单；`card_lab.py` 需补两种新事件的构造器。

## 本族**拒绝**（计划都产不出，或产出了但 `params['refuse']` 让它 fail-closed）

  · `6th_airlanding_brigade`「友方单位造成 1 点对战伤害时，**改为**造成 3 点。」——替换词「改为」；
    `run_face_body` 无替换槽 ⇒ 回执 `conditional_body`（这条走既有 `friendly_combat_damage` 头）。
  · `kawasaki_ki10`「友方日本单位攻击后，本单位具有 +1 攻击力，**直到回合结束**。」——
    `run_face_body` 按「，」拆句 ⇒ 时长子句被拆掉会把"临时"执行成"永久" ⇒ `duration_body` 拒绝。
  · `stz5_katyusha`「本单位造成对战伤害时，将**等量**的“爆破”加入手中。」——`amount_binding_body`
    （`run_face_body` 不把事件里的 amount 绑进正文）。
  · `pzl_37_o`「友方波兰空军被消灭时，随机将 1 张波兰流亡牌加入手牌。」——正文不可编译
    （`body_uncompiled`，卡池无该模板）。
  · `meteor`／`me_bf_109_g_fi`——触发头后面还有别的句子 ⇒ `unhandled_follow_sentence`
    （不做半编译；比既有派发器更严：既有处只记 `follow_sentences` 仍执行正文）。
  · `2nd_michigan`（「…**移动或攻击**时」复合头，需移动+攻击两个 producer）／
    `infantry_regiment_25`（「**对战词条数**不小于 2」无判据）／
    `layforce`·`raf_mustang`（「被敌方**指向或攻击**时」复合头，同一事件可能双触发）／
    `t28`（钳击门控＋正文「返回所有者卡组顶」不可编译）／`jagdpanzer_iv`·`stuka_87g_vet`
    （「攻击**并消灭**」复合头＋隐藏信息）／`grumman_goose`·`do_or_die`（本回合临时观察者，
    是"授予常驻触发"的另一族）——**均不承接**（计划 None），逐条写进测试 `REFUSED`。

## 口径/未核实（写进回执 `assumption`）

  · 限频继承 `run_face_body`：`(实例, 'trigger_dispatch:<head>')` **每回合一次**；「本单位攻击后」
    这类可多次触发的头官方是否限频**未核实**（要放开需改共享文件）。
  · 「友方<筛选>攻击时」**含观察者自己**（它也是友方单位）；「其他单位攻击本单位」按字面排除自身；
    「友方<筛选>被消灭时」同样含观察者自己（若其满足筛选）。
  · 卡名族筛选只认**实测过的一族**：`喷火`＝卡名含"喷火"（spitfire_mk_ia／ii／iia／v／v_pl／
    usaaf_spitfire_ix），是否应含其它衍生形态**未核实**。
  · 「先」（`other_unit_attacks_self`）＝在伤害造成前；由 producer 时点保证，本模块不改顺序。
  · 正文执行**以观察者拥有者为施放方**（`run_face_body` 既有口径）。
"""
import re

from facts import ON_BOARD
from promote_deploy_face import run_face_body

import effects_trigger_dispatch as dispatch
from effects_trigger_dispatch import (CONDITIONAL_TOKENS, LEAD_PREFIX_RE, TRIGGER_ASSUMPTION,
                                      TriggerHead, _event_summary, _event_view, _filter_ok,
                                      _filter_spec, _sentences)

FAMILY_KINDS = ('unit_attacks', 'unit_attacked', 'unit_killed', 'combat_damage',
                'attacked_enemy_hq')

FAMILY_ASSUMPTION = (
    '限频继承 run_face_body（同一头每实例每回合一次；"攻击后"类是否限频未核实）；'
    '「友方<筛选>攻击时」含观察者自己；「其他单位攻击本单位」排除自身；'
    '卡名族筛选只认实测过的一族（喷火＝卡名含"喷火"，是否含其它衍生未核实）；'
    '「先」由 producer 时点（伤害造成前）保证；正文以观察者拥有者为施放方')

# 正文里出现即 **fail-closed** 的词（理由见模块 docstring；比既有派发器更严）
BODY_TOKENS = (
    ('conditional_body', CONDITIONAL_TOKENS),                      # 若／如果／否则／改为
    ('duration_body', ('直到', '本回合', '下个友方回合')),           # 时长会被 run_face_body 拆掉
    ('amount_binding_body', ('等量', '等同于')),                    # 事件 amount 绑不进正文
)
# 卡名族筛选词（只认实测过的：喷火 Mk Ia／II／IIa／V／V PL／USAAF Spitfire IX）
NAME_FAMILIES = {'喷火': '喷火'}
EMPTY_SPEC = {'types': (), 'faction': None, 'not_faction': None,
              'attribute': None, 'not_attribute': None}
_ONCE = r'(?P<once>一回合一次[，,]\s*)?'


class CombatHead(TriggerHead):
    """本族头＝`TriggerHead` ＋ 一个"正文「其」绑定到事件哪个字段"的槽。"""

    __slots__ = ('bind_to', 'phase')

    def __init__(self, name, kind, pattern, parse, guard, bind_to=None, producer='',
                 assumption=''):
        super().__init__(name, kind, pattern, parse, guard, producer=producer,
                         assumption=assumption)
        self.bind_to = bind_to


def _once(match):
    params = {}
    if 'once' in match.groupdict():
        params['once'] = match.group('once') is not None
    return params


def _filter_params(raw):
    """筛选词 → params 片段；判不出返回 None（该头不承接）。"""
    text = (raw or '').strip()
    if text.endswith('单位'):
        text = text[:-2].strip()
    if not text:
        return {'filter': EMPTY_SPEC, 'name_contains': None, 'filter_text': ''}
    spec = _filter_spec(text)
    if spec is not None:
        return {'filter': spec, 'name_contains': None, 'filter_text': text}
    family = NAME_FAMILIES.get(text)
    if family is not None:
        return {'filter': EMPTY_SPEC, 'name_contains': family, 'filter_text': text}
    return None                                  # 兵种/阵营/词条/卡名族都判不出 ⇒ 不猜


def _unit_ok(actions, inst, params):
    """实例是否满足该头的筛选词（兵种/阵营/词条 ∪ 卡名族）。"""
    if inst is None:
        return False
    if not _filter_ok(actions, inst, params.get('filter') or EMPTY_SPEC):
        return False
    needle = params.get('name_contains')
    if needle:
        name = actions.gs.facts.get(inst.card_id).get('name') or ''
        if needle not in name:
            return False
    return True


def _other(side):
    return 'opp' if side == 'self' else 'self'


# ── ① 友方<筛选>攻击时/后（kind unit_attacks）────────────────────────────
def _parse_friendly_attacks(match):
    params = _once(match)
    parsed = _filter_params(match.group('filter'))
    if parsed is None:
        return None
    params.update(parsed)
    params['phase'] = 'when' if match.group('phase') == '时' else 'after'
    return params


def _guard_friendly_attacks(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_attacks'):
        return False, 'event_kind'
    attacker = ev['inst'] or ev['data'].get('attacker')
    if attacker is None:
        return False, 'event_missing_attacker'
    phase = ev['data'].get('phase')
    if phase is not None and phase != params['phase']:
        return False, 'phase_mismatch'
    if getattr(attacker, 'owner', None) != source.owner:
        return False, 'not_friendly_attacker'
    if not _unit_ok(actions, attacker, params):
        return False, 'filter_mismatch'
    return True, None


# ── ② 本单位攻击时/后（kind unit_attacks）─────────────────────────────────
def _parse_self_attacks(match):
    params = _once(match)
    params['phase'] = 'when' if match.group('phase') == '时' else 'after'
    return params


def _guard_self_attacks(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_attacks'):
        return False, 'event_kind'
    attacker = ev['inst'] or ev['data'].get('attacker')
    if getattr(attacker, 'inst', None) != getattr(source, 'inst', None):
        return False, 'not_the_attacker'
    phase = ev['data'].get('phase')
    if phase is not None and phase != params['phase']:
        return False, 'phase_mismatch'
    return True, None


# ── ②b 本单位攻击被压制单位时（需 data.target）────────────────────────────
def _parse_self_suppressed_target(match):
    params = _once(match)
    params.update({'phase': 'when', 'target_state': 'suppressed'})
    return params


def _guard_self_suppressed_target(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_attacks'):
        return False, 'event_kind'
    attacker = ev['inst'] or ev['data'].get('attacker')
    if getattr(attacker, 'inst', None) != getattr(source, 'inst', None):
        return False, 'not_the_attacker'
    target = ev['data'].get('target')
    if target is None:
        return False, 'event_missing_target'
    if not getattr(target, 'suppressed', False):
        return False, 'target_not_suppressed'
    if getattr(target, 'zone', None) not in ON_BOARD:
        return False, 'target_off_board'
    return True, None


# ── ③a 其他单位攻击本单位时（kind unit_attacked，需 data.attacker）─────────
def _parse_other_attacks_self(match):
    params = _once(match)
    params['before_damage'] = match.group('before') is not None
    return params


def _guard_other_attacks_self(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_attacked'):
        return False, 'event_kind'
    defender = ev['inst'] or ev['data'].get('inst')
    if getattr(defender, 'inst', None) != getattr(source, 'inst', None):
        return False, 'not_the_defender'
    attacker = ev['data'].get('attacker')
    if attacker is None:
        return False, 'event_missing_attacker'
    if getattr(attacker, 'inst', None) == getattr(source, 'inst', None):
        return False, 'attacker_is_self'
    return True, None


# ── ③b 友方<筛选>被消灭时（kind unit_killed）──────────────────────────────
def _parse_friendly_killed(match):
    params = _once(match)
    parsed = _filter_params(match.group('filter'))
    if parsed is None:
        return None
    params.update(parsed)
    return params


def _guard_friendly_killed(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_killed'):
        return False, 'event_kind'
    dead = ev['inst'] or ev['data'].get('inst')
    if dead is None:
        return False, 'event_missing_instance'
    if getattr(dead, 'owner', None) != source.owner:
        return False, 'not_friendly_death'
    if not _unit_ok(actions, dead, params):
        return False, 'filter_mismatch'
    return True, None


# ── ①b 本单位造成[N 点]对战伤害时（kind combat_damage）────────────────────
def _parse_self_combat_damage(match):
    params = _once(match)
    params['min_damage'] = int(match.group('n')) if match.group('n') else 1
    params['exact'] = match.group('n') is not None
    return params


def _guard_self_combat_damage(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'combat_damage'):
        return False, 'event_kind'
    dealer = ev['inst'] or ev['data'].get('inst')
    if getattr(dealer, 'inst', None) != getattr(source, 'inst', None):
        return False, 'not_the_dealer'
    side = ev['data'].get('side') if ev['side'] is None else ev['side']
    if side is not None and side != source.owner:
        return False, 'not_friendly_damage'
    amount = ev['data'].get('amount')
    if amount is None:
        return False, 'event_missing_amount'
    if amount < params['min_damage']:
        return False, 'amount_below_threshold'
    return True, None


HEADS = (
    CombatHead(
        'friendly_unit_attacks', 'unit_attacks',
        _ONCE + r'友方(?P<filter>[^，。]{0,10}?)攻击(?P<phase>时|后)[，,]\s*(?P<body>.+?)。?$',
        _parse_friendly_attacks, _guard_friendly_attacks,
        producer='combat.Combat.attack（攻击行动成立后、伤害前/后各一次；事件带 attacker 与 phase；'
                 '**producer 待 Lead 加**）',
        assumption=FAMILY_ASSUMPTION),
    CombatHead(
        'self_attacks', 'unit_attacks',
        _ONCE + r'本单位攻击(?P<phase>时|后)[，,]\s*(?P<body>.+?)。?$',
        _parse_self_attacks, _guard_self_attacks,
        producer='combat.Combat.attack（同上）。注：简单正文已由既有「攻击时/攻击后」执行器认账，'
                 '合并时应避免与既有执行器双触发（本头只补计划覆盖）',
        assumption=FAMILY_ASSUMPTION),
    CombatHead(
        'self_attacks_suppressed_target', 'unit_attacks',
        _ONCE + r'本单位攻击被压制单位时[，,]\s*(?P<body>.+?)。?$',
        _parse_self_suppressed_target, _guard_self_suppressed_target, bind_to='target',
        producer='combat.Combat.attack（事件 data.target＝被攻击单位；**producer 待 Lead 加**）',
        assumption=FAMILY_ASSUMPTION),
    CombatHead(
        'other_unit_attacks_self', 'unit_attacked',
        _ONCE + r'其他单位攻击本单位时[，,]\s*(?P<before>先)?\s*(?P<body>.+?)。?$',
        _parse_other_attacks_self, _guard_other_attacks_self, bind_to='attacker',
        producer='combat.Combat.attack 的 unit_attacked 派发点（伤害造成**前**）；'
                 '**事件需补 data.attacker**（Lead）',
        assumption=FAMILY_ASSUMPTION),
    CombatHead(
        'friendly_unit_killed', 'unit_killed',
        _ONCE + r'友方(?P<filter>[^，。]{0,10}?)(?:单位)?被消灭时[，,]\s*(?P<body>.+?)。?$',
        _parse_friendly_killed, _guard_friendly_killed,
        producer='死亡唯一出口之后（death_rules.resolve_death／damage.destroy_unit）；'
                 '**producer 待 Lead 加**'),
    CombatHead(
        'self_combat_damage', 'combat_damage',
        _ONCE + r'本单位造成(?:(?P<n>\d+) *点)?对战伤害时[，,]\s*(?P<body>.+?)。?$',
        _parse_self_combat_damage, _guard_self_combat_damage,
        producer='combat／damage.damage_unit 的对战伤害结算点（既有 combat_damage 派发点同址）'),
)
HEADS_BY_NAME = {head.name: head for head in HEADS}

HEAD_DOC = tuple({'name': head.name, 'kind': head.kind, 'pattern': head.pattern.pattern,
                  'producer': head.producer} for head in HEADS)


def _body_clauses(body):
    """与 `run_face_body` 完全同口径地拆句（用于**计划期**可执行性预检）。"""
    text = (body or '').replace('。', '，')
    clauses = [part.strip() for part in text.split('，') if part.strip()]
    return [clause if clause.endswith('。') else clause + '。' for clause in clauses]


def _refusal(params, follow):
    """计划期 fail-closed 判据：返回拒绝原因或 None。"""
    if follow:
        return 'unhandled_follow_sentence'
    body = params.get('body') or ''
    for reason, tokens in BODY_TOKENS:
        if any(token in body for token in tokens):
            return reason
    import effect_lang as _el
    for clause in _body_clauses(body):
        compiled = _el.compile_effect(clause)
        if compiled is None or not compiled.get('run'):
            return 'body_uncompiled'
    return None


def plan_head(text):
    """牌文 → `(head, kind, params) | None`（本族新头优先，再回退既有同族头）。"""
    sentences = _sentences(text)
    for index, sentence in enumerate(sentences):
        candidate, once = sentence, False
        lead = LEAD_PREFIX_RE.match(candidate)
        if lead is not None:
            once, candidate = True, candidate[lead.end():].strip()
        for head in HEADS:
            params = head.match(candidate)
            if params is None:
                continue
            if once:
                params['once'] = True
            follow = sentences[index + 1:]
            params['follow_sentences'] = list(follow)
            params['refuse'] = _refusal(params, follow)
            return head.name, head.kind, params
    planned = dispatch.plan_trigger_head(text)          # 既有同族头（④ 等）
    if planned is not None and planned[1] in FAMILY_KINDS:
        head_name, kind, params = planned
        # 既有头本来只在**执行时**按 `conditional_body` 拦条件词、且"后续句"仍会半执行；
        # 本族口径更严：委派来的计划也补一次计划期 fail-closed 判定（不覆盖既有头自己的 refuse）。
        if params.get('refuse') is None:
            params['refuse'] = _refusal(params, params.get('follow_sentences'))
        return head_name, kind, params
    return None


def _receipts(gs):
    return dispatch._receipts(gs)


def run_head(actions, source, plan, event=None):
    """按 `plan` 派发一次本族触发：既有头**委派** dispatcher，新头走同一守卫顺序。"""
    if plan is None:
        return None
    head_name, kind, params = plan
    if head_name in dispatch.HEADS_BY_NAME:
        return dispatch.run_trigger(actions, source, plan, event)
    head = HEADS_BY_NAME.get(head_name)
    ev = _event_view(event)
    gs = getattr(actions, 'gs', None)
    receipt = {'head': head_name, 'kind': kind, 'event': _event_summary(ev),
               'card_id': getattr(source, 'card_id', None),
               'source': getattr(source, 'inst', None), 'fired': False,
               'skipped': None, 'result': None, 'assumption': TRIGGER_ASSUMPTION}
    store = _receipts(gs) if gs is not None else None
    if source is None:
        receipt['skipped'] = 'missing_source'
        if store is not None:
            store.append(receipt)
        return receipt
    if head is None:
        receipt['skipped'] = 'unknown_head'
        if store is not None:
            store.append(receipt)
        return receipt
    # 轮 283：动态数值层能认领的正文放行（见 dispatch 同口径）。
    if params.get('refuse') == 'conditional_body':
        try:
            import effects_dynamic_amount_face as _dyn_refuse2
            if _dyn_refuse2.plan(params.get('body') or '') is not None:
                params = dict(params)
                params['refuse'] = None
        except Exception:                            # noqa: BLE001
            pass
    if params.get('refuse'):
        receipt['skipped'] = params['refuse']
        receipt['follow_sentences'] = list(params.get('follow_sentences') or [])
        if store is not None:
            store.append(receipt)
        return receipt
    ok, reason = head.guard(actions, source, params, ev)
    if not ok:
        receipt['skipped'] = 'event_guard:%s' % reason
        if store is not None:
            store.append(receipt)
        return receipt
    # 轮 283：动态数值层可接管的正文（如「若攻击力大于 1，获得 -1 攻击力」）先认领，
    # 不让条件守卫拒绝（与 `effects_trigger_dispatch.run_trigger` 同口径）。
    _body_pre2 = params.get('body') or ''
    _dyn_plan2 = None
    try:
        import effects_dynamic_amount_face as _dyn2
        _dyn_plan2 = _dyn2.plan(_body_pre2)
    except Exception:                                # noqa: BLE001
        _dyn_plan2 = None
    tokens = ([] if _dyn_plan2 is not None
              else [token for token in CONDITIONAL_TOKENS if token in _body_pre2])
    if tokens:
        receipt['skipped'] = 'conditional_body'
        receipt['conditional_tokens'] = tokens
        if store is not None:
            store.append(receipt)
        return receipt
    # 「其」绑定：ki51_sonia→被攻击单位；beaufighter→攻击方；其余同派发器口径
    promoted = None
    if ev is not None and head.bind_to:
        promoted = ev['data'].get(head.bind_to)
    if promoted is None:
        promoted = (ev['inst'] if ev is not None else None) or source
    body = params.get('body') or ''
    face_key = 'trigger_dispatch:%s' % head_name
    _dyn_result2 = None
    try:
        if _dyn_plan2 is not None:
            _dyn_result2 = _dyn2.run(actions, source, promoted, body)
    except Exception as _dyn_exc2:                   # noqa: BLE001
        _dyn_result2 = {'ok': False, 'reason': 'dynamic_amount_error: %s' % _dyn_exc2}
    if _dyn_result2 is not None:
        result = _dyn_result2
    else:
        result = run_face_body(actions, source, body, face_key, promoted=promoted)
    receipt['fired'] = bool(result) and not result.get('skipped')
    receipt['result'] = result
    if result.get('skipped'):
        receipt['skipped'] = 'body:%s' % result['skipped']
    receipt['body'] = body
    receipt['bound_to'] = getattr(promoted, 'inst', None)
    if params.get('follow_sentences'):
        receipt['unhandled_follow'] = list(params['follow_sentences'])
    if gs is not None:
        gs.log.append(('head_plans_combat', source.inst, head_name, receipt['fired']))
    if store is not None:
        store.append(receipt)
    return receipt


def fire_head(actions, side, event, kind=None, require_verified=False):
    """producer 便捷入口：对该方候选观察者逐个 `plan_head` → `run_head`。"""
    ev = _event_view(event)
    event_kind = kind or (ev['kind'] if ev else None)
    player = actions.gs.players.get(side)
    if player is None:
        return []
    candidates = list(player.units_on_board())
    for zone in (player.hand, player.discard):
        for inst in zone:
            if inst not in candidates:
                candidates.append(inst)
    gate = None
    if require_verified:
        try:
            import dispatch_verified as gate
        except Exception:                                    # noqa: BLE001
            gate = None
    receipts = []
    for inst in candidates:
        text = actions.gs.facts.effective_text(inst) or ''
        if gate is not None and not gate.verified(text):
            continue
        plan = plan_head(text)
        if plan is None:
            continue
        _head, head_kind, _params = plan
        if event_kind is not None and head_kind != event_kind:
            continue
        receipt = run_head(actions, inst, plan, event)
        if receipt is not None:
            receipts.append(receipt)
    return receipts
