# -*- coding: utf-8 -*-
"""观测用效果层：把"打牌广播那一刻"的引擎状态**原样录下来**（task-5 只读实验）。

为什么需要它（写域说明）
------------------------
`Actions.play_order`（``tools/sim/actions.py:221-229``）在**结算之后**才广播
``order_played``：扣费、`move_to(DISCARD)`、`discard.append`、`action_index += 1`、
`Mutation('play_order')`、`log.append(('play_order', ...))` 全部先于
``self.drain_events(Event('order_played', ...))`` 发生。要**实测**这次广播在引擎内部
看到的状态，就必须有一个"在广播里跑、且不改状态"的效果。

本模块是 `effect_registry` 设计的扩展点（文件名以 ``effects_`` 开头即被
``discover()`` 自动 import，见 `effect_registry.py` 文件头），**不修改任何既有文件**。
它只提供一个记分模板 ``played_timing_probe``：

  · 不修改任何状态（零 mutation、零资源变化）；
  · 把广播时刻的读数写进 ``gs.played_card_observations``，供探针/测试取用。

命中文本 ``⟦打牌时点探针⟧`` 是合成观察者的记号，卡池 1664 张里没有任何牌文包含它，
因此本模板不会参与任何真实牌的择优（``effect_snapshot`` 的逐卡结果不受影响）。
"""
# 直接跑（python -X utf8 tools/sim/xxx.py）时 sys.path 里是 tools/sim 本身；
# 包内导入（tools.sim.xxx）时走相对导入。两种都必须能登记模板。
try:
    from effect_registry import declare_priority_head, pattern
except ImportError:                                    # pragma: no cover
    from .effect_registry import declare_priority_head, pattern

# 观察者牌文里的记号（合成文本用；不得出现在任何真实牌文里）
PROBE_MARKER = '⟦打牌时点探针⟧'
PROBE_TEMPLATE = 'played_timing_probe'
OBSERVATIONS_ATTR = 'played_card_observations'


def _observations(gs):
    store = getattr(gs, OBSERVATIONS_ATTR, None)
    if store is None:
        store = []
        setattr(gs, OBSERVATIONS_ATTR, store)
    return store


def reset_observations(gs):
    """清空该局的探针读数（同一 gs 上可重复跑场景）。"""
    setattr(gs, OBSERVATIONS_ATTR, [])


def captured(gs):
    """本局已录到的读数（list[dict]）。"""
    return list(getattr(gs, OBSERVATIONS_ATTR, []) or [])


def _log_tail(gs, limit=6):
    return [list(entry) for entry in gs.log[-limit:]]


def observe_broadcast(actions, side):
    """读取**广播时刻**的引擎状态（真值取自当前 gs，不做任何推演）。

    只记录"广播点能看到什么"，不修改任何字段——因此它自己不会制造差异。
    """
    gs = actions.gs
    played = getattr(gs, 'played_card_probe_target', None)
    player = gs.players[side]
    record = {
        'broadcast_side': side,
        'played_inst': getattr(played, 'inst', None),
        'played_card_id': getattr(played, 'card_id', None),
        'played_zone': getattr(played, 'zone', None),
        'played_in_hand': played in player.hand,
        'played_in_discard': played in player.discard,
        'status': getattr(played, 'zone', None),
        'command_points': player.command_points,
        'hand_count': len(player.hand),
        'discard_count': len(player.discard),
        'slots': player.slots,
        'hq': player.hq,
        'action_index': gs.action_index,
        'log_length': len(gs.log),
        'mutation_count': len(actions.mutations),
        'mutation_kinds': [m.kind for m in actions.mutations],
        'log_tail': _log_tail(gs),
    }
    return record


@pattern(PROBE_TEMPLATE)
def _played_timing_probe(actions, side, text, card_id):
    """登记"记录打牌时点"模板；命中记号才返回，绝不触碰状态。"""
    if PROBE_MARKER not in (text or ''):
        return None

    def run(actions_, side_, target=None):
        record = observe_broadcast(actions_, side_)
        _observations(actions_.gs).append(record)
        return {'ok': True, 'observed': len(_observations(actions_.gs)),
                'zone': record['played_zone'], 'cp': record['command_points']}

    return {'name': PROBE_TEMPLATE, 'marker': PROBE_MARKER, 'run': run,
            'requires_target': False,
            'note': '零状态改动：只把广播时刻读数写进 gs.played_card_observations'}


# 声明优先头：合成牌文只含记号，不加入这里也不会抢别的模板；
# 显式声明是为了让"择优结果逐卡不变"的守卫审计者一读就懂（历史顺序不受影响）。
declare_priority_head((PROBE_TEMPLATE,))
