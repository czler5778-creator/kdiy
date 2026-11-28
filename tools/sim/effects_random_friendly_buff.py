"""随机友方增益执行器（W-02 余量，轮 141）。

背景：`island_hopping`「使敌方总部获得：“每回合，累计受到的伤害不小于 3 时，随机使 1 个友方单位
获得 +2+2。”」的内层是**随机选靶**增益；轮 121 因"阈值触发没有目标槽"把整卡降级为未接线，
恢复条件写的就是"随机友方增益执行器"。本层补这个执行器：

  · `plan_inner(text)`：识别「随机使 N 个友方单位获得 +A+A」形状（只认 N=1 的实测形状，其余拒绝）；
  · `apply(actions, side, plan)`：从**持有该能力一方**的场上友方单位中均匀随机选 N 个，+A/+A；
    空场 ⇒ 零改动 `ok=True, applied=0`（如实记录，不算失败）。

随机源＝引擎种子化 RNG（`random_ops.effect_rng`，裁定 R2 同口径，同种子可复现）。
"""
import re

PLAN_RE = re.compile(r'^随机使\s*(?P<count>\d+)\s*个友方单位获得\s*\+\s*(?P<a>\d+)\s*\+\s*(?P<d>\d+)$')

ASSUMPTION = ('从**持有该能力一方**的场上友方单位中均匀随机选取（引擎种子化 RNG，同种子可复现）；'
              '空场时零改动（如实记为 applied=0）；"随机使 1 个"只按单目标实现（多目标形状本轮不猜）')


def plan_inner(text):
    match = PLAN_RE.match((text or '').strip().rstrip('。'))
    if match is None or int(match.group('count')) != 1:
        return None
    return {'kind': 'random_friendly_buff',
            'attack': int(match.group('a')), 'defense': int(match.group('d')),
            'assumption': ASSUMPTION}


def apply(actions, side, plan):
    """给持有者一方的场上友方单位随机 1 个 +A/+A；返回可核对读数。"""
    gs = actions.gs
    units = list(gs.players[side].units_on_board())
    if not units:
        gs.log.append(('hq_random_friendly_buff_no_targets', side))
        return {'ok': True, 'applied': 0, 'reason': '持有方场上没有友方单位（零改动）'}
    import random_ops
    chosen = random_ops.effect_rng(actions).choose(units)
    attack = int(plan.get('attack', 0))
    defense = int(plan.get('defense', 0))
    chosen.attack_delta += attack
    chosen.defense_delta += defense
    from actions import Mutation
    actions.mutations.append(Mutation('stat_delta', chosen, attack=attack,
                                      defense=defense, source='随机友方增益（总部能力）'))
    gs.log.append(('hq_random_friendly_buff', side, chosen.inst, attack, defense))
    return {'ok': True, 'applied': 1, 'target': chosen.inst,
            'attack': attack, 'defense': defense, 'assumption': ASSUMPTION}
