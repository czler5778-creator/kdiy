"""「被完全修复时，…」观察者（ITEM-0091，goal 第 23 批 Lead 侧欠账）。

依据（牌文自身）：`60th_infantry_regiment`「被完全修复时，将 1 个复制加入支援阵线。」——
这类牌的**主语是被修复的那个单位自己**，因此事件的 `inst` 就是效果来源（`self_instance`）。

派发点（唯一）：`effect_lang._repair` 在"修复前有伤害、修复后归零"时
`drain_events(Event('repaired', side=target.owner, inst=target))`——
即**完全修复**（`heal_or_repair` 的 `full=True` 分支）。`heal_all_group` 等群体修复同一口径（本轮只接单体模板）。
"""
from sources import CARD_TEXT

REPAIRED_MARKER = '被完全修复时'


class RepairedObserverRule:
    """`repaired` kind 的观察者：被完全修复的单位触发自己的从句。"""

    kind = 'repaired'
    basis = CARD_TEXT
    text_pattern = REPAIRED_MARKER

    def _body(self, text):
        """从句正文（触发头之后的部分）；说不清就返回 None。"""
        if REPAIRED_MARKER not in text:
            return None
        body = text.split(REPAIRED_MARKER, 1)[1].lstrip('，, ')
        return body or None

    def serves(self, text):
        """该牌文是否属于本规则能完整执行的形状。

        注意：族批模板（`effects_copy_batch.copy_self_to_support` 等）把**触发头也写进了自己的正则**
        （整句匹配「被完全修复时，将 1 个复制加入支援阵线。」），因此这里按**整段牌文**编译，
        不是只编译从句正文——否则会误判"不服务"。
        """
        import effect_lang
        if self._body(text) is None:
            return False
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
        store = getattr(gs, 'repaired_triggers', None)
        if store is None:
            store = []
            gs.repaired_triggers = store
        store.append({'source': inst.inst, 'template': compiled['name'],
                      'result': result})
        gs.log.append(('repaired_observer', inst.owner, inst.inst, compiled['name']))
        return ()
