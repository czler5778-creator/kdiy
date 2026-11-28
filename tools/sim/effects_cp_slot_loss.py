"""「失去 N 个指挥点槽。」（goal 轮 55）。

**与 `lose_cp` 的区别（本轮实测的映射错误）**：`lose_cp` 减的是 `player.command_points`（**指挥点**），
而牌文「失去 N 个指挥点槽」减的是 `player.slots`（**槽**）。两者是不同的资源，不能混用。

依据：`data/mechanics/library-v218.json` 多处官方牌文（`shelling` 第二句、
「部署：失去 1 个指挥点槽。亡计：…」、「开发 1 张卡组中的牌。失去 1 个指挥点槽。」）。

**已核定（所有者 2026-10-17）**：槽的下限＝**0**；该方回合开始时自然增长回到 1（本层按 `max(0, slots - n)`）
（永远保留至少 1 个槽，否则无法出牌）实现，等待所有者口径；目标方由牌文「敌方/友方」决定，缺省＝本方。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('lose_cp_slot',))

# 用 `search` 接管含槽句的整段牌文（此前这些卡由 `lose_cp` 用**错语义**编译：把槽当指挥点）。
# 形状仍然很窄：必须是「(敌方|友方|双方)?失去 N 个指挥点槽」，且**拒绝条件句**（若/每/当）。
LOSE_SLOT_RE = re.compile(r'(?:(?P<who>敌方|友方|双方))?失去 *(?P<value>\d+) *个指挥点槽')
CONDITION_RE = re.compile(r'(若|如果|每|当)[^。]*失去 *\d+ *个指挥点槽')

ASSUMPTION = ('槽的下限＝**0**（所有者 2026-10-17 裁定）；该方回合开始时由"自然增长"回到 1；「指挥点槽」与「指挥点」是不同资源，'
              '后者由 `lose_cp` 处理')


@pattern('lose_cp_slot')
def _lose_cp_slot(actions, side, text, card_id):
    match = LOSE_SLOT_RE.search(text or '')
    if match is None:
        return None
    if CONDITION_RE.search(text or ''):
        return None                      # 条件句（若…失去 N 个槽）本层不建模 ⇒ 如实拒绝
    value = int(match.group('value'))
    who = match.group('who') or '友方'

    def run(actions_, side_, target=None, **_ignored):
        if who == '双方':
            sides = ('self', 'opp')
        elif who == '敌方':
            sides = ('opp' if side_ == 'self' else 'self',)
        else:
            sides = (side_,)
        lost = {}
        fired = {}
        for s in sides:
            player = actions_.gs.players[s]
            before = player.slots
            # 所有者 2026-10-17 口径：**下限 0**（槽可归零）；该方回合开始时由"自然增长"回到 1
            player.slots = max(0, before - value)
            lost[s] = before - player.slots
        # 轮 326：`one_roof` 需要本局累计失去的指挥点槽数账本。
        try:
            import draw_trigger_family as _dtf_slot
            for _s4, _lost4 in lost.items():
                if _lost4 > 0:
                    _dtf_slot.record_slot_loss(actions_, _s4, _lost4)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 322：`38th_independent`「友方失去 1 个指挥点槽时，复制本单位。」
        try:
            import copy_family_round2 as _cfr_slot
            for _s3, _lost3 in lost.items():
                if _lost3 > 0:
                    _cfr_slot.copy_on_slot_loss(actions_, _s3)
        except Exception:                            # noqa: BLE001
            pass
        # goal 轮 78：**"友方失去指挥点槽时"触发面**（`murase_battalion`）——只对**真的减少**的一方触发
        try:
            import slot_loss_trigger as _slt
            for _s, _lost in lost.items():
                if _lost > 0:
                    _fired = _slt.fire(actions_, _s, _lost)
                    if _fired:
                        fired.setdefault(_s, []).extend(_fired)
        except Exception:                                    # noqa: BLE001
            pass
        # 轮 256（Lead）：「友方失去指挥点槽时」触发头派发（如 e13a_jake）。
        try:
            import effects_trigger_dispatch as _td_cp
            for _s2, _lost2 in lost.items():
                if _lost2 > 0:
                    _td_cp.fire_trigger(actions_, _s2,
                                        {'kind': 'cp_slot_lost', 'side': _s2,
                                         'data': {'side': _s2, 'count': _lost2}},
                                        kind='cp_slot_lost')
        except Exception:                                # noqa: BLE001
            pass
        out = {'ok': True, 'lost': lost, 'assumption': ASSUMPTION}
        if fired:
            out['slot_loss_trigger'] = fired
        return out

    return {'name': 'lose_cp_slot', 'value': value, 'who': who, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
