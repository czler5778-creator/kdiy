"""L2 火力分配：一轮内多单位攻击同一目标／分别攻击，直到目标被消灭或攻击者耗尽。

官方依据：
- 每个单位各自行动（攻击也是一次行动），因此火力分配＝**把多个单位的攻击编排到一个目标序列**；
- 目标在结算中途被消灭时，后续分配给它的攻击**应重新指向**（本层默认"跳过并报告"，不自动改派，
  因为自动改派会替玩家做决策）；
- 对空（战斗机）与守护／烟幕的合法性由 `targeting` 判定，不合法抛"不可判定"。
"""
from sources import OFFICIAL, Sourced

SOURCE_FIRE_ALLOCATION = Sourced(
    '火力分配＝多单位按顺序攻击；目标中途被消灭时默认跳过并如实报告，不自动改派（避免替玩家决策）',
    OFFICIAL, '项目规则手册·攻击流程；本项目口径：不自动改派')

MAX_ATTACKERS = 8


class FirePlan:
    def __init__(self, combat):
        self.combat = combat
        self.gs = combat.gs

    def allocate(self, side, attackers, target=None, face=False):
        """把 `attackers` 按顺序攻击同一目标（target=None 且 face=True 时打总部）。"""
        rounds = []
        for attacker in attackers[:MAX_ATTACKERS]:
            if attacker not in self.gs.players[side].units_on_board():
                rounds.append({'attacker': getattr(attacker, 'inst', None),
                               'ok': False, 'reason': '攻击者已不在场上（跳过）'})
                continue
            if not face and target is not None:
                if target not in self.gs.players['opp' if side == 'self' else 'self'].units_on_board():
                    rounds.append({'attacker': attacker.inst, 'ok': False,
                                   'reason': '目标已被消灭，本次攻击跳过（不自动改派）'})
                    continue
            try:
                result = self.combat.attack(side, attacker, target=target, face=face)
            except Exception as error:  # noqa: BLE001 — 合法性错误要如实报告
                rounds.append({'attacker': attacker.inst, 'ok': False,
                               'reason': '%s: %s' % (type(error).__name__, str(error)[:120])})
                continue
            rounds.append({'attacker': attacker.inst, 'ok': result['ok'],
                           'damage': result.get('damage'),
                           'damage_dealt': result.get('damage_dealt'),
                           'counter': result.get('counter')})
        total = sum(r.get('damage_dealt') or r.get('damage') or 0 for r in rounds if r.get('ok'))
        return {'rounds': rounds, 'attackers_used': sum(1 for r in rounds if r.get('ok')),
                'total_damage': total, 'skipped': [r for r in rounds if not r.get('ok')],
                'note': '目标中途被消灭时跳过，不自动改派（避免替玩家决策）',
                'source': SOURCE_FIRE_ALLOCATION.as_dict()}
