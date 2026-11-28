r"""**轮 194 批：1 张卡**（ITEM-0091；机制族＝"使用牌触发"族里的**条件子句**补齐）。

  · `jade_division`「友方使用 1 张日本牌时，获得 +1+1，若攻击力不小于 10，获得守护。」
    —— 触发面（某国牌）与第一子句（`self_buff`）已有；本轮补第二子句
    `if_attack_at_least_grant_guard`（**自指条件句**：本单位当前攻击力 ≥N 才获得守护，否则零动作）。
    主体由 `used_card_face` 按「，」逐子句编译执行；`used_card_face` 对 `requires_target` 模板会传入本单位实例，
    因此条件句能把"本单位"当作 target 求值。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('if_attack_at_least_grant_guard',))
declare_priority(('if_attack_at_least_grant_guard',))

# 条件从句会被 `_matches` 掩码成「〇+」⇒ 两支都要接受
CONDITIONAL_GUARD_RE = re.compile(
    r'^(?:若攻击力不小于 *(?P<n>\d+)|〇+)\s*[，,]\s*获得守护 *。?$')

ASSUMPTION = ('条件句按**本单位**当前攻击力判定（含修正）；不满足 ⇒ 零动作（不授予守护）；'
              '「获得守护」写 `granted_keywords`（与既有授予词条通道一致）')


@pattern('if_attack_at_least_grant_guard')
def _if_attack_at_least_grant_guard(actions, side, text, card_id):
    match = CONDITIONAL_GUARD_RE.match((text or '').strip())
    if match is None:
        return None
    threshold = int(match.group('n')) if match.groupdict().get('n') else None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '条件句需要本单位实例（used_card_face 传 target）'}
        attack = int(target.current_stats(gs.facts, gs)['attack'])
        if threshold is not None and attack < threshold:
            return {'ok': True, 'granted': False, 'attack': attack, 'threshold': threshold,
                    'reason': '攻击力不足，零动作', 'assumption': ASSUMPTION}
        granted = getattr(target, 'granted_keywords', None)
        if granted is None:
            granted = set()
            target.granted_keywords = granted
        granted.add('guard')
        gs.log.append(('if_attack_at_least_grant_guard', side_, getattr(target, 'inst', None), attack))
        return {'ok': True, 'granted': True, 'attack': attack, 'threshold': threshold,
                'assumption': ASSUMPTION}

    return {'name': 'if_attack_at_least_grant_guard', 'run': run,
            'requires_target': True, 'assumption': ASSUMPTION}
