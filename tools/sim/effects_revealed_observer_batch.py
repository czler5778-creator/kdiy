"""**明牌观察者 + 突击队批**（ITEM-0091，goal 轮 166；依据所有者裁定 R41/R42）。

两张卡（此前 unmatched / 已如实拒绝）：
  · `lysander_pl`「敌方使用明牌时，对其总部造成 1 点伤害。」（EN: "When an enemy plays a revealed card,
    deal 1 damage to their HQ."）——**被动触发观察者**：按 R41 不选靶（对象＝使用方总部，确定性）；
    挂在既有"一张牌被使用后"的派发点（`used_card_face.main_hook`，`actions.play_order/deploy` 已调用，
    因此**不需要改 actions.py**）；"明牌"判定用 `revealed_state.is_revealed`（R42 的状态账本）。
  · `infiltrate`「每个友方突击队随机对 1 个敌方目标造成等同于敌方明牌数的伤害。」
    （EN: "Each friendly Commando deals damage equal to the number of enemy revealed cards to a random enemy target."）
    ——「突击队」依据：`card_word_filters` 的 `突击队`（R26 括注的 6 张 `*_commando`）；
    「随机敌方目标」＝引擎 RNG（可同种子复现），伤害＝敌方明牌数（`revealed_state.count`）。
    此前在 `effects_word_filtered_batch.REFUSED` 中"如实拒绝"，本轮转正（从清单移出并注明去向）。
"""
import re

from effect_registry import declare_priority, pattern

import card_word_filters
import random_ops
import revealed_state
import revealed_intel_bridge as bridge

declare_priority(('infiltrate_commando_revealed_damage',))

LYSANDER_RE = re.compile(
    r'^敌方使用明牌时[，,]\s*对其总部造成 *(?P<amount>\d+) *点伤害 *。?$')
INFILTRATE_RE = re.compile(
    r'^每个友方突击队随机对 *1 *个敌方目标造成等同于敌方明牌数的伤害 *。?$')

ASSUMPTION = ('「明牌」用 revealed_state 账本（R42）；观察者对象＝**使用明牌那一方**的总部（确定性，R41 不选靶）；'
              '「突击队」用 card_word_filters（R26 的 6 张 *_commando）；随机目标用引擎 RNG（同种子可复现）')


def lysander_plan(text):
    """观察者面：`{'amount': N}` 或 None。"""
    match = LYSANDER_RE.match((text or '').strip())
    if match is None:
        return None
    return {'amount': int(match.group('amount'))}


def observer_hook(actions, side, played):
    """`side` 刚使用了 `played`；检查**对手**场上的"敌方使用明牌"观察者并结算。返回回执列表。"""
    gs = actions.gs
    other = 'opp' if side == 'self' else 'self'
    receipts = []
    revealed = bridge.was_revealed_when_played(gs, side, played)
    for inst in gs.players[other].units_on_board():
        plan_ = lysander_plan(gs.facts.effective_text(inst) or '')
        if plan_ is None:
            continue
        if not revealed:
            receipts.append({'card_id': inst.card_id, 'source': inst.inst, 'skipped': 'not_revealed'})
            continue
        from damage import damage_hq
        result = damage_hq(actions, side, plan_['amount'], source='明牌观察者')
        gs.log.append(('revealed_observer_fired', inst.inst, played.card_id, plan_['amount']))
        receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                         'template': 'revealed_play_observer', 'templates': ['revealed_play_observer'],
                         'damaged_hq': side, 'amount': plan_['amount'], 'result': result,
                         'assumption': ASSUMPTION})
    return receipts


@pattern('infiltrate_commando_revealed_damage')
def _infiltrate(actions, side, text, card_id):
    if INFILTRATE_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_hq, damage_unit
        gs = actions_.gs
        commandos = [inst for inst in gs.players[side_].units_on_board()
                     if card_word_filters.matches_word(gs.facts, inst, '突击队') is True]
        if not commandos:
            return {'ok': False, 'reason': '没有友方突击队（该牌无目标）'}
        enemy = 'opp' if side_ == 'self' else 'self'
        amount = bridge.count(gs, enemy)
        pool = list(gs.players[enemy].units_on_board()) + ['HQ']
        rng = random_ops.effect_rng(actions_)
        hits = []
        for unit in commandos:
            chosen = rng.choose(pool)
            if chosen == 'HQ':
                result = damage_hq(actions_, enemy, amount, source='突击队')
                hits.append({'source': unit.inst, 'target': 'HQ', 'amount': amount})
            else:
                result = damage_unit(actions_, chosen, amount, source='突击队')
                hits.append({'source': unit.inst, 'target': chosen.inst, 'amount': amount})
            gs.log.append(('infiltrate_hit', unit.inst, hits[-1]['target'], amount, result))
        return {'ok': True, 'amount': amount, 'hits': hits, 'assumption': ASSUMPTION}

    return {'name': 'infiltrate_commando_revealed_damage', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
