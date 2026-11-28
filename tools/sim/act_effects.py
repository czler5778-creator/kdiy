"""Shared action adapters.

ActEffectRule migrates the exact self-action family at its existing payment event.
FriendlyActProgramRule observes action_completed after the outer movement/combat
path resolves, binding the live observer as source and the actor cost as context.
Unknown conditions/clauses are rejected as a complete program.
"""
import re

from triggers import CARD_TEXT

ACT_HEAD_RE = re.compile(r'^\s*(?:本单位\s*)?行动后\s*[，,]')
# 只接**主体就是本单位**的行动后效果：从句后紧跟自指动词（升为/获得/具有/得到）。
# "行动后，对 1 个敌方单位造成伤害"这类需要玩家选择目标的，**不接**（否则会拿错目标）。
ACT_SELF_TAIL_RE = re.compile(r'^\s*(?:本单位\s*)?行动后\s*[，,]\s*(?:升为|获得|具有|得到)')


class ActEffectRule:
    """`act` kind 的通用执行器：跑该单位自己的「行动后，…」效果。"""

    kind = 'act'
    basis = CARD_TEXT

    def matches(self, gs, event):
        inst = event.inst
        if inst is None:
            return False
        return bool(ACT_SELF_TAIL_RE.match(gs.facts.effective_text(inst) or ''))

    def apply(self, actions, event):
        inst = event.inst
        gs = actions.gs
        text = gs.facts.effective_text(inst) or ''
        from event_program import plan_event, execute_program
        program = plan_event('act', text, gs.facts)
        record = {'source': inst.inst, 'card_id': inst.card_id, 'template': None, 'result': None}
        if program is None:
            record['result'] = {'ok': False, 'reason': '行动后效果未完整支持（不猜）'}
        else:
            record['template'] = program.steps[0].template
            record['result'] = execute_program(actions, event, program)
        produced = getattr(gs, 'act_triggers', None)
        if produced is None:
            produced = []
            gs.act_triggers = produced
        produced.append(record)
        gs.log.append(('act_effect', event.side, inst.inst, record['template']))
        return ()


class FriendlyActProgramRule:
    """Friendly observers use the same event plan with an explicit source binding."""
    kind = 'action_completed'
    basis = CARD_TEXT

    def matches(self, gs, event):
        from event_program import plan_event
        if event.side not in gs.players or event.inst is None:
            return False
        return any((p is not None and p.source_mode == 'friendly_observer')
                   for i in gs.players[event.side].units_on_board()
                   for p in (plan_event('action_completed', gs.facts.effective_text(i), gs.facts),))

    def apply(self, actions, event):
        from event_program import plan_event, execute_program
        gs = actions.gs
        for source in tuple(gs.players[event.side].units_on_board()):
            p = plan_event('action_completed', gs.facts.effective_text(source), gs.facts)
            if p is None or p.source_mode != 'friendly_observer':
                continue
            result = execute_program(actions, event, p, source=source)
            if not hasattr(gs, 'friendly_act_triggers'):
                gs.friendly_act_triggers = []
            gs.friendly_act_triggers.append({'source':source.inst, 'actor':event.inst.inst,
                                            'template':p.steps[0].template,'result':result})
        return ()
