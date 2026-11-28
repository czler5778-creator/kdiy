"""L1 度量层：state hash、循环检测、迭代次数、每轮伤害、断链点。

这层是"别再拍脑袋说 9 次"的机制保证：结论只能来自实际执行出的状态序列。
"""
import hashlib
import json


def state_fingerprint(gs, use_instances=True):
    """状态的稳定指纹。

    默认用**实例身份**：循环里 #2 与 #3 互换是**不同的状态**（牌在物理上换了位置），
    只有真正回到同一实例布局才算环。若按卡名多重集，会把"仍在轮换"误判成"回到原状"，
    从而错误地报"循环结束"——这是"别4 循环"的典型陷阱。
    """
    def cell(inst):
        if inst is None:
            return None
        key = inst.inst if use_instances else inst.card_id
        return (key, sorted(inst.protect_flags))
    blob = {
        'turn': gs.turn, 'active': gs.active,
        'players': {
            side: {
                'cp': p.command_points, 'slots': p.slots, 'hq': p.hq,
                'support': [cell(i) for i in p.support],
                'frontline': [cell(i) for i in p.frontline],
                'hand': sorted((i.inst if use_instances else i.card_id) for i in p.hand),
                'deck': sorted((i.inst if use_instances else i.card_id) for i in p.deck),
                'discard': sorted((i.inst if use_instances else i.card_id) for i in p.discard),
            } for side, p in gs.players.items()
        },
    }
    return hashlib.sha256(json.dumps(blob, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()[:16]


class Trace:
    def __init__(self, max_iter):
        self.max_iter = max_iter
        self.steps = []
        self.seen = {}
        self.loop_at = None
        self.stopped_by = None

    def record(self, index, fingerprint, note=''):
        self.seen.setdefault(fingerprint, index)
        self.steps.append({'index': index, 'fingerprint': fingerprint, 'note': note})

    def summary(self):
        return {'iterations': len(self.steps) - 1, 'steps_recorded': len(self.steps),
                'loop_at': self.loop_at, 'stopped_by': self.stopped_by,
                'note': 'MAX_ITER 是安全阀：stopped_by="max_iter" 表示**未证明**循环有限，'
                        '不得当作"循环已结束"'}


def run_action_loop(actions, side, inst, max_iter=200):
    """反复让同一个单位"行动"，每次记录：行动费／回蓝／净变化／指挥点余额。

    这是"行动回蓝"型引擎（虎王坦克）的可执行判定：若每轮净收益 ≥ 0，
    行动就能在同一回合内反复进行（只受回合时限约束）。
    """
    gs = actions.gs
    player = gs.players[side]
    trace = Trace(max_iter)
    trace.record(0, state_fingerprint(gs), 'start')
    rows, stop_reason = [], None
    for step in range(1, max_iter + 1):
        cp_before = player.command_points
        action = actions.act(side, inst)
        if not action['ok']:
            stop_reason = action['reason']
            break
        actions.drain_events(action['event'])
        gains = [m for m in actions.mutations if m.kind == 'cp_gain']
        gain = gains[-1].detail.get('amount', 0) if gains else 0
        cp_after = player.command_points
        rows.append({'iteration': step, 'action_cost': action['cost'], 'cp_gain': gain,
                     'cp_before': cp_before, 'cp_after': cp_after, 'net': cp_after - cp_before,
                     'units_counted': (gains[-1].detail.get('units') if gains else None)})
        fingerprint = state_fingerprint(gs)
        repeated = fingerprint in trace.seen and trace.seen[fingerprint] != step
        trace.record(step, fingerprint, 'act cost=%d gain=%d' % (action['cost'], gain))
        if repeated:
            trace.loop_at = (step, trace.seen[fingerprint])
            stop_reason = 'loop'
            break
    else:
        stop_reason = 'max_iter'
    trace.stopped_by = stop_reason
    summary = trace.summary()
    summary.update({'iterations_detail': rows, 'stop_reason': stop_reason,
                    'net_per_iteration': sorted({r['net'] for r in rows}),
                    'note': '若 net_per_iteration ≥ 0，行动可在同回合内反复；'
                            'max_iter 仅安全阀'})
    return summary


def run_deploy_loop(actions, side, card_id, max_iter=200, stop_when=None):
    """反复部署同一张牌（从手牌），每次记录：花费／扣费前后指挥点／撤退次数／总部伤害。

    这是"回合内重复执行"的可执行实现：结论（迭代次数、每轮伤害）只来自实际的
    状态迁移与 state hash，不来自任何手写公式。
    """
    gs = actions.gs
    player = gs.players[side]
    trace = Trace(max_iter)
    trace.record(0, state_fingerprint(gs), 'start')
    iterations, retreats, blocked = [], 0, 0
    stop_reason = None
    for step in range(1, max_iter + 1):
        candidates = [i for i in player.hand if i.card_id == card_id]
        if not candidates:
            stop_reason = 'no_copy_in_hand'
            break
        inst = candidates[0]
        cost = actions.deploy_cost(side, inst)
        if cost > player.command_points:
            stop_reason = 'insufficient_command_points'
            break
        cp_before = player.command_points
        result = actions.deploy(side, inst)
        if not result['ok']:
            stop_reason = result.get('reason', 'deploy_failed')
            break
        # 部署者自己不触发；场上其他同效果单位依次结算（所有者 Q3）
        produced = actions.drain_events(result['event'])
        step_retreats = sum(1 for e in produced if e.kind == 'leave_board')
        step_blocked = sum(1 for m in actions.mutations if m.kind == 'retreat_blocked')
        retreats += step_retreats
        blocked = step_blocked
        iterations.append({'iteration': step, 'cost': cost,
                           'cp_before': cp_before, 'cp_after': player.command_points,
                           'retreats': step_retreats, 'blocked_total': step_blocked,
                           'support_used': sum(1 for c in player.support if c is not None),
                           'hand_copies': sum(1 for i in player.hand if i.card_id == card_id)})
        fingerprint = state_fingerprint(gs)
        repeated = fingerprint in trace.seen and trace.seen[fingerprint] != step
        trace.record(step, fingerprint, 'cost=%d retreats=%d' % (cost, step_retreats))
        if repeated:
            trace.loop_at = (step, trace.seen[fingerprint])
            stop_reason = 'loop'
            break
        if stop_when and stop_when(gs, step):
            stop_reason = 'stop_condition'
            break
    else:
        stop_reason = 'max_iter'
    trace.stopped_by = stop_reason
    summary = trace.summary()
    summary.update({
        'iterations_detail': iterations,
        'retreats_total': retreats,
        'hq_damage': dict(getattr(gs, 'hq_damage', {})),
        'stop_reason': stop_reason,
        'note': '迭代次数与伤害来自实际执行的状态序列；max_iter 仅为安全阀',
    })
    return summary
