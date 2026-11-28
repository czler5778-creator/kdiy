"""HQ 防御力与"本次事件的伤害量"挂钩的模板（ITEM-0091 第二十八批）。

真实牌（实测 6 张，牌文只有这**两种**形状）：
  · 461st_rifles／845th_rifles   「本单位受到伤害时，使友方总部获得等量的防御力。」
  · 7th_alpini_regiment／80th_pasubio／9_2_coastal_gun／fiat_g_50
                                 「本单位造成伤害时，使友方总部获得同等防御力。」
触发时机（`本单位受到伤害时`／`本单位造成伤害时`）**已在 `effect_lang.CLASSIFIED_TRIGGERS` 里**，
所以效果一旦能编译，这 6 张就是 complete——不需要改触发分类。

关键口径：效果值＝**本次事件的伤害量**，编译期不可能知道。
因此 `run` 必须由调用方用 `amount=` 传入；**不传就拒绝**（返回 ok=False 并说明缺什么），
不猜、不填 0、不写死数值。这沿用本项目"宁可拒绝也不近似"的纪律：
牌文可编译 ≠ 效果可执行，两者分开报告。

未核实：官方是否按"实际造成的伤害"还是"面板攻击力"取值；是否对本方其它来源的伤害生效。
"""
import re

from effect_registry import declare_priority, pattern

# 本层只有这一条模板，声明顺序即可（不需要抢历史头）
declare_priority(('hq_defense_from_event',))

# **整句锚定**：句首要么是已被统一守卫掩成 `〇` 的从句，要么是这两种真实触发从句；
# 其余任何多余子句都拒绝（不做半编译）。
HQ_DEFENSE_LINK_RE = re.compile(
    r'^(?:〇+|本单位(?:造成|受到)伤害时)[，,] *使友方总部获得(?:同等|等量的?)防御力。?$')


def _event_amount(value, name='amount'):
    """事件参数契约：**非负整数**。返回 (ok, value_or_reason)。

    独立验证（IND-0091-002）实测：`True`／`1.5`／`"2"` 被 `int()` 强转后照常加总部，
    `garbage`／列表／字典直接抛异常。这里改为**改状态前**校验：
    `bool` 明确排除（它是 int 的子类）、浮点/字符串/负数一律拒绝并给出原因。
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return False, '%s 必须是整数（收到 %r）' % (name, value)
    if value < 0:
        return False, '%s 不能为负（收到 %d）' % (name, value)
    return True, value


@pattern('hq_defense_from_event')
def _hq_defense_from_event(actions, side, text, card_id):
    """「<本单位造成/受到伤害时>，使友方总部获得同等/等量的防御力。」"""
    if not HQ_DEFENSE_LINK_RE.match((text or '').strip()):
        return None

    def run(actions_, side_, target=None, amount=None):
        if amount is None:
            return {'ok': False,
                    'reason': '需要触发事件的伤害量（用 amount= 传入）；本模板不猜、不填 0'}
        ok, checked = _event_amount(amount)
        if not ok:
            return {'ok': False, 'reason': checked}
        player = actions_.gs.players[side_]
        player.hq += checked
        from actions import Event
        actions_.queue_event(Event('hq_defense_gained', side=side_, amount=checked))
        actions_.drain_events()
        return {'ok': True, 'defense': checked, 'hq_after': player.hq,
                'note': '防御力＝本次事件的伤害量（口径未与官方核实）'}
    return {'name': 'hq_defense_from_event', 'run': run, 'requires_target': False,
            'needs_event_amount': True}
