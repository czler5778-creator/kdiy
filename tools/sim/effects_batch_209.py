r"""**轮 209 批（附）：`7th_scottish_borderers` 情报溢出伤害**（所有者裁定 2026-10-19）。

裁定原文（A＋补充）：
  「A」=「情报溢出」＝ Intel 揭示数**超过**敌方卡数的余量；
  补充 =「是情报数超过敌方**"不是明牌"**的余量」。

⇒ 实现：`revealed_intel_bridge.sync_intel` 补看时 `overflow = intel合计 − 敌方尚未明牌数`，
>0 时对场上每个「每溢出 1 情报，对敌方总部造成 1 点伤害。」来源各结算一次溢出伤害（打敌方总部）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(())
declare_priority(())

OVERFLOW_TEXT_RE = re.compile(r'^每溢出 *1 *情报 *[，,] *对敌方总部造成 *1 *点伤害 *。?')

ASSUMPTION = ('「情报溢出」= 情报合计 − 敌方**尚未明牌**手牌数（裁定 A＋补充）；'
              '每个来源单位各结算一次（多个来源叠加）；伤害走 `damage.damage_hq`（有 actions 时）／'
              '无 actions 时直接扣 HQ 并记日志（明牌补看是惰性路径，可能无 actions 上下文）')


def plan(text):
    return OVERFLOW_TEXT_RE.match((text or '').replace('\r', ' ').strip())


def apply_overflow(gs, viewer_side, overflow, actions=None):
    """对 `viewer_side` 场上每个来源结算 `overflow` 点敌方总部伤害；返回明细。"""
    import static_rule_faces
    enemy = 'opp' if viewer_side == 'self' else 'self'
    sources = static_rule_faces.intel_overflow_sources(gs, viewer_side)
    if not sources or overflow <= 0:
        return []
    rows = []
    for source in sources:
        if actions is not None:
            import damage
            dealt = damage.damage_hq(actions, enemy, overflow, source='情报溢出:%s' % source.card_id)
        else:
            player = gs.players[enemy]
            before = player.hq
            player.hq = max(0, before - overflow)
            dealt = before - player.hq
            gs.hq_damage = getattr(gs, 'hq_damage', {})
            gs.hq_damage[enemy] = gs.hq_damage.get(enemy, 0) + dealt
        gs.log.append(('intel_overflow_damage', viewer_side, getattr(source, 'inst', None),
                       enemy, overflow, dealt))
        rows.append({'source': getattr(source, 'inst', None), 'amount': overflow,
                     'dealt': dealt, 'target_side': enemy})
    return rows
