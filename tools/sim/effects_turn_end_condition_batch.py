"""「友方回合结束时，若<盘面/历史谓词>，<效果>」条件型回合结束观察者（W-05 第一批，轮 124）。

为什么单独一层：`turn_flow.end` 的 ④ 段（模板声明 `needs_turn_end_hook`）此前对任何含
「若/如果/否则」的牌文**一律 fail-closed**（`trigger_skipped_unmodeled`）；⑤ 段（文本头
`event_program.plan_turn_end`）的 `plan_body` 也不认"若…"从句。于是这一组 4 张卡都不接线。

本层按 `deploy_effects`（轮 120）与 `actions._CONDITION_AWARE_TEMPLATES` 的同一先例：
**整句锚定 + 自带条件求值**，模板声明 `condition_modeled=True`，由 `turn_flow.end` ④ 段放行。
条件是**盘面/本回合历史谓词**，在结算时刻无歧义求值：

  · `24th_uan`「友方回合结束时，若本回合没有单位被消灭，对本单位造成 1 点伤害。」（`gs.dead_by_turn`）
  · `cannone_da_47`「…若友方单位数不大于敌方单位，对本单位造成 1 点伤害。」
  · `macchi_c_202`「…若友方总部防御力小于敌方总部，对本单位造成 2 点伤害。」
  · `43_infantry_regiment`「…若卡组顶是偶数花费的牌，将其抽取。」（抽＝复用既有 `draw` 模板的 run）

边界（assumption，不猜）：
  · "本回合没有单位被消灭"＝`gs.dead_by_turn[当前回合]` 为空（**双方**都算；账本唯一写入点＝damage.destroy_unit）；
  · "将其抽取"＝抽牌库顶 1 张（条件判定时看到的那张），走既有 draw 通道（尊重"无法抽牌"时效限制）；
  · 条件为假 ⇒ 零状态改动；条件为真但效果被拒（如免疫）如实返回。
> 掩码纪律：`mask_trigger_clauses` 会把句首「友方回合结束时，」掩成等长 〇（实测 7 个），
> 整句锚定模板必须在**掩码形态**下也命中，否则会被掩码守卫丢弃（本项目踩过多次的坑）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('turn_end_self_damage_if_no_death',
             'turn_end_self_damage_if_unit_parity',
             'turn_end_self_damage_if_hq_behind',
             'turn_end_draw_if_deck_top_even')
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

HEAD = r'^(?:友方回合结束时|〇{2,20})\s*[，,]\s*'
SELF_DAMAGE = r'对本单位造成\s*(?P<n>\d+)\s*点伤害。?\s*$'
ASSUMPTION = ('条件是结算时刻可无歧义求值的盘面/本回合历史谓词；条件为假零状态改动；'
              '「本回合没有单位被消灭」按 damage.destroy_unit 的唯一账本 gs.dead_by_turn 判定；'
              '「将其抽取」走既有 draw 通道（尊重无法抽牌时效限制）')

NO_DEATH_RE = re.compile(HEAD + r'若本回合没有单位被消灭\s*[，,]\s*' + SELF_DAMAGE)
UNIT_PARITY_RE = re.compile(HEAD + r'若友方单位数不大于敌方单位\s*[，,]\s*' + SELF_DAMAGE)
HQ_BEHIND_RE = re.compile(HEAD + r'若友方总部防御力小于敌方总部\s*[，,]\s*' + SELF_DAMAGE)
DECK_TOP_EVEN_RE = re.compile(HEAD + r'若卡组顶是偶数花费的牌\s*[，,]\s*将其抽取。?\s*$')


def _no_death_this_turn(gs, side_):
    # `turn_flow.end` 的 ③ 段已把 `gs.turn` 推进到**下一回合**，④ 段才执行本模板；
    # 因此"本回合"＝刚结束的那一回合＝`gs.turn_ended`（turn_flow 在推进前记录）或 `gs.turn - 1`。
    ended = getattr(gs, 'turn_ended', None)
    if ended is None:
        ended = gs.turn - 1
    return not (getattr(gs, 'dead_by_turn', None) or {}).get(ended)


def _unit_parity(gs, side_):
    other = 'opp' if side_ == 'self' else 'self'
    return (len(gs.players[side_].units_on_board())
            <= len(gs.players[other].units_on_board()))


def _hq_behind(gs, side_):
    other = 'opp' if side_ == 'self' else 'self'
    return gs.players[side_].hq < gs.players[other].hq


def _self_damage(actions_, side_, target, value):
    if target is None:
        return {'ok': False, 'reason': '缺少本单位实例（自指模板必须由执行器传入）'}
    from damage import damage_unit
    actual = damage_unit(actions_, target, value, source='回合结束')
    return {'ok': True, 'condition': True, 'damage': actual,
            'target': getattr(target, 'inst', None), 'assumption': ASSUMPTION}


def _self_damage_builder(name, regex, condition, value):
    def builder(actions, side, text, card_id):
        if regex.match((text or '').strip()) is None:
            return None

        def run(actions_, side_, target=None, **_ignored):
            ok = condition(actions_.gs, side_)
            if not ok:
                return {'ok': True, 'condition': False, 'skipped': True,
                        'assumption': ASSUMPTION}
            return _self_damage(actions_, side_, target, value)
        return {'name': name, 'run': run, 'requires_target': False,
                'self_instance': True, 'needs_turn_end_hook': True,
                'trigger_side': 'self', 'condition_modeled': True,
                'condition': condition.__name__, 'assumption': ASSUMPTION}
    return builder


pattern('turn_end_self_damage_if_no_death')(_self_damage_builder(
    'turn_end_self_damage_if_no_death', NO_DEATH_RE, _no_death_this_turn, 1))
pattern('turn_end_self_damage_if_unit_parity')(_self_damage_builder(
    'turn_end_self_damage_if_unit_parity', UNIT_PARITY_RE, _unit_parity, 1))
pattern('turn_end_self_damage_if_hq_behind')(_self_damage_builder(
    'turn_end_self_damage_if_hq_behind', HQ_BEHIND_RE, _hq_behind, 2))


@pattern('turn_end_draw_if_deck_top_even')
def _turn_end_draw_if_deck_top_even(actions, side, text, card_id):
    if DECK_TOP_EVEN_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        deck = gs.players[side_].deck
        if not deck:
            return {'ok': False, 'reason': '卡组为空：卡组顶不存在，条件不成立',
                    'condition': False, 'assumption': ASSUMPTION}
        cost = gs.facts.get(deck[0].card_id).get('cost')
        if not isinstance(cost, int):
            return {'ok': False, 'reason': '卡组顶花费不是数值，不猜',
                    'condition': None, 'assumption': ASSUMPTION}
        if cost % 2:
            return {'ok': True, 'condition': False, 'skipped': True,
                    'assumption': ASSUMPTION}
        import effect_lang
        draw = effect_lang.compile_effect('抽 1 张牌')
        result = draw['run'](actions_, side_)
        return {'ok': bool(result.get('ok')), 'condition': True, 'draw': result,
                'assumption': ASSUMPTION}
    return {'name': 'turn_end_draw_if_deck_top_even', 'run': run,
            'requires_target': False, 'needs_turn_end_hook': True,
            'trigger_side': 'self', 'condition_modeled': True,
            'condition': 'deck_top_even', 'assumption': ASSUMPTION}
