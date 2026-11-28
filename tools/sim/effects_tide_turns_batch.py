"""**`the_tide_turns`：洗手牌→抽等量→按洗入的海军牌数对**所有单位**造成伤害**（goal 轮 90）。

牌文：「将所有手牌洗入卡组，抽取等量卡牌。对所有单位造成等同于洗入的海军牌数的伤害。」
此前整卡 **compile_effect 为 None**（无模板）⇒ 完全打不出。

本模板**一个锚定整句形状**（同仓库 `lose_cp_slot` 等"专项模板"惯例），语义链：
  ① 记录洗手牌**之前**的海军牌数 N（`naval_rules.is_naval_instance`，含"算作海军"的授予）；
  ② 把整手牌洗入卡组并用牌库 RNG 洗切；
  ③ 抽回**等量**（`Deck.draw`，含疲劳/手牌上限的既有处理）；
  ④ 对**双方所有单位**造成 N 点伤害（「所有单位」按 R3＝双方）。
未核实（写进 assumption）：官方是否"逐个抽"还是"一次性抽等量"（本实现按等量一次抽）；
N 的判定时点取"洗手牌之前"（与"洗入的海军牌数"字面一致）。
"""
import re

from effect_registry import declare_priority, pattern

import naval_rules

declare_priority(('shuffle_hand_draw_equal_naval_damage',))

ASSUMPTION = ('N＝**洗手牌之前**手牌里的海军牌数（`naval_rules.is_naval_instance`）；'
              '伤害对象＝**双方所有单位**（R3「所有」＝双方）；抽牌按"一次抽等量"（未核实是否逐个抽）')

TEXT_RE = re.compile(
    r'^将所有手牌洗入卡组\s*[，,]\s*抽取等量卡牌\s*。\s*'
    r'对所有单位造成等同于洗入的海军牌数的伤害\s*。?$')


@pattern('shuffle_hand_draw_equal_naval_damage')
def _tide_turns(actions, side, text, card_id):
    if TEXT_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        player = gs.players[side_]
        # **正在打出的这张**不算"洗入的手牌"（它已离开手牌进入结算；`play_order` 之后会移除它，
        # 若这里把它洗走，会与"从手牌移除"冲突——同库 `lose_cp_slot` 等专项模板同理）
        being_played = getattr(actions_, 'playing_inst', None)
        hand = [card for card in player.hand if card is not being_played]
        naval = [card for card in hand if naval_rules.is_naval_instance(gs, card)]
        count = len(naval)
        # ② 洗手牌入卡组并洗切
        for card in hand:
            player.hand.remove(card)
            card.move_to('deck')
            player.deck.append(card)
        deck = getattr(actions_, 'deck', None)
        if deck is not None:
            player.deck = deck.rng.shuffle(player.deck)
        # ③ 抽等量
        drawn = {'drawn': [], 'fatigue_damage': 0}
        if deck is not None and hand:
            drawn = deck.draw(side_, len(hand), actions_)
        # ④ 对所有单位造成等同海军牌数的伤害（R3：双方）
        from damage import damage_unit
        hits = []
        for owner in ('self', 'opp'):
            for unit in list(gs.players[owner].units_on_board()):
                if count <= 0:
                    break
                damage_unit(actions_, unit, count)
                hits.append({'owner': owner, 'inst': unit.inst, 'damage': unit.damage})
        return {'ok': True, 'shuffled_hand': len(hand), 'naval_count': count,
                'drawn': drawn.get('drawn'), 'fatigue_damage': drawn.get('fatigue_damage'),
                'hits': hits, 'assumption': ASSUMPTION}

    return {'name': 'shuffle_hand_draw_equal_naval_damage', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
