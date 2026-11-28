"""**「手牌中所有<筛选词>牌获得 -N 花费」族**（goal 轮 105）。

  · `pzl_p_11`「使手牌中所有**流亡**牌获得 -1 花费。」（官方 EN：Give all exiled cards in your hand -1 cost.）
  · `your_courage`「使手中的**协力**牌获得 -1 花费。使手中、卡组和场上的所有友方协力单位获得 +1+1。」

筛选词判定复用 `card_word_filters.matches_word(..., context={'gs': gs})`（流亡＝`exile` 字段、协力＝`bond` 属性，
两者都已在该层实现）；费用修正写 `instance.cost_delta`（`current_cost` 会 `max(0, …)` 兜底）。
未核实（写进 assumption）：词牌费用可降到 0（牌文未写"至少为 1"⇒ 不设下限）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import card_word_filters

declare_priority(('hand_word_cost_then_buff_word_units',))
declare_combined(('hand_word_cost_then_buff_word_units',))

ASSUMPTION = ('筛选词复用 `card_word_filters.matches_word`（流亡＝exile 字段／协力＝bond 属性）；'
              '费用修正写 `cost_delta`，不设下限（牌文未写"至少为 1"）')

_COURAGE_RE = re.compile(
    r'^使手中的(?P<word1>[^，。]{1,6})牌获得 *(?P<delta>-\d+) *花费\s*。\s*'
    r'使手中、卡组和场上的所有友方(?P<word2>[^，。]{1,6})单位获得 *\+(?P<atk>\d+)\+(?P<def>\d+)\s*。?$')


def _matches(gs, inst, word):
    return card_word_filters.matches_word(gs.facts, inst, word, context={'gs': gs}) is True


@pattern('hand_word_cost_then_buff_word_units')
def _hand_word_cost_then_buff(actions, side, text, card_id):
    match = _COURAGE_RE.match((text or '').strip())
    if match is None:
        return None
    word1 = match.group('word1').strip()
    delta = int(match.group('delta'))
    word2 = match.group('word2').strip()
    atk, defense = int(match.group('atk')), int(match.group('def'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        player = gs.players[side_]
        steps = []
        touched_cards = []
        for card in list(player.hand):
            if _matches(gs, card, word1):
                card.cost_delta += delta
                touched_cards.append(card.inst)
        steps.append({'step': 'hand_cost', 'word': word1, 'delta': delta,
                      'touched': touched_cards})
        # goal 轮 106：官方 EN 是「your Bond units **everywhere** get +1+1」⇒ 手牌/卡组/场上都要覆盖
        touched_units = []
        candidates = list(player.units_on_board()) + list(player.hand) + list(player.deck)
        for unit in candidates:
            if getattr(unit, 'zone', None) not in ('support', 'frontline', 'hand', 'deck'):
                continue
            if _matches(gs, unit, word2):
                unit.attack_delta += atk
                unit.defense_delta += defense
                touched_units.append(unit.inst)
        steps.append({'step': 'buff_board_units', 'word': word2,
                      'attack': atk, 'defense': defense, 'touched': touched_units})
        gs.log.append(('hand_word_cost_then_buff', side_, word1, len(touched_cards),
                       word2, len(touched_units)))
        return {'ok': True, 'steps': steps, 'assumption': ASSUMPTION}

    return {'name': 'hand_word_cost_then_buff_word_units', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
