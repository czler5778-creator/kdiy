"""**天气牌批**（ITEM-0091，goal 轮 161；依据所有者裁定 R42「天气按状态建模」）。

三张卡（此前整卡 unmatched，官方 EN 原文入模块）：
  · `blue_sky`「It will be Sunny.」／中「将是晴天。」⇒ 设置天气 sunny
  · `gale`「A Storm is coming.」／中「风暴将至。」⇒ 设置天气 storm
  · `mist`「Rain is on its way.」／中「即将降雨。」⇒ 设置天气 rain

状态层见 `weather_state.py`：全局 `gs.weather`（被覆盖、无自动过期）＋按回合使用账本
`gs.weather_played[(turn, side)]`（供"若本回合使用过晴天牌/降雨牌"类条件消费）。
"""
import re

from effect_registry import declare_priority, pattern

import weather_state

declare_priority(('set_weather_sunny', 'set_weather_rain', 'set_weather_storm'))

PHRASE_TO_KIND = {
    '将是晴天': 'sunny',
    '即将降雨': 'rain',
    '风暴将至': 'storm',
}
TEXT_RE = re.compile(r'^(?P<phrase>将是晴天|即将降雨|风暴将至)\s*。?$')

ASSUMPTION = weather_state.ASSUMPTION


def _build(card_id, kind):
    def run(actions_, side_, target=None, **_ignored):
        old, new = weather_state.set_weather(actions_.gs, kind, side_)
        return {'ok': True, 'weather': new, 'previous': old, 'assumption': ASSUMPTION}

    name = 'set_weather_%s' % kind
    return {'name': name, 'weather': kind, 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


def _shared(actions, side, text, card_id):
    match = TEXT_RE.match((text or '').strip())
    if match is None:
        return None
    kind = PHRASE_TO_KIND[match.group('phrase')]
    return _build(card_id, kind)


@pattern('set_weather_sunny')
def _sunny(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    if compiled is None or compiled['name'] != 'set_weather_sunny':
        return None
    return compiled


@pattern('set_weather_rain')
def _rain(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    if compiled is None or compiled['name'] != 'set_weather_rain':
        return None
    return compiled


@pattern('set_weather_storm')
def _storm(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    if compiled is None or compiled['name'] != 'set_weather_storm':
        return None
    return compiled
