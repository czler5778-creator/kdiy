"""「随机将 1 张<族名>加入手牌」——R45（凭空造牌）＋ R52（种子化随机）。

所有者 R45 原文：「你看研发的描述，就是凭空造牌」——
即从**卡池**按名称族随机取 1 张，创建实例加入手牌，不依赖卡组内容。
R52：「都可以」→ 随机一律走种子化 `Rng`（同种子可回放）；无 rng 时 fail-closed。
"""
import re

from effect_registry import pattern

# 轮 240：族名**收紧为「研发」**（R45 原文语境）。宽匹配会把
# `agency_africa`「随机将 1 张敌方明牌的复制加入手牌。」的宾语当族名，抢走专用模板。
FAMILY_ADD_RE = re.compile(r'^随机将 *1 *张(?P<family>研发)加入(?:手牌|手中)。?$')


@pattern('random_family_add_to_hand')
def _random_family_add(actions, side, text, card_id):
    match = FAMILY_ADD_RE.fullmatch((text or '').strip())
    if match is None:
        return None
    family = match.group('family').strip()

    def run(actions_, side_, target=None):
        gs = actions_.gs
        candidates = sorted(cid for cid, card in gs.facts.catalog.cards.items()
                            if family in (card.get('name') or ''))
        if not candidates:
            return {'ok': False, 'reason': '卡池里没有「%s」族' % family}
        rng = getattr(getattr(actions_, 'deck', None), 'rng', None)
        if rng is None:
            return {'ok': False, 'reason': '缺少种子化随机源（R52：必须可回放）'}
        chosen = rng.choose(candidates)
        player = gs.players[side_]
        inst = gs.new_instance(chosen, side_, 'hand')
        player.hand.append(inst)
        return {'ok': True, 'card_id': chosen, 'inst': inst.inst, 'family': family,
                'assumption': 'R45：凭空造牌（卡池按名称族随机）；R52：种子化随机'}
    return {'name': 'random_family_add_to_hand', 'family': family, 'run': run,
            'requires_target': False}
