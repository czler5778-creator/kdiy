"""「敌方回合结束时，若敌方没有部署单位，对其总部造成 4 点伤害」条件型回合结束观察者（W-05 第四批，轮 127）。

真实卡：`fw_190_f9`（战斗机 4/5）「敌方回合结束时，若敌方没有部署单位，对其总部造成 4 点伤害。」

为什么单独一层：`turn_flow.end` ④ 段（模板声明 `needs_turn_end_hook`）对含「若」牌文此前一律 fail-closed
（`condition_modeled` 放行是轮 124 建立的通道）；本卡的条件是**该回合历史**（敌方在刚结束的回合里有没有
部署过单位），需要 `actions.deploy` 的部署账本 `gs.deployed_by_turn` 与 `turn_flow` 记录的
`gs.turn_ended`／`gs.turn_ended_side` 两个口径（两者都是本卡引入/扩展的唯一读取口径）。

assumption：
  · "敌方没有部署单位"＝刚结束的那个**敌方回合内**、敌方阵营通过 `Actions.deploy` 成功部署的**单位部署数为 0**
    （不含"加入战场"类效果；账本只记录部署成功点）；
  · 伤害走 `damage_hq`（受总部减伤等既有机制影响，如实返回）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('turn_end_enemy_no_deploy_hq_damage',)
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

# 句首「敌方回合结束时，」会被 mask_trigger_clauses 掩成等长 〇（7 个）
RE = re.compile(r'^(?:敌方回合结束时|〇{2,20})\s*[，,]\s*'
                r'若敌方没有部署单位\s*[，,]\s*'
                r'对其总部造成\s*(?P<n>\d+)\s*点伤害。?\s*$')

ASSUMPTION = ('"敌方没有部署单位"＝刚结束的敌方回合内、敌方通过 Actions.deploy 成功部署的单位数为 0'
              '（不含"加入战场"类效果）；伤害走 damage_hq，受既有总部减伤机制影响')


def _ended_side(gs):
    side = getattr(gs, 'turn_ended_side', None)
    if side not in ('self', 'opp'):
        return None
    return side


def _no_enemy_deploy(gs, ended_side):
    ledger = getattr(gs, 'deployed_by_turn', None) or {}
    ended_turn = getattr(gs, 'turn_ended', None)
    if ended_turn is None:
        return None
    return not [row for row in ledger.get(ended_turn, [])
                if row.get('side') == ended_side]


@pattern('turn_end_enemy_no_deploy_hq_damage')
def _turn_end_enemy_no_deploy_hq_damage(actions, side, text, card_id):
    match = RE.match((text or '').strip())
    if match is None:
        return None
    value = int(match.group('n'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        ended_side = _ended_side(gs)
        if ended_side is None:
            return {'ok': False, 'reason': '缺少刚结束回合的阵营口径（gs.turn_ended_side）',
                    'assumption': ASSUMPTION}
        no_deploy = _no_enemy_deploy(gs, ended_side)
        if no_deploy is None:
            return {'ok': False, 'reason': '缺少刚结束回合号（gs.turn_ended）',
                    'assumption': ASSUMPTION}
        if not no_deploy:
            return {'ok': True, 'condition': False, 'skipped': True, 'ended_side': ended_side,
                    'assumption': ASSUMPTION}
        from damage import damage_hq
        actual = damage_hq(actions_, ended_side, value, source='回合结束')
        gs.log.append(('turn_end_enemy_no_deploy_hq_damage', ended_side, value, actual))
        return {'ok': True, 'condition': True, 'ended_side': ended_side,
                'requested': value, 'hq_damage': actual, 'assumption': ASSUMPTION}
    return {'name': 'turn_end_enemy_no_deploy_hq_damage', 'run': run,
            'requires_target': False, 'needs_turn_end_hook': True,
            'trigger_side': 'opp', 'condition_modeled': True,
            'condition': 'enemy_no_deploy_in_ended_turn', 'assumption': ASSUMPTION}
