# -*- coding: utf-8 -*-
"""R59「指向后转化」＋ R60「此单位/此效果回指＋递归」规划器（ITEM-0091，2026-10-20；task-4 workerD）。

本模块**只提供规划器**（`plan_*`），不注册模板、不改任何既有文件：四个 `plan_*` 返回
**可执行计划**（`{'name','run',…}`），由 Lead 在对应执行路径上接线（接入点见交付报告）。
所有写点都复用既有原语，本模块不新建判定通道：

  · 转化（R49：换成该卡号的**全新实例**、旧实例进 `removed`、伤害/增益/关键词/计数一律不继承）
    ＝ `effects_transform_batch._convert`（既有唯一写点，含 `convert` 事件派发）；
  · 伤害 ＝ `damage.damage_unit`（唯一伤害入口）；
  · 随机 ＝ `random_ops.effect_rng`（所有者裁定 R2：引擎种子化 RNG，同种子可复现）；
  · 落位 ＝ `player.place`（支援阵线第一个空格，`spawn_ops`／`add_named_to_support` 同口径）。

## 依据（`docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md` R59／R60）

  · **R59**：`5th_wilno_brigade`「部署：将本单位转换为 1 个单位。」＝部署时**指向场上任意单位
    （可含敌方）**，本单位按 R49 转化为**该单位**的卡号实例。「1 个单位」这个写法**本身**就是
    "指向任意单位后转换为它"（此前"无具体描述 ⇒ 不实现"的解释被 R59 覆盖）。
  · **R60a** `123s`：「此单位」＝**被部署的那个单位**；转换按 R49，但「获得此效果」＝
    **转化后新实例仍带这句触发效果**；**可递归**（转换后的单位遇到友方部署会继续转换）。
  · **R60b** `crossfire`：「对所有敌方单位造成 N 点伤害。若有单位被消灭，重复此效果。」
    ＝**无限重复**，直到"无单位"或"某次触发没有单位死亡"；每次结算后检查本轮是否有单位被消灭，
    有则**整句重放**（再全体 N 伤）。
  · **R60c** `kokuras_sword`：「亡计：若是敌方回合，随机将 1 个日本陆军加入支援阵线，
    使其获得此效果。」＝**可以无限继承**（新单位获得同样亡计，其死亡时可再生成）。
  · **工程护栏**：每事件最多 `MAX_RECURSION = 200` 次递归（所有者 2026-10-20 第三轮确认可接受）；
    **只防死循环、不改语义**——超限时记 `gs.log` 的 `('recursion_limit', …)` 并中止该事件。

## 递归计数与"获得此效果"标记（gs 级存储，不改 `Instance.__slots__`）

`Instance` 是 `__slots__` 类（`facts.py`，共享文件），因此本模块把两类状态放在 **gs 级**：

  · `gs.recursive_ref_event`：`{event_key: 已递归次数}`——**每事件**计数，事件结束由调用方
    `end_event()` 清（护栏按事件计，不跨事件累计；"无限继承"指跨事件链，不消耗同一事件的额度）；
  · `gs.recursive_ref_granted`：`{实例号: 授予的效果文本}`——「获得此效果」的标记，
    读取入口 `has_granted_effect(gs, inst)`。**接入点**：123s 的部署观察者与 kokuras 的亡计派发
    需要在触发前查这个标记（否则"递归"不会发生）。
"""
import re

from facts import ON_BOARD, SUPPORT

MAX_RECURSION = 200
EVENT_KEY = 'recursive_ref_event'
GRANTED_KEY = 'recursive_ref_granted'

# 123s 的"此效果"文本（R60a：转化后新实例仍带这句）
SELF_EFFECT_TEXT = '友方单位部署时，将本单位转换为此单位并使其获得此效果。'

RECURSION_ASSUMPTION = (
    '工程护栏 MAX_RECURSION=200：**每事件**最多 200 次递归，超限记 gs.log 的 '
    "('recursion_limit', event, 次数) 并中止该事件（只防死循环、不改语义；"
    '所有者 2026-10-20 第三轮确认可接受）。递归计数按事件存在 gs.recursive_ref_event，'
    '「获得此效果」标记存在 gs.recursive_ref_granted（实例是 __slots__ 类，不改 facts.py）。'
)
CONVERT_ASSUMPTION = (
    '转化按 R49 复用 `effects_transform_batch._convert`：换成目标卡号的**全新实例**'
    '（同卡位、旧实例进 removed 区）、伤害/增益/关键词/行动计数**一律不继承**、'
    '新实例 deployed_turn＝当前回合、并派发 convert 事件'
)


class RecursionBudget:
    """**每事件**递归预算：`step()` 返回 False 表示已达 `MAX_RECURSION`（记一次日志后中止）。"""

    def __init__(self, gs, event, limit=None):
        self.gs = gs
        self.event = event
        self.limit = MAX_RECURSION if limit is None else int(limit)
        self.count = 0
        self.exceeded = False

    def step(self):
        if self.count >= self.limit:
            if not self.exceeded:
                self.exceeded = True
                try:
                    self.gs.log.append(('recursion_limit', self.event, self.count, self.limit))
                except AttributeError:
                    pass
            return False
        self.count += 1
        return True

    def state(self):
        return {'event': self.event, 'count': self.count, 'limit': self.limit,
                'exceeded': self.exceeded}


def event_counts(gs):
    """`{event: 次数}`（只读，供回执/测试核对护栏）。"""
    return dict(getattr(gs, EVENT_KEY, None) or {})


def begin_event(gs, event):
    """登记一次事件并返回预算对象（计数从 0 起；同名事件重入会沿用已有计数）。"""
    store = getattr(gs, EVENT_KEY, None)
    if store is None:
        store = {}
        setattr(gs, EVENT_KEY, store)
    return RecursionBudget(gs, event)


def end_event(gs, event):
    """事件结束：清该事件的计数（护栏按事件计，不跨事件累计）。"""
    store = getattr(gs, EVENT_KEY, None) or {}
    store.pop(event, None)


def granted_effects(gs):
    return dict(getattr(gs, GRANTED_KEY, None) or {})


def grant_effect(gs, inst, text=SELF_EFFECT_TEXT):
    """给实例挂「获得此效果」标记（gs 级；实例是 __slots__ 类）。返回标记文本。"""
    store = getattr(gs, GRANTED_KEY, None)
    if store is None:
        store = {}
        setattr(gs, GRANTED_KEY, store)
    store[getattr(inst, 'inst', None)] = text
    return text


def has_granted_effect(gs, inst):
    """该实例是否带有「获得此效果」标记（123s 递归 / kokuras 继承的读取入口）。"""
    return getattr(inst, 'inst', None) in (getattr(gs, GRANTED_KEY, None) or {})


# ── 形状正则（整句锚定；句首触发从句被 `mask_trigger_clauses` 掩码成 `〇` 的形态也吃）──
_SELF_CONVERT_RE = re.compile(
    r'^(?:部署：|战吼：)\s*将本单位转换为 *1 *个单位。?\s*$')
_SELF_EFFECT_RE = re.compile(
    r'^(?:(?:[^，。]{2,20}[时后])|(?:〇+))[，,]\s*'
    r'将本单位转换为此单位并使其获得此效果。?\s*$')
_REPEAT_UNTIL_NO_DEATH_RE = re.compile(
    r'^对所有(?P<side>敌方|友方)单位造成 *(?P<value>\d+) *点伤害。\s*'
    r'若有单位被消灭，重复此效果。?\s*$')
_DEATHRATTLE_INHERIT_RE = re.compile(
    r'^亡计：\s*若是(?P<turn_side>敌方|友方)回合[，,]\s*随机将 *(?P<count>\d+) *个'
    r'(?P<faction>[^，。]{1,6}?)(?P<cls>陆军|空军|单位)加入 *(?:友方)?支援阵线[，,]'
    r'\s*使其获得此效果。?\s*$')

_LAND_CLASSES = {'陆军': ('infantry', 'tank', 'artillery'),
                 '空军': ('fighter', 'bomber'),
                 '单位': ('infantry', 'tank', 'artillery', 'fighter', 'bomber')}


def _faction_key(word):
    """中文阵营词 → 卡池 faction；认不出来返回 None（调用方据此拒绝，不猜）。"""
    from effect_lang import FACTION_WORDS
    return FACTION_WORDS.get((word or '').strip())


def _self_instance(actions, source):
    """取"本单位"实例：调用方按引擎既有约定用 `source=` 传入被部署/触发的本体。"""
    if source is not None:
        return source
    return None


# ── R59：指向场上任意单位后转化为该单位 ─────────────────────────────
def plan_self_convert_target(text, limit=None):
    """「部署：将本单位转换为 1 个单位。」→ 指向场上**任意**单位（可含敌方）后转化为它。

    返回 `{'name','run','requires_target','player_target','requires_source','assumption'}`；
    形状不符返回 `None`。`run(actions, side, target=<被指向单位>, source=<本单位>, …)`。
    """
    if _SELF_CONVERT_RE.match((text or '').strip()) is None:
        return None
    assumption = ('R59：牌文「转换为 1 个单位」＝部署时指向场上**任意单位（可含敌方）**，'
                  '本单位按 R49 转化为**该被指向单位**的卡号实例；' + CONVERT_ASSUMPTION
                  + '；目标已是本单位卡号／目标就是本单位 ⇒ 跳过（与 convert_* 层"已是目标卡'
                    '则跳过"同口径，零改动）')

    def run(actions_, side_, target=None, source=None, **_ignored):
        import effects_transform_batch as _transform
        gs = actions_.gs
        base = {'name': 'self_convert_target', 'assumption': assumption}
        me = _self_instance(actions_, source)
        if me is None:
            return dict(base, ok=False, reason='需要本单位实例（source=被部署的本单位）')
        if getattr(me, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='本单位不在场上（zone=%r）' % (me.zone,))
        if target is None:
            return dict(base, ok=False,
                        reason='该效果需要指定目标：场上任意 1 个单位（可含敌方）')
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='被指向的单位不在场上（zone=%r）'
                        % (target.zone,))
        if target is me:
            return dict(base, ok=True, converted=False, skipped='本单位',
                        reason='被指向的就是本单位：转化为自身是否重置换新说不清 ⇒ 跳过')
        if target.card_id == me.card_id:
            return dict(base, ok=True, converted=False, skipped='同卡号',
                        reason='本单位已经是该卡号 ⇒ 跳过（不重置换新）')
        outcome = _transform._convert(actions_, me, target.card_id, source=None)
        if not outcome.get('ok'):
            return dict(base, ok=False, converted=False, reason=outcome.get('reason'))
        return dict(base, ok=True, converted=True, new=outcome['new'],
                    old=outcome['old'], card_id=outcome['card_id'],
                    pointed=target.inst, zone=outcome['zone'], slot=outcome['slot'])

    return {'name': 'self_convert_target', 'run': run, 'requires_target': True,
            'player_target': True,
            # 既有部署执行器按 `requires_source` 把**被部署的本单位**当 source 传进来
            'requires_source': True, 'assumption': assumption}


# ── R60a：123s 转换后获得此效果（可递归）─────────────────────────────
def plan_self_effect_grant(text, limit=None):
    """「友方单位部署时，将本单位转换为此单位并使其获得此效果。」→ 转化＋授予"此效果"标记。

    返回 `{'name','run','trigger','grant_text','assumption'}`；形状不符返回 `None`。
    `run(actions, side, target=<被部署单位>, source=<本单位>, event_key=…)`。
    """
    if _SELF_EFFECT_RE.match((text or '').strip()) is None:
        return None
    assumption = ('R60a：「此单位」＝**被部署的那个单位**（target）；转换按 R49；'
                  '「获得此效果」＝转化后的**新实例**仍带这句触发效果（标记写入 '
                  'gs.recursive_ref_granted，读取入口 has_granted_effect）；**可递归**——'
                  '转换后的单位再次遇到友方部署会继续转换（部署观察者查标记后重入本计划）；'
                  + CONVERT_ASSUMPTION + '；' + RECURSION_ASSUMPTION)

    def run(actions_, side_, target=None, source=None, event_key=None, **_ignored):
        import effects_transform_batch as _transform
        gs = actions_.gs
        key = event_key or 'self_effect_grant:%s' % getattr(source, 'inst', '?')
        budget = begin_event(gs, key)
        base = {'name': 'self_effect_grant', 'trigger': 'friendly_deploy',
                'event': key, 'grant_text': SELF_EFFECT_TEXT, 'assumption': assumption}
        if not budget.step():
            return dict(base, ok=False, limited=True, reason='递归护栏：本事件已达上限 %d'
                        % MAX_RECURSION)
        try:
            me = _self_instance(actions_, source)
            if me is None:
                return dict(base, ok=False, reason='需要本单位实例（source=本单位）')
            if getattr(me, 'zone', None) not in ON_BOARD:
                return dict(base, ok=False, reason='本单位不在场上（zone=%r）' % (me.zone,))
            if target is None:
                return dict(base, ok=False, reason='需要被部署单位的实例（target=被部署单位）')
            if target is me:
                return dict(base, ok=True, converted=False, skipped='target_is_self',
                            reason='触发主体就是本单位：跳过（不自我转化）')
            if target.card_id == me.card_id:
                return dict(base, ok=True, converted=False, skipped='same_card',
                            reason='本单位已是该卡号 ⇒ 跳过（不重置换新）')
            outcome = _transform._convert(actions_, me, target.card_id, source=None)
            if not outcome.get('ok'):
                return dict(base, ok=False, converted=False, reason=outcome.get('reason'))
            new_inst = gs.find(outcome['new'])
            grant_effect(gs, new_inst, SELF_EFFECT_TEXT)
            return dict(base, ok=True, converted=True, new=outcome['new'],
                        old=outcome['old'], card_id=outcome['card_id'],
                        granted=grant_effect(gs, new_inst, SELF_EFFECT_TEXT),
                        recursion=budget.state())
        finally:
            # 单次触发在本事件内没有天然递归点（递归发生在**下一个**部署事件），
            # 事件结束即清计数；护栏只在"同事件被重入"这种病态链上起作用。
            end_event(gs, key)

    return {'name': 'self_effect_grant', 'run': run, 'trigger': 'friendly_deploy',
            'requires_target': True, 'player_target': True, 'requires_source': True,
            'grant_text': SELF_EFFECT_TEXT, 'assumption': assumption}


# ── R60b：crossfire 无限重复直到无单位／某次无死亡 ────────────────────
def plan_repeat_until_no_death(text, limit=None):
    """「对所有<敌方>单位造成 N 点伤害。若有单位被消灭，重复此效果。」→ 整句重放循环。

    返回 `{'name','run','value','target_side','assumption'}`；形状不符返回 `None`。
    `run(actions, side, …)`：每轮对存活目标逐个 `damage_unit`；本轮有单位被消灭 ⇒ 重放；
    无单位可打 或 本轮无死亡 ⇒ 停；轮次达 `MAX_RECURSION` ⇒ 记 `recursion_limit` 并停。
    """
    match = _REPEAT_UNTIL_NO_DEATH_RE.match((text or '').strip())
    if match is None:
        return None
    value = int(match.group('value'))
    side_word = match.group('side')
    assumption = ('R60b：**无限重复**直到"无单位"或"某次结算没有单位被消灭"；每次结算后检查'
                  '本轮是否**有单位被消灭**（按"结算前快照里、结算后已不在场上"计数，'
                  '含伤害致死与后续触发致死），有则整句重放（再全体 %d 伤）；'
                  '伤害走唯一入口 damage.damage_unit；' % value + RECURSION_ASSUMPTION)

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_unit
        gs = actions_.gs
        owner = side_ if side_word == '友方' else ('opp' if side_ == 'self' else 'self')
        budget = begin_event(gs, 'repeat_until_no_death')
        base = {'name': 'repeat_until_no_death', 'value': value, 'target_side': owner,
                'event': 'repeat_until_no_death', 'assumption': assumption}
        passes, killed_total, per_pass = 0, 0, []
        limited = False
        try:
            while True:
                alive = [inst for inst in gs.players[owner].units_on_board()]
                if not alive:
                    break
                if not budget.step():
                    limited = True
                    break
                passes += 1
                snapshot = list(alive)
                for inst in snapshot:                     # 逐个结算：前一个可能已被消灭
                    if getattr(inst, 'zone', None) not in ON_BOARD:
                        continue
                    damage_unit(actions_, inst, value, source='repeat_until_no_death')
                killed = [inst.inst for inst in snapshot
                          if getattr(inst, 'zone', None) not in ON_BOARD]
                killed_total += len(killed)
                per_pass.append({'pass': passes, 'targets': len(snapshot),
                                 'killed': killed})
                if not killed:
                    break
        finally:
            end_event(gs, 'repeat_until_no_death')
        return dict(base, ok=True, passes=passes, killed=killed_total,
                    per_pass=per_pass, limited=limited,
                    reason='递归护栏：本事件已达上限 %d 次' % MAX_RECURSION if limited else None)

    return {'name': 'repeat_until_no_death', 'run': run, 'value': value,
            'target_side': side_word, 'requires_target': False, 'assumption': assumption}


# ── R60c：kokuras 亡计「使其获得此效果」可无限继承 ────────────────────
def plan_deathrattle_inherit(text, limit=None):
    """「亡计：若是<敌方>回合，随机将 N 个<日本>陆军加入支援阵线，使其获得此效果。」

    返回 `{'name','run','trigger','faction','classes','turn_side','assumption'}`；
    形状不符（阵营词没有卡池字段等）返回 `None`。
    `run(actions, side, dying=<死亡实例>)`：条件＝当前是**该阵营视角的敌方回合**；
    随机取卡池里同阵营、同兵种类的单位；落支援阵线第一个空格；给新实例挂
    「获得此效果」标记（它死亡时可再次触发 ⇒ 无限继承）。
    """
    match = _DEATHRATTLE_INHERIT_RE.match((text or '').strip())
    if match is None:
        return None
    faction = _faction_key(match.group('faction'))
    if faction is None:                         # 阵营词没有卡池字段 ⇒ 整条拒绝（不猜）
        return None
    count = int(match.group('count'))
    classes = _LAND_CLASSES[match.group('cls')]
    turn_side = match.group('turn_side')
    assumption = ('R60c：**可以无限继承**——加入的单位获得同样亡计（标记写入 '
                  'gs.recursive_ref_granted，读取入口 has_granted_effect），其死亡时可再生成；'
                  '触发条件沿用「若是%s回合」（相对**亡计持有者**）；随机＝引擎种子化 RNG'
                  '（random_ops.effect_rng，裁定 R2 同种子可复现），候选＝卡池里 faction=%s、'
                  '兵种∈%s 的**单位**（含非 collectible 形态，未核实）；落点＝支援阵线第一个空格，'
                  '已满 ⇒ 不加入（PLAYER-043 同口径）、零改动并如实回报；不发 deploy 事件、'
                  '只记 deployed_turn＝当前回合。' % (turn_side, faction, list(classes))
                  + RECURSION_ASSUMPTION)

    def run(actions_, side_, dying=None, target=None, **_ignored):
        from random_ops import effect_rng
        gs = actions_.gs
        # 亡计属于**持有者**：有 dying 实例时以它的 owner 为准（否则用调用方给的 side）
        owner_side = getattr(dying, 'owner', None) or side_
        budget = begin_event(gs, 'deathrattle_inherit')
        base = {'name': 'deathrattle_inherit', 'trigger': 'deathrattle',
                'faction': faction, 'classes': list(classes), 'turn_side': turn_side,
                'owner_side': owner_side, 'assumption': assumption}
        try:
            expected_active = owner_side if turn_side == '友方' else (
                'opp' if owner_side == 'self' else 'self')
            if getattr(gs, 'active', None) != expected_active:
                return dict(base, ok=True, fired=False, added=[],
                            reason='不是%s回合（零改动）' % turn_side)
            player = gs.players[owner_side]
            if player.free_slots(SUPPORT) <= 0:
                return dict(base, ok=True, fired=False, added=[],
                            reason='支援阵线已满：不加入（PLAYER-043，零改动）')
            pool = []
            for card_id in sorted(gs.facts.catalog.cards):
                row = gs.facts.get(card_id)
                if row.get('faction') != faction:
                    continue
                if row.get('type') not in classes:
                    continue
                pool.append(card_id)
            if not pool:
                return dict(base, ok=False, fired=False, added=[],
                            reason='卡池里没有 faction=%s 的该类单位（不猜）' % faction)
            made = []
            for _ in range(count):
                if player.free_slots(SUPPORT) <= 0:
                    break
                if not budget.step():
                    return dict(base, ok=True, fired=bool(made), added=made, limited=True,
                                reason='递归护栏：本事件已达上限 %d 次' % MAX_RECURSION)
                chosen = effect_rng(actions_).choose(pool)
                inst = gs.new_instance(chosen, owner_side, SUPPORT)
                slot = player.place(inst, SUPPORT)
                if slot is None:                 # 预检后不可达；真出现就如实报错
                    raise AssertionError('预检过的支援阵线空格位已被占用')
                inst.deployed_turn = gs.turn
                from actions import Mutation
                actions_.mutations.append(Mutation('deathrattle_inherit', inst,
                                                   by=owner_side, card_id=chosen, slot=slot,
                                                   grant=SELF_EFFECT_TEXT))
                gs.log.append(('deathrattle_inherit', owner_side, inst.inst, chosen, slot))
                grant_effect(gs, inst, SELF_EFFECT_TEXT)
                made.append(inst.inst)
            return dict(base, ok=True, fired=bool(made), added=made, card_id=chosen
                        if made else None, count=len(made))
        finally:
            end_event(gs, 'deathrattle_inherit')

    return {'name': 'deathrattle_inherit', 'run': run, 'trigger': 'deathrattle',
            'faction': faction, 'classes': classes, 'turn_side': turn_side,
            'requires_target': False, 'assumption': assumption}


PLANNERS = (plan_self_convert_target, plan_self_effect_grant,
            plan_repeat_until_no_death, plan_deathrattle_inherit)


def plan(text):
    """依次尝试四个规划器，返回第一个非 None 的计划（供 Lead 的接入点直接调用）。"""
    for planner in PLANNERS:
        planned = planner(text)
        if planned is not None:
            return planned
    return None
