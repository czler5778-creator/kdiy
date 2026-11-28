# -*- coding: utf-8 -*-
"""**手牌被动族**（轮 280）：「若在手中/手牌中，每次<事件>时，获得 ±N 花费」。

为什么需要账本：这类牌文的触发**发生在手牌里**（不在场上、没有触发头），效果是"每次事件累积
修改这张牌的花费"。既有模板/派发层都接不到；本层用**事件账本**在事件发生时对"当时在手牌里"的
匹配卡累加计数，`auras.cost_delta` 读取计数 × 每次数值。

覆盖（真实卡，逐卡真实流程实测见 test_sim_batch_280）：
  · `4th_guards_rifles`「若在手中，敌方每抽 1 张牌，获得 -1 花费。」
  · `39th_bologna_regiment`「若在手牌中，友方单位被消灭时，获得 +1 花费。」
  · `wellington`「若在手牌中，友方使用指令时，获得 -2 花费。」
  · `sturmbrigade_rhodos`「若在手牌中，每次友方反制触发时，获得 -2 花费。」
  · `mig_3`「触发敌方反制时，若在手牌中，获得 -2 花费。」

口径：只在事件发生时**仍在手牌**的卡累加（之后进/离手不回溯）；事件侧别按牌文"敌方/友方"相对
**持卡方**判定；账本按 `(inst, event)` 存于 `gs.hand_passive_counts`（跨回合持久）。
"""
import re

_OPP_DRAW_RE = re.compile(
    r'^若在(?:手中|手牌中)[，,]\s*敌方每抽\s*(?P<n>\d+)\s*张牌[，,]\s*获得\s*(?P<delta>[+-]\d+)\s*花费。?$')
_FRIENDLY_KILLED_RE = re.compile(
    r'^若在(?:手中|手牌中)[，,]\s*友方单位被消灭时[，,]\s*获得\s*(?P<delta>[+-]\d+)\s*花费。?$')
_FRIENDLY_ORDER_RE = re.compile(
    r'^若在(?:手中|手牌中)[，,]\s*友方使用指令时[，,]\s*获得\s*(?P<delta>[+-]\d+)\s*花费。?$')
_FRIENDLY_COUNTER_RE = re.compile(
    r'^若在(?:手中|手牌中)[，,]\s*每次友方反制触发时[，,]\s*获得\s*(?P<delta>[+-]\d+)\s*花费。?$')
_FRIENDLY_COOP_RE = re.compile(
    r'^若在(?:手中|手牌中)[，,]\s*每次友方使用协力牌[，,]\s*使友方总部获得\s*(?P<delta>[+-]?\d+)\s*防御力。?$')
_ZERO_COST_RE = re.compile(
    r'^若有友方单位被消灭[，,]\s*部署花费为 *0[，,]?\s*直到回合结束。?$')
_ENEMY_COUNTER_RE = re.compile(
    r'^触发敌方反制时[，,]\s*若在(?:手中|手牌中)[，,]\s*获得\s*(?P<delta>[+-]\d+)\s*花费。?$')

ASSUMPTION = ('事件账本只在事件发生时仍在该方手牌中的卡上累加；花费修正按"计数 × 每次数值"持续生效；'
              '事件侧别按持卡方判定（敌方抽牌 / 友方单位被消灭 / 友方使用指令 / 友方反制触发 / 敌方反制触发）。')


def parse(text):
    """牌文 → {'event': key, 'every': n, 'delta': ±N}；不匹配返回 None。"""
    body = (text or '').strip()
    match = _OPP_DRAW_RE.match(body)
    if match:
        return {'event': 'opp_draw', 'every': int(match.group('n')),
                'delta': int(match.group('delta'))}
    match = _FRIENDLY_COOP_RE.match(body)
    if match:
        return {'event': 'friendly_coop_played', 'every': 1,
                'delta': int(match.group('delta')), 'effect': 'hq_defense'}
    for pattern, event in ((_FRIENDLY_KILLED_RE, 'friendly_unit_killed'),
                           (_FRIENDLY_ORDER_RE, 'friendly_order_played'),
                           (_FRIENDLY_COUNTER_RE, 'friendly_counter_triggered'),
                           (_ENEMY_COUNTER_RE, 'enemy_counter_triggered')):
        match = pattern.match(body)
        if match:
            return {'event': event, 'every': 1, 'delta': int(match.group('delta'))}
    return None


def zero_cost_active(gs, inst):
    """`35th_rifle_regiment`：本回合有友方单位被消灭 ⇒ 该牌部署花费为 0（直到回合结束）。"""
    if gs is None or inst is None:
        return False
    if not _ZERO_COST_RE.match(gs.facts.effective_text(inst) or ''):
        return False
    owner = getattr(inst, 'owner', None)
    ledger = getattr(gs, 'dead_by_turn', None) or {}
    return any(entry.get('owner') == owner for entry in ledger.get(getattr(gs, 'turn', -1), []))

def _counts(gs):
    store = getattr(gs, 'hand_passive_counts', None)
    if store is None:
        store = {}
        gs.hand_passive_counts = store
    return store


def _matches(holder, side, spec_event, event):
    """事件侧别归属：holder＝持卡方，side＝事件发生方。"""
    if event == 'opp_draw':                       # side＝抽牌方
        return holder != side
    if event == 'friendly_unit_killed':           # side＝被消灭单位所有者
        return holder == side
    if event == 'friendly_order_played':          # side＝使用指令方
        return holder == side
    if event == 'friendly_coop_played':           # side＝使用协力牌方
        return holder == side
    if event == 'counter_triggered':              # side＝反制拥有方
        if spec_event == 'friendly_counter_triggered':
            return holder == side
        return holder != side
    return False


def note(gs, event, side, amount=1):
    """事件发生：给匹配的**手牌**累加计数。返回被累加的卡号。"""
    facts = gs.facts
    counts = _counts(gs)
    touched = []
    for holder in ('self', 'opp'):
        for card in gs.players[holder].hand:
            spec = parse(facts.effective_text(card) or '')
            if spec is None:
                continue
            if not _matches(holder, side, spec['event'], event):
                continue
            inc = amount if spec['every'] == 1 else amount // spec['every']
            key = '%s|%s' % (card.inst, spec['event'])
            counts[key] = counts.get(key, 0) + inc
            if spec.get('effect') == 'hq_defense':
                gs.players[holder].hq += spec['delta'] * inc
                gs.log.append(('hand_passive_hq', holder, card.inst, spec['delta'] * inc))
            touched.append(card.card_id)
    return touched


def cost_delta(gs, inst):
    """该实例（手牌中）由手牌被动累积的费用修正。"""
    if gs is None or inst is None:
        return 0
    if getattr(inst, 'zone', None) != 'hand':
        return 0
    spec = parse(gs.facts.effective_text(inst) or '')
    if spec is None:
        return 0
    counts = _counts(gs)
    key = '%s|%s' % (getattr(inst, 'inst', None), spec['event'])
    return counts.get(key, 0) * spec['delta'] * spec['every']
