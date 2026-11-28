"""Start-of-own-turn permanent group stat gain for the official 2e RMT text.

The official v219 English and Chinese texts both say the units *get* +1+1 at
the start of the turn. This is a state change at that time, not a board aura.
The old aura path granted +1+1 before the first turn and removed it when the
source left; this layer uses TurnFlow.begin's existing trigger dispatch.
"""

import re

from effect_registry import declare_priority, pattern


NAME = 'turn_start_group_buff_non_french'
declare_priority((NAME,))

_BODY = '使所有友方非法国单位获得 +1+1'
_TEXT = re.compile(r'^(?:友方回合开始时|〇+)[，,]\s*' + re.escape(_BODY) + r'。?$')
ASSUMPTION = ('官方 v219 中英文均为回合开始获得 +1+1；每次触发对当时在场的非法国友方'
              '单位写入永久攻击/防御修正。回合开始各触发的具体先后未由卡文给出，沿用 TurnFlow.begin 顺序。')


@pattern(NAME)
def _turn_start_group_buff(actions, side, text, card_id=None):
    if _TEXT.fullmatch((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from actions import Mutation

        gs = getattr(actions_, 'gs', None)
        if gs is None or side_ not in gs.players:
            return {'ok': False, 'reason': '缺少对局上下文'}
        affected = []
        for unit in list(gs.players[side_].units_on_board()):
            if gs.facts.get(unit.card_id).get('faction') == 'France':
                continue
            unit.attack_delta += 1
            unit.defense_delta += 1
            actions_.mutations.append(Mutation('stat_delta', unit,
                                               attack=1, defense=1,
                                               source=NAME))
            affected.append(unit.inst)
        gs.log.append((NAME, side_, tuple(affected)))
        return {'ok': True, 'affected': affected, 'attack': 1, 'defense': 1}

    return {'name': NAME, 'run': run, 'requires_target': False,
            'basis': 'own_turn_start_trigger', 'assumption': ASSUMPTION}
