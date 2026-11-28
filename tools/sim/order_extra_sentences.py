"""**额外句**执行器（goal 轮 55；轮 57 起**部署路径**也调用同一入口）。

挂点（同一实现，两个入口）：
  · `actions.play_order` —— **指令**的多句正文；
  · `deploy_effects.DeployEffectRule.apply` —— **单位部署**的多句正文。


背景：`tools/analysis/multi_sentence_audit.py` 实测 66 张卡"整段编译只认领一句、另一句被丢掉"
（`shelling`「…对其造成 1 点伤害。**敌方失去 1 个指挥点槽。**」是典型）。全量放开会动 66 张卡，
风险不可控 ⇒ 本层用**显式允许清单**：只跑已逐卡验证、且额外句**无条件且自足**的卡；
`expected_template` 必须与实时编译结果一致，否则**记日志跳过**（不硬跑、不猜）。

清单外的卡：一行不动（审计报告里保留完整清单，供后续按批逐张核实）。
"""
EXTRA_SENTENCES = {
    # `shelling`「压制所有敌方单位，对其造成 1 点伤害。敌方失去 1 个指挥点槽。」
    #   整段 → `suppress_all_typed`（只管前半）；额外句无条件、作用于敌方。
    #   注意：`lose_cp` 管的是**指挥点**，本条是**槽** ⇒ 用 `lose_cp_slot`（本轮实测发现原映射错误）
    'shelling': [{'sentence': '敌方失去 1 个指挥点槽。', 'expected_template': 'lose_cp_slot',
                  'side': 'enemy'}],
    # `anders_army`「抽 2 张牌。对友方总部造成 2 点伤害。」
    #   整段 → `damage_own_hq`（只认领后半）；额外句无条件、作用于本方。
    'anders_army': [{'sentence': '抽 2 张牌。', 'expected_template': 'draw'}],
    # goal 轮 56：按审计清单（`multi-sentence-audit.json`）逐条核对后追加 6 张——
    # 全部是**指令**、额外句**无条件且自足**（不需要外部目标），模板与实时编译一致：
    'sincerely_yours': [{'sentence': '抽 2 张牌。', 'expected_template': 'draw'}],
    'radar': [{'sentence': '抽 1 张牌。', 'expected_template': 'draw'}],
    'retribution_e': [{'sentence': '抽 1 张牌。', 'expected_template': 'draw'}],
    # `hq_defense` 把传入的 `side` 当**接收方**（不解析措辞）⇒ 用 `side_mode='wording'`
    'attack_in_the_colonies': [{'sentence': '使友方总部获得 +5 防御力。',
                                'expected_template': 'hq_defense', 'side_mode': 'wording'}],
    # goal 轮 100：`respite` 已改由整卡锚定模板 `aoe_buff_then_enemy_hq_defense` **独家结算**
    # （含「使敌方总部获得 +5 防御力」这句）⇒ 从本白名单移除，避免**双结算**（此前实测 +10 而非 +5）。
    'dug_in': [{'sentence': '将 1 张“转变战法”洗入卡组。',
                'expected_template': 'shuffle_named_into_deck'}],
    # goal 轮 57：**部署路径**的额外句（`deploy_effects` 调用同一执行器）。
    # `332nd_engineer_regiment`「部署：额外获得 1 个指挥点槽。使友方总部获得 +2 防御力。」
    '332nd_engineer_regiment': [{'sentence': '使友方总部获得 +2 防御力。',
                                 'expected_template': 'hq_defense', 'side_mode': 'wording'}],
    # goal 轮 61：**"第一句被丢"**的同族卡（`tools/analysis/template_coverage_audit.py` 的候选清单
    # 逐张核对后接入）——此前只有"第二句被丢"那批入清单，这一批是胜者落在了**后面**的句子。
    'nzans': [{'sentence': '使友方总部获得 +3 防御力。', 'expected_template': 'hq_defense',
               'side_mode': 'wording'}],
    'field_hospital': [{'sentence': '完全修复所有友方单位。',
                        'expected_template': 'heal_group_filtered'}],
    'free_french_navy': [{'sentence': '抽取卡组顶行动花费为 3 的单位。',
                          'expected_template': 'draw_deck_top_filtered'}],
    'pressurized_cabin': [{'sentence': '将 1 张“B-29 超级堡垒”加入手牌。',
                           'expected_template': 'add_named_to_hand'}],
    # goal 轮 67：`dark_deeds` 的第二句（「抽 1 张牌。」）——第三句「下个友方回合结束时，将其弃掉。」
    # 的「其」＝**这张刚抽到的牌**（知识包 EN："Draw a card. Discard it…"），故抽牌必须先真的执行。
    'dark_deeds': [{'sentence': '抽 1 张牌。', 'expected_template': 'draw'}],
    # 轮 62：`ijn_akagi` **不入清单**——第二句「使其本回合具有 -2 花费」实测编译为 `cost_delta`
    # （**要求指定目标**），当额外句跑只会被拒；正确形状需要"手牌费用修正"模板，记承接。
    # **注意**：`mobile_defense`／`audacity`／`imperial_weapon_no_2` 的第二句是**延迟/进场效果**，
    # `destroy_target`／`damage_scaled_unit`／`set_cost_zero`／`cost_delta`（都要求指定目标），而牌文本身没有目标 ⇒
    # `play_order` 直接拒绝、整卡打不出。这不是"额外句"能修的，属**错模板**（同轮 58 的 `7075` 一类），
    # 修法＝让宽的模板**让位** + 补更具体的模板；已记入承接（轮 61 发现，附证据）。
}

ASSUMPTION = ('额外句按"主句结算成功后、按牌文顺序执行"实现；只跑**允许清单**内的卡，'
              '清单外一行不动（审计报告里有完整清单）')


def extras_for(card_id):
    return list(EXTRA_SENTENCES.get(card_id) or ())


def run_extras(actions, card_id, side):
    """`side`＝**施放方**（不是目标方）；目标由牌文措辞（敌方/友方）决定。"""
    """返回执行回执列表；没有清单项或模板不符则返回空列表（并记日志，不静默）。"""
    entries = []
    for item in extras_for(card_id):
        import effect_lang
        compiled = effect_lang.compile_effect(item['sentence'])
        if compiled is None or compiled.get('name') != item['expected_template']:
            actions.gs.log.append(('order_extra_sentence_uncompiled', card_id,
                                   item['sentence'][:28]))
            continue
        # **两种约定必须分开**（两轮实测）：
        #   · 默认（`side_mode='caster'`）：模板自己按「敌方/友方」相对**施放方**解析（如 `lose_cp_slot`）；
        #     此时**不能**预先把 side 翻成对面，否则双重否定（轮 55：传 'opp' 又翻回 'self' ⇒ 减了自家的槽）。
        #   · `side_mode='wording'`：模板把 `side` 直接当**接收方**（如 `hq_defense`／`draw`）⇒
        #     由执行器按牌文措辞解析（含「敌方」⇒ 对面）。
        target_side = side
        if item.get('side_mode') == 'wording':
            opponent = 'opp' if side == 'self' else 'self'
            target_side = opponent if '敌方' in item['sentence'] else side
        try:
            outcome = compiled['run'](actions, target_side)
        except Exception as exc:                                  # noqa: BLE001
            outcome = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        actions.gs.log.append(('order_extra_sentence', card_id, item['sentence'][:28]))
        entries.append({'card_id': card_id, 'sentence': item['sentence'],
                        'template': compiled['name'], 'side': target_side,
                        # goal 轮 67：把 `drawn` 一并写进回执——「下个友方回合结束时，将其弃掉。」
                        # 的「其」＝**刚抽到的那张牌**（知识包 EN："Discard it…"），
                        # 登记必须发生在**额外句跑完之后**才能取到它。
                        'drawn': (outcome.get('drawn') if isinstance(outcome, dict) else None),
                        'result': outcome, 'assumption': ASSUMPTION})
    return entries
