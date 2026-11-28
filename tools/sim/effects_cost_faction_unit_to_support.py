"""「将 1 个花费为 N 的<阵营>单位加入支援阵线。」（goal 轮 59，`strong_bond` 授予来的内层）。

口径与既有 `effects_generate.random_add_to_support` 一致：**从卡池**随机取符合条件的单位（不是从牌库检索），
随机源用对局 RNG（`actions.rng`，可复现）；落位遵守战线容量（满则如实报部分结果）。

**未核实（写进 assumption）**：官方是否要求"从本方牌库"而非卡池、取牌后是否洗切；知识包无该条文。
"""
import re

from effect_lang import FACTION_WORDS
from effect_registry import declare_priority, pattern
from facts import SUPPORT

declare_priority(('add_cost_faction_unit_to_support',))

# 与 `effects_hq_defense.HQ_DEFENSE_LINK_RE` 同形：可选前缀＝**守卫掩码** `〇+` 或真实触发从句
# （本卡被授予的写法是「友方回合开始时，将 1 个花费为 3 的美国单位加入支援阵线。」）。
HEAD_PREFIX = r'(?:〇+[，,]?\s*|(?:友方|敌方)?回合开始时\s*[，,]\s*)?'
ADD_COST_FACTION_RE = re.compile(
    HEAD_PREFIX + r'将 *(?P<count>\d+) *个花费为 *(?P<cost>\d+) *的'
    r'(?P<faction>[^，。]{1,6}?)单位加入支援阵线。?$')
FACTION_SYNONYMS = {'德军': '德国', '美军': '美国', '日军': '日本', '苏军': '苏联',
                    '英军': '英国', '法军': '法国', '意军': '意大利', '波军': '波兰'}

ASSUMPTION = ('从**卡池**随机取符合条件的单位（与 `random_add_to_support` 同口径）；'
              '官方是否限定"从本方牌库"、是否洗切——知识包无条文，未核实；'
              '由对局 RNG 抽取以保证同种子可复现')


@pattern('add_cost_faction_unit_to_support')
def _add_cost_faction_unit_to_support(actions, side, text, card_id):
    match = ADD_COST_FACTION_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    cost = int(match.group('cost'))
    faction_word = match.group('faction').strip()
    faction = FACTION_WORDS.get(FACTION_SYNONYMS.get(faction_word, faction_word))
    if faction is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        facts = actions_.gs.facts
        pool = [cid for cid, card in facts.catalog.cards.items()
                if card.get('type') in ('infantry', 'tank', 'artillery', 'aircraft', 'navy')
                and (card.get('cost') or 0) == cost and card.get('faction') == faction]
        if not pool:
            return {'ok': False, 'reason': '卡池里没有"花费 %d 的%s单位"' % (cost, faction_word),
                    'assumption': ASSUMPTION}
        player = actions_.gs.players[side_]
        import random_ops
        made = []
        for _ in range(count):
            lane = [i for i in player.lane(SUPPORT) if i is not None]
            if len(lane) >= actions_.gs.lane_capacity(SUPPORT):
                break
            cid = random_ops.effect_rng(actions_).choose(pool)
            inst = actions_.gs.new_instance(cid, side_, SUPPORT)
            player.place(inst, SUPPORT)
            made.append(inst.inst)
        return {'ok': bool(made), 'added': made, 'cost': cost, 'faction': faction,
                'pool_size': len(pool), 'assumption': ASSUMPTION,
                'reason': '' if made else '支援阵线已满'}

    return {'name': 'add_cost_faction_unit_to_support', 'count': count, 'cost': cost,
            'faction': faction, 'run': run, 'requires_target': False, 'assumption': ASSUMPTION}
