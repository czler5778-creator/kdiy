"""「敌方指向或攻击本单位时，+N 花费」的**消费端**（ITEM-0091，goal 第 14 批）。

实测三张（全量分析缺口；第四张 `tupolev_sb2` 带「钳击：」前缀，本批**故意不接**，已写承接）：

  · `pb4y2_privateer`「敌方指向或攻击本单位时，+2 花费。」
  · `red_devils`「敌方指向或攻击本单位时，+1 花费。」
  · `sturmi`「敌方指向或攻击本单位时，+2 花费。」

语义＝**敌方把这个单位当作目标时，那次行动要多付 N 点花费**。两个消费点（都在既有费用计算处）：

  · 攻击：`combat.Combat.attack` 调 `actions.act(side, attacker, extra_cost=…)`；
  · 指令指向：`actions.play_order` 在算 `cost` 时加上指向目标的加费。

编译侧（`effects_targeting_surcharge`）只登记**空体标记**（`state_changed=False`＋`dispatch_ref`），
模板名进 `TARGETING_SURCHARGE_TEMPLATES`，回执据此报 `指向加费已接线`。

边界（未核实）：加费只按**牌面写着加费的那个单位**是否为目标计算（与"被指向/被攻击"同源），
不追溯"是否真的有敌方卡在指向"；`钳击` 前缀的第四张未接。
"""
from __future__ import annotations

import re

# 两种形态都要吃（`effect_lang._matches` 的通用守卫：掩码后仍须命中，否则视为"只在触发从句里命中"）：
#   · 原句：`敌方指向或攻击本单位时，+2 花费。`
#   · 掩码句：`〇〇〇〇〇〇〇〇〇〇〇，+2 花费。`（触发从句被 `mask_trigger_clauses` 换成〇）
# 运行时 `surcharge_for` 读的是**牌面原文**，走的是第一个分支。
SURCHARGE_RE = re.compile(r'^(?:敌方(?:指向或攻击|指向|攻击)本单位时，|〇+[，,]\s*)'
                          r'\+(?P<value>\d+) *花费。?$')

TARGETING_SURCHARGE_TEMPLATES = frozenset({'targeting_surcharge_marker'})

ASSUMPTION = ('加费按"目标牌面写着加费"计算；不追溯来源卡是否真的指向；「钳击：」前缀的第四张未接')


def surcharge_for(gs, target):
    """目标单位给"指向/攻击它的那方"带来的额外花费（0＝无）。"""
    if target is None or getattr(target, 'inst', None) is None:
        return 0
    # 轮 317：`grim_day`「直到下个友方回合开始，敌方指向或攻击友方单位时，+2 花费。」
    try:
        import persistent_grants_and_surcharge as _pgs_sc
        _grim_extra = _pgs_sc.surcharge_extra(gs, target)
        if _grim_extra:
            return _grim_extra
    except Exception:                            # noqa: BLE001
        pass
    from facts import FRONTLINE, SUPPORT
    if getattr(target, 'zone', None) not in (SUPPORT, FRONTLINE):
        return 0
    # goal 轮 50：印刷文本**逐字不变**；印刷失配时再逐条扫描**被授予**的能力片段
    # （`order_of_the_day` 的「使所有友方“游击队员”获得：“敌方指向或攻击本单位时，+1 花费。”」）。
    # 不把两者拼起来整段 match——拼接串会让锚定整段的 `SURCHARGE_RE` 必然失配。
    text = (gs.facts.effective_text(target) or '').strip()
    match = SURCHARGE_RE.match(text)
    if match is None:
        for granted in list(getattr(target, 'granted_ability_text', None) or []):
            hit = SURCHARGE_RE.match((granted or '').strip())
            if hit is not None:
                return int(hit.group('value'))
    if match is None:
        # goal 第 21 批：**钳击门控**的加费（`tupolev_sb2`「钳击：敌方指向或攻击本单位时，+2 花费。」）
        # ——只有配对生效时才算，判定在 `pincer_rules.surcharge`（单一来源）。
        import pincer_rules
        return pincer_rules.surcharge(gs, target)
    return int(match.group('value'))


def surcharge_sources(gs, target):
    """与 `surcharge_for` 同源，附上牌文（便于日志/证据）。"""
    value = surcharge_for(gs, target)
    if not value:
        return []
    return [{'target': target.inst, 'value': value,
             'text': (gs.facts.effective_text(target) or '').strip(),
             'assumption': ASSUMPTION}]
