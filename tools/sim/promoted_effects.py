"""晋升共享消费者首片：仅准确锚定的单子句；非官方客户端校准。

只读当前绑定牌文和现有效果执行器；不以编译整牌第一命中近似多子句。
晋升事件由Promotion.promote成功换卡后发出；直接部署老兵不触发。
"""
import re

from sources import CARD_TEXT

HEAD = re.compile(r'^升为老兵时[，,]\s*(.+)$')


def plan_promoted(text, facts=None):
    from event_program import plan_event
    program = plan_event('promoted', text, facts)
    if program is None:
        return None
    template = (program.steps[0].template if len(program.steps) == 1
                else 'other_friendly_and_hq_defense')
    return {'body': program.body, 'template': template}


class PromotedEffectRule:
    kind = 'promoted'
    basis = CARD_TEXT

    def matches(self, gs, event):
        # 使用晋升时文本快照，不把后续同实例变化当成本次晋升的新效果。
        return event.inst is not None and bool(HEAD.match(event.data.get('effective_text', '')))

    def apply(self, actions, event):
        text = event.data.get('effective_text', '')
        plan = plan_promoted(text, actions.gs.facts)
        record = {'source': event.inst.inst, 'card_id': event.data.get('card_id'),
                  'from_card_id': event.data.get('from_card_id'), 'side': event.side,
                  'template': plan['template'] if plan else None}
        if plan is None:
            record['result'] = {'ok': False, 'reason': '晋升效果未完整支持或具名卡不唯一（不近似）'}
        else:
            from event_program import plan_event, execute_program
            program = plan_event('promoted', text, actions.gs.facts)
            record['result'] = execute_program(actions, event, program)
        if not hasattr(actions.gs, 'promotion_triggers'):
            actions.gs.promotion_triggers = []
        actions.gs.promotion_triggers.append(record)
        actions.gs.log.append(('promoted_effect', event.side, event.inst.inst, record['template']))
        return ()
