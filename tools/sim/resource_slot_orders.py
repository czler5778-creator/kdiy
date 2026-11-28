"""“额外获得指挥点槽”八张官方指令的逐卡执行裁决。

共用接口是 `Actions.play_order`。只有整张牌已由一个完整模板或专用分支结算时才计为接线；
条件、延迟和多子句卡即使某个子句能编译，也继续保持缺口。
"""


FAMILY = {
    'america_at_war': ('额外获得 1 个指挥点槽。若剩余指挥点数不小于 2，抽 1 张牌。',
                       None, '剩余指挥点条件及后续抽牌未形成完整计划'),
    'asw_patrol': ('额外获得 3 个指挥点槽。若美国是盟国，随机消灭 1 个敌方单位。',
                   None, '盟国条件及随机消灭未形成完整计划'),
    'depth_charges': ('额外获得 1 个指挥点槽。使友方总部具有烟幕，直到下个友方回合开始。',
                      'depth_charges_slot_and_hq_smoke', None),
    'in_hour_of_need': ('额外获得 2 个指挥点槽。', 'grant_cp_slot', None),
    'retribution_i': ('造成 3 点伤害。抽 3 张牌。额外获得 3 个指挥点槽。使所有友方单位获得 +3+3。',
                      None, '四个效果尚未由同一完整计划结算'),
    'southern_plan': ('额外获得 1 个指挥点槽。敌方失去 1 个指挥点槽。',
                      None, '敌方失去的是指挥点槽，不能用失去当前指挥点近似'),
    'the_war_machine': ('额外获得 1 个指挥点槽。', 'grant_cp_slot', None),
    'war_bonds': ('额外获得 2 个指挥点槽。下个友方回合开始时，额外抽 1 张牌。',
                  None, '下个友方回合开始的延迟抽牌未接入'),
}


def adjudicate(facts, card_id):
    spec = FAMILY.get(card_id)
    if spec is None:
        return None
    expected, template, reason = spec
    if (facts.get(card_id).get('effect') or '').strip() != expected:
        return {'state': 'blocked', 'reason': '官方牌文版本已变化'}
    if reason:
        return {'state': 'blocked', 'reason': reason}
    return {'state': 'executable', 'template': template}


def executable_card_ids(facts):
    return tuple(sorted(card_id for card_id in FAMILY
                        if adjudicate(facts, card_id)['state'] == 'executable'))
