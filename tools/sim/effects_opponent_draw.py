"""Exact opponent draw effect; the drawing side is the card owner's opponent."""
import re

from effect_registry import declare_priority, pattern

declare_priority(('draw_opponent',))


@pattern('draw_opponent')
def _draw_opponent(actions, side, text, card_id):
    match = re.fullmatch(r'(?:亡计：)?敌方抽 *(\d+) *张牌。?', (text or '').strip())
    if match is None:
        return None
    count = int(match.group(1))
    if count <= 0:
        return None

    def run(actions_, side_, target=None):
        deck = getattr(actions_, 'deck', None)
        if deck is None:
            return {'ok': False, 'reason': '未接入牌库，无法让敌方抽牌'}
        opponent = 'opp' if side_ == 'self' else 'self'
        result = deck.draw(opponent, count, actions_)
        return {'ok': True, 'side': opponent, 'drawn': result['drawn'],
                'fatigue_damage': result['fatigue_damage']}

    return {'name': 'draw_opponent', 'value': count, 'run': run,
            'requires_target': False}
