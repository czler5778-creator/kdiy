r"""**按目标自身对战词条数的攻击加成**（ITEM-0091，goal 轮 190；`kv1s`）。

牌文（CN）「其他友方单位每有 1 个对战词条，其具有 +1 攻击力。」
EN："Your other units have +1 attack for each of their combat keywords."

语义要点：
  · 加成**来自**持有该牌文的单位（`kv1s` 在场才生效），作用于**其他**友方单位；
  · 加成量取决于**目标自身**的对战词条数（不是来源、也不是全场合计）；
  · 每次读面板重算（与其他光环同口径），`kv1s` 离场/被抑制即失效。

消费点：`auras.attack_delta`（追加 `keyword_scaling_aura.attack_bonus`）；通道认账：`card_rule_channels`。
"""
ASSUMPTION = ('"对战词条"＝`combat_keywords.KEYWORDS` 的 7 类；加成＝目标自身词条数 ×1；'
              '只作用于**其他**友方单位（不含来源自身）；每次读面板重算')

SOURCE_TEXT = '其他友方单位每有 1 个对战词条，其具有 +1 攻击力。'


def _has_source(gs, side, besides=None):
    for inst in gs.players[side].units_on_board():
        if besides is not None and getattr(inst, 'inst', None) == getattr(besides, 'inst', None):
            continue
        if (gs.facts.effective_text(inst) or '').strip() == SOURCE_TEXT:
            return inst
    return None


def attack_bonus(gs, inst):
    """目标单位从"其他友方 kv1s 型来源"获得的攻击加成（每次调用按当前场面重算）。"""
    owner = getattr(inst, 'owner', None)
    if gs is None or inst is None or owner not in gs.players:
        return 0
    if getattr(inst, 'zone', None) not in ('support', 'frontline'):
        return 0
    source = _has_source(gs, owner, besides=inst)
    if source is None:
        return 0
    import combat_keywords
    return int(combat_keywords.count(gs.facts, inst))


def recognized(text):
    if (text or '').strip() != SOURCE_TEXT:
        return None
    return {'channel': 'keyword_scaling_aura',
            'planner': 'auras.attack_delta→keyword_scaling_aura.attack_bonus',
            'assumption': ASSUMPTION}
