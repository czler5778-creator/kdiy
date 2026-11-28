"""**静态规则模板**（goal 轮 92）：为"规则早已生效、但自身牌文没有模板"的静态卡补**编译绑定**。

背景（轮 91 发现）：静态规则类卡的规则由**别处的执行路径**守卫（例如
`kagoshima_regiment` 由 `_hq_defense` 守卫、`big_red_one` 由 `Instance.current_cost` 覆盖、
`finnish_boys` 由弃牌漏斗守卫、`tottori_regiment` 由修复模板守卫），
但 `compile_effect(自身牌文)` 仍返回 `None` ⇒ 编译尺把它们算"未编译"。

本模板只做**登记**（`run` 返回 `{'ok': True, 'static': True}` 空操作），**不重复实现规则**；
匹配范围严格限定为下面这 4 条已核定的静态规则文本（逐条锚定，不泛化）。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('static_rule_passthrough',))

# 已**确实接通**规则的静态卡牌文（逐条锚定；新增必须同时有执行点与正反例测试）
STATIC_RULES = {
    '双方总部无法获得防御力。': 'kagoshima_regiment',
    '友方手牌花费为 4。': 'big_red_one',
    '友方手牌无法被弃掉。': 'finnish_boys',
    '所有单位无法被修复。': 'tottori_regiment',
    '本单位的伤害无视重甲。': 'stug_iiig',
    # goal 轮 106（官方 EN「Your Exile cards cost 1 less.」＝静态光环）
    '使手牌中所有流亡牌获得 -1 花费。': 'pzl_p_11',
    '每回合，双方只能使用至多 1 张指令。': '60th_cavalry_regiment',
    # goal 轮 109（官方 EN「The first card played by the enemy each turn costs double.」）
    '每回合，敌方使用的第 1 张牌花费翻倍。': 'a6m221_zero',
    # goal 轮 110（官方 EN「While in the frontline, your HQ cannot be reduced below 1 defense.」／
    # 「Units with 4 or more attack cannot attack.」）
    '本单位在前线时，友方总部的防御力无法降为 1 以下。': 'm26_pershing',
    # 掩码形态：编译前「本单位在前线时，」会被 `mask_trigger_clauses` 掩成「〇〇〇〇〇〇〇，」⇒
    # 模板收到的是**去掉前置从句**的正文，故补一条同源键（同一张卡、同一规则）
    '友方总部的防御力无法降为 1 以下。': 'm26_pershing',
    '攻击力不小于 4 的单位无法攻击。': 'no_3_commando',
    # goal 轮 111（`t3485_1945`「无法被抑制或失去冲击。」）：抑制侧本就有消费者，
    # 「无法失去冲击」本批在 `effects_strip_keywords`（剥夺词条唯一写点）加了豁免
    '无法被抑制或失去冲击。': 't3485_1945',
}

_TEXT_RE = re.compile('^(?:%s)$' % '|'.join(re.escape(text) for text in STATIC_RULES))

ASSUMPTION = ('本模板只做**编译绑定**（空操作）；规则的执行点在其他模块：'
              '`kagoshima_regiment`→`_hq_defense` 守卫／`big_red_one`→`Instance.current_cost`／'
              '`finnish_boys`→弃牌漏斗／`tottori_regiment`→修复模板／`stug_iiig`→对战伤害的重甲减免点')


@pattern('static_rule_passthrough')
def _static_rule(actions, side, text, card_id):
    stripped = (text or '').strip()
    # goal 轮 110：编译前触发从句会被 `mask_trigger_clauses` 掩成「〇〇〇〇〇〇〇，」⇒
    # 去掉前导掩码段后再匹配（仅影响匹配，不改变规则语义）
    candidates = [stripped, re.sub(r'^〇+[，,]\s*', '', stripped)]
    key = next((cand for cand in candidates if _TEXT_RE.match(cand) is not None), None)
    if key is None:
        return None
    rule_owner = STATIC_RULES[key]
    assumption = ASSUMPTION

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'static': True, 'rule_owner': rule_owner,
                'assumption': assumption}

    return {'name': 'static_rule_passthrough', 'run': run, 'requires_target': False,
            'rule_owner': rule_owner, 'assumption': assumption}
