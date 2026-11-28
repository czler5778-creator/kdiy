# -*- coding: utf-8 -*-
"""**晋升族的真实 producer**（轮 285）：把"条件/事件型晋升"接到真实流程上。

`promotion.Promotion.promote` 早已存在，但除 `on_turn_start` 的条件形态外，下面这些牌文没有生产者：
  · `16th_infantry_brigade`「友方使用降雨牌或风暴牌后，升为老兵。」
  · `266th_guard_rifles_vet`「友方部署单位时，若可能，使其升为老兵。」
  · `190th_guard_rifles`「（无法攻击或移动。）友方消灭至少 4 个敌方单位时，升为老兵。」
  · `182_landwehr`「友方单位累计行动三次后，升为老兵。」
  · `bt7_1937`「在场上的第四回合开始时，升为老兵。」

口径（全部**只读既有账本**，不新造状态）：
  · 天气：`gs.log` 的 `play_order` 条目里，卡面文本恰为天气设置句（`即将降雨。`／`风暴将至。`／`将是晴天。`）；
  · 击杀：`gs.kills_by_turn[turn]` 的 `killer_owner` 累计（`damage.destroy_unit` 的唯一写入点）；
  · 行动：`gs.log` 里该方的 `attack`／`move`／`act` 条目累计（同一账本口径）；
  · 在场回合：`inst.deployed_turn` → `(gs.turn - deployed_turn)//2 + 1`（与 `turn_begin` 派发同口径）。
`check(gs, sides=None)` 幂等：只对**文本匹配且条件成立**的单位调用 `Promotion.promote`（每单位一次）。
"""
import re

WEATHER_SETTER_TEXTS = ('即将降雨。', '风暴将至。', '将是晴天。')
WEATHER_ORDER_RE = re.compile(r'^友方使用(?:晴天|降雨|风暴)牌(?:[或、](?:晴天|降雨|风暴)牌)*后[，,]升为老兵。?$')
DEPLOY_PROMOTE_RE = re.compile(r'^友方部署单位时[，,]若可能[，,]使其升为老兵。?$')
KILL_PROMOTE_RE = re.compile(r'^(?:无法攻击或移动。)?友方消灭至少 *(?P<n>\d+) *个敌方单位时[，,]升为老兵。?$')
ACTION_PROMOTE_RE = re.compile(r'^友方单位累计行动 *(?P<n>[一二三四五六七八九十\d]+) *次后[，,]升为老兵。?$')
SHOCK_RE = re.compile(r'^本单位冲击后[，,]升为老兵。?$')
KILL_LAND_RE = re.compile(r'^敌方陆军被消灭后[，,]升为老兵。?$')
DAMAGED_RE = re.compile(r'^(?:防御力无法降为 1 以下。)?受到伤害后[，,]升为老兵。?$')
HQ_DAMAGE_RE = re.compile(r'^敌方总部累计受到的伤害(?:不小于|大于等于) *(?P<n>[一二三四五六七八九十\d]+) *时[，,]升为老兵。?$')
LAND_TYPES = ('infantry', 'tank', 'artillery')
TURN_ON_BOARD_RE = re.compile(r'^在场上的第 *(?P<n>[一二三四五六七八九十\d]+) *回合开始时[，,]升为老兵。?$')
CN_NUM = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}

def _num(text):
    return int(text) if str(text).isdigit() else CN_NUM[str(text)]

# `actions.act()` 是**行动**的唯一日志点（移动/攻击都经它）；`move` 另有一条日志，
# 若把两者都算会双计（实测 2 次移动被算成 4 次）。
ACTION_LOG_KINDS = ('act',)


def _cards_matching(gs, side, pattern):
    out = []
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        text = (gs.facts.effective_text(unit) or '').strip()
        match = pattern.match(text)
        if match is not None:
            out.append((unit, match))
    return out


def _weather_played(gs, side):
    for entry in getattr(gs, 'log', []):
        if not isinstance(entry, (list, tuple)) or len(entry) < 4 or entry[0] != 'play_order':
            continue
        if entry[1] != side:
            continue
        try:
            text = (gs.facts.get(entry[3]).get('effect') or '').strip()
        except Exception:                                # noqa: BLE001
            continue
        if text in WEATHER_SETTER_TEXTS:
            return True
    return False


def _land_kills(gs, side):
    """该方消灭的**敌方陆军**数量（按 `kills_by_turn` 的 victim_card 类型判定）。"""
    total = 0
    for rows in (getattr(gs, 'kills_by_turn', None) or {}).values():
        for row in rows:
            if row.get('killer_owner') != side:
                continue
            try:
                if gs.facts.get(row.get('victim_card')).get('type') in LAND_TYPES:
                    total += 1
            except Exception:                        # noqa: BLE001
                continue
    return total

def _took_damage(gs, inst):
    for entry in getattr(gs, 'log', []):
        if isinstance(entry, (list, tuple)) and len(entry) >= 3 \
                and entry[0] == 'damage' and entry[2] == getattr(inst, 'inst', None):
            return True
    return False

def _enemy_kills(gs, side):
    total = 0
    for rows in (getattr(gs, 'kills_by_turn', None) or {}).values():
        for row in rows:
            if row.get('killer_owner') == side:
                total += 1
    return total


def _actions_taken(gs, side):
    total = 0
    for entry in getattr(gs, 'log', []):
        if isinstance(entry, (list, tuple)) and len(entry) >= 2 and entry[0] in ACTION_LOG_KINDS \
                and entry[1] == side:
            total += 1
    return total


def _promote(gs, inst):
    from promotion import Promotion
    promotion = Promotion(gs)
    ok, _target = promotion.can_promote(inst)
    if not ok:
        return None
    return promotion.promote(inst)


def check(gs, sides=('self', 'opp')):
    """对两侧场上单位求值四类事件型晋升；返回已晋升回执列表。"""
    results = []
    for side in sides:
        attacks = _actions_taken(gs, side)
        kills = _enemy_kills(gs, side)
        weather = None
        for unit, match in _cards_matching(gs, side, WEATHER_ORDER_RE):
            if weather is None:
                weather = _weather_played(gs, side)
            if weather:
                row = _promote(gs, unit)
                if row:
                    results.append({'producer': 'weather_played', 'side': side, 'result': row})
        for unit, match in _cards_matching(gs, side, KILL_PROMOTE_RE):
            if kills >= _num(match.group('n')):
                row = _promote(gs, unit)
                if row:
                    results.append({'producer': 'enemy_kills', 'side': side, 'result': row})
        for unit, match in _cards_matching(gs, side, ACTION_PROMOTE_RE):
            if attacks >= _num(match.group('n')):
                row = _promote(gs, unit)
                if row:
                    results.append({'producer': 'team_actions', 'side': side, 'result': row})
        for unit, match in _cards_matching(gs, side, SHOCK_RE):
            if getattr(unit, 'shock_spent', False):
                row = _promote(gs, unit)
                if row:
                    results.append({'producer': 'shock_used', 'side': side, 'result': row})
        land_kills = _land_kills(gs, side)
        for unit, match in _cards_matching(gs, side, KILL_LAND_RE):
            if land_kills >= 1:
                row = _promote(gs, unit)
                if row:
                    results.append({'producer': 'enemy_land_killed', 'side': side, 'result': row})
        for unit, match in _cards_matching(gs, side, DAMAGED_RE):
            if _took_damage(gs, unit):
                row = _promote(gs, unit)
                if row:
                    results.append({'producer': 'took_damage', 'side': side, 'result': row})
        for unit, match in _cards_matching(gs, side, HQ_DAMAGE_RE):
            other = 'opp' if side == 'self' else 'self'
            dealt = (getattr(gs, 'hq_damage', None) or {}).get(other, 0)
            if dealt >= _num(match.group('n')):
                row = _promote(gs, unit)
                if row:
                    results.append({'producer': 'enemy_hq_damage', 'side': side, 'result': row})
        for unit, match in _cards_matching(gs, side, TURN_ON_BOARD_RE):
            deployed = getattr(unit, 'deployed_turn', None)
            if deployed is None:
                continue
            turns = (gs.turn - deployed) // 2 + 1
            if turns >= _num(match.group('n')):
                row = _promote(gs, unit)
                if row:
                    results.append({'producer': 'turns_on_board', 'side': side,
                                    'turns': turns, 'result': row})
    return results


def on_played(gs, side, played):
    """一张牌被使用后（含部署）：天气设置句可能触发 16th 类；部署也可能触发 266th 类。"""
    results = []
    try:
        text = (gs.facts.effective_text(played) or '').strip()
    except Exception:                                    # noqa: BLE001
        return results
    if text in WEATHER_SETTER_TEXTS:
        # 该 `play_order` 日志可能在钩子之后才写 ⇒ 天气判定以**被使用的牌本身**为准。
        for watcher, match in _cards_matching(gs, side, WEATHER_ORDER_RE):
            row = _promote(gs, watcher)
            if row:
                results.append({'producer': 'weather_played', 'side': side, 'result': row})
        results.extend(check(gs))
    # 266th：使**刚部署的单位**升为老兵（若它有老兵版本）
    for watcher, match in _cards_matching(gs, side, DEPLOY_PROMOTE_RE):
        if getattr(played, 'zone', None) not in ('support', 'frontline'):
            continue
        row = _promote(gs, played)
        if row:
            results.append({'producer': 'friendly_deploy', 'side': side,
                            'watcher': getattr(watcher, 'card_id', None), 'result': row})
    return results
