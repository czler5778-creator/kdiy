"""「友方额外获得 1 个指挥点槽时，…」观察者（ITEM-0091，2026-10-16；goal 第 4 批）。

派发点：`effect_lang._grant_cp_slot.run` 在**真正加上槽位**时排 `cp_slot_gained` 事件（唯一写入点）。
本模块是消费端：把"该方在场、牌文以「友方额外获得 N 个指挥点槽时，」开头"的单位自己的效果跑一遍。

两张真实牌（本批接通）：
  · `1st_texas_infantry`「友方额外获得 1 个指挥点槽时，将本单位的攻击力和防御力翻倍。」→ `panel_double`
  · `sb2c_helldiver`「友方额外获得 1 个指挥点槽时，将 1 张本单位的复制加入手牌。」→ `copy_self_to_hand`

边界：
  · 只认「**友方**额外获得…时」——该方的槽位增加才触发（对手加槽不触发）；
  · 自然增长（`turn_flow` 的回合开始 +槽）**不经过** `_grant_cp_slot`，故不触发（"额外获得"的牌文口径）；
  · 自指：编译出的计划声明 `self_instance` 或以「本单位」为主语（`subject == '本单位'`）时，
    把该单位自身当 `target` 传入；否则不带 target 调用（不猜对象）。
"""
from __future__ import annotations

import re

from sources import CARD_TEXT

CP_SLOT_HEAD_RE = re.compile(r'^\s*友方额外获得 *\d+ *个指挥点槽时\s*[，,]')
# 轮 311：三阶阈值型（`tropic_lightning`「友方第一次额外获得指挥点槽时，…」）。
CP_SLOT_THRESHOLD_RE = re.compile(r'^\s*友方第[一二三]次额外获得指挥点槽时')


class CpSlotObserverRule:
    """`cp_slot_gained` 事件的执行器：逐个在场观察者跑自己的效果。"""

    kind = 'cp_slot_gained'
    basis = CARD_TEXT

    def matches(self, gs, event):
        return any(CP_SLOT_HEAD_RE.match(gs.facts.effective_text(inst) or '')
                   or CP_SLOT_THRESHOLD_RE.match(gs.facts.effective_text(inst) or '')
                   for inst in gs.players[event.side].units_on_board())

    def apply(self, actions, event):
        import effect_lang
        gs = actions.gs
        out = []
        for inst in list(gs.players[event.side].units_on_board()):
            text = gs.facts.effective_text(inst) or ''
            if CP_SLOT_THRESHOLD_RE.match(text):
                try:
                    import leftmost_and_slot_thresholds as _lst_t
                    fired = _lst_t.note_extra_slot(actions, event.side)
                except Exception as exc:                  # noqa: BLE001
                    fired = {'ok': False, 'error': str(exc)}
                records = getattr(gs, 'cp_slot_triggers', None)
                if records is None:
                    records = []
                    gs.cp_slot_triggers = records
                records.append({'source': inst.inst, 'card_id': inst.card_id,
                                'trigger': '友方第 N 次额外获得指挥点槽时',
                                'template': 'threshold_stages', 'result': fired})
                out.append(records[-1])
                continue
            if not CP_SLOT_HEAD_RE.match(text):
                continue
            compiled = effect_lang.compile_effect(text, gs.facts.get(inst.card_id).get('type'))
            if compiled is None:
                entry = {'source': inst.inst, 'template': None,
                         'result': {'ok': False, 'reason': '效果未编译（不猜）'}}
            else:
                try:
                    kwargs = {}
                    if compiled.get('self_instance') or compiled.get('subject') == '本单位':
                        kwargs['target'] = inst
                    result = compiled['run'](actions, inst.owner, **kwargs)
                except Exception as exc:                      # noqa: BLE001
                    result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
                entry = {'source': inst.inst, 'card_id': inst.card_id,
                         'template': compiled['name'], 'result': result,
                         'trigger': '友方额外获得指挥点槽时',
                         'gained': event.data.get('amount')}
            records = getattr(gs, 'cp_slot_triggers', None)
            if records is None:
                records = []
                gs.cp_slot_triggers = records
            records.append(entry)
            gs.log.append(('cp_slot_observer', event.side, inst.inst, entry.get('template')))
            out.append(entry)
        # 注意：`_apply_rules` 会把 `apply` 的返回值当**新事件**继续派发，
        # 因此本规则只留记录、不产生事件（返回空元组）。
        return ()
