# -*- coding: utf-8 -*-
"""轮 327（Lead）：`long_lance`（消灭 1 个单位；若攻击力≤3 抽 2）与 `sea_embargo`（+1+1；若是空军开发 1 张英国空军）。

assumption：
  · `long_lance` 的目标可以是任意单位（牌文只写「1 个单位」）。
  · `sea_embargo` 的"攻击力不大于 2 的英国空军"从卡池按 type=fighter/bomber、faction=Britain、attack≤2 取；
    "开发"复用既有 `develop_capture` 的落点口径（入手）。
"""
from facts import HAND_LIMIT as _HL  # noqa: N812  (deck 里的 int 版见下)

LONG_LANCE_TEXT = '消灭 1 个单位。若其攻击力不大于 3，抽 2 张牌。'
SEA_EMBARGO_TEXT = '使 1 个单位获得 +1+1。若是空军，开发 1 张攻击力不大于 2 的英国空军。'

ASSUMPTION = ('long_lance 目标不限敌我（牌文只写"1 个单位"）；其攻击力按当前面板（含 buff）判定。'
              'sea_embargo 的"空军"=fighter/bomber；"开发英国空军"按攻击力≤2 从卡池取并入手（复用 develop 落点）。')


def _facts():
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


_FACTS = None


def plan_kind(text):
    body = (text or '').strip()
    if body == LONG_LANCE_TEXT:
        return 'long_lance'
    if body == SEA_EMBARGO_TEXT:
        return 'sea_embargo'
    return None


def run_long_lance(actions, side, target=None, choice=None, card_inst=None):
    gs = actions.gs
    if target is None:
        return {'ok': False, 'reason': '需要指定 1 个单位', 'assumption': ASSUMPTION}
    from damage import destroy_unit
    attack = int(target.current_stats(gs.facts, gs).get('attack') or 0)
    destroy_unit(actions, target, reason='long_lance')
    drawn = []
    if attack <= 3:
        result = actions.deck.draw(side, 2, actions)
        drawn = list(result.get('drawn') or [])
    gs.log.append(('long_lance', side, getattr(target, 'inst', None), attack, drawn))
    return {'ok': True, 'killed': getattr(target, 'inst', None), 'attack': attack,
            'drawn': drawn, 'assumption': ASSUMPTION}


def run_sea_embargo(actions, side, target=None, choice=None, card_inst=None):
    gs = actions.gs
    if target is None:
        return {'ok': False, 'reason': '需要指定 1 个单位', 'assumption': ASSUMPTION}
    target.attack_delta += 1
    target.defense_delta += 1
    kind = gs.facts.get(target.card_id).get('type')
    developed = None
    if kind in ('fighter', 'bomber'):
        from deck import HAND_LIMIT
        player = gs.players[side]
        if len(player.hand) >= HAND_LIMIT:
            gs.log.append(('sea_embargo_hand_full', side))
            return {'ok': True, 'buffed': getattr(target, 'inst', None), 'developed': None,
                    'skipped': 'hand_full', 'assumption': ASSUMPTION}
        pool = [cid for cid, row in _facts().catalog.cards.items()
                if row.get('type') in ('fighter', 'bomber')
                and row.get('faction') == 'Britain'
                and int(row.get('attack') or 0) <= 2]
        if pool:
            developed = pool[0]
            inst = gs.new_instance(developed, side, 'hand')
            player.hand.append(inst)
            inst.move_to('hand')
    gs.log.append(('sea_embargo', side, getattr(target, 'inst', None), developed))
    return {'ok': True, 'buffed': getattr(target, 'inst', None), 'developed': developed,
            'assumption': ASSUMPTION}
