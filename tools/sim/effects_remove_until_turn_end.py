"""`volunteer_corps`「移除 1 个单位，直到回合结束。」的模板（goal 第 37 批）。

唯一写点 `removal_rules.remove_unit(..., return_rule=RETURN_TURN_END)`；归还由本轮新增的
`turn_flow.end` → `removal_rules.on_turn_end` 生产者负责（此前无生产者 ⇒ 记录永不回来）。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('remove_target_until_turn_end',))

ASSUMPTION = ('「直到回合结束」＝**回合结束时归还**（`RETURN_TURN_END`，归还位置沿用 `removal_rules` 的既有口径）；'
              '生产者为 `turn_flow.end` 新增的 `removal_rules.on_turn_end` 调用')

REMOVE_UNTIL_TURN_END_RE = re.compile(r'^移除\s*1\s*个单位[，,]直到回合结束。?$')


@pattern('remove_target_until_turn_end')
def _remove_target_until_turn_end(actions, side, text, card_id):
    if REMOVE_UNTIL_TURN_END_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        import removal_rules
        result = removal_rules.remove_unit(actions_, target,
                                           return_rule=removal_rules.RETURN_TURN_END,
                                           reason='remove_until_turn_end')
        return {'ok': True, 'removed': getattr(target, 'inst', None),
                'return_rule': 'turn_end', 'result': result, 'assumption': ASSUMPTION}

    return {'name': 'remove_target_until_turn_end', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
