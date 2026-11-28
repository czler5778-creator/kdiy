"""「友方转换卡牌时，…」观察者（ITEM-0091，goal 第 26 批）。

依据（牌文自身）：`312th_novgorod`「友方转换卡牌时，将 1 个“摩托化步兵第 6 团”加入支援阵线。」
`51st_rifle_brigade`「友方转换卡牌时，获得 +1+2。」／`bergmann_battalion`「一回合一次，友方转换卡牌时，抽 1 张牌。」

派发点（唯一）：`effects_transform_batch._convert` 在换卡成功后
`drain_events(Event('convert', side=owner, inst=new, data={...}))`。

口径：
  · 观察者是**场上单位自己**（不是被转换的那个）⇒ 事件发生在某方场上时，**该方**在场上带此从句的单位结算；
  · 「一回合一次」按 `gs.turn` 自键记一次（`bergmann_battalion`），与既有"每回合一次"账本同纪律；
  · 触发从句主体是"友方转换卡牌"⇒ 只看**转换发起方**（`event.side`）与观察者 owner 相同。
"""
from sources import CARD_TEXT

CONVERT_MARKER = '友方转换卡牌时'


class FriendlyConvertObserverRule:
    """`convert` kind 的观察者：友方（同 owner）发生转换时结算自己的从句。"""

    kind = 'convert'
    basis = CARD_TEXT
    text_pattern = CONVERT_MARKER

    def _body(self, text):
        if CONVERT_MARKER not in text:
            return None
        body = text.split(CONVERT_MARKER, 1)[1].lstrip('，, ')
        return body or None

    def serves(self, text):
        import effect_lang
        if self._body(text) is None:
            return False
        once = '一回合一次' in text
        candidate = text
        if once:
            # 「一回合一次，」是**频次前缀**，不属于从句正文 ⇒ 剥掉后用 body 编译
            candidate = text.split('，', 1)[1] if '，' in text else text
            if candidate.startswith(CONVERT_MARKER):
                candidate = candidate
        return effect_lang.compile_effect(candidate) is not None

    def matches(self, gs, event):
        if event.inst is None:
            return False
        return any(self.serves(gs.facts.effective_text(inst) or '')
                   for owner in ('self', 'opp')
                   for inst in gs.players[owner].units_on_board())

    def apply(self, actions, event):
        import effect_lang
        gs = actions.gs
        owner = event.side
        produced = []
        for inst in list(gs.players[owner].units_on_board()):
            text = gs.facts.effective_text(inst) or ''
            if self._body(text) is None or not self.serves(text):
                continue
            once = '一回合一次' in text
            if once:
                key = (inst.inst, gs.turn)
                seen = getattr(gs, 'convert_observer_once', None)
                if seen is None:
                    seen = set()
                    gs.convert_observer_once = seen
                if key in seen:
                    continue
                seen.add(key)
            candidate = text.split('，', 1)[1] if once and '，' in text else text
            compiled = effect_lang.compile_effect(candidate)
            if compiled is None:
                continue
            result = compiled['run'](actions, owner, new_instance_target(inst, event))
            produced.append({'source': inst.inst, 'template': compiled['name'],
                             'result': result})
        if produced:
            store = getattr(gs, 'convert_observer_triggers', None)
            if store is None:
                store = []
                gs.convert_observer_triggers = store
            store.extend(produced)
            gs.log.append(('convert_observer', owner, len(produced)))
        return ()


def new_instance_target(observer, event):
    """自指模板（「获得 +1+2」等）要的是**观察者自己**；需要被转换者的模板从 `event.data` 取。

    当前三张的从句都是自指（加单位／自身加成／抽牌），因此统一传观察者实例；
    若将来出现"对被转换者"的从句，再按 `event.data` 扩展（不猜）。
    """
    return observer
