r"""**轮 197 批：3 张"部署：若…"条件型部署效果**（ITEM-0091）。

  · `4th_brigade_nz`「部署：若手牌数小于 3，抽牌直至手牌数为 3。」
  · `14th_brigade_nz`「部署：若从手中最左侧部署，额外获得 1 个指挥点槽。」
    （`grant_cp_slot` 模板**明确拒绝条件句**，故独立模板；"最左侧"由 `Actions.deploy` 写入
    `gs.deploy_context['leftmost']` 供模板读取。）
  · `qf_40mm_mk_iii`「部署：若本回合友方对敌方总部造成过伤害，复制本单位。」
    （需要按回合的总部伤害账本：`turn_ledger.record_hq_damage`／`hq_damage_this_turn`，
    在 `damage.damage_hq` 实际结算后记账；复制＝同卡新实例放入同一阵线。）
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('deploy_fill_hand_to', 'deploy_leftmost_extra_cp_slot',
                  'deploy_copy_self_if_hq_damaged'))
declare_priority(('deploy_fill_hand_to', 'deploy_leftmost_extra_cp_slot',
                  'deploy_copy_self_if_hq_damaged'))

FILL_RE = re.compile(r'^部署 *[：:] *若手牌数小于 *(?P<n>\d+)[，,] *抽牌直至手牌数为 *(?P<m>\d+) *。?$')
LEFTMOST_SLOT_RE = re.compile(r'^部署 *[：:] *若从手中最左侧部署 *[，,] *额外获得 *(?P<n>\d+) *个指挥点槽 *。?$')
COPY_IF_HQ_RE = re.compile(r'^部署 *[：:] *若本回合友方对敌方总部造成过伤害 *[，,] *复制本单位 *。?$')

ASSUMPTION_FILL = ('条件在**部署结算时**读取当前手牌数（不含刚离开手牌的自身）；抽到 n 为止，牌库不足则如实停止')
ASSUMPTION_LEFT = ('"从手中最左侧部署"＝部署调用时该实例是手牌第 1 张（`Actions.deploy` 计算并写入 '
                   '`gs.deploy_context`）；槽位上限沿用 `state.SLOT_HARD_CAP`')
ASSUMPTION_COPY = ('"本回合友方对敌方总部造成过伤害"＝`turn_ledger` 按回合记账的**实际**伤害>0；'
                   '复制＝同卡新实例放入同一阵线（与原单位属性修正无关，记假设）')


def _draw_until(actions_, side_, target_count):
    gs = actions_.gs
    player = gs.players[side_]
    drawn = []
    deck = getattr(actions_, 'deck', None)
    while len(player.hand) < target_count and player.deck:
        if deck is not None:
            result = deck.draw(side_, 1, actions=actions_)
            drawn.extend(result.get('drawn') or [])
        else:
            card = player.deck.pop(0)
            card.zone = 'hand'
            player.hand.append(card)
            drawn.append(getattr(card, 'inst', None))
        actions_.drain_events()
    return drawn


@pattern('deploy_fill_hand_to')
def _deploy_fill_hand_to(actions, side, text, card_id):
    match = FILL_RE.match((text or '').strip())
    if match is None:
        return None
    threshold = int(match.group('n'))
    target = int(match.group('m'))

    def run(actions_, side_, target_inst=None, **_ignored):
        gs = actions_.gs
        hand = gs.players[side_].hand
        if len(hand) >= threshold:
            return {'ok': True, 'drawn': 0, 'reason': '手牌数不小于阈值，零动作',
                    'assumption': ASSUMPTION_FILL}
        drawn = _draw_until(actions_, side_, target)
        gs.log.append(('deploy_fill_hand_to', side_, len(drawn)))
        return {'ok': True, 'drawn': len(drawn), 'assumption': ASSUMPTION_FILL}

    return {'name': 'deploy_fill_hand_to', 'run': run, 'requires_target': False, 'condition_modeled': True,
            'assumption': ASSUMPTION_FILL}


@pattern('deploy_leftmost_extra_cp_slot')
def _deploy_leftmost_extra_cp_slot(actions, side, text, card_id):
    match = LEFTMOST_SLOT_RE.match((text or '').strip())
    if match is None:
        return None
    amount = int(match.group('n'))

    def run(actions_, side_, target_inst=None, **_ignored):
        from state import SLOT_HARD_CAP
        gs = actions_.gs
        leftmost = bool((getattr(gs, 'deploy_context', None) or {}).get('leftmost'))
        if not leftmost:
            return {'ok': True, 'granted': 0, 'reason': '非最左侧部署，零动作',
                    'assumption': ASSUMPTION_LEFT}
        player = gs.players[side_]
        cap = getattr(SLOT_HARD_CAP, 'value', SLOT_HARD_CAP)
        before = player.slots
        player.slots = min(cap, before + amount)
        gs.log.append(('deploy_leftmost_extra_cp_slot', side_, amount, before, player.slots))
        return {'ok': True, 'granted': player.slots - before, 'assumption': ASSUMPTION_LEFT}

    return {'name': 'deploy_leftmost_extra_cp_slot', 'run': run, 'requires_target': False, 'condition_modeled': True,
            'assumption': ASSUMPTION_LEFT}


@pattern('deploy_copy_self_if_hq_damaged')
def _deploy_copy_self_if_hq_damaged(actions, side, text, card_id):
    if COPY_IF_HQ_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target_inst=None, **_ignored):
        import turn_ledger
        gs = actions_.gs
        dealt = turn_ledger.hq_damage_this_turn(gs, side_)
        if dealt <= 0:
            return {'ok': True, 'copied': False, 'reason': '本回合未对敌方总部造成伤害，零动作',
                    'assumption': ASSUMPTION_COPY}
        source = target_inst
        if source is None:
            board = gs.players[side_].units_on_board()
            source = board[-1] if board else None
        if source is None:
            return {'ok': False, 'reason': '找不到要复制的单位'}
        zone = getattr(source, 'zone', 'support')
        copy = gs.new_instance(source.card_id, side_, zone)
        gs.players[side_].place(copy, zone)
        gs.log.append(('deploy_copy_self_if_hq_damaged', side_, source.inst, copy.inst, dealt))
        return {'ok': True, 'copied': True, 'copy': getattr(copy, 'inst', None), 'hq_damage': dealt,
                'assumption': ASSUMPTION_COPY}

    return {'name': 'deploy_copy_self_if_hq_damaged', 'run': run, 'requires_target': False, 'condition_modeled': True,
            'assumption': ASSUMPTION_COPY}
