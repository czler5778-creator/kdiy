"""L2 关键词表：官方词条 → 可执行语义。

原则：**只实现有确切依据的语义**；语义含歧义或未查证的一律列在 `UNRESOLVED`，
由调用方抛"不可判定"，不得静默当无效果（那会让 AI 得出错误结论）。

词条来源：官方 Wiki 游戏知识／项目规则手册（`extra_input_skill/references/kards-rules.md`）。
"""
from sources import OFFICIAL, Sourced

SOURCE_KEYWORDS = Sourced(
    '词条语义：闪击/烟幕/守护/伏击/重甲/狂热/山地/钳击/情报/修复/动员/老兵/协力/隐秘',
    OFFICIAL, '项目规则手册·词条表；官方 Wiki 游戏知识')

# ── 已实现（有确切语义）──────────────────────────────────────
IMPLEMENTED = {
    'blitz': '部署当回合即可行动（否则召唤失调）',
    'guard': '相邻的非守护单位不能被轰炸机／炮兵以外的敌军攻击',
    'smokescreen': '行动前不能被敌方单位攻击；行动后失去',
    'ambush': '每回合首次被攻击时先造成伤害；若攻击者被消灭则其伤害作废',
    'heavyArmorN': '受到的对战伤害减少 N（上限 3）；对指令/效果伤害无效',
    'fury': '每回合可攻击两次（本层按"行动上限＋1"实现）',
    'pincer': '钳击：本单位攻击并消灭 1 个单位时，触发钳击效果（由具体牌规则处理）',
    'alpine': '山地：不受"撤退"类效果影响（本层按撤退免疫实现）',
    'intelN': '情报 N：显示对手 N 张非明牌手牌（可见性模型已实现）',
    'covert': '隐秘：不能被对手指定为目标（直到其行动）',
}

# ── 未解决（必须抛不可判定，不得静默忽略）────────────────────
UNRESOLVED = {
    'BecomesVeteran': '老兵晋升（升级触发与面板变化需逐张牌文核对）',
    'VeteranOf': '老兵来源标识（数据字段，非战斗语义）',
    'OnlySpawnable': '仅可由生成产生（组卡限制，非战斗语义）',
    'bond': '协力：相邻同名/同国单位的加成规则未查证',
    'salvage': '打捞：从弃牌堆取回的时机与张数未查证',
}

ACTION_LIMIT = {'fury': 2}
DEFAULT_ACTION_LIMIT = 1

# 第五批：牌文里用的**词条中文名 → 卡池属性键**（译名表，来源＝上面的官方词条清单）。
# 用途：部署观察者等族要在牌文里按"山地/守护/闪击…"筛单位，而卡池存的是英文键。
# 只列**卡池里真实存在**的键（`facts.raw_attributes` 实测），查不到的词一律判"判不出来"→ 拒绝。
KEYWORD_NAMES = {
    '闪击': 'blitz', '烟幕': 'smokescreen', '守护': 'guard', '伏击': 'ambush',
    '狂热': 'fury', '山地': 'alpine', '钳击': 'pincer', '隐秘': 'covert',
    '隐蔽': 'covert', '动员': 'mobilize', '冲击': 'shock', '协力': 'bond',
    '打捞': 'salvage', '重甲': 'heavyArmor',
    # 所有者裁定 R42（2026-10-18，原话「是，是」）：「奋战」＝`fury`（与「狂热」同一词条键）
    '奋战': 'fury',
}


def attribute_for_word(word):
    """词条中文名 → 卡池属性键；认不出来返回 None（调用方必须据此拒绝，不得猜）。"""
    return KEYWORD_NAMES.get((word or '').strip())


def has_word(facts, inst, word):
    """该实例是否具有牌文里那个词条（重甲按 heavyArmorN 前缀匹配）。"""
    key = attribute_for_word(word)
    if key is None:
        return None                      # 判不出来
    attributes = facts.effective_attributes(inst)
    if key == 'heavyArmor':
        return any(a.startswith('heavyArmor') for a in attributes)
    return key in attributes


def action_limit(facts, inst):
    """该单位每回合可行动次数（狂热＝2）。"""
    attrs = facts.effective_attributes(inst)
    limit = DEFAULT_ACTION_LIMIT
    for key, value in ACTION_LIMIT.items():
        if key in attrs:
            limit = max(limit, value)
    return limit


def action_index(facts, inst):
    """该单位本回合**已**行动次数（`action_used` 由整数计数承载时读取）。"""
    used = getattr(inst, 'action_used', 0)
    return used if isinstance(used, int) else (1 if used else 0)


def has(facts, inst, keyword):
    """是否具有该词条：**卡面自带** ∪ **由效果临时获得**。"""
    return keyword in facts.effective_attributes(inst)


def lose_smokescreen(facts, inst):
    """行动造成的烟幕状态转换；仅首次从有效变为失效时返回 True。

    后续「失去烟幕时」观察者应接在这一共用入口，不能分别监听移动/攻击。
    """
    if not has(facts, inst, 'smokescreen') or inst.lost_smokescreen:
        return False
    inst.lost_smokescreen = True
    return True


def remove_keywords(actions, inst, names):
    """剥夺目标原生及授予词条；烟幕经统一事件入口触发观察者。"""
    from actions import Event

    removed = []
    for name in names:
        if name == 'deathrattle':
            inst.lost_deathrattle = True
            removed.append(name)
        elif name == 'smokescreen':
            if lose_smokescreen(actions.gs.facts, inst):
                actions.drain_events(Event('smokescreen_lost', side=inst.owner, inst=inst))
                removed.append(name)
            inst.removed_keywords.add(name)
            inst.granted_keywords.discard(name)
        elif name in ('guard', 'ambush'):
            if name in actions.gs.facts.effective_attributes(inst):
                removed.append(name)
            inst.removed_keywords.add(name)
            inst.granted_keywords.discard(name)
        else:
            raise ValueError('不支持剥夺词条: ' + name)
    return removed


def unresolved_attrs(facts, inst):
    """该单位身上**未解决**的词条（调用方可据此抛"不可判定"）。"""
    return sorted(a for a in facts.effective_attributes(inst)
                  if a in UNRESOLVED)


def describe():
    """给 AI／回执看的词条表。"""
    return {
        'implemented': dict(IMPLEMENTED),
        'unresolved': dict(UNRESOLVED),
        'note': '未解决词条必须抛"不可判定"，不得当作无效果',
    }
