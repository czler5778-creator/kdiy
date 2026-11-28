"""Conservative move-scene scope; no attack or arbitrary unit claims."""
from machine_turn_support import supported_turn_card, TURN_NEUTRAL_ATTRIBUTES
from event_program import ACTION_REFUND_TEXT


def supported_move_card(facts, cid):
    # 轮 322：牌文**静态禁止行动**（「无法攻击或移动。」）的卡不属于可移动集合——
    # 该句在引擎里已有消费者（movement.move / combat.attack），不再是'未接线'。
    try:
        if (facts.get(cid).get('effect') or '').strip().startswith('无法攻击或移动'):
            return False
    except Exception:                                # noqa: BLE001
        pass
    if supported_turn_card(facts, cid):
        return True
    row = facts.get(cid)
    attrs = facts.raw_attributes.get(cid, [])
    if row['type'] not in ('infantry','tank'):
        return False
    extras = [a for a in attrs if a not in TURN_NEUTRAL_ATTRIBUTES and not a.startswith('VeteranOf:')]
    if cid == '182_landwehr_vet':
        return row['effect'] == ACTION_REFUND_TEXT and not extras
    if cid == '102_grenadier':
        return (row['effect'] == '行动后，升为老兵。'
                and extras == ['BecomesVeteran:102_grenadier_vet']
                and facts.get('102_grenadier_vet')['effect'] == ''
                and supported_turn_card(facts, '102_grenadier_vet'))
    return False


def unsupported_move_board(gs):
    return [i.inst for p in gs.players.values() for i in p.units_on_board()
            if not supported_move_card(gs.facts,i.card_id)]
