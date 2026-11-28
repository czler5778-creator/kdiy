r"""**轮 180 批：换手/洗牌族 2 张 ＋ 真·未匹配清单工具**（ITEM-0091）。

卡：
  · `take_liberty`「双方将所有手牌洗入卡组，抽 4 张牌。」
  · `tropical_storm`「双方将所有手牌洗入卡组，抽取等同于最大洗入数量的卡牌。」

实现要点：
  · 双方把**手牌**（排除正在结算的这张指令）洗回各自卡组（用引擎 RNG 打乱，同种子可复现）；
  · 抽取张数：`take_liberty` 固定 4；`tropical_storm` ＝ 双方**洗入张数的较大者**（"最大洗入数量"）；
  · 抽牌优先走 `actions.deck.draw`（疲劳/手牌上限/事件与既有抽牌同源）；无牌库上下文时退回手工取牌并记 ASSUMPTION。

另有 `tools/sim/true_unmatched.py`：**现算**真·未匹配清单（`compile_all` 空 ∧ 通道不认账），
避免再用过期分析文件（轮 179 教训）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import random_ops

declare_combined(('take_liberty_shuffle_both_draw4', 'tropical_storm_shuffle_both_draw_max'))
declare_priority(('take_liberty_shuffle_both_draw4', 'tropical_storm_shuffle_both_draw_max'))

TAKE_LIBERTY_RE = re.compile(r'^双方将所有手牌洗入卡组 *[，,]\s*抽 *4 *张牌 *。?$')
TROPICAL_RE = re.compile(r'^双方将所有手牌洗入卡组 *[，,]\s*抽取等同于最大洗入数量的卡牌 *。?$')

ASSUMPTION = ('洗入＝双方手牌（排除正在结算的指令）回到各自卡组后由引擎 RNG 打乱；'
              '抽牌优先 `actions.deck.draw`（疲劳/上限/事件同源），无牌库上下文时手工取牌并注明')


def _shuffle_hands(actions, resolving):
    """双方手牌洗回卡组；返回 {side: 洗入张数}。"""
    gs = actions.gs
    counts = {}
    rng = random_ops.effect_rng(actions)
    for side in ('self', 'opp'):
        player = gs.players[side]
        moved = [inst for inst in player.hand if inst is not resolving]
        for inst in moved:
            player.hand.remove(inst)
            player.deck.append(inst)
        rng.shuffle(player.deck)
        counts[side] = len(moved)
        gs.log.append(('shuffle_hand_into_deck', side, len(moved)))
    return counts


def _draw(actions, side, count):
    deck = getattr(actions, 'deck', None)
    if deck is not None:
        return deck.draw(side, count, actions=actions)
    gs = actions.gs
    player = gs.players[side]
    drawn = []
    for _ in range(count):
        if not player.deck:
            break
        card = player.deck.pop(0)
        card.move_to('hand')
        player.hand.append(card)
        drawn.append(card.inst)
    gs.log.append(('draw', side, drawn))
    return {'side': side, 'drawn': drawn, 'fatigue_damage': 0}


def _cast(actions, side, resolving, amount):
    counts = _shuffle_hands(actions, resolving)
    if amount is None:
        amount = max(counts.values())
    draws = {side_: _draw(actions, side_, amount) for side_ in ('self', 'opp')}
    return {'shuffled': counts, 'draw_count': amount,
            'drawn': {side_: len((draws[side_].get('drawn') or [])) for side_ in draws},
            'assumption': ASSUMPTION}


@pattern('take_liberty_shuffle_both_draw4')
def _take_liberty(actions, side, text, card_id):
    if TAKE_LIBERTY_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, resolving=None, **_ignored):
        return dict(_cast(actions_, side_, resolving, 4), ok=True,
                    name='take_liberty_shuffle_both_draw4')

    return {'name': 'take_liberty_shuffle_both_draw4', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('tropical_storm_shuffle_both_draw_max')
def _tropical_storm(actions, side, text, card_id):
    if TROPICAL_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, resolving=None, **_ignored):
        return dict(_cast(actions_, side_, resolving, None), ok=True,
                    name='tropical_storm_shuffle_both_draw_max')

    return {'name': 'tropical_storm_shuffle_both_draw_max', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
