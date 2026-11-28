r"""**轮 183 批：1 张模板卡 ＋ 2 张静态部署门通道卡**（ITEM-0091）。

  · `sustained_pressure`「对 1 个单位造成等同于本回合单位行动花费的指挥点数的伤害。」
    —— 模板 `sustained_pressure_damage`：伤害＝`turn_ledger.act_cost_this_turn(gs, side)`（本回合实际行动扣费合计）。
  · `13e_dragons`／`152e_rgiment` —— **静态部署门**（无触发面，不走模板）：语义在 `deploy_gate`，
    消费点＝`Actions.deploy` 入口守卫；由 `card_rule_channels` 认账。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('sustained_pressure_damage',))
declare_priority(('sustained_pressure_damage',))

SUSTAINED_RE = re.compile(
    r'^对 *1 *个单位造成等同于本回合单位行动花费的指挥点数的伤害 *。?$')

ASSUMPTION = ('`sustained_pressure`：行动花费按 `Actions.act` 的**实际扣费**累加（含光环修正，本回合归零）；'
              '若本回合尚未行动则伤害为 0（如实结算，不拒发）')


@pattern('sustained_pressure_damage')
def _sustained_pressure(actions, side, text, card_id):
    if SUSTAINED_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_unit
        import turn_ledger
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个单位（未给 target）'}
        amount = turn_ledger.act_cost_this_turn(gs, side_)
        result = damage_unit(actions_, target, amount, source='sustained_pressure')
        gs.log.append(('sustained_pressure', side_, amount, getattr(target, 'inst', None)))
        return {'ok': True, 'target': getattr(target, 'inst', None), 'amount': amount,
                'result': result, 'assumption': ASSUMPTION}

    return {'name': 'sustained_pressure_damage', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
