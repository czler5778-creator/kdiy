r"""**轮 182 批：3 张卡**（ITEM-0091；机制族＝"消灭＋条件失槽"／"全体撤退＋条件结束回合"／"具名单位＋授予总部免疫"）。

  · `ferocious_assault`「消灭 1 个步兵。若其攻击力大于友方指挥点槽数，失去 1 个指挥点槽。」
    —— 条件模板（整句一个 run）：先消灭目标步兵，再按**当前攻击力 > 我方槽数**判是否失 1 槽。
  · `repel_the_attack`「使所有敌方单位撤退。若不是最右侧手牌，结束回合。」
    —— 先让敌方场上所有单位撤退（`Actions.retreat`，含官方挡撤退规则），再按"打出时是不是最右"决定是否结束回合
    （`resolving` 由 `play_order` 传入）。
  · `hel`「使 1 个"军团"获得 +6 防御力，且："友方总部具有免疫。"」
    —— 目标限名为"军团"的单位；+6 防御并附上**被授予能力原文**；`immunity` 白名单扩展为
    「(回合中，)?(友方总部|总部)?具有免疫」并从 `grant_aware_text` 读（授予来源也能生效）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('destroy_infantry_then_lose_slot', 'retreat_all_enemies_then_maybe_end_turn',
                  'legion_defense_and_hq_immunity'))
declare_priority(('destroy_infantry_then_lose_slot', 'retreat_all_enemies_then_maybe_end_turn',
                  'legion_defense_and_hq_immunity'))

ASSAULT_RE = re.compile(
    r'^消灭 *1 *个步兵。(?:若其攻击力大于友方指挥点槽数[，,]|〇+[，,]?)\s*失去 *1 *个指挥点槽。?$')
REPEL_RE = re.compile(
    r'^使所有敌方单位撤退。(?:若不是最右侧手牌[，,]|〇+[，,]?)\s*结束回合。?$')
# 注意：`effect_lang` 在匹配前会**剥离被授予的能力原文**（`strip_granted_abilities`）——
# 因此这里只能匹配剥离后的头「使 1 个“军团”获得 +6 防御力，且：」；内层语义回读印刷原文校验（见 run 的计划期检查）。
HEL_RE = re.compile(r'^使 *1 *个“[^”]+”获得 *\+6 *防御力[，,]?且 *[：:]?$')
HEL_INNER = '友方总部具有免疫'

ASSUMPTION = ('`ferocious_assault`："其攻击力"取**当前**攻击力（含修正），槽数取 `player.slots`；'
              '`repel_the_attack`："最右侧"以 `play_order` 传入的 `resolving` 与手牌尾位比较（打出中仍在手牌）；'
              '`hel`：总部免疫作为**被授予能力原文**挂在目标单位上（来源离场是否失效未核实）')


@pattern('destroy_infantry_then_lose_slot')
def _ferocious_assault(actions, side, text, card_id):
    if ASSAULT_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from effect_lang import destroy_unit
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个步兵（未给 target）'}
        if gs.facts.get(target.card_id).get('type') != 'infantry':
            return {'ok': False, 'reason': '目标必须是步兵'}
        attack = int(target.current_stats(gs.facts, gs)['attack'])
        player = gs.players[side_]
        slots_before = player.slots
        if not destroy_unit(actions_, target, 'effect_destroy'):
            return {'ok': False, 'reason': '目标不在场上'}
        lost = 0
        if attack > slots_before:
            player.slots = max(0, slots_before - 1)
            lost = slots_before - player.slots
            try:
                import slot_loss_trigger as _slt
                if lost > 0:
                    _slt.fire(actions_, side_, lost)
            except Exception:                            # noqa: BLE001
                pass
        gs.log.append(('ferocious_assault', side_, attack, slots_before, lost))
        return {'ok': True, 'target': target.inst, 'attack': attack,
                'slots_before': slots_before, 'slots_lost': lost, 'assumption': ASSUMPTION}

    return {'name': 'destroy_infantry_then_lose_slot', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('retreat_all_enemies_then_maybe_end_turn')
def _repel_the_attack(actions, side, text, card_id):
    if REPEL_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, resolving=None, **_ignored):
        gs = actions_.gs
        enemy = 'opp' if side_ == 'self' else 'self'
        results = []
        for inst in list(gs.players[enemy].units_on_board()):
            results.append(actions_.retreat(enemy, inst))
        player = gs.players[side_]
        rightmost = bool(player.hand) and player.hand[-1] is resolving
        ended = False
        if not rightmost:
            import turn_flow
            turn_flow.TurnFlow(gs, actions_).end(side_)
            ended = True
        gs.log.append(('repel_the_attack', side_, len(results), rightmost, ended))
        return {'ok': True, 'retreated': len(results), 'rightmost': rightmost,
                'turn_ended': ended, 'assumption': ASSUMPTION}

    return {'name': 'retreat_all_enemies_then_maybe_end_turn', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


_INNER_CACHE = {}


def _stripped_head_has_inner(stripped, card_id, actions):
    """剥离后的头 ＋ 印刷原文都确认内层才算命中（`_matches` 调用时 `card_id` 可能是 None）。"""
    if card_id is not None:
        gs_for_facts = getattr(actions, 'gs', None)
        if gs_for_facts is not None:
            printed = gs_for_facts.facts.get(card_id).get('effect') or ''
            return HEL_INNER in printed
    cached = _INNER_CACHE.get(stripped)
    if cached is None:
        import effect_lang as _el
        import facts as _facts
        catalog = _facts.CardFacts().catalog.cards
        cached = any(_el.strip_granted_abilities((row.get('effect') or '')).strip() == stripped
                     and HEL_INNER in (row.get('effect') or '')
                     for row in catalog.values())
        _INNER_CACHE[stripped] = cached
    return cached


@pattern('legion_defense_and_hq_immunity')
def _hel(actions, side, text, card_id):
    stripped = (text or '').strip()
    if HEL_RE.match(stripped) is None:
        return None
    # 计划期校验：剥离后的头本身不足以认定内层；须用印刷原文确认「友方总部具有免疫」。
    if not _stripped_head_has_inner(stripped, card_id, actions):
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个"军团"单位（未给 target）'}
        if (gs.facts.get(target.card_id).get('name') or '') != '军团':
            return {'ok': False, 'reason': '目标必须是"军团"'}
        target.defense_delta += 6
        granted = getattr(target, 'granted_ability_text', None)
        if granted is None:
            granted = []
            target.granted_ability_text = granted
        granted.append('友方总部具有免疫。')
        gs.log.append(('hel', side_, target.inst, 6))
        return {'ok': True, 'target': target.inst, 'defense': 6,
                'hq_immune': True, 'assumption': ASSUMPTION}

    return {'name': 'legion_defense_and_hq_immunity', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
