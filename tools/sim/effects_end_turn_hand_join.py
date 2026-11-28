"""**敌方回合结束：从手牌按指挥点条件加入战场**（ITEM-0091，goal 轮 173；依据所有者裁定 **R43**）。

裁定原文：「3。采用与遥远的桥相同的加入机制」
牌面：`ki61ii_tony`（fighter，cost 6，blitz）「敌方回合结束时，花费友方剩余的 7 个指挥点加入战场。」
（EN 缺；按中文牌面实现。）

与"遥远的桥"的关系：两者都是**敌方回合结束时触发、把一张牌加入战场**的**同一套派发时机**；
但 `a_bridge_too_far` 是**反制牌**（`counter_activated` 手牌，`TurnFlow.end` 的反制循环分支），
`ki61ii_tony` 是**单位牌**，不进反制循环 ⇒ 本层在反制循环**之后**补一段"手牌加入"派发。

口径（写进 ASSUMPTION，未核实项）：
  · 触发时机＝**敌方回合结束时**（`TurnFlow.end(ended_side)` 中，卡主＝`ended_side` 的对手）；
  · 费用＝**花费 7 个指挥点**（从卡主剩余指挥点扣；不足 7 ⇒ 不加入、不扣费，留在手牌）；
  · 落点＝**支援阵线**（若满 ⇒ 不加入、不扣费，留在手牌）；加入后视为本回合已部署
    （该卡自带 blitz，闪击允许当回合行动——与既有部署口径一致）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

from facts import SUPPORT

declare_combined(('end_turn_hand_join',))
declare_priority(('end_turn_hand_join',))

JOIN_RE = re.compile(
    # 触发从句会被 `effect_lang._matches` 掩成「〇〇〇…」⇒ 必须同时接受掩码形（152/154/168 的同一教训）
    r'^(?:敌方回合结束时|〇+)\s*[，,]\s*花费友方剩余的 *(?P<cost>\d+) *个指挥点加入战场 *。?$')

ASSUMPTION = ('R43：与"遥远的桥"同一派发时机（敌方回合结束时加入战场），但本卡是单位牌、走"手牌加入"分支；'
              '花费 N 点指挥点（不足不加入不扣费）；落点支援阵线（满则不加入不扣费）；加入后按本回合已部署处理')


def plan(text):
    match = JOIN_RE.match((text or '').strip())
    if match is None:
        return None
    return {'cost': int(match.group('cost'))}


def _join(actions, owner_side, card):
    """把 `card`（手牌实例）按条件加入支援阵线；返回结果 dict。"""
    gs = actions.gs
    owner = gs.players[owner_side]
    info = plan(gs.facts.effective_text(card) or '')
    if info is None:
        return {'ok': False, 'reason': '牌文不是"敌方回合结束加入"形状'}
    if card not in owner.hand:
        return {'ok': False, 'reason': '不在手牌'}
    if int(owner.command_points) < info['cost']:
        return {'ok': False, 'reason': '指挥点不足（需要 %d，现有 %d）' % (info['cost'], owner.command_points)}
    if owner.free_slots(SUPPORT) <= 0:
        return {'ok': False, 'reason': '支援阵线已满'}
    owner.command_points = int(owner.command_points) - info['cost']
    made = gs.new_instance(card.card_id, owner_side, SUPPORT)
    owner.hand.remove(card)
    owner.place(made, SUPPORT)
    made.deployed_turn = gs.turn
    gs.log.append(('end_turn_hand_join', owner_side, made.inst, info['cost']))
    return {'ok': True, 'joined': made.inst, 'paid': info['cost'],
            'command_points': int(owner.command_points), 'assumption': ASSUMPTION}


def resolve(actions, ended_side):
    """`TurnFlow.end(ended_side)` 调用：扫描**卡主**（ended_side 的对手）手牌，按条件逐个加入。"""
    gs = actions.gs
    owner_side = 'opp' if ended_side == 'self' else 'self'
    owner = gs.players[owner_side]
    rows = []
    for card in list(owner.hand):
        if plan(gs.facts.effective_text(card) or '') is None:
            continue
        rows.append({'card_id': card.card_id, 'result': _join(actions, owner_side, card)})
    return rows


@pattern('end_turn_hand_join')
def _end_turn_hand_join(actions, side, text, card_id):
    info = plan(text)
    if info is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定手牌中的本单位实例（未给 target）'}
        return _join(actions_, getattr(target, 'owner', side_), target)

    return {'name': 'end_turn_hand_join', 'cost': info['cost'], 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
