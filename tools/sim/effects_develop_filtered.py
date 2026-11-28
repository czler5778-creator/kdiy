"""「从 3 张随机<国家>精英单位中选择 1 张加入手牌」＝**按筛选词的开发**（ITEM-0091，goal 第 9 批）。

**依据**：`data/mechanics/用户游戏词条规则-2026-10-04.md` 能力类 15——开发＝**从特定卡池随机 3 张中选择 1 张**
加入手牌；`zone_ops_program` 的区操作表也把「开发 N 张<限定>」列为 `develop`（需 `choice`）。
具名池形式（「从“A”、“B”和“C”中开发 1 张」）早已由 `effects_generate.develop_named` 承担；
本层补的是**筛选词池**形式，实测 5 张：

  · `a_few_good_men`「从 3 张随机美国精英单位中选择 1 张加入手牌。」
  · `afrika_korps`「…德军精英单位…」／`heroes_of_the_soviet_union`「…苏联…」
  · `his_majestys_chosen`「…英国…」／`soul_of_old_japan`「…日本…」

筛选词只认 **<国家>精英**：国家走 `effect_lang.FACTION_WORDS`（含同义词「德军」→德国），
「精英」按所有者裁定 **R21**＝卡池 `rarity == 'Elite'`。其余筛选词（兵种、能力词、主国…）一律拒绝。

**未核实（写进返回值 assumption）**：未被选中的候选**留在卡池**（不改变卡池，官方未说明是否置底）；
候选与选择都由调用方显式给出（`requires_choice=True`，没有 choice 时如实拒绝、零改动）。
"""
import re

from effect_lang import FACTION_WORDS
from effect_registry import declare_priority, pattern
from facts import HAND, HAND_LIMIT

declare_priority(('develop_filtered',))

DEVELOP_FILTERED_RE = re.compile(
    r'^从 *(?P<count>\d+) *张随机(?P<filter>[^，。]{1,12}?)中选择 *(?P<k>\d+) *张加入手牌。?$')
# 同义国家词（卡面用「德军」，卡池 faction 用 Germany）
FACTION_SYNONYMS = {'德军': '德国', '美军': '美国', '日军': '日本', '苏军': '苏联',
                    '英军': '英国', '法军': '法国', '意军': '意大利', '波军': '波兰'}

ASSUMPTION = ('开发按"从卡池随机 N 张选 1"实现（词条规则能力类 15）；未选中的候选留在卡池（是否置底未核实）；'
              '必须由调用方给出显式 choice，否则零改动拒绝')


@pattern('develop_filtered')
def _develop_filtered(actions, side, text, card_id):
    match = DEVELOP_FILTERED_RE.match((text or '').strip())
    if match is None:
        return None
    count, pick = int(match.group('count')), int(match.group('k'))
    if count < 2 or pick != 1:
        return None
    raw = match.group('filter').strip()
    for suffix in ('单位', '卡牌', '牌'):
        if raw.endswith(suffix):
            raw = raw[:-len(suffix)]
    if not raw.endswith('精英'):
        return None
    nation = raw[:-len('精英')].strip()
    nation = FACTION_SYNONYMS.get(nation, nation)
    faction = FACTION_WORDS.get(nation)
    if faction is None:
        return None

    def run(actions_, side_, target=None, *, choice=None, options=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法判定开发池', 'assumption': ASSUMPTION}
        gs = actions_.gs
        # 轮 265 修：牌文要求「精英**单位**」——池必须同时限兵种（此前只按 rarity 过滤，
        # 实测会抽到 Elite 指令牌，导致 5 张选择族"执行了但语义错"）。
        _unit_types = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
        pool = [cid for cid, row in gs.facts.catalog.cards.items()
                if row.get('faction') == faction and (row.get('rarity') or '') == 'Elite'
                and row.get('type') in _unit_types]
        base = {'faction': faction, 'filter': raw, 'pool_size': len(pool),
                'assumption': ASSUMPTION, 'basis': 'owner_ruling_official（R21：精英＝rarity Elite）'}
        if not pool:
            return dict(base, ok=False, reason='卡池里没有%s精英单位' % nation)
        if options is None:
            import random_ops
            rng = random_ops.effect_rng(actions_)
            options = rng.pick(pool, min(count, len(pool)))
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
        gs.log.append(('develop_filtered', side_, inst.inst, picked, choice))
        return dict(base, ok=True, options=options, developed=picked, hand=inst.inst)

    return {'name': 'develop_filtered', 'count': count, 'faction': faction,
            'run': run, 'requires_target': False, 'requires_choice': True,
            'assumption': ASSUMPTION}
