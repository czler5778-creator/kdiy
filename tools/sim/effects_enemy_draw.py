"""「敌方每抽 N 张牌，对其总部造成 M 点伤害」——抽牌惩罚族（ITEM-0091 第二十九批）。

真实牌（实测 3 张同形，触发已被分类器归入 `敌方抽牌时`，所以效果一能编译就是 complete）：
  · 125th_rifle_regiment「敌方每抽 1 张牌，对其总部造成 1 点伤害。」
  · bt7_1937_vet／kv1_1941「敌方每抽 1 张牌，对其总部造成 2 点伤害。」

"其"＝**本单位所有者的敌方**，所以伤害落在 `opp`（对 `self` 而言），沿用 `damage_hq`。
（同族第 4 张 `4th_guards_rifles` 是"若在手中…获得 -1 花费"，语义不同，本层**不接**。）

执行侧口径：牌文是"每抽 N 张"，而一次抽牌事件的**张数**编译期不可能知道，
因此 `run` 必须由调用方传 `drawn=`（本次事件抽了几张）；不传就拒绝（不猜、不填 1），
`triggers = drawn // N` 才是实际触发次数。与 `effects_hq_defense` 同一纪律：
**可编译 ≠ 可执行**，两者分开报告。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('damage_enemy_hq_on_draw',))

# 整句锚定：句首要么是已被统一守卫掩成 `〇` 的触发从句，要么是原文的"敌方每抽 N 张牌"。
DRAW_PUNISH_RE = re.compile(
    r'^(?:〇+|敌方每抽 *(?P<draws>\d+) *张牌)[，,] *对其总部造成 *(?P<damage>\d+) *点伤害。?$')


@pattern('damage_enemy_hq_on_draw')
def _damage_enemy_hq_on_draw(actions, side, text, card_id):
    """「敌方每抽 N 张牌，对其总部造成 M 点伤害。」"""
    match = DRAW_PUNISH_RE.match((text or '').strip())
    if match is None:
        return None
    # 掩码形式拿不到 N（从句被 〇 覆盖）——那是守卫检查用的同形状结果，真正选中的对象来自原文。
    draws = int(match.group('draws')) if match.group('draws') else 1
    damage = int(match.group('damage'))
    if draws <= 0:
        return None

    def run(actions_, side_, target=None, drawn=None):
        if drawn is None:
            return {'ok': False,
                    'reason': '需要本次抽牌事件的张数（用 drawn= 传入）；本模板不猜、不填 1'}
        # 事件参数契约（IND-0091-003）：**非负整数**；bool 排除、浮点/字符串/负数拒绝。
        if isinstance(drawn, bool) or not isinstance(drawn, int):
            return {'ok': False, 'reason': 'drawn 必须是整数（收到 %r）' % (drawn,)}
        if drawn < 0:
            return {'ok': False, 'reason': 'drawn 不能为负（收到 %d）' % drawn}
        triggers = drawn // draws
        if triggers <= 0:
            return {'ok': True, 'triggers': 0, 'damage': 0}
        from damage import damage_hq
        opponent = 'opp' if side_ == 'self' else 'self'
        total = triggers * damage
        dealt = damage_hq(actions_, opponent, total, source='抽牌惩罚')
        return {'ok': True, 'triggers': triggers, 'damage': dealt,
                'note': '每抽 %d 张触发一次；本次抽了 %d 张' % (draws, drawn)}
    return {'name': 'damage_enemy_hq_on_draw', 'draws': draws, 'damage': damage,
            'run': run, 'requires_target': False, 'needs_event_count': True}
