"""L1 回合推进与延迟结算（第二战线的"下个敌方回合结束时"需要它）。

设计：
- `TurnEngine` 维护回合序号与"事件队列"；延迟效果写成 `(fire_turn, fire_phase, callback)`；
- 回合推进时把到期的延迟效果结算掉，并**逐条记录**，便于回执核对；
- 复制体生成不触发"部署"类效果（`actions.place_from_effect` 不走 deploy 事件），
  这是用户 2026-10-06 明确的口径："他无法触发部署的回蓝"。
"""
from sources import CARD_TEXT, OWNER, Sourced, Undecidable

# 第二战线的延迟结算：下个敌方回合结束时
SECOND_FRONT_DELAY_TEXT = '下个敌方回合结束时'

SOURCE_RETURN_NOT_DEPLOY = Sourced(
    '由效果"返回并复制"进场的单位**不算部署**，不触发部署类效果',
    OWNER, '所有者 2026-10-06：「仔细看第二战线的功能，他无法触发部署的回蓝」')
SOURCE_SECOND_FRONT = Sourced(
    '移除 1 个德国陆军；下个敌方回合结束时，将其返回并复制（1 张 → 2 张）',
    CARD_TEXT, '第二战线牌文；所有者确认「A对」（返回 1 ＋ 复制 1）')


class Scheduled:
    __slots__ = ('fire_turn', 'fire_phase', 'callback', 'label', 'fired')

    def __init__(self, fire_turn, fire_phase, callback, label):
        self.fire_turn = fire_turn
        self.fire_phase = fire_phase      # 'end'
        self.callback = callback
        self.label = label
        self.fired = False

    def __repr__(self):
        return '<Scheduled %s @turn%d.%s fired=%s>' % (self.label, self.fire_turn,
                                                       self.fire_phase, self.fired)


class TurnEngine:
    """回合推进 + 延迟结算。"""

    def __init__(self, gs):
        self.gs = gs
        self.queue = []
        self.history = []

    # ── 排程 ────────────────────────────────────────────────
    def schedule(self, offset_turns, phase, callback, label):
        """在 `当前回合 + offset_turns` 的某个阶段结算。"""
        item = Scheduled(self.gs.turn + offset_turns, phase, callback, label)
        self.queue.append(item)
        self.gs.log.append(('schedule', label, item.fire_turn, phase))
        return item

    # ── 推进 ────────────────────────────────────────────────
    def advance(self, side=None):
        """推进一个回合；返回本回合到期的结算记录。"""
        self.gs.turn += 1
        if side:
            self.gs.active = side
        fired = []
        for item in list(self.queue):
            if item.fired or item.fire_turn > self.gs.turn:
                continue
            if item.fire_phase == 'end':
                result = item.callback()
                item.fired = True
                self.queue.remove(item)
                fired.append({'label': item.label, 'turn': self.gs.turn, 'result': result})
                self.history.append(fired[-1])
                self.gs.log.append(('delayed_resolve', item.label, self.gs.turn))
        return fired

    def pending(self):
        return [{'label': i.label, 'fire_turn': i.fire_turn, 'fired': i.fired} for i in self.queue]
