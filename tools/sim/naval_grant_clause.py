"""**"使卡组顶的牌算作是海军"授予从句**（goal 轮 87）。

牌文形状（`rm_roma`／`betasom`）：「…**使卡组顶的牌算作是海军，直到下个友方回合结束。**」
所有者口径：这张牌（卡组顶）在**直到下个友方回合结束**前算作海军牌。

实现：`plan` 识别从句（含是否限时）；`apply` 调 `naval_rules.grant_deck_top`
（限时 ⇒ `until_turn = 当前回合 + 1`，由 `TurnFlow.end` 的 `naval_rules.expire` 清理）。

未核实（写进 assumption）：若"下个友方回合"中途又有新的授予，取**较晚的到期**（本实现以最后一次写入为准）。
"""
import re

GRANT_RE = re.compile(r'使卡组顶的牌算作是海军(?:[，,]?\s*直到下个友方回合结束)?')

ASSUMPTION = ('限时授予：`until_turn = 登记回合 + 1`，由回合结束的 `naval_rules.expire` 清理；'
              '多次授予以最后一次写入为准（未核实官方叠加口径）')


def plan(text):
    """是否含该授予从句 → `{'timed': bool}` 或 None。"""
    if not text:
        return None
    match = GRANT_RE.search(text)
    if match is None:
        return None
    return {'timed': '直到下个友方回合结束' in match.group(0)}


def apply(actions, side, text):
    """执行授予；返回回执（不适用则空 dict）。"""
    plan_ = plan(text)
    if plan_ is None:
        return {}
    gs = actions.gs
    import naval_rules
    until = gs.turn + 1 if plan_['timed'] else None
    entry = naval_rules.grant_deck_top(gs, side, until_turn=until)
    active, _until = naval_rules.deck_top_is_naval(gs, side)
    return {'kind': 'naval_deck_top_grant', 'side': side, 'timed': plan_['timed'],
            'until_turn': until, 'active': active, 'entry': entry, 'assumption': ASSUMPTION}
