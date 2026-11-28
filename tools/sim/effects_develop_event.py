"""开发成功后的总部触发能力（W-02 余量，轮 143）：`yank`。

`yank`「使友方总部获得：“每回合，友方首次开发时，再开发 1 张“惩戒”。”」
  · 授予：`grant_ability.plan_hq_develop_grant` → `actions.play_order` 存进 `gs.hq_abilities`
    （trigger=friendly_develop，once_per_turn）；
  · 消费者：本层 `after_resolve` 在**任何成功结算**后检查"本次是否发生了开发"，若是则该方每回合**首次**
    开发后把指定卡名的 1 张加入手牌；`turn_flow.begin` 重置 fired_this_turn。

开发判定（assumption）：结果里带 `developed` 键，或模板名属于既有开发族（`develop_*`／
`random_add_elite_*`／`add_cost_faction_unit_to_support`）。未覆盖"经由非 play_order 路径的开发"（如
部署触发内的开发），已写进 limitation。
"""
DEVELOP_TEMPLATE_PREFIXES = ('develop_',)   # 只认真·开发族（development 语义），
                                            # 「随机加入手牌」等不算开发（轮 143 收紧）

ASSUMPTION = ('「每回合首次开发」按该方回合内第一次**成功开发**计数；触发时把指定卡名的 1 张加入手牌'
              '（同名多版本取基础系列 Base，仍不唯一则拒绝；开发池口径沿用既有 develop 族＝卡池随机而非卡组）；'
              '开发判定＝结果含 developed 键或模板属既有开发族（非 play_order 路径的开发未覆盖，limitation）')


def _is_develop(result, template):
    if not isinstance(result, dict):
        return False
    if result.get('developed'):
        return True
    name = template or result.get('template') or ''
    return any(name.startswith(prefix) for prefix in DEVELOP_TEMPLATE_PREFIXES)


def resolve_named_card(gs, card_name):
    """按卡名解析唯一卡 id：同名多版本取**基础 id**（其它 id 都以它为前缀）；仍不唯一 ⇒ None。"""
    matches = [cid for cid, row in gs.facts.catalog.cards.items()
               if row.get('name') == card_name]
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]
    bases = [cid for cid in matches
             if all(other == cid or other.startswith(cid) for other in matches)]
    return bases[0] if len(bases) == 1 else None


def after_resolve(actions, side, result, template):
    """结算成功后检查该方"每回合首次开发"能力；返回触发记录（无需触发则为 None）。"""
    gs = getattr(actions, 'gs', None)
    if gs is None or not _is_develop(result, template):
        return None
    entries = [entry for entry in (getattr(gs, 'hq_abilities', None) or {}).get(side, [])
               if isinstance(entry, dict) and entry.get('trigger') == 'friendly_develop']
    fired = []
    for entry in entries:
        if entry.get('fired_this_turn'):
            continue
        card_name = entry.get('card_name')
        resolved = resolve_named_card(gs, card_name)
        if resolved is None:
            gs.log.append(('hq_develop_no_card', side, card_name))
            continue
        matches = [resolved]
        if len(gs.players[side].hand) >= 10:
            gs.log.append(('hq_develop_hand_full', side, card_name))
            continue
        inst = gs.new_instance(matches[0], side, 'hand')
        gs.players[side].hand.append(inst)
        entry['fired_this_turn'] = True
        fired.append({'card_id': matches[0], 'hand': inst.inst, 'name': card_name})
        gs.log.append(('hq_develop_extra', side, matches[0], inst.inst, card_name))
    return fired or None
