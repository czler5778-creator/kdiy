"""按**阵营＋兵种＋重量**开发的整句模板（W-02 最后一张，轮 145）。

实测卡：`contest_doctrine` 主句「开发 1 张德国中型或重型坦克。」

**依据（所有者裁定 R31，2026-10-18 原话）**：「德国轻型坦克是花费1-3k的坦克，中或重型是4k及以上」。
⇒ 重量不依赖客户端 weight 字段（卡池数据集没有该字段，此前正因此保持未接线），而用**费用**判定：
  · 轻型 = 费用 1–3；中型/重型 = 费用 ≥4。
本模块把「轻型/中型/重型/中型或重型/轻型或中型」映射为费用区间，并支持阵营＋兵种筛选。
开发口径沿用既有 develop 族（随机展示 3 张、必须显式 choice 选 1；`develop_pool` 同口径）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from effect_lang import FACTION_WORDS
from facts import HAND, HAND_LIMIT

TEMPLATES = ('develop_weight_filtered',)
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

RE = re.compile(
    r'^开发\s*(?P<count>\d+)\s*张\s*(?P<faction>[德国苏联美国英国日本意大利法国波兰]+)?\s*'
    r'(?P<weight>轻型或中型|中型或重型|轻型|中型|重型)?\s*'
    r'(?P<unit>坦克|步兵|炮兵|空军|飞机)\s*。?$')

# 所有者裁定 R31：轻型＝费用 1–3；中型/重型＝费用 ≥4（卡池无 weight 字段，按费用判定）
LIGHT_MAX_COST = 3
WEIGHT_RANGES = {
    '轻型': (1, LIGHT_MAX_COST),
    '中型或重型': (LIGHT_MAX_COST + 1, 99),
    '轻型或中型': (1, 99),          # 未由裁定覆盖的写法：按"轻或中"= ≤? 无法区分 ⇒ 整卡拒绝
}
UNIT_TYPES = {'坦克': 'tank', '步兵': 'infantry', '炮兵': 'artillery',
              '空军': ('fighter', 'bomber'), '飞机': ('fighter', 'bomber')}
FACTION_SYNONYMS = {'德军': '德国', '美军': '美国', '日军': '日本', '苏军': '苏联',
                    '英军': '英国', '法军': '法国', '意军': '意大利', '波军': '波兰'}

ASSUMPTION = ('重量按所有者裁定 R31＝费用判定（轻型 1–3；中型/重型 ≥4），不依赖客户端 weight 字段；'
              '开发口径沿用既有 develop 族（随机 3 张展示、必须显式 choice）；'
              '「轻型或中型」这类裁定未覆盖的组合整体拒绝（不猜）')


def _spec(text):
    match = RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    weight = match.group('weight')
    if weight not in WEIGHT_RANGES:
        return None
    if weight == '轻型或中型':
        return None                       # 裁定未覆盖，拒绝
    faction_word = match.group('faction')
    faction = None
    if faction_word:
        faction = FACTION_WORDS.get(FACTION_SYNONYMS.get(faction_word, faction_word))
        if faction is None:
            return None
    unit = UNIT_TYPES[match.group('unit')]
    return {'count': count, 'weight': weight, 'faction': faction, 'unit': unit,
            'cost_range': WEIGHT_RANGES[weight]}


@pattern('develop_weight_filtered')
def _develop_weight_filtered(actions, side, text, card_id):
    spec = _spec(text)
    if spec is None:
        return None
    if spec['count'] != 1:
        return None                       # 多次开发次序未由裁定给出（与既有 develop 族同口径）

    def run(actions_, side_, target=None, *, choice=None, options=None, **_ignored):
        gs = actions_.gs
        low, high = spec['cost_range']
        unit_types = spec['unit'] if isinstance(spec['unit'], tuple) else (spec['unit'],)
        pool = [cid for cid, row in gs.facts.catalog.cards.items()
                if (spec['faction'] is None or row.get('faction') == spec['faction'])
                and (row.get('type') or '') in unit_types
                and isinstance(row.get('cost'), int) and low <= row['cost'] <= high]
        base = {'filter': text, 'pool_size': len(pool), 'cost_range': [low, high],
                'faction': spec['faction'], 'unit': unit_types,
                'assumption': ASSUMPTION,
                'basis': 'owner_ruling R31（德国轻型坦克＝花费 1-3k；中/重型＝4k 及以上）'}
        if not pool:
            return dict(base, ok=False, reason='卡池里没有满足该筛选的卡')
        if options is None:
            import random_ops
            rng = random_ops.effect_rng(actions_)
            options = list(rng.pick(pool, min(3, len(pool))))
        else:
            options = list(options)
        if type(choice) is not int or not 0 <= choice < len(options):
            return dict(base, ok=False, options=options,
                        reason='必须显式选择开发候选 0~%d' % (len(options) - 1))
        picked = options[choice]
        player = gs.players[side_]
        if len(player.hand) >= HAND_LIMIT.value:
            return dict(base, ok=False, options=options, developed=picked, reason='手牌已满')
        inst = gs.new_instance(picked, side_, HAND)
        player.hand.append(inst)
        gs.log.append(('develop_weight_filtered', side_, inst.inst, picked, spec['weight']))
        return dict(base, ok=True, options=options, developed=picked, hand=inst.inst)
    return {'name': 'develop_weight_filtered', 'count': 1, 'run': run,
            'requires_choice': True, 'assumption': ASSUMPTION}
