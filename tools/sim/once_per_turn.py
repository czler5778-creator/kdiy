"""「一回合一次」限额：整局状态上的共享入口。

为什么单独成模块：全池有 **15 张**卡带「一回合一次，…」（`dornier_do_17z`／`158_nachschub`／
`2_marine_division`／`feldherrnhalle_rifles`／`gifu_regiment`／`heinkel_he_59`…），
而此前**没有任何一处实现限额**——只要触发条件再次满足就会第二次、第三次结算，
属于"过度触发"这一类语义错误。这里给一个共享入口，先由 `triggers.LeaveBoardPayoffRule`
消费（dornier），其余卡在各自的触发接线时复用。

所有者 PLAYER-038/042：每回合一次以单位实例为基准；单位转换后是新实例，计数从新实例开始。
条件满足且开始结算时就占用额度，嵌套触发不得在效果结束后才记。
限额按 `gs.turn`（当前回合）记忆，回合号变化自然重置。
"""
_ONCE_KEY = 'once_per_turn'


def _store(gs):
    store = getattr(gs, _ONCE_KEY, None)
    if store is None:
        store = {}
        setattr(gs, _ONCE_KEY, store)
    return store


def allow(gs, key):
    """本回合该 key 还可以触发吗？可以则**占用**并返回 True。"""
    store = _store(gs)
    if store.get(key) == gs.turn:
        return False
    store[key] = gs.turn
    return True


def allow_instance(gs, inst, ability):
    """单位能力的唯一入口：实例身份＋能力名，进入结算前立即占用。"""
    return allow(gs, '%s:%s' % (ability, inst.inst))


def fired_this_turn(gs, key):
    """只查询不占用（供回执/测试用）。"""
    return _store(gs).get(key) == gs.turn


def state(gs):
    return dict(_store(gs))
