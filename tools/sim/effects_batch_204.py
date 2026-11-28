r"""**轮 204 批：2 张卡**（ITEM-0091；机制族＝"限时效果指令"）。

  · `embargo`「下个回合，敌方失去 2 个指挥点。」
    —— 目标方**下个回合开始时**扣 CP；复用既有 `delayed_destroy.schedule_cp_loss`／
    `resolve_turn_start`（`turn_flow.begin` 在"补满到槽数"之后结算，轮 66 口径）。
    模板名以 `timed_` 前缀 ⇒ 复用 `trigger_known` 的限时窗口归类。
  · `km_tirpitz`「对敌方总部造成 4 点伤害。下个敌方回合中，敌方无法部署单位。」
    —— 两段效果**一条模板**执行：立即 4 点总部伤害 ＋ 登记 `no_deploy` 限时限制
    （消费点＝`Actions.deploy` 既有守卫）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('timed_enemy_cp_loss_next_turn', 'timed_damage_hq_and_no_deploy'))
declare_priority(('timed_enemy_cp_loss_next_turn', 'timed_damage_hq_and_no_deploy'))

EMBARGO_RE = re.compile(r'^下个回合 *[，,]\s*敌方失去 *(?P<n>\d+) *个指挥点 *。?$')
TIRPITZ_RE = re.compile(
    r'^对敌方总部造成 *(?P<d>\d+) *点伤害 *。\s*下个敌方回合中 *[，,]\s*敌方无法部署单位 *。?$')

ASSUMPTION = ('`embargo`：窗口＝**敌方下一个回合开始时**（`delayed_destroy` 既有口径：补满到槽数之后扣除，'
              '登记回合之后的目标方回合结算）；`km_tirpitz`：4 点总部伤害即时结算，`no_deploy` 窗口沿用 '
              '`timed_restriction` 既有口径（登记回合之后的目标方回合，回合结束到期）；两段效果同一模板，避免半执行')


def _enemy(side):
    return 'opp' if side == 'self' else 'self'


@pattern('timed_enemy_cp_loss_next_turn')
def _timed_enemy_cp_loss_next_turn(actions, side, text, card_id):
    match = EMBARGO_RE.match((text or '').strip())
    if match is None:
        return None
    amount = int(match.group('n'))

    def run(actions_, side_, target=None, **_ignored):
        import delayed_destroy
        entry = delayed_destroy.schedule_cp_loss(actions_, _enemy(side_), amount)
        actions_.gs.log.append(('embargo_scheduled', side_, _enemy(side_), amount))
        return {'ok': True, 'scheduled': entry, 'amount': amount,
                'target_side': _enemy(side_), 'assumption': ASSUMPTION}

    return {'name': 'timed_enemy_cp_loss_next_turn', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('timed_damage_hq_and_no_deploy')
def _timed_damage_hq_and_no_deploy(actions, side, text, card_id):
    match = TIRPITZ_RE.match((text or '').strip())
    if match is None:
        return None
    damage_amount = int(match.group('d'))

    def run(actions_, side_, target=None, **_ignored):
        import damage
        import timed_restriction
        enemy = _enemy(side_)
        dealt = damage.damage_hq(actions_, enemy, damage_amount, source='km_tirpitz')
        entry = timed_restriction.add(actions_, side_, {'no_deploy': True})
        actions_.gs.log.append(('km_tirpitz_resolved', side_, dealt, bool(entry)))
        return {'ok': True, 'hq_damage': dealt, 'timed_restriction': entry,
                'assumption': ASSUMPTION}

    return {'name': 'timed_damage_hq_and_no_deploy', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
