"""群体增益的「计数／具名／排除」三形状（ITEM-0091，2026-10-16；goal 第 1 批：derivable-now 之一）。

为什么单列一层：`effect_lang.aoe_buff_friendly` 已经承担「使（所有|其他|全体）友方<阵营/兵种>获得 +A+B」，
并在 docstring 里**明确拒绝**引号卡名与「非<阵营>」——本层补的就是它拒掉的那三种写法，外加"按数量"的整组增益：
逐卡来源＝全量分析的 `derivable-now`（语义 op 已全被我方引擎覆盖，只差形状接线）。

  · `503rd_motors`「部署：使所有友方“轻步兵”获得 +1+1。」            → `aoe_buff_named_unit`
  · `the_alliance`「使所有友方非美国单位获得 +2+2。」                  → `aoe_buff_excluding_faction`
  · `ancestral_call`「使所有友方单位获得等同于同一阵线其他单位数量的攻击力。」 → `aoe_buff_by_lane_peers`
  · `the_big_three`「使所有友方单位每有 1 个不同国家的友方单位，获得一次 +1+1。」 → `aoe_buff_by_distinct_factions`

写入路径与 `aoe_buff_friendly` 相同（`inst.attack_delta` / `inst.defense_delta`），**不另写第二份数值口径**。
拒绝优先：卡名解析不了／阵营未登记／形状不符 → 编译期返回 None（牌留给未命中，不猜）。

未核实（写进返回值 assumption）：
  · 「同一阵线其他单位数量」按**结算时**同阵线（zone）内其他友方单位计数（不含自己），
    不区分"本单位是否在该阵线"；牌文未说明时点。
  · 「每有 1 个不同国家的友方单位」＝在场友方单位的**不同阵营数**（faction 字段），不含手牌/卡组/总部。
"""
import re

from effect_lang import FACTION_WORDS
from effect_registry import declare_priority, pattern
from spawn_ops import resolve_named_unit

declare_priority(('aoe_buff_named_unit', 'aoe_buff_excluding_faction',
                  'aoe_buff_by_lane_peers', 'aoe_buff_by_distinct_factions'))

NAMED_RE = re.compile(r'^(?:(?:部署|亡计|指令)：)?使 *(?:所有|全体) *友方 *[“"](?P<name>[^”"]+)[”"] *(?:获得|得到) *'
                      r'\+(?P<attack>\d+)\+(?P<defense>\d+)。?$')
EXCLUDING_RE = re.compile(r'^(?:(?:部署|亡计|指令)：)?使 *(?:所有|全体) *友方 *非(?P<faction>[^，。]{1,4}?)(?:单位)? *(?:获得|得到) *'
                          r'\+(?P<attack>\d+)\+(?P<defense>\d+)。?$')
LANE_PEERS_RE = re.compile(r'^(?:(?:部署|亡计|指令)：)?使 *(?:所有|全体) *友方单位 *获得等同于 *同一阵线其他单位数量 *的攻击力。?$')
DISTINCT_RE = re.compile(r'^(?:(?:部署|亡计|指令)：)?使 *(?:所有|全体) *友方单位 *每有 *1 *个不同国家的友方单位，? *获得一次 *'
                         r'\+(?P<attack>\d+)\+(?P<defense>\d+)。?$')

ASSUMPTION = ('数量/集合在结算时读取；「同一阵线其他单位」按 zone 内其他友方单位计数（不含自己）；'
              '「不同国家」按在场友方单位的 faction 去重（不含手牌/卡组/总部）')


def _buff(inst, attack, defense):
    inst.attack_delta += attack
    inst.defense_delta += defense


@pattern('aoe_buff_named_unit')
def _aoe_buff_named_unit(actions, side, text, card_id):
    """使（所有）友方“<卡名>”获得 +A+B。

    卡名解析在**结算时**做（编译期拿不到卡池）：解析不到就整条拒绝、零状态改动——
    与 `effect_lang` 侧具名模板同一口径（编译只锁定形状与数字，名字留给运行时核对）。
    """
    match = NAMED_RE.match((text or '').strip())
    if match is None:
        return None
    attack, defense = int(match.group('attack')), int(match.group('defense'))
    name = match.group('name')

    def run(actions_, side_, target=None):
        request = resolve_named_unit(actions_.gs.facts, name)
        if not request.ok:
            return {'ok': False, 'reason': request.reason, 'named': name, 'assumption': ASSUMPTION}
        hits = []
        for inst in actions_.gs.players[side_].units_on_board():
            if inst.card_id != request.card_id:
                continue
            _buff(inst, attack, defense)
            hits.append(inst.inst)
        return {'ok': True, 'attack': attack, 'defense': defense, 'hits': hits,
                'named': name, 'named_card_id': request.card_id, 'assumption': ASSUMPTION}

    return {'name': 'aoe_buff_named_unit', 'attack': attack, 'defense': defense, 'named': name,
            'run': run, 'requires_target': False, 'assumption': ASSUMPTION}


@pattern('aoe_buff_excluding_faction')
def _aoe_buff_excluding_faction(actions, side, text, card_id):
    """使（所有）友方非<阵营>单位获得 +A+B（阵营词必须已登记）。"""
    match = EXCLUDING_RE.match((text or '').strip())
    if match is None:
        return None
    faction = FACTION_WORDS.get(match.group('faction').strip())
    if faction is None:
        return None
    attack, defense = int(match.group('attack')), int(match.group('defense'))

    def run(actions_, side_, target=None):
        hits, skipped = [], []
        for inst in actions_.gs.players[side_].units_on_board():
            if actions_.gs.facts.get(inst.card_id)['faction'] == faction:
                skipped.append(inst.inst)
                continue
            _buff(inst, attack, defense)
            hits.append(inst.inst)
        return {'ok': True, 'attack': attack, 'defense': defense, 'hits': hits,
                'excluded_faction': faction, 'excluded': skipped, 'assumption': ASSUMPTION}

    return {'name': 'aoe_buff_excluding_faction', 'attack': attack, 'defense': defense,
            'excluded_faction': faction, 'run': run, 'requires_target': False, 'assumption': ASSUMPTION}


@pattern('aoe_buff_by_lane_peers')
def _aoe_buff_by_lane_peers(actions, side, text, card_id):
    """使所有友方单位获得等同于同一阵线其他单位数量的攻击力（逐单位各算各的）。"""
    if LANE_PEERS_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None):
        units = actions_.gs.players[side_].units_on_board()
        by_zone = {}
        for inst in units:
            by_zone.setdefault(inst.zone, []).append(inst)
        grants = []
        for inst in units:
            peers = len(by_zone.get(inst.zone, [])) - 1
            _buff(inst, peers, 0)
            grants.append({'unit': inst.inst, 'attack': peers})
        return {'ok': True, 'hits': [row['unit'] for row in grants], 'grants': grants,
                'assumption': ASSUMPTION}

    return {'name': 'aoe_buff_by_lane_peers', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('aoe_buff_by_distinct_factions')
def _aoe_buff_by_distinct_factions(actions, side, text, card_id):
    """使所有友方单位每有 1 个不同国家的友方单位，获得一次 +A+B。"""
    match = DISTINCT_RE.match((text or '').strip())
    if match is None:
        return None
    attack, defense = int(match.group('attack')), int(match.group('defense'))

    def run(actions_, side_, target=None):
        units = actions_.gs.players[side_].units_on_board()
        factions = {actions_.gs.facts.get(inst.card_id)['faction'] for inst in units}
        factions.discard(None)
        count = len(factions)
        hits = []
        for inst in units:
            _buff(inst, attack * count, defense * count)
            hits.append(inst.inst)
        return {'ok': True, 'attack': attack * count, 'defense': defense * count,
                'distinct_factions': count, 'hits': hits, 'assumption': ASSUMPTION}

    return {'name': 'aoe_buff_by_distinct_factions', 'attack': attack, 'defense': defense,
            'run': run, 'requires_target': False, 'assumption': ASSUMPTION}
