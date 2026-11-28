"""**天气状态**（ITEM-0091，goal 轮 161；依据所有者裁定 R42「天气按状态建模」）。

牌面（官方 EN）：
  · `blue_sky`「It will be Sunny.」／中「将是晴天。」
  · `gale`「A Storm is coming.」／中「风暴将至。」
  · `mist`「Rain is on its way.」／中「即将降雨。」

口径（写进 ASSUMPTION，不当作官方规则）：
  · 天气是**全局状态** `gs.weather ∈ {'sunny','rain','storm'}`；被天气牌**覆盖**，无自动过期
    （牌文是"将要是"的预告式措辞，未核实是否有延迟生效/持续期）；
  · 同时登记**按回合的使用账本** `gs.weather_played[(turn, side)] = kind`，
    供既有"若本回合使用过晴天牌/降雨牌"这类条件消费（与 `out_of_the_sun` 等口径对接）；
  · 本层不判定"是否下雨/晴天"的次级效果（各自模板按需读 `current()`）。
"""
WEATHERS = ('sunny', 'rain', 'storm')
WORD_TO_KIND = {'晴天': 'sunny', '降雨': 'rain', '风暴': 'storm'}
KIND_TO_WORD = {kind: word for word, kind in WORD_TO_KIND.items()}

ASSUMPTION = ('天气按全局状态建模（R42）：被天气牌覆盖、无自动过期；同时登记按回合使用账本；'
              '"将是/即将/将至"按立即生效实现（无延迟生效依据）')


def set_weather(gs, kind, side=None):
    """把天气置为 `kind`，并登记本回合使用账本（**按种类集合**，支持同回合多张天气牌）；返回 (旧值, 新值)。"""
    if kind not in WEATHERS:
        raise ValueError('未知天气：%r' % (kind,))
    old = getattr(gs, 'weather', None)
    gs.weather = kind
    ledger = getattr(gs, 'weather_played', None)
    if ledger is None:
        ledger = {}
        gs.weather_played = ledger
    if side is not None:
        ledger.setdefault((gs.turn, side), set()).add(kind)
    gs.log.append(('weather_set', side, old, kind))
    # 轮 301（R53）：打出天气牌即标记「本回合已使用天气」（一方一回合只能使用一个）。
    try:
        import weather_forecast as _wf_mark
        _wf_mark.mark_weather_used(gs, side)
    except Exception:                                # noqa: BLE001
        pass
    return old, kind


def current(gs):
    """当前天气（无则 None）。"""
    return getattr(gs, 'weather', None)


def played_this_turn(gs, side=None, kind=None):
    """本回合是否使用过天气牌（可按阵营/天气种类过滤；同回合多张可行）。"""
    ledger = getattr(gs, 'weather_played', None) or {}
    if side is not None:
        kinds = ledger.get((gs.turn, side)) or set()
    else:
        kinds = set()
        for key, value in ledger.items():
            if key[0] == gs.turn:
                kinds |= set(value or ())
    if kind is not None:
        return kind in kinds
    return bool(kinds)
