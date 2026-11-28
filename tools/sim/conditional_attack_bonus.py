"""「对抗 X 时，具有 +N 攻击力」条件攻击加成（R51，轮 237）。

所有者裁定 R51（原文）：「9.攻/守双向，不打总部，（但其他额外的特效伤害也会加成），当前值」
落地口径：
  · **双向**：攻方对符合条件的防守方生效；防守方反击时对符合条件的攻击方同样生效；
  · **不打总部**：`opponent_is_hq=True` 时返回 0；
  · **当前值**：条件里比较/取值的攻击力一律用 `current_stats`（含光环/buff/临时修正）；
  · 特效伤害加成（"其他额外的特效伤害也会加成"）本轮**未接**：承接，见轮证据。

温度：纯函数 + 文本正则，不依赖编译链（避免上一轮那类编译尺/归属回归）。
"""
import re

BONUS_RE = re.compile(r'^对抗(?P<what>[^，。]{1,16})(?:时|单位时)，具有 *\+(?P<value>\d+) *点?攻击力')


def _current_attack(gs, unit):
    return int(unit.current_stats(gs.facts, gs).get('attack') or 0)


def _matches(gs, owner_side, opponent, what):
    if opponent is None:
        return False
    what = what.strip()
    if what == '坦克':
        return gs.facts.get(opponent.card_id).get('type') == 'tank'
    if what == '闪击单位':
        attrs = gs.facts.effective_attributes(opponent) or ()
        return 'blitz' in attrs or 'blitz' in (getattr(opponent, 'granted_keywords', set()) or set())
    if what == '守护单位':
        attrs = gs.facts.effective_attributes(opponent) or ()
        return 'guard' in attrs or 'guard' in (getattr(opponent, 'granted_keywords', set()) or set())
    if what in ('守护单位和总部', '守护单位或总部'):
        attrs = gs.facts.effective_attributes(opponent) or ()
        return 'guard' in attrs or 'guard' in (getattr(opponent, 'granted_keywords', set()) or set())
    return False


def bonus(gs, unit, opponent, opponent_is_hq=False):
    """该单位对 `opponent` 的「对抗 X 时 +N 攻击力」加成（R51）。"""
    if gs is None or unit is None or opponent_is_hq:
        return 0
    text = gs.facts.effective_text(unit) or ''
    total = 0
    for sentence in [part.strip() for part in text.split('。') if part.strip()]:
        match = BONUS_RE.match(sentence)
        if match is None:
            continue
        what = match.group('what')
        value = int(match.group('value'))
        if what in ('攻击力更高的单位', '攻击力比本单位高的单位'):
            if opponent is not None and _current_attack(gs, opponent) > _current_attack(gs, unit):
                total += value
            continue
        if _matches(gs, getattr(unit, 'owner', None), opponent, what):
            total += value
    return total
