"""回合结束观察者族（第六批，口径 A 第 4 轮）：文本触发头「（友方|敌方）回合结束时，…」。

与既有 `needs_turn_end_hook` 执行器的分工（**避免双倍结算**）：
  · `turn_flow.end` 的 ④ 段管"模板自己声明了 `needs_turn_end_hook`"的卡（如 `119_grenadier_vet`）；
  · 本规则管"牌文以回合结束头开头"的卡；**显式跳过**上面那类（compiled 声明 hook 就跳过）。
派发点：`turn_flow.end` 里 `drain_events(Event('turn_end', side=…))`（与 deploy 同模式）。
"""
from sources import CARD_TEXT

TURN_END_MARKER = '回合结束时'



# ── 轮 251：「友方回合结束时」专用计划（7 张，形状各一但都很窄）────────────
import re as _re

_SPECIAL = (
    ('no_enemy_draw', _re.compile(r'^若没有敌方单位，抽 (\d+) 张牌。$')),
    ('frontline_friendly_draw', _re.compile(r'^若前线有友方单位，抽 (\d+) 张牌。$')),
    ('frontline_friendly_buff', _re.compile(r'^若前线有友方单位，获得 \+(\d+)\+(\d+)。$')),
    ('draw_then_discard', _re.compile(r'^抽 (\d+) 张牌，将其弃掉。$')),
    ('random_friendly_infantry_attack', _re.compile(r'^随机使 1 个友方步兵获得 \+(\d+) 攻击力。$')),
    ('adjacent_keyword', _re.compile(r'^使相邻单位获得(动员|闪击|守护|烟幕|伏击|狂热|冲击)。$')),
    ('random_nation_infantry_support',
     _re.compile(r'^随机将 1 个花费为 (\d+) 的(美国|苏联|英国|德国|日本|意大利|法国)步兵加入支援阵线。$')),
)

_NATIONS = {'美国': 'USA', '苏联': 'Soviet', '英国': 'Britain', '德国': 'Germany',
            '日本': 'Japan', '意大利': 'Italy', '法国': 'France'}
_KEYWORDS = {'动员': 'mobilize', '闪击': 'blitz', '守护': 'guard', '烟幕': 'smokescreen',
             '伏击': 'ambush', '狂热': 'fury', '冲击': 'shock'}


def plan_special(text):
    """返回 (kind, params) 或 None。"""
    body = (text or '').strip()
    prefix = '友方回合结束时，'
    if not body.startswith(prefix):
        return None
    body = body[len(prefix):].strip()
    for kind, rx in _SPECIAL:
        m = rx.fullmatch(body)
        if m is not None:
            return kind, m.groups()
    return None


def run_special(actions, inst, plan):
    """执行专用计划；任何前提不成立 ⇒ 零改动返回 skipped。"""
    kind, groups = plan
    gs = actions.gs
    side = inst.owner
    player = gs.players[side]
    other = 'opp' if side == 'self' else 'self'

    def draw(n):
        return actions.deck.draw(side, n, actions)

    if kind == 'no_enemy_draw':
        if gs.players[other].units_on_board():
            return {'ok': True, 'skipped': 'enemy_present'}
        n = int(groups[0])
        return {'ok': True, 'drawn': draw(n)['drawn']}
    if kind == 'frontline_friendly_draw':
        if not [u for u in player.lane('frontline') if u is not None]:
            return {'ok': True, 'skipped': 'no_friendly_frontline'}
        n = int(groups[0])
        return {'ok': True, 'drawn': draw(n)['drawn']}
    if kind == 'frontline_friendly_buff':
        if not [u for u in player.lane('frontline') if u is not None]:
            return {'ok': True, 'skipped': 'no_friendly_frontline'}
        atk, dfn = int(groups[0]), int(groups[1])
        inst.attack_delta += atk
        inst.defense_delta += dfn
        return {'ok': True, 'attack': atk, 'defense': dfn}
    if kind == 'draw_then_discard':
        n = int(groups[0])
        drawn = draw(n)
        dropped = []
        for inst_id in list(drawn.get('drawn') or []):
            # `deck.draw` 的 `drawn` 是**实例 id**（如 '102nd_rifles#1'），不是卡号。
            hit = next((c for c in player.hand if c.inst == inst_id), None)
            if hit is None:
                continue
            player.hand.remove(hit)
            hit.move_to('discard')
            player.discard.append(hit)
            dropped.append(hit.card_id)
        return {'ok': True, 'drawn': list(drawn.get('drawn') or []), 'discarded': dropped}
    if kind == 'random_friendly_infantry_attack':
        rng = getattr(getattr(actions, 'deck', None), 'rng', None)
        pool = [u for u in player.units_on_board()
                if gs.facts.get(u.card_id).get('type') == 'infantry']
        if rng is None or not pool:
            return {'ok': True, 'skipped': 'no_random_pool'}
        target = rng.choose(sorted(pool, key=lambda u: u.inst))
        atk = int(groups[0])
        target.attack_delta += atk
        return {'ok': True, 'target': target.inst, 'attack': atk}
    if kind == 'adjacent_keyword':
        import position_rules
        neighbors = position_rules.neighbor_instances(gs, inst)
        flag = _KEYWORDS[groups[0]]
        for unit in neighbors:
            flags = getattr(unit, 'granted_keywords', None)
            if flags is None:
                flags = set()
                unit.granted_keywords = flags
            flags.add(flag)
            unit.removed_keywords.discard(flag)
        return {'ok': True, 'keyword': flag, 'targets': [u.inst for u in neighbors]}
    if kind == 'random_nation_infantry_support':
        cost = int(groups[0])
        faction = _NATIONS[groups[1]]
        rng = getattr(getattr(actions, 'deck', None), 'rng', None)
        pool = sorted(cid for cid, card in gs.facts.catalog.cards.items()
                      if (card.get('type') == 'infantry' and (card.get('cost') or 0) == cost
                          and card.get('faction') == faction))
        if rng is None or not pool:
            return {'ok': True, 'skipped': 'no_random_pool'}
        chosen = rng.choose(pool)
        lane = player.lane('support')
        slot = next((i for i, cell in enumerate(lane) if cell is None), None)
        if slot is None:
            return {'ok': True, 'skipped': 'support_full'}
        made = gs.new_instance(chosen, side, 'support')
        player.place(made, 'support', slot)
        return {'ok': True, 'spawned': chosen, 'slot': slot}
    return {'ok': False, 'reason': '未知专用计划'}


class TurnEndObserverProgramRule:
    """`turn_end` kind 的通用观察者：由**在场单位**自己的回合结束头触发。"""

    kind = 'turn_end'
    basis = CARD_TEXT
    text_pattern = TURN_END_MARKER
    # `回合结束时` 会命中很多其它句式（部署、亡计…），声明为粗筛标记：
    # 未覆盖的卡进 `wide_candidates` 待办清单，不计入 `unserved` 缺口。
    wide_pattern = True

    def serves(self, text):
        from event_program import plan_turn_end
        # goal 第 22 批：钳击门控的回合结束头（`222nd_guard_rifles`）按**剥前缀后的 body**判定
        import pincer_rules
        body = pincer_rules.pincer_body(text)
        candidate = (body + '。') if body is not None else text
        if plan_special(candidate) is not None:
            return True
        return plan_turn_end(candidate) is not None

    def _owned_by_hook_executor(self, gs, inst):
        """④ 段已经接手的卡（模板声明 needs_turn_end_hook）不由本规则重复执行。"""
        import effect_lang
        compiled = effect_lang.compile_effect(gs.facts.grant_aware_text(inst),
                                              gs.facts.get(inst.card_id).get('type'))
        return bool(compiled and compiled.get('needs_turn_end_hook'))

    def _candidate_text(self, gs, inst):
        """观察者要匹配的牌文：钳击门控的按 body（并报告配对是否生效）。"""
        import pincer_rules
        body = pincer_rules.pincer_body(gs.facts.grant_aware_text(inst))
        if body is None:
            return gs.facts.grant_aware_text(inst), True
        return (body + '。'), pincer_rules.active(gs, inst)

    def matches(self, gs, event):
        from event_program import plan_turn_end
        for p in gs.players.values():
            for i in p.units_on_board():
                text, gated = self._candidate_text(gs, i)
                if not gated or self._owned_by_hook_executor(gs, i):
                    continue
                if plan_turn_end(text) is not None or plan_special(text) is not None:
                    return True
        return False

    def apply(self, actions, event):
        from event_program import plan_turn_end, execute_program
        gs = actions.gs
        produced = []
        for owner in ('self', 'opp'):
            for source in list(gs.players[owner].units_on_board()):
                if self._owned_by_hook_executor(gs, source):
                    continue
                # goal 第 22 批：钳击门控的回合结束能力——按 body 规划，且**配对生效才执行**
                text, gated = self._candidate_text(gs, source)
                if not gated:
                    gs.log.append(('pincer_inactive_clause', source.inst, 'turn_end'))
                    continue
                special = plan_special(text)
                if special is not None:
                    __res = run_special(actions, source, special)
                    produced.append({'source': source.inst, 'card_id': source.card_id,
                                     'template': 'turn_end_special:%s' % special[0],
                                     'result': __res})
                    continue
                program = plan_turn_end(text)
                if program is None:
                    continue
                result = execute_program(actions, event, program, source=source)
                produced.append({'source': source.inst, 'card_id': source.card_id,
                                 'template': program.steps[0].template,
                                 'steps': [step.template for step in program.steps],
                                 'result': result})
        if produced:
            store = getattr(gs, 'turn_end_observer_triggers', None)
            if store is None:
                store = []
                gs.turn_end_observer_triggers = store
            store.extend(produced)
            gs.log.append(('turn_end_observer', event.side,
                           [p['template'] for p in produced]))
        return ()
