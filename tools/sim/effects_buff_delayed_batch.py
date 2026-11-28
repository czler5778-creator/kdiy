"""**「buff 目标 + 延迟消灭」整卡模板**（goal 轮 101）。

  · `honor`「使 1 个友方单位获得 +4+4。回合结束时，将其消灭。」（官方 EN：Give a friendly unit +4+4.
    At the end of the turn, destroy it.）⇒ buff ＋ **本回合结束**消灭；
  · `romanian_bridgehead`「使 1 个单位获得 +2+2 和闪击。两回合后，将其消灭。」⇒ buff ＋ 闪击 ＋ **两回合后**消灭。

两者都整句锚定（`declare_priority`＋`declare_combined`），延迟消灭复用 `delayed_destroy` 的新时点。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import delayed_destroy

declare_priority(('buff_then_destroy_this_turn_end', 'buff_then_destroy_after_two_turns'))
declare_combined(('buff_then_destroy_this_turn_end', 'buff_then_destroy_after_two_turns'))

ASSUMPTION = ('延迟消灭时点复用 `delayed_destroy`：本回合结束／两个该方回合结束后；'
              '中途离场的实例按"跳过不补触发"处理（同该层既有口径）')

_HONOR_RE = re.compile(
    r'^使 *1 *个(?P<scope>友方单位)获得 *\+(?P<atk>\d+)\+(?P<def>\d+)\s*。\s*'
    r'(?:回合结束时|〇+)\s*[，,]\s*将其消灭\s*。?$')
_BRIDGE_RE = re.compile(
    r'^使 *1 *个单位获得 *\+(?P<atk>\d+)\+(?P<def>\d+)\s*和闪击\s*。\s*'
    r'(?:两回合后|〇+)\s*[，,]\s*将其消灭\s*。?$')


@pattern('buff_then_destroy_this_turn_end')
def _buff_then_destroy_this_turn_end(actions, side, text, card_id):
    match = _HONOR_RE.match((text or '').strip())
    if match is None:
        return None
    atk, defense = int(match.group('atk')), int(match.group('def'))

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        target.attack_delta += atk
        target.defense_delta += defense
        entry = delayed_destroy.schedule(actions_, side_, [target],
                                         kind='destroy_this_turn_end')
        return {'ok': True,
                'steps': [{'step': 'buff', 'target': getattr(target, 'inst', None),
                           'attack': atk, 'defense': defense},
                          {'step': 'schedule_destroy_this_turn_end', 'entry': entry}],
                'assumption': ASSUMPTION}

    return {'name': 'buff_then_destroy_this_turn_end', 'run': run,
            'requires_target': True, 'assumption': ASSUMPTION}


@pattern('buff_then_destroy_after_two_turns')
def _buff_then_destroy_after_two_turns(actions, side, text, card_id):
    match = _BRIDGE_RE.match((text or '').strip())
    if match is None:
        return None
    atk, defense = int(match.group('atk')), int(match.group('def'))

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        target.attack_delta += atk
        target.defense_delta += defense
        keywords = getattr(target, 'granted_keywords', None)
        if keywords is None:
            keywords = set()
            target.granted_keywords = keywords
        keywords.add('blitz')
        entry = delayed_destroy.schedule(actions_, side_, [target],
                                         kind='destroy_after_two_turns')
        return {'ok': True,
                'steps': [{'step': 'buff', 'target': getattr(target, 'inst', None),
                           'attack': atk, 'defense': defense, 'keyword': 'blitz'},
                          {'step': 'schedule_destroy_after_two_turns', 'entry': entry}],
                'assumption': ASSUMPTION}

    return {'name': 'buff_then_destroy_after_two_turns', 'run': run,
            'requires_target': True, 'assumption': ASSUMPTION}
