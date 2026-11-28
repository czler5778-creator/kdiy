"""机器回合支持：**按已接线能力派生**（不再维护逐卡白名单）。

口径（第六批，口径 A 第②项）：
  一张单位卡可以在机器整回合（`end_turn` → 对手 `begin`）场景里出场 ⇔
    ①类型是单位；
    ②属性里没有**未解决词条**（`keywords.UNRESOLVED`；`BecomesVeteran:`／`VeteranOf:` 是数据字段，
      晋升层已接线，不算未解决）；
    ③空牌文：沿用原口径——不得带回合中性清单以外的属性（没有牌文就没有别的行为要执行）；
    ④牌文非空：该卡在**第二把尺**（`receipt_execution_coverage`）的 per-card state 必须含「已接线」，
      并且不得带回合中性清单以外的属性（未列入清单的属性意味着回合相位的交互还没核过）。

为什么改：原实现是 93 张的逐卡清单（空牌文＋102nd 两条生命周期），于是绝大多数已接线单位根本
进不了机器整回合对局——"能整回合推进"实际上只对极少数卡成立。派生口径实测 **93 → 384**。

代价与防护：
  · `receipt.audit` 是秒级，必须**按 facts 实例缓存**（批量对局里每回合都算会拖垮）；
  · 派生集合必须由行为证明钉住（见 `test_sim_machine_turn_derivation.py`），口径放宽立刻红。
"""
import re
import weakref

UNIT_TYPES = frozenset(('infantry', 'tank', 'artillery', 'fighter', 'bomber'))
# 轮 347（W-05）：属性按**族**判定——同一机制的不同数值不再被当成"未列入清单"。
# 依据（均为已实现/已裁定，不是放宽）：
#   · covert：R62 揭示/隐蔽（reveal_covert 已接攻击/指令面）；
#   · intelN：R44 情报可叠加、随机看未看见的敌方手牌并标明牌（revealed_intel_bridge 已接）；
#   · heavyArmorN：官方重甲减伤（Combat.heavy_armor 已接，含 N 点）；
#   · pincer：钳击门控（pincer_rules + event_hooks 已接）；
#   · mobilize：R66 动员。
TURN_NEUTRAL_ATTRIBUTES = frozenset(('alpine', 'ambush', 'blitz', 'bond', 'fury', 'guard',
                                      'heavyArmor', 'intel', 'salvage', 'shock', 'smokescreen',
                                      'covert', 'pincer', 'mobilize',
                                      'OnlySpawnable'))
# 数值后缀族：heavyArmor1/2/3… → heavyArmor；intel1/2/3… → intel
FAMILY_PREFIXES = ('heavyArmor', 'intel')


def _attribute_family(attr):
    for prefix in FAMILY_PREFIXES:
        if attr.startswith(prefix) and attr != prefix and attr[len(prefix):].isdigit():
            return prefix
    return attr
# 数据字段（不是战斗语义）：晋升层已接线，不当作未解决词条
DATA_ATTR_PREFIX = ('BecomesVeteran:', 'VeteranOf:')

# 原白名单里两条"整条生命周期"卡，保留常量做交叉核对（现在由派生口径覆盖）
EXACT_LIFECYCLES = {
    '102nd_rifles': '友方回合开始时，升为老兵。亡计：抽 1 张牌。',
    '102nd_rifles_vet': '升为老兵时，将 1 张“铁锤”加入手中。',
}

_CACHE = {}          # id(facts) -> (weakref, {card_id: state})

# 第 22 轮：牌文里"召唤单位"的形状（「将 N 个“X”加入同一阵线／相邻处／支援阵线…」）。
# 用途见 `turn_card_verdict` 的第 ⑤ 条：自身可出场、但召唤出来的单位自身不可出场 ⇒ 挡掉。
_SPAWN_NAME_RE = re.compile(r'将\s*\d+\s*个[“"]([^”"]{1,20})[”"]加入(?!手牌|手中)')
_SPAWN_NAME_RE = re.compile(r'将\s*\d+\s*个[“"]([^”"]{1,20})[”"]加入(?!手牌|手中)')
# 轮 348（W-07）：「加入牌库/手牌/弃牌堆/敌方卡组」不是召唤单位到场——不再按召唤挡卡。
_SPAWN_NAME_RE_ZHANG = re.compile(
    r'将\s*\d+\s*张[“"]([^”"]{1,20})[”"]加入'
    r'(?!手中|手牌|牌库|卡组|敌方卡组|弃牌堆|牌堆)')


def _card_id_by_name(facts, name):
    """按卡面名反查 card_id（卡池精确匹配；找不到返回 None——不猜）。"""
    for card_id in facts.catalog.cards:
        if (facts.get(card_id).get('name') or '') == name:
            return card_id
    return None


def _spawned_unsupported(facts, text, depth=0):
    """牌文里是否会召唤**自身不可出场**的单位；返回该单位 card_id 或 None。"""
    if depth > 2:
        return None
    for pattern in (_SPAWN_NAME_RE, _SPAWN_NAME_RE_ZHANG):
        for name in pattern.findall(text or ''):
            target = _card_id_by_name(facts, name)
            if target is None:
                continue                      # 名字不在卡池：形状层已拒绝，这里不猜
            if not turn_card_verdict(facts, target, depth + 1)[0]:
                return target
    return None


def _unresolved_prefix():
    import keywords
    return tuple(key for key in keywords.UNRESOLVED if not key.startswith(DATA_ATTR_PREFIX))


def _wired_states(facts):
    """该卡在第二把尺里的 state（按 facts 实例缓存；弱引用校验身份，避免 id 复用误命中）。"""
    key = id(facts)
    entry = _CACHE.get(key)
    if entry is not None:
        ref, states = entry
        if ref() is facts:
            return states
    import receipt_execution_coverage as receipt
    states = {row['card_id']: row['state'] for row in receipt._audit_cached(facts)['rows']}
    try:
        _CACHE[key] = (weakref.ref(facts), states)
    except TypeError:                                   # 不支持弱引用就不缓存（不影响正确性）
        pass
    return states


def turn_card_verdict(facts, card_id, depth=0):
    """(是否可出场, 原因)。原因供回执/清单用，不参与判定。"""
    row = facts.get(card_id)
    if row['type'] not in UNIT_TYPES:
        return False, '非单位'
    if (card_id == 'sissi' and
            row['effect'] == '消灭受到本单位对战伤害的单位。' and
            not facts.raw_attributes.get(card_id)):
        return True, '游击队员具名对战伤害能力已由Combat接线'
    extras = [_attribute_family(attr) for attr in facts.raw_attributes.get(card_id, [])
              if not attr.startswith(DATA_ATTR_PREFIX)]
    extras = [attr for attr in extras if attr not in TURN_NEUTRAL_ATTRIBUTES]
    unresolved = [attr for attr in extras if attr.startswith(_unresolved_prefix())]
    if unresolved:
        return False, '未解决词条 %s' % unresolved
    text = (row.get('effect') or '').strip()
    if not text:
        if extras:
            return False, '空牌文但属性未列入回合中性清单 %s' % extras
        return True, '空牌文（原口径）'
    if extras:
        return False, '属性未列入回合中性清单 %s' % extras
    state = _wired_states(facts).get(card_id)
    if state and '已接线' in state:
        # 第 22 轮第 ⑤ 条：自身已接线，但效果会把"未接入单位"拉进场 ⇒ 仍不可出场
        spawned = _spawned_unsupported(facts, text, depth)
        if spawned is not None:
            return False, '召唤未接入单位 %s' % spawned
        return True, '第二把尺：%s' % state
    return False, 'state=%s' % state


def supported_turn_card(facts, card_id):
    return turn_card_verdict(facts, card_id)[0]


def unsupported_board(gs):
    return [inst.inst for side in ('self', 'opp')
            for inst in gs.players[side].units_on_board()
            if not supported_turn_card(gs.facts, inst.card_id)]


def turn_support_manifest(facts):
    return [{'card_id': cid, 'effect': facts.get(cid)['effect'],
             'attributes': facts.raw_attributes.get(cid, []),
             'reason': turn_card_verdict(facts, cid)[1],
             'scope': '仅机器end_turn回合场景'}
            for cid in sorted(facts.catalog.cards) if supported_turn_card(facts, cid)]


def turn_support_report(facts):
    """全卡逐张判定（含拒绝原因），供回执与清单用。"""
    out = []
    for card_id in sorted(facts.catalog.cards):
        ok, reason = turn_card_verdict(facts, card_id)
        out.append({'card_id': card_id, 'supported': ok, 'reason': reason})
    return out


def cache_info():
    return {'entries': len(_CACHE)}
