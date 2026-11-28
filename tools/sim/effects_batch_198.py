r"""**轮 198 批：2 张卡**（ITEM-0091；机制族＝"部署条件/部署尾部句"）。

  · `304_panzergrenadier`「部署：本回合，若此前敌方总部受到过伤害，获得 +2+2。」
    **现状缺陷**：整句被通用模板编译成 `self_buff`（**无条件** +2+2）⇒ 半执行；
    本轮由条件模板接管：读 `turn_ledger.hq_damage_this_turn(gs, side)`（本轮 197 建的账本），
    >0 才 +2+2，否则零动作。
  · `7th_brigade`「没有手牌时，升为老兵。部署：弃掉最左侧手牌。」
    **现状缺陷**：牌文不以「部署：」开头 ⇒ 通用 `DeployEffectRule` 不匹配，部署句**不可达**；
    本轮加一条**窄部署规则**（`DeployTailDiscardLeftmostRule`）在通用执行器**之前**接管该形状。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('deploy_buff_if_enemy_hq_damaged',))
declare_priority(('deploy_buff_if_enemy_hq_damaged',))

BUFF_IF_HQ_RE = re.compile(
    r'^部署 *[：:] *本回合 *[，,] *若此前敌方总部受到过伤害 *[，,] *获得 *\+2\+2 *。?$')

ASSUMPTION = ('"本回合此前敌方总部受到过伤害"＝`turn_ledger.hq_damage_this_turn(gs, 本方)`>0'
              '（按 gs.turn 归零；记账点在 `damage.damage_hq` 实际结算后）')

TAIL_DISCARD_TEXT = '部署：弃掉最左侧手牌。'


@pattern('deploy_buff_if_enemy_hq_damaged')
def _deploy_buff_if_enemy_hq_damaged(actions, side, text, card_id):
    if BUFF_IF_HQ_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target_inst=None, **_ignored):
        import turn_ledger
        gs = actions_.gs
        dealt = turn_ledger.hq_damage_this_turn(gs, side_)
        if dealt <= 0:
            return {'ok': True, 'applied': 0, 'reason': '此前敌方总部未受伤，零动作',
                    'assumption': ASSUMPTION}
        board = gs.players[side_].units_on_board()
        self_inst = target_inst or (board[-1] if board else None)
        if self_inst is None:
            return {'ok': False, 'reason': '找不到刚部署的单位'}
        self_inst.attack_delta += 2
        self_inst.defense_delta += 2
        gs.log.append(('deploy_buff_if_enemy_hq_damaged', side_, getattr(self_inst, 'inst', None), dealt))
        return {'ok': True, 'applied': 2, 'hq_damage': dealt, 'assumption': ASSUMPTION}

    return {'name': 'deploy_buff_if_enemy_hq_damaged', 'run': run,
            'requires_target': False, 'condition_modeled': True, 'assumption': ASSUMPTION}


class DeployTailDiscardLeftmostRule:
    """「…。部署：弃掉最左侧手牌。」——部署句不在句首的窄规则（通用执行器按前缀匹配接不到）。

    只在牌文**含**该部署句时接管；执行＝把该方最左侧手牌弃入弃牌堆（官方"弃掉"不触发弃牌事件；
    本层不写 `gs.log`，避免改变公共日志序列）。
    """

    kind = 'deploy'
    basis = '牌文原文'

    def matches(self, gs, event):
        inst = event.inst
        if inst is None:
            return False
        return TAIL_DISCARD_TEXT in (gs.facts.effective_text(inst) or '')

    def apply(self, actions, event):
        # 部署规则的 apply 必须返回**可迭代事件**（Actions.drain_events 逐条入队）；
        # 读数写入 gs.deploy_triggers（与 DeployEffectRule 同口径），返回空元组。
        inst = event.inst
        gs = actions.gs
        player = gs.players[inst.owner]
        record = {'source': getattr(inst, 'inst', None), 'card_id': inst.card_id,
                  'template': 'deploy_tail_discard_leftmost_hand', 'result': None}
        if not player.hand:
            record['result'] = {'ok': True, 'discarded': None, 'reason': '没有手牌，零动作'}
        else:
            card = player.hand.pop(0)
            card.zone = 'discard'
            player.discard.append(card)
            record['result'] = {'ok': True, 'discarded': getattr(card, 'inst', None),
                                'card_id': card.card_id}
        produced = getattr(gs, 'deploy_triggers', None)
        if produced is None:
            produced = []
            gs.deploy_triggers = produced
        produced.append(record)
        return ()
