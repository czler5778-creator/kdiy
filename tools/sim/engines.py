"""L1 引擎识别：判断一个卡组是否具备某类"可重复引擎"，并列出**缺哪一件**。

与 L0（`tools/mvp/archetype.py::engine_verify`）的区别：L0 只核对牌文前提与算术；
这里产出的是**可交给执行器跑的引擎描述**（触发件／受益人／循环用的牌），
再由 `interface.run` 实际执行。
"""
from sources import CARD_TEXT, Sourced

# 判据（全部来自牌文原文）
RETREAT_TRIGGER_TEXT = '友方部署单位时'          # 别-4：友方部署单位时，本单位撤退
SELF_LEAVE_TEXT = '本单位撤退'
LEAVE_PAYOFF_TEXT = '不因消灭离开战场时'          # 金泽联队
COST_AURA_TEXT = '友方单位具有'                  # 别-4：友方单位具有 -2 花费
PROTECT_GRANT_TEXT = '无法撤退'                  # 背水一战
HAND_TO_UNIT_TEXT = '将其转换为 1 个单位'         # 监视

SLOT_DEPLOY_RETREAT = '部署-撤退-离场收益循环'


class EngineNeeds:
    """引擎所需材料：名称 + 判定函数。"""

    def __init__(self, key, label, text, hint, source=CARD_TEXT):
        self.key, self.label, self.text, self.hint, self.source = key, label, text, hint, source


NEEDS = (
    EngineNeeds('trigger', '触发件（友方部署单位时离场）', RETREAT_TRIGGER_TEXT,
                '需要一张"友方部署单位时，本单位撤退/返回手牌"的单位'),
    EngineNeeds('payoff', '离场收益（不因消灭离开战场）', LEAVE_PAYOFF_TEXT,
                '需要一张"单位不因消灭离开战场时…"的受益牌'),
    EngineNeeds('reducer', '减费件（友方单位具有 -N 花费）', COST_AURA_TEXT,
                '需要一张"友方单位具有 -N 花费"的光环牌，才能把循环费降到 0'),
    EngineNeeds('protect', '保护件（无法撤退）', PROTECT_GRANT_TEXT,
                '需要给其中一张贴"无法撤退"，否则两张会互相撤走、循环不成立'),
)


def detect(catalog_cards, facts, counts):
    """识别"部署-撤退-离场收益循环"是否具备全部材料；缺件时逐条列出。"""
    found = {need.key: [] for need in NEEDS}
    for card_id, count in counts.items():
        text = facts.get(card_id)['effect']
        for need in NEEDS:
            if need.text in text:
                found[need.key].append({'card_id': card_id, 'name': facts.get(card_id)['name'],
                                        'count': count})
    missing = [{'key': need.key, 'label': need.label, 'hint': need.hint}
               for need in NEEDS if not found[need.key]]
    # 循环体＝同时是触发件且自己会撤退的牌（别-4）；受益人是离场收益牌。
    loop_cards = [row['card_id'] for row in found['trigger']
                  if SELF_LEAVE_TEXT in facts.get(row['card_id'])['effect']]
    return {
        'kind': SLOT_DEPLOY_RETREAT,
        'available': not missing,
        'found': found,
        'missing': missing,
        'loop_card_ids': loop_cards,
        'payoff_card_ids': [row['card_id'] for row in found['payoff']],
        'protect_card_ids': [row['card_id'] for row in found['protect']],
        'reducer_card_ids': [row['card_id'] for row in found['reducer']],
        'verdict': ('材料齐备：可执行 %s' % SLOT_DEPLOY_RETREAT) if not missing
                   else '循环不成立：缺少 %s' % '、'.join(m['label'] for m in missing),
        'scope': '材料判定依据牌文原文；能否真的循环由执行器实跑决定（见 interface.run）',
    }

# ── 第二类引擎：动作回蓝循环（虎王坦克）────────────────────────
ACTION_CP_TEXT = '本单位部署或行动后'
ACTION_CP_PER_UNIT_TEXT = '每有 1 个友方德国单位，获得'
SLOT_ACTION_CP = '行动回蓝循环'


def detect_action_cp(facts, counts, faction='Germany'):
    """识别"行动后按部队规模回指挥点"的引擎（虎王坦克）。

    材料：① 回蓝单位（牌文含"本单位部署或行动后…每有 1 个友方德国单位，获得 N 个指挥点"）；
          ② 足够的同国部队规模（否则回蓝量不足以覆盖行动费）；
          ③ 该单位必须有官方行动费记录。
    """
    found = []
    for card_id, count in counts.items():
        text = facts.get(card_id)['effect']
        if ACTION_CP_PER_UNIT_TEXT in text and ACTION_CP_TEXT in text:
            facts_row = facts.get(card_id)
            found.append({'card_id': card_id, 'name': facts_row['name'], 'count': count,
                          'operation_cost': facts_row['operation_cost']})
    missing = []
    if not found:
        missing.append({'key': 'cp_unit', 'label': '回蓝单位（部署或行动后按部队规模回指挥点）',
                        'hint': '需要一张"本单位部署或行动后，每有 1 个友方德国单位，获得 N 个指挥点"的单位'})
    else:
        no_ops = [row['name'] for row in found if type(row['operation_cost']) is not int]
        if no_ops:
            missing.append({'key': 'operation_cost',
                            'label': '官方行动费记录（%s）' % '、'.join(no_ops),
                            'hint': '没有行动费就无法判定每轮行动成本，执行器会抛"不可判定"'})
    return {'kind': SLOT_ACTION_CP, 'available': not missing, 'found': {'cp_unit': found},
            'missing': missing, 'loop_card_ids': [row['card_id'] for row in found],
            'verdict': ('材料齐备：可执行 %s' % SLOT_ACTION_CP) if not missing
                       else '循环不成立：缺少 %s' % '、'.join(m['label'] for m in missing),
            'scope': '回蓝量＝2×在场同国单位数（读牌文）；能否反复行动由执行器实跑决定'}
