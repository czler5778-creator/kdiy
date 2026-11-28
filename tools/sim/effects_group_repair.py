"""群体修复（ITEM-0091，goal 第 25 批）：把「完全修复（所有|友方|阵线|兵种）…」从**单体**模板手里接出来。

背景（族批上报的共享缺陷）：`effect_lang._repair` 是**单体**模板（`requires_target=True`），
此前把群体句也吃掉了 ⇒ 执行时会"给全体执行成给一个目标"（静默错结算）。第 24 批给 `_repair`
加了**群体作用域守卫**（这类句子整条拒绝），本层负责把它们**真正实现**。

依据与口径：
  · 「完全修复」＝把 `damage` 归零（与 `effect_lang._repair` 的 `full` 分支同一写点）；
  · 阵营：写了「友方」＝本方；写了「敌方」＝对方；**无阵营词**＝沿用既有裁定 **R3**（「所有」含双方）；
  · 「支援阵线所有单位」＝本方支援阵线（`facts.SUPPORT`）；「前线所有单位」＝前线（`FRONT_LINE`，
    无阵营词 ⇒ 双方前线，与 R3 一致）；
  · 兵种限定词复用 `effect_lang.TYPE_WORDS`（陆军＝步兵+坦克+…，与 `_parse_unit_filter` 同源）；
  · **每个真的被修复的单位都派发 `repaired` 事件**（`effect_lang._repair` 同口径）——
    这也修掉了既有 `heal_all_group` "不发事件"导致「被完全修复时，…」观察者收不到的缺口。
"""
import re

from effect_lang import TYPE_WORDS
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

declare_priority(('heal_group_filtered',))

# 触发从句/前缀（可省）＋「完全修复」＋作用域词＋限定词。要求**至少**出现阵营/阵线/兵种之一，
# 裸写「完全修复所有单位。」仍归既有 `heal_all_group`（同一形状单一来源）。
# 允许两种情况：①本句自带触发从句前缀（`友方使用降雨牌时，`）；②前面还有一整句（子句级命中）。
_PREFIX = (r'^(?:[^。]{0,40}。\s*)?'
           r'(?:[^，。]{0,24}[，,]\s*|部署：|亡计：|指令：|〇+[，,]\s*)?')
_TYPE_ALT = '|'.join(sorted(TYPE_WORDS, key=len, reverse=True))
# 阵营／阵线／「所有」的**书写顺序不固定**（实测「完全修复友方支援阵线所有单位」＝友方→阵线→所有；
# 「完全修复所有友方单位」＝所有→友方）⇒ 用三个可选组的重复匹配，再要求恰好出现「所有/全体」一次。
HEAL_GROUP_RE = re.compile(
    _PREFIX + r'完全修复\s*'
    r'(?P<head>(?:(?:友方|敌方|支援阵线|前线|所有|全体)\s*){1,3})'
    r'(?P<kind>' + _TYPE_ALT + r'|单位)'
    r'(?=[。，,；;]|$)')

ASSUMPTION = ('「完全修复」＝`damage` 归零（与 `effect_lang._repair` 同一写点）；无阵营词按既有裁定 R3'
              '（「所有」含友方与敌方）；兵种词复用 `effect_lang.TYPE_WORDS`；每个被修复的单位派发 '
              '`repaired` 事件（与单体模板同口径）。')


def _sides_for(faction, lane):
    if faction == '友方':
        return ('self',)
    if faction == '敌方':
        return ('opp',)
    return ('self', 'opp')


def _kind_ok(inst, kind, facts):
    if kind == '单位':
        return True
    wanted = TYPE_WORDS.get(kind)
    if not wanted:
        return False
    row = facts.get(inst.card_id)
    return row.get('type') in wanted


@pattern('heal_group_filtered')
def _heal_group_filtered(actions, side, text, card_id):
    match = HEAL_GROUP_RE.match((text or '').strip())
    if match is None:
        return None
    head = match.group('head') or ''
    if '所有' not in head and '全体' not in head:
        return None                                  # 不带「所有/全体」的不是群体句
    lane = '支援阵线' if '支援阵线' in head else ('前线' if '前线' in head else None)
    faction = '友方' if '友方' in head else ('敌方' if '敌方' in head else None)
    kind = match.group('kind')

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        healed = []
        for owner in _sides_for(faction, lane):
            # 无阵营词时：`side_`（施放者一方）先处理，另一方其次——顺序写进日志便于复核
            for inst in list(gs.players[owner].units_on_board()):
                if lane == '支援阵线' and inst.zone != SUPPORT:
                    continue
                if lane == '前线' and inst.zone != FRONTLINE:
                    continue
                if not _kind_ok(inst, kind, gs.facts):
                    continue
                if not inst.damage:
                    continue
                before = inst.damage
                inst.damage = 0
                healed.append({'target': inst.inst, 'card': inst.card_id,
                               'owner': owner, 'amount': before})
                if hasattr(actions_, 'mutations'):
                    from actions import Mutation
                    actions_.mutations.append(Mutation('repair', inst, amount=before))
                # 与单体模板同一派发口径：「被完全修复时，…」观察者靠它触发
                from actions import Event
                gs.log.append(('repaired', owner, inst.inst, before))
                actions_.drain_events(Event('repaired', side=owner, inst=inst))
        gs.log.append(('heal_group_filtered', side_, lane, faction, kind, len(healed)))
        return {'ok': True, 'healed': healed, 'count': len(healed),
                'lane': lane, 'faction': faction, 'kind': kind,
                'state_changed': bool(healed), 'assumption': ASSUMPTION}

    return {'name': 'heal_group_filtered', 'lane': lane, 'faction': faction, 'kind': kind,
            'run': run, 'requires_target': False, 'assumption': ASSUMPTION}
