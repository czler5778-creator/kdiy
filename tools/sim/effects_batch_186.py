r"""**轮 186 批：3 张卡**（ITEM-0091；机制族＝"卡组顶海军条件"＋"下一个伤害指令 +1"）。

  · `22nd_marines_vet`「若卡组顶是海军牌，造成双倍伤害。」——**扩展既有** `double_damage_conditional`：
    新增条件种类 `deck_top_naval`（判据唯一来源 `naval_rules.deck_top_is_naval`），
    消费端＝`passives.attacker_multiplier`（已有）。
  · `lovat_scouts`「友方卡组顶的牌算作是海军。」——静态授予（无触发面）：语义在 `naval_rules.static_grant_sources`，
    消费者＝`passives._condition_ok(deck_top_naval)`；走 `card_rule_channels` 的 `deck_top_naval_grant` 通道认账。
  · `imperial_decree`「使本回合下个友方伤害指令造成的伤害 +1。」——模板 `next_damage_order_bonus`：
    登记到 `gs.next_order_damage_bonus`，消费端＝`damage_modifiers.apply`（指令结算期间**一次性**加算并清账）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('next_damage_order_bonus',))
declare_priority(('next_damage_order_bonus',))

DECREE_RE = re.compile(r'^使本回合下个友方伤害指令造成的伤害 *\+1 *。?$')

ASSUMPTION = ('`imperial_decree`：只对**下一个**友方**伤害指令**生效（本回合内）；指令结算期间第一次造成伤害时加 1 并清账；'
              '同一指令的多段伤害只加一次（未核实的官方时序，按"下个指令"字面读）')


@pattern('next_damage_order_bonus')
def _next_damage_order_bonus(actions, side, text, card_id):
    if DECREE_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        ledger = getattr(gs, 'next_order_damage_bonus', None)
        if ledger is None:
            ledger = {}
            gs.next_order_damage_bonus = ledger
        ledger[side_] = int(ledger.get(side_, 0)) + 1
        gs.log.append(('next_damage_order_bonus', side_, ledger[side_]))
        return {'ok': True, 'bonus': ledger[side_], 'assumption': ASSUMPTION}

    return {'name': 'next_damage_order_bonus', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}
