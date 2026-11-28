"""「被返回手中时，…」观察者（ITEM-0091，goal 第 25 批）。

依据（牌文自身）：`iosef_stalin_ii`「本单位被返回手中时，将 1 个复制加入支援阵线。」——
主语是**被返回的那个单位自己**，事件的 `inst` 即效果来源（`self_instance`）。

派发点（唯一）：`effect_lang._bounce` 在 `destination == 'hand'` 时
`drain_events(Event('returned_to_hand', side=inst.owner, inst=inst))`。
"""
from sources import CARD_TEXT

RETURNED_MARKER = '被返回手中时'


class ReturnedToHandObserverRule:
    """`returned_to_hand` kind 的观察者：被返回手中的单位触发自己的从句。"""

    kind = 'returned_to_hand'
    basis = CARD_TEXT
    text_pattern = RETURNED_MARKER

    def _body(self, text):
        if RETURNED_MARKER not in text:
            return None
        body = text.split(RETURNED_MARKER, 1)[1].lstrip('，, ')
        return body or None

    def serves(self, text):
        import effect_lang
        if self._body(text) is None:
            return False
        # 族批模板（`effects_copy_batch.copy_self_to_support`）把触发头写进了自己的正则，
        # 因此按**整段牌文**编译。
        return effect_lang.compile_effect(text) is not None

    def matches(self, gs, event):
        if event.inst is None:
            return False
        return self.serves(gs.facts.effective_text(event.inst))

    def apply(self, actions, event):
        import effect_lang
        gs = actions.gs
        inst = event.inst
        text = gs.facts.effective_text(inst)
        if self._body(text) is None:
            return ()
        compiled = effect_lang.compile_effect(text)
        if compiled is None:
            return ()
        result = compiled['run'](actions, inst.owner, target=inst)
        store = getattr(gs, 'returned_to_hand_triggers', None)
        if store is None:
            store = []
            gs.returned_to_hand_triggers = store
        store.append({'source': inst.inst, 'template': compiled['name'],
                      'result': result})
        gs.log.append(('returned_to_hand_observer', inst.owner, inst.inst,
                       compiled['name']))
        return ()
