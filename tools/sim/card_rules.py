"""逐卡可执行规则（L1）：把牌文编译成（事件 → 条件 → 动作）。

与 `triggers.py` 的分工：那里放**口径与变体旋钮**，这里放**具体牌的规则实现**。
每条规则带来源（牌文原文／所有者实测）。
"""
import re

import group_buff_and_discard_draw

from actions import Mutation
from sources import CARD_TEXT

# 牌文模式
CP_PER_UNIT_TEXT = '每有 1 个友方德国单位，获得'      # 虎王坦克
ACTION_AFTER_TEXT = '本单位部署或行动后'
REMOVE_GERMAN_TEXT = '移除 1 个德国陆军'              # 第二战线
RETURN_COPY_TEXT = '将其返回并复制'


def _int_after(text, pattern):
    match = re.search(pattern, text)
    return int(match.group(1)) if match else None


class ActionCpPayoff:
    """`虎王坦克`：本单位部署或行动后，每有 1 个友方德国单位，获得 N 个指挥点。

    "行动回蓝"型引擎：**行动后**把指挥点补回来；若净收益 > 行动费就能反复行动。

    第四十四批（D3）：牌文是「本单位**部署或**行动后」两个触发。此前只登记在 `act` 上，
    部署半边完全没有实现（`DeployEffectRule` 只认「部署：」前缀，接不到这句）。
    现在同一规则**同时登记在 `act` 与 `deploy`**：部署事件由 `turn_flow._execute` 排空
    （`drain_events(result['event'])`），因此部署当次也会结算。依据见 `second_front.py`
    已写明的口径：「返回并复制不算部署 → 不触发部署类效果（虎王的部署回蓝）」。
    """

    kind = 'act'
    basis = CARD_TEXT
    text_pattern = CP_PER_UNIT_TEXT

    def matches(self, gs, event):
        if event.inst is None:
            return False
        text = gs.facts.effective_text(event.inst)
        return self.text_pattern in text and ACTION_AFTER_TEXT in text

    def apply(self, actions, event):
        gs = actions.gs
        text = gs.facts.effective_text(event.inst)
        per = _int_after(text, r'每有 1 个友方德国单位，获得 *(\d+) *个指挥点')
        if not per:
            return []
        # 部队规模＝该方在场的德国单位数（牌文未排除自己）
        count = sum(1 for inst in gs.players[event.side].units_on_board()
                    if gs.facts.get(inst.card_id)['faction'] == 'Germany')
        gain = per * count
        gs.players[event.side].command_points += gain
        actions.mutations.append(Mutation('cp_gain', event.inst, amount=gain, units=count))
        gs.log.append(('cp_gain', event.side, event.inst.inst, gain, count))
        return []


class BacklineCopyNote:
    """`第二战线`：移除 1 个德国陆军；下个敌方回合结束时，将其返回并复制。

    **本层只记录该机制存在，不实现"跨回合返回"**（那需要回合推进与拥有者归属），
    并抛出"未建模"提示，避免把跨回合循环当成本回合循环。
    """

    kind = 'order_resolve'
    basis = CARD_TEXT
    text_pattern = REMOVE_GERMAN_TEXT

    def matches(self, gs, event):
        return event.inst is not None and REMOVE_GERMAN_TEXT in gs.facts.effective_text(event.inst)

    def apply(self, actions, event):
        raise NotImplementedError('第二战线的"下个敌方回合结束时返回并复制"尚未建模：'
                                 '它跨回合，不属于本回合循环')


def rules_for_variant(variant='default'):
    """所有者背书的规则集：口径旋钮来自 triggers.VARIANTS，具体牌规则来自本模块。"""
    import triggers
    cfg = triggers.VARIANTS.get(variant, triggers.VARIANTS['default'])
    import action_chain
    import act_effects
    import cp_slot_observers
    import deploy_effects
    import deploy_observers
    import effects_batch_198
    import effects_batch_199
    import effects_batch_206
    import turn_end_observers
    import repaired_observers
    import returned_observers
    import convert_observers
    import promoted_effects
    import smoke_loss_rules
    return {
        'deploy': [triggers.DeployRetreatRule(trigger_self=cfg['trigger_self'],
                                              protect_mode=cfg['protect_mode']),
                   action_chain.DeployInfantryDiscount(),
                   # 第四十四批（D3）：「本单位部署**或**行动后，…」的部署半边（虎王坦克）。
                   # 该牌文不是「部署：」前缀，通用 DeployEffectRule 接不到。
                   ActionCpPayoff(),
                   # 轮 198：**部署句不在句首**的窄规则（`7th_brigade`「…。部署：弃掉最左侧手牌。」）
                   # 轮 199：**中段「部署：」尾部句可整句编译**的通用窄规则（`panzer_iiif`／`p1y_ginga`）
                   # ——前缀匹配的通用执行器接不到；放在通用执行器之前。
                   effects_batch_199.DeployTailCompiledRule(),
                   # 轮 199：**按部署位置授予关键字**的观察者（`27th_mg_battalion`）。
                   effects_batch_199.DeployPositionalKeywordRule(),
                   # ——通用执行器按「部署：」前缀匹配接不到；窄规则放在通用之前。
                   effects_batch_198.DeployTailDiscardLeftmostRule(),
                   # 轮 206：部署条件分支窄规则（整卡两分支求值，先于通用执行器）。
                   effects_batch_206.DeployConditionalBranchRule(),
                   # 第五十一批（主线「先接线」第二类）：通用「部署：…」执行器。
                   # 放在逐卡规则**之后**：专属规则先跑，通用执行器再跑本实例自己的部署效果。
                   deploy_effects.DeployEffectRule(),
                   # 第五批（口径 A 第 3 轮）：**部署观察者**族——被部署单位触发、由另一个
                   # 在场单位结算（"友方山地单位加入或部署时…／敌方单位部署时，将其…"）。
                   # 只认 `event_program.plan_deploy` 能整句匹配的形状（多子句/判不出的筛选词一律不匹配）。
                   deploy_observers.DeployObserverProgramRule()],
        # 第六批（口径 A 第 4 轮）：**回合结束**的文本触发头（「友方/敌方回合结束时，…」）。
        # 派发点＝`turn_flow.end` 里的 `drain_events(Event('turn_end', …))`；
        # 与既有 `needs_turn_end_hook` 执行器分工，本规则跳过后者已接手的卡（防双倍结算）。
        'repaired': [repaired_observers.RepairedObserverRule()],
        'returned_to_hand': [returned_observers.ReturnedToHandObserverRule()],
        'convert': [convert_observers.FriendlyConvertObserverRule()],
        'turn_end': [turn_end_observers.TurnEndObserverProgramRule()],
        # goal 第 4 批：「友方额外获得 1 个指挥点槽时，…」观察者——
        # 派发点＝effect_lang._grant_cp_slot 排出的 `cp_slot_gained` 事件。
        'cp_slot_gained': [cp_slot_observers.CpSlotObserverRule()],
        'promoted': [promoted_effects.PromotedEffectRule()],
        'leave_board': [triggers.LeaveBoardPayoffRule()],
        # 第三十二批：引擎级出牌路径（从手牌打出指令 → 广播 order_played）
        'order_played': [triggers.OrderPlayedRule()],
        # 动作回蓝（虎王）＋ 行动链（第 30 步兵团／蓝色军团／第 3 装甲掷弹兵团／豹式坦克 A 型）
        'act': [ActionCpPayoff(),
                action_chain.GermanActedDiscount(),
                action_chain.BlueLegionGrowth(),
                action_chain.GrenadierGrowth(),
                action_chain.TankTrackGrowth(),
                # 第五十二批（主线"先接线"第三类）：通用「行动后，…」执行器（逐卡规则之后）
                act_effects.ActEffectRule()],
        'action_completed': [act_effects.FriendlyActProgramRule()],
        'smokescreen_lost': [smoke_loss_rules.SmokeLossObservers()],
        # 第三十五批：伤害／抽牌触发纳入统一派发（规则体转发给 event_hooks，避免两处逻辑分叉）
        'damaged': [triggers.DamagedTriggerRule()],
        # 轮 299：`m4a1`「友方因敌方弃牌时，抽取此牌」的弃牌观察者。
        'card_discarded': [group_buff_and_discard_draw.DiscardDrawSelfObserver()],
        'drawn': [triggers.DrawnTriggerRule()],
        'dealt_damage': [triggers.DealtDamageTriggerRule()],
        'hq_defense_gained': [triggers.HqDefenseGainedRule()],
    }
