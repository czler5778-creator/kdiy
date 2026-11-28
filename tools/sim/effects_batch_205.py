r"""**轮 205 批：2 张卡**（ITEM-0091；机制族＝"限时效果"剩余两张）。

  · `raid`「下个敌方回合中，敌方手牌具有 +2 花费。」
    —— 数值型限时限制 `hand_cost_plus`：`timed_restriction.add_to(target, {'hand_cost_plus': True}, amounts=...)`，
    消费点＝`Actions.play_order` 的费用计算（扣费前 +N）。
  · `reichsbank`「下个友方回合，获得 5 个指挥点，无法使用指令。」
    —— 两段：`delayed_destroy.schedule_cp_gain`（下个**自己**回合开始补满后 +5 CP）＋
    `timed_restriction.add_to(self, {'no_orders': True})`（下个自己回合禁指令，消费点＝`play_order` 既有 no_orders 守卫）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('timed_enemy_hand_cost_plus', 'timed_reichsbank_next_turn'))
declare_priority(('timed_enemy_hand_cost_plus', 'timed_reichsbank_next_turn'))

RAID_RE = re.compile(r'^下个敌方回合中 *[，,]\s*敌方手牌具有 *\+(?P<n>\d+) *花费 *。?$')
REICHSBANK_RE = re.compile(
    r'^下个友方回合 *[，,]\s*获得 *(?P<cp>\d+) *个指挥点 *[，,]\s*无法使用指令 *。?$')

ASSUMPTION = ('`raid`：窗口沿用 `timed_restriction`（登记回合之后的敌方回合）；数值型 flag 用 `amount()` 读取，'
              '加费在扣费前结算（与实际付费一致）；`reichsbank`：CP 在**下个自己回合开始、补满到槽数之后**加，'
              '"无法使用指令"同时同窗口（登记方自己的下个回合），两段同一模板执行避免半执行')


@pattern('timed_enemy_hand_cost_plus')
def _timed_enemy_hand_cost_plus(actions, side, text, card_id):
    match = RAID_RE.match((text or '').strip())
    if match is None:
        return None
    amount = int(match.group('n'))

    def run(actions_, side_, target=None, **_ignored):
        import timed_restriction
        enemy = 'opp' if side_ == 'self' else 'self'
        entry = timed_restriction.add_to(actions_, enemy, {'hand_cost_plus': True},
                                        amounts={'hand_cost_plus': amount})
        actions_.gs.log.append(('raid_scheduled', side_, enemy, amount))
        return {'ok': True, 'target_side': enemy, 'amount': amount,
                'scheduled_turn': entry['scheduled_turn'], 'assumption': ASSUMPTION}

    return {'name': 'timed_enemy_hand_cost_plus', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('timed_reichsbank_next_turn')
def _timed_reichsbank_next_turn(actions, side, text, card_id):
    match = REICHSBANK_RE.match((text or '').strip())
    if match is None:
        return None
    cp_amount = int(match.group('cp'))

    def run(actions_, side_, target=None, **_ignored):
        import delayed_destroy
        import timed_restriction
        gain = delayed_destroy.schedule_cp_gain(actions_, side_, cp_amount)
        entry = timed_restriction.add_to(actions_, side_, {'no_orders': True})
        actions_.gs.log.append(('reichsbank_scheduled', side_, cp_amount))
        return {'ok': True, 'cp_gain': cp_amount, 'cp_entry': gain,
                'no_orders_entry': entry, 'assumption': ASSUMPTION}

    return {'name': 'timed_reichsbank_next_turn', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
