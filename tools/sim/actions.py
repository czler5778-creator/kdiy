"""L1 动作层：动作原语 ＋ `resolve_until_stable`（批次执行、state hash 去重、MAX_ITER 安全阀）。

原则（ITEM-0080／0082）：
- 动作只做"状态迁移＋发出事件"，具体效果由 `triggers` 里的规则订阅；
- **无法撤退** 的单位不因任何原因进入撤退流程（所有者 Q2）；
- 未建模的动作／规则 → 抛 `Undecidable`，禁止静默通过；
- `MAX_ITER` 是**安全阀**：达到上限时明确报告"因安全阀停止"，不得当成"循环有限"。
"""
import re

from facts import HAND, SUPPORT, FRONTLINE, DISCARD
from sources import OWNER, OFFICIAL, Sourced, Undecidable

# 第十一批（ITEM-0091-PARTIAL-COMPILE-CLAUSE-DROP）：**未建模条件**的 fail-closed 守卫。
# `turn_flow`／`event_hooks`／`death_rules`／`deploy_effects` 都有这道守卫，**指令打出路径此前没有**
# → 77 张含条件标记的指令会被编译成非条件感知模板并**无条件结算**（其中 57 张被第二把尺计作
# 「打出即结算」）。宁可 fail-closed 也不许执行错的效果。
# 本层自带一份同名常量（避免与 turn_flow 形成 import 环），并有测试断言与 turn_flow 的 pattern 相同。
_UNMODELED_COND_RE = re.compile(r'若|如果|否则')
# 条件感知模板（与 `effects_conditional` 注册的模板一致；同 `receipt.CONDITION_AWARE_TEMPLATES`）
# goal 第 39 批：**条件感知白名单**扩容——带「若/如果」的二段式指令由本层模板**整句**处理
# （两段＋条件在同一次结算里做完），因此不再需要 fail-closed 守卫。
_CONDITION_AWARE_TEMPLATES = (
    'double_damage_conditional',
    'damage_target_if_friendly_air',
    'damage_target_if_friendly_strong_bomber',
    'damage_target_if_isolated',
    'damage_then_retreat_if_veteran',
    'damage_or_destroy_if_free_cost',
    'suppress_then_if_already_pinned_destroy',
    'inhibit_then_if_cheap_destroy',
    'suppress_then_if_frontline_retreat',
    'repair_then_if_pinned_unpin',
    'order_damage_overflow_random',
    'frontline_damage_then_draw',
    'discard_random_enemy_then_draw_if_revealed',
    'retreat_enemy_frontline_then_add_named',
    'momentum_add_named_to_frontline',
    'add_two_named_one_frontline',
    'trigger_deathrattle_as_caster',
    'destroy_infantry_then_lose_slot',
    'retreat_all_enemies_then_maybe_end_turn',
    # 轮 244（R46）：run 内求值「若构筑之外则重复」⇒ 条件已建模（实现在 `effects_outside_deck.py`）
    'draw_extreme_cost_from_deck',
)

# 所有者 2026-10-06：挡一切撤退行为
CANNOT_RETREAT = '无法撤退'
SOURCE_CANNOT_RETREAT = Sourced('挡一切撤退（含自身触发与被强制）', OWNER,
                               '所有者答复 Q2：「挡一切"撤退"行为」')
# 官方 Wiki：撤退去向（**所有者 2026-10-06 纠正读法**：满员条件只对"从前线撤退"生效）
SOURCE_RETREAT_DEST = Sourced('支援阵线→一律回手牌；前线→支援阵线，支援阵线满员才回手牌',
                             OFFICIAL,
                             '官方 Wiki 游戏知识·撤退；所有者 2026-10-06 纠正：'
                             '"支援阵线已满"只约束从前线撤退的落点')

MAX_ITER_DEFAULT = 200

# PLAYER-031/047: these two deployment counters resolve after the deployed
# unit's own deployment effect. Keep exact text guards so a changed card does
# not silently inherit this implementation.
POST_DEPLOY_COUNTER_TEXT = {
    'careless_talk': '敌方单位部署时，对其造成 3 点伤害。',
    'airstrike': '敌方单位部署时，将其返回手牌。敌方随机弃 1 张牌。',
    'from_the_deep': '敌方单位部署时，将其消灭。',
    'aerial_reconnaissance': '敌方部署单位时，使友方手牌中的指令获得 -1 花费，花费至少为 1。',
    'stranglehold': '敌方部署单位时，失去剩余指挥点。',
    'night_hunters': '敌方单位部署时，将其消灭。抽 1 张牌。',
    'lost_convoy': '敌方单位部署时，使其获得 -2 攻击力。',
    'radar_alert': '敌方单位部署时，随机将 1 个与其花费相近的英国空军加入战场。',
    'hit_the_drop_point': '敌方单位部署时，将其抑制。可影响隐蔽单位。',
    'ski_troops': '敌方单位部署时，将其抑制，然后将 1 个“游击队员”加入支援阵线。',
    'km_prinz_eugen': '敌方单位部署时，将其返回卡组顶并转换为“生产”。',
}
# W-05（轮 130）：**部署反制的消费者证据串**——每张在 `_resolve_post_deploy_counter` 的分支条件/元组字面量。
# 编译尺的 `card_rule_channels.deploy_counter` 通道只有在该证据串**仍存在于本文件**时才认账
# （防止"分支被删而计数还在"）。
POST_DEPLOY_COUNTER_EVIDENCE = {
    'careless_talk': "if card_id == 'careless_talk':",
    'airstrike': "if card_id == 'airstrike':",
    'from_the_deep': "if card_id == 'from_the_deep':",
    'aerial_reconnaissance': "if card_id == 'aerial_reconnaissance':",
    'stranglehold': "if card_id == 'stranglehold':",
    'night_hunters': "if card_id == 'night_hunters':",
    'lost_convoy': "if card_id == 'lost_convoy':",
    'radar_alert': "if card_id == 'radar_alert':",
    'hit_the_drop_point': "if card_id in ('hit_the_drop_point', 'ski_troops'):",
    'ski_troops': "if card_id == 'ski_troops':",
    'km_prinz_eugen': "if card_id == 'km_prinz_eugen':",
}
TARGET_COUNTER_TEXT = '指令或部署指向友方单位时，将其反制。'
ORDER_COUNTER_TEXT = {
    'close_call': TARGET_COUNTER_TEXT,
    'interception': '敌方指令指向友方目标时，将其反制。',
    'secret_operatives': '敌方指令指向友方单位时，将其反制，使被指向单位获得 +2 防御力。',
    'dowding_system': '敌方使用花费不小于 4 的指令时，将其反制。',
    'ultra': '敌方使用指令时，将其反制，抽 1 张牌。',
    'lure': '敌方使用本回合的第二张指令时，将其反制。',
    'hms_sceptre': '敌方使用指令时，将其反制，转换为“计划”并返回手牌。',
    'foiled_plans': '敌方指令使用时，对敌方总部造成等同于其花费的伤害。',
}
TURN_END_COUNTER_TEXT = {
    'first_responders': '敌方回合结束时，将 1 个“第 5 步兵旅”加入支援阵线。若敌方单位数不小于 3，使其获得 +3+3。',
    'a_bridge_too_far': '敌方回合结束时，若可能，将 1 个“三号坦克 J 型”加入前线。否则，消灭前线所有单位。',
}
HQ_DAMAGE_COUNTER_TEXT = {
    'hms_talbot': '友方总部即将受到致命伤害时，先获得 +6 防御力。',
    'retaliation': '友方总部受到伤害后，对敌方总部造成同等伤害。',
    'sisu': '友方总部受到伤害时，改为由敌方总部承受。',
    'heartland_defense': '友方总部受到伤害时，将 1 个“游击队员”加入支援阵线。使其获得同等的攻击力和防御力。',
    'national_fire_service': '本回合，每次友方总部受到的伤害至多为 1。',
}
FRIENDLY_DEATH_COUNTER_TEXT = {
    'fresh_recruits': '友方单位被消灭时，随机使 1 个友方单位获得 +2+3。',
    'swift_response': '友方单位被消灭时，使所有友方单位获得 +1+1 和冲击。',
    'rescue_mission': '友方单位被消灭时，将 2 张复制加入手牌。',
    'retribution_l': '友方单位被消灭时，随机消灭 1 个敌方单位。',
}
DRAW_COUNTER_TEXT = {
    'lightning_strike': '敌方额外抽 1 张牌时，对其总部造成 4 点伤害。',
}
# W-05（轮 131）：剩余反制族（指令/友方死亡/抽牌）的**消费者证据串**——各卡在
# `play_order` 反制链 / `resolve_friendly_death_counters` / `resolve_extra_draw_counters` 里的
# 分支条件或元组字面量；通道认账只在证据串仍存在时成立。
ORDER_COUNTER_EVIDENCE = {
    'close_call': "('close_call', 'interception', 'secret_operatives')",
    'interception': "('close_call', 'interception', 'secret_operatives')",
    'secret_operatives': "if counter.card_id == 'secret_operatives':",
    'dowding_system': "(card.card_id == 'dowding_system' and cost >= 4)",
    'ultra': "if counter.card_id == 'ultra':",
    'lure': "(card.card_id == 'lure' and prior_orders == 1)",
    'hms_sceptre': "if counter.card_id == 'hms_sceptre':",
    'foiled_plans': "if counter.card_id == 'foiled_plans':",
}
FRIENDLY_DEATH_COUNTER_EVIDENCE = {
    'fresh_recruits': "card.card_id in FRIENDLY_DEATH_COUNTER_TEXT",
    'swift_response': "card.card_id in FRIENDLY_DEATH_COUNTER_TEXT",
    'rescue_mission': "if counter.card_id == 'rescue_mission':",
    'retribution_l': "if counter.card_id == 'retribution_l':",
}
DRAW_COUNTER_EVIDENCE = {
    'lightning_strike': "card.card_id == 'lightning_strike'",
}
NON_UNIT_ACTION_COUNTER_TEXT = dict(POST_DEPLOY_COUNTER_TEXT,
    **ORDER_COUNTER_TEXT,
    **TURN_END_COUNTER_TEXT,
    **HQ_DAMAGE_COUNTER_TEXT,
    **FRIENDLY_DEATH_COUNTER_TEXT,
    **DRAW_COUNTER_TEXT,
    evasive_action='敌方部署单位部署时，反制其部署。')


def turn_end_only_counter(facts, counter):
    return (counter.card_id in TURN_END_COUNTER_TEXT and
            facts.effective_text(counter) == TURN_END_COUNTER_TEXT[counter.card_id])


def hq_damage_only_counter(facts, counter):
    return (counter.card_id in HQ_DAMAGE_COUNTER_TEXT and
            facts.effective_text(counter) == HQ_DAMAGE_COUNTER_TEXT[counter.card_id])


def friendly_death_only_counter(facts, counter):
    return (counter.card_id in FRIENDLY_DEATH_COUNTER_TEXT and
            facts.effective_text(counter) == FRIENDLY_DEATH_COUNTER_TEXT[counter.card_id])


def counter_ignores_unit_action(facts, counter):
    """Exact-text counters known to trigger on deploy/order, never move/attack."""
    return (counter.card_id in NON_UNIT_ACTION_COUNTER_TEXT and
            facts.effective_text(counter) == NON_UNIT_ACTION_COUNTER_TEXT[counter.card_id])


class Mutation:
    """一次状态迁移的记录（供度量层与回执）。"""

    __slots__ = ('kind', 'inst', 'detail')

    def __init__(self, kind, inst=None, **detail):
        self.kind = kind
        self.inst = inst
        self.detail = detail

    def __repr__(self):
        name = self.inst.inst if self.inst is not None else '-'
        return '<%s %s %s>' % (self.kind, name, self.detail or '')


# 按 GameState 反查当前的 Actions：`Deck.draw` 在自己拿不到 actions 时用它（第三十八批）
_ACTIONS_BY_GS = {}


def actions_for_gs(gs):
    """该 GameState 上最近构造的 Actions；没有就返回 None（不抛异常）。"""
    return _ACTIONS_BY_GS.get(gs)


class Actions:
    def __init__(self, gs, rules=None, retreat_mode='wiki'):
        self.gs = gs
        from deck import game_deck
        game_deck(gs)
        # 第三十八批（独立验证 IND-0091-001 的根因）：空注册表＝**标准规则集**。
        # 机器调用方习惯写 `Actions(gs, {})`；若把空表当成"没有规则"，触发会**静默丢失**。
        # 想要"确实没有规则"就显式传非空表（如 `{'damaged': []}`）。
        if not rules:
            from triggers import RuleRegistry
            rules = RuleRegistry().as_actions_rules()
        self.rules = rules
        _ACTIONS_BY_GS[gs] = self
        self.mutations = []
        self.event_queue = []
        self._draining = False
        # 撤退去向口径：'wiki'（默认，官方＋所有者纠正）／'always_support'（我最初的误读，供敏感性对照）
        self.retreat_mode = retreat_mode

    @property
    def deck(self):
        from deck import game_deck
        return game_deck(self.gs)

    @deck.setter
    def deck(self, value):
        if value is None:
            raise ValueError('整局抽牌上下文不可清空')
        from deck import game_deck
        game_deck(self.gs,value)

    # ── 查询 ────────────────────────────────────────────────
    def cost_reducers_on_field(self, side, pattern):
        """在场且牌文匹配 pattern 的单位（减费件等）。"""
        out = []
        for inst in self.gs.players[side].units_on_board():
            text = self.gs.facts.effective_text(inst)
            if pattern in text:
                out.append(inst)
        return out

    def deploy_cost(self, side, inst):
        """部署费＝基础费 − Σ(在场减费件的减费量)，最低 0（所有者 Q5 暂按可叠加，标未确认）。"""
        base = self.gs.facts.get(inst.card_id)['cost'] or 0
        delta = 0
        for reducer in self.cost_reducers_on_field(side, '友方单位具有'):
            text = self.gs.facts.effective_text(reducer)
            for value in _cost_values(text):
                delta -= value
        # goal 第 31 批：**该实例自身的计数型费用光环**（「每有 1 个友方单位，具有 -1 花费。」）
        # 读取方＝auras.cost_delta（唯一入口；同样按当前场面重算）
        import auras
        delta += auras.cost_delta(self.gs, inst)
        # 轮 327：`committed_crew`（喷火 0 费，绝对覆盖）/`raf_ground_crew`（友方喷火 -2）/`l4_grasshopper`（友方谢尔曼 -1）。
        try:
            import cost_aura_round3 as _car3_cost
            _override = _car3_cost.cost_override(self.gs, inst)
            if _override is not None:
                return max(0, int(_override))
            delta += _car3_cost.cost_delta(self.gs, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 325：`3rd_canadian_division`「友方被收缴单位具有 -2 花费。」
        try:
            import cost_aura_round2 as _car_deploy
            delta += _car_deploy.deploy_cost_delta(self.gs, inst)
        except Exception:                        # noqa: BLE001
            pass
        return max(0, base + delta)

    # ── 动作 ────────────────────────────────────────────────
    def activate_counter(self, side, inst):
        """只实现官方明确的反制激活状态；触发条件与效果不在此原语中猜测。"""
        gs = self.gs
        player = gs.players.get(side)
        if player is None or gs.active != side or inst not in player.hand:
            return {'ok': False, 'reason': '只能在己方回合激活手牌中的反制'}
        if gs.facts.get(inst.card_id).get('type') != 'countermeasure':
            return {'ok': False, 'reason': '只有反制牌可以激活'}
        if inst.counter_activated:
            return {'ok': False, 'reason': '反制已经激活'}
        cost = inst.current_cost(gs.facts, gs=gs)
        if cost > player.command_points:
            return {'ok': False, 'reason': '指挥点不足', 'cost': cost,
                    'available': player.command_points}
        player.command_points -= cost
        gs.counter_hidden_spend[side] += cost
        inst.counter_activated = True
        inst.counter_paid = cost
        gs.action_index += 1
        gs.log.append(('counter_activated', side, inst.inst, cost))
        return {'ok': True, 'cost': cost, 'inst': inst.inst}

    def deactivate_counter(self, side, inst):
        """己方主动取消激活，按官方帮助退还实际支付的指挥点。"""
        gs = self.gs
        player = gs.players.get(side)
        if (player is None or gs.active != side or inst not in player.hand
                or not inst.counter_activated):
            return {'ok': False, 'reason': '只能在己方回合取消手牌中已激活的反制'}
        refund = inst.counter_paid
        player.command_points += refund
        gs.counter_hidden_spend[side] -= refund
        inst.counter_activated = False
        inst.counter_paid = 0
        gs.action_index += 1
        gs.log.append(('counter_deactivated', side, inst.inst, refund))
        return {'ok': True, 'refund': refund, 'inst': inst.inst}

    def expire_counters_after_enemy_turn(self, ended_side):
        """该敌方回合未触发者失活并留在手牌，不退还激活费用。"""
        owner = 'opp' if ended_side == 'self' else 'self'
        expired = []
        for inst in self.gs.players[owner].hand:
            if not inst.counter_activated:
                continue
            inst.counter_activated = False
            inst.counter_paid = 0
            expired.append(inst.inst)
            self.gs.log.append(('counter_expired', owner, inst.inst))
        return expired

    def resolve_post_attack_counters(self, attacker_side, attacker):
        """Post-combat counters run before board 'attacked after' observers."""
        # 轮 343（R67-3）：`c6n_saiun` 在场时双方反制无法触发。
        try:
            import c6n_and_seized_kill as _c6n_block_act
            if _c6n_block_act.counters_blocked(self.gs):
                self.gs.log.append(('counters_blocked_by_c6n', attacker_side))
                return []
        except Exception:                            # noqa: BLE001
            pass
        opponent = 'opp' if attacker_side == 'self' else 'self'
        owner = self.gs.players[opponent]
        expected = '单位攻击后，将其压制。抽 1 张牌。'
        counters = [card for card in owner.hand if card.counter_activated and
                    card.card_id == 'against_the_odds' and
                    self.gs.facts.effective_text(card) == expected]
        activation_order = {row[2]: index for index, row in enumerate(self.gs.log)
                            if row[0] == 'counter_activated'}
        fired = []
        for counter in sorted(counters, key=lambda card:
                              activation_order.get(card.inst, -1)):
            owner.hand.remove(counter)
            counter.move_to(DISCARD)
            owner.discard.append(counter)
            counter.counter_activated = False
            counter.counter_paid = 0
            self.gs.log.append(('counter_triggered', opponent, counter.inst,
                                'against_the_odds', attacker.inst))
            # 轮 259（Lead）：**反制触发时** 派发（观察者可两侧，by_side=反制拥有者）。
            try:
                import effects_trigger_dispatch as _td_ctr
                _ctr_owner = opponent
                for _ctr_side in ('self', 'opp'):
                    _td_ctr.fire_trigger(self, _ctr_side,
                                         {'kind': 'counter_triggered', 'inst': counter,
                                          'data': {'by_side': _ctr_owner}},
                                         kind='counter_triggered')
            except Exception:                        # noqa: BLE001
                pass

            if attacker.zone in (SUPPORT, FRONTLINE):
                attacker.pin(self.gs)
                self.mutations.append(Mutation('pin', attacker,
                                               source='反制:迎难而上'))
            drawn = self.deck.draw(opponent, 1, self)
            self.gs.log.append(('counter_draw', counter.inst, list(drawn['drawn']),
                                drawn['fatigue_damage']))
            fired.append(counter.inst)
        return fired

    def resolve_friendly_death_counters(self, event):
        """PLAYER-033/062: counters precede this death's own payoff."""
        from random_ops import effect_rng
        owner = self.gs.players[event.side]
        counters = [card for card in owner.hand if card.counter_activated and
                    card.card_id in FRIENDLY_DEATH_COUNTER_TEXT and
                    self.gs.facts.effective_text(card) ==
                    FRIENDLY_DEATH_COUNTER_TEXT[card.card_id]]
        activation_order = {row[2]: index for index, row in enumerate(self.gs.log)
                            if row[0] == 'counter_activated'}
        fired = []
        for counter in sorted(counters, key=lambda card:
                              activation_order.get(card.inst, -1)):
            owner.hand.remove(counter)
            counter.move_to(DISCARD)
            owner.discard.append(counter)
            counter.counter_activated = False
            counter.counter_paid = 0
            self.gs.log.append(('counter_triggered', event.side, counter.inst,
                                counter.card_id, event.inst.inst))
            # 轮 259（Lead）：**反制触发时** 派发（观察者可两侧，by_side=反制拥有者）。
            try:
                import effects_trigger_dispatch as _td_ctr
                _ctr_owner = event.side
                for _ctr_side in ('self', 'opp'):
                    _td_ctr.fire_trigger(self, _ctr_side,
                                         {'kind': 'counter_triggered', 'inst': counter,
                                          'data': {'by_side': _ctr_owner}},
                                         kind='counter_triggered')
            except Exception:                        # noqa: BLE001
                pass

            if counter.card_id == 'rescue_mission':
                made = []
                for _ in range(2):
                    if len(owner.hand) >= 9:
                        break
                    copy = self.gs.new_instance(event.data['card_id'], event.side, HAND)
                    owner.hand.append(copy)
                    made.append(copy.inst)
                self.gs.log.append(('counter_copy_to_hand', counter.inst,
                                    event.data['card_id'], made, 2 - len(made)))
                fired.append(counter.inst)
                continue
            if counter.card_id == 'retribution_l':
                enemies = list(self.gs.players[
                    'opp' if event.side == 'self' else 'self'].units_on_board())
                victim = effect_rng(self).choose(enemies) if enemies else None
                if victim is not None:
                    from damage import destroy_unit
                    # The new death chain settles before the original unit's
                    # deathrattle. Isolate already queued older events.
                    older = self.event_queue
                    was_draining = self._draining
                    self.event_queue = []
                    self._draining = False
                    try:
                        destroy_unit(self, victim, reason='反制:惩戒')
                    finally:
                        nested_tail = self.event_queue
                        self.event_queue = older + nested_tail
                        self._draining = was_draining
                self.gs.log.append(('counter_random_destroy', counter.inst,
                                    victim.inst if victim else None))
                fired.append(counter.inst)
                continue
            friends = list(owner.units_on_board())
            if counter.card_id == 'fresh_recruits':
                friends = [effect_rng(self).choose(friends)] if friends else []
                attack, defense = 2, 3
            else:
                attack, defense = 1, 1
            for friend in friends:
                friend.attack_delta += attack
                friend.defense_delta += defense
                if counter.card_id == 'swift_response':
                    friend.granted_keywords.add('shock')
                    friend.shock_spent = False
                self.mutations.append(Mutation('stat_delta', friend,
                                               attack=attack, defense=defense,
                                               source='反制:' + counter.card_id))
            self.gs.log.append(('counter_death_buff', counter.inst,
                                [friend.inst for friend in friends], attack, defense))
            fired.append(counter.inst)
        return fired

    def resolve_extra_draw_counters(self, drawing_side, draw_count):
        """Extra draw includes hand overflow; empty-deck attempts do not count."""
        if draw_count <= 0:
            return []
        from damage import damage_hq
        owner_side = 'opp' if drawing_side == 'self' else 'self'
        owner = self.gs.players[owner_side]
        counters = [card for card in owner.hand if card.counter_activated and
                    card.card_id == 'lightning_strike' and
                    self.gs.facts.effective_text(card) ==
                    DRAW_COUNTER_TEXT['lightning_strike']]
        activation_order = {row[2]: index for index, row in enumerate(self.gs.log)
                            if row[0] == 'counter_activated'}
        fired = []
        for counter in sorted(counters, key=lambda card:
                              activation_order.get(card.inst, -1)):
            owner.hand.remove(counter)
            counter.move_to(DISCARD)
            owner.discard.append(counter)
            counter.counter_activated = False
            counter.counter_paid = 0
            self.gs.log.append(('counter_triggered', owner_side, counter.inst,
                                'lightning_strike', drawing_side, draw_count))
            damage_hq(self, drawing_side, 4, source='反制:闪电袭击')
            fired.append(counter.inst)
        return fired

    def deploy(self, side, inst, zone=SUPPORT, index=None, choice=None, target=None,
               pincer_partner=None):
        """部署：检查费用与阵线容量 → 占位 → 扣费 → 发出 `deploy` 事件。

        第 24 轮：新增 `choice` 参数——部署侧也有「部署：抉择：A 或 B」的卡
        （如 `5th_rangers`「部署：抉择：使本单位的行动花费为 0 或 获得 +4+4」）。
        第 29 轮：新增 `target` 参数——部署侧也有需要**玩家自选目标**的效果
        （如 `kyoto_regiment`「部署：移除 1 个敌方单位，直到本单位离开战场。」）。
        两者都随 `deploy` 事件传给部署效果层；未给时由模板**如实拒绝**（不半执行）。
        """
        # 轮 179（`u48`）：「下个敌方回合中，敌方无法部署单位。」——限时限制消费点。
        try:
            import timed_restriction as _tres_deploy
            if _tres_deploy.active(self.gs, side, 'no_deploy'):
                return {'ok': False, 'reason': '本回合被限制部署（timed_restriction.no_deploy）'}
        except Exception:                            # noqa: BLE001
            pass
        # 轮 183（`13e_dragons`／`152e_rgiment`）：**牌文自带部署门**——静态规则，入口处零状态改动拒绝。
        try:
            import deploy_gate as _dgate
            _blocked = _dgate.blocked(self.gs, side, inst)
            if _blocked:
                return {'ok': False, 'reason': _blocked}
        except Exception:                            # noqa: BLE001
            pass
        if inst not in self.gs.players[side].hand:
            raise Undecidable('部署的卡必须在该方手牌中（未建模从其它区部署）')
        card_type = self.gs.facts.get(inst.card_id).get('type')
        if card_type not in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
            return {'ok': False, 'reason': '非单位牌不能作为单位部署；反制请用 activate_counter',
                    'type': card_type}
        opponent = 'opp' if side == 'self' else 'self'
        active_counters = [card for card in self.gs.players[opponent].hand
                           if card.counter_activated and
                           not turn_end_only_counter(self.gs.facts, card) and
                           not hq_damage_only_counter(self.gs.facts, card) and
                           not friendly_death_only_counter(self.gs.facts, card)]
        # PLAYER-047: the pre-deploy-effect cancellation class means cards
        # like EVASIVE ACTION, not every counter triggered by deployment.
        # Every unsupported active counter is rejected before state mutation.
        if any(card.card_id != 'evasive_action' and
               not (card.card_id == 'close_call' and
                    self.gs.facts.effective_text(card) == TARGET_COUNTER_TEXT) and
               (card.card_id not in POST_DEPLOY_COUNTER_TEXT or
                self.gs.facts.effective_text(card) != POST_DEPLOY_COUNTER_TEXT[card.card_id])
               for card in active_counters):
            return {'ok': False, 'reason': '已激活反制的部署触发链尚未接入'}
        activation_order = {row[2]: index for index, row in enumerate(self.gs.log)
                            if row[0] == 'counter_activated'}
        active_counters.sort(key=lambda card: activation_order.get(card.inst, -1))
        targeted_friend = (target is not None and getattr(target, 'owner', None) == opponent
                           and getattr(target, 'zone', None) in (SUPPORT, FRONTLINE))
        cancel_counter = next((card for card in active_counters
                               if card.card_id == 'evasive_action' or
                               (card.card_id == 'close_call' and targeted_friend)), None)
        cancel_deploy_effect = bool(cancel_counter and
                                    self.gs.facts.effective_text(inst).lstrip().startswith('部署：'))
        cost = self.deploy_cost(side, inst)
        player = self.gs.players[side]
        if cost > player.command_points:
            return {'ok': False, 'reason': '指挥点不足', 'cost': cost,
                    'available': player.command_points}
        placed = player.place(inst, zone, index)
        if placed is None:
            return {'ok': False, 'reason': '战线满员', 'zone': zone}
        # 轮 209（`black_prince`）：**前线至多有 N 个单位**——动态容量上限。
        try:
            import static_rule_faces as _srf_flcap
            _fl_cap = _srf_flcap.frontline_capacity_limit(self.gs)
            if zone == FRONTLINE and _fl_cap is not None:
                _front_count = sum(1 for u in player.units_on_board()
                                   if getattr(u, 'zone', None) == FRONTLINE)
                # 计数发生在 `player.place` 之后（含刚部署的自身）⇒ 用 > 判定
                if _front_count > _fl_cap:
                    player.remove_placed(inst) if hasattr(player, 'remove_placed') else None
                    return {'ok': False, 'zone': zone,
                            'reason': '前线至多 %d 个单位（静态规则在场）' % _fl_cap,
                            'blocked_by': 'frontline_capacity_limit'}
        except Exception:                            # noqa: BLE001
            pass
        # goal 轮 77：**部署前**快照"它是不是手牌最左侧"（官方 EN："when you play your left-most card"，
        # "play" 含单位部署）——`hand.remove` 之后就无法判定位次了。
        deployed_leftmost = bool(player.hand) and player.hand[0] is inst
        # 轮 197：最左侧部署上下文（与 play_order 同口径；不写日志）。
        self.gs.deploy_context = {'leftmost': deployed_leftmost,
                                  'rightmost': bool(player.hand) and player.hand[-1] is inst,
                                  'turn': getattr(self.gs, 'turn', None)}
        player.hand.remove(inst)
        player.command_points -= cost
        # goal 轮 109：登记"该方本回合打出了一张牌"（单位部署；供「敌方首张牌双倍费」判定）
        try:
            import static_rule_faces as _srf_card_note
            _srf_card_note.note_card_played(self.gs, side)
        except Exception:                                    # noqa: BLE001
            pass
        inst.deployed_turn = self.gs.turn      # 记录部署回合（召唤失调判定）
        self.gs.action_index += 1
        if cancel_deploy_effect:
            counter = cancel_counter
            owner = self.gs.players[opponent]
            owner.hand.remove(counter)
            counter.move_to(DISCARD)
            owner.discard.append(counter)
            counter.counter_activated = False
            counter.counter_paid = 0
            self.gs.log.append(('counter_triggered', opponent, counter.inst,
                                'cancel_deploy_effect', inst.inst))
            # 轮 259（Lead）：**反制触发时** 派发（观察者可两侧，by_side=反制拥有者）。
            try:
                import effects_trigger_dispatch as _td_ctr
                _ctr_owner = opponent
                for _ctr_side in ('self', 'opp'):
                    _td_ctr.fire_trigger(self, _ctr_side,
                                         {'kind': 'counter_triggered', 'inst': counter,
                                          'data': {'by_side': _ctr_owner}},
                                         kind='counter_triggered')
            except Exception:                        # noqa: BLE001
                pass

        event = Event('deploy', side=side, inst=inst, zone=zone, index=placed, cost=cost,
                      choice=choice, target=target,
                      cancel_deploy_effect=cancel_deploy_effect,
                      post_deploy_counters=[card.inst for card in active_counters
                                            if card.card_id in POST_DEPLOY_COUNTER_TEXT])
        self.mutations.append(Mutation('deploy', inst, cost=cost, index=placed))
        self.gs.log.append(('deploy', side, inst.inst, cost, placed))
        # 轮 254（Lead 接入 workerB）：**部署触发头** —— 只对 dispatch_verified 白名单派发。
        try:
            import dispatch_verified as _dv_dep
            import effects_trigger_dispatch as _td_dep
            # 用 fire_trigger 内部的白名单门控（按**观察者**文本）；这里不能按被部署单位文本判断。
            _order = _td_dep.next_deploy_order(self.gs, side)
            _td_dep.fire_trigger(self, side,
                                 {'kind': 'unit_deployed', 'side': side, 'inst': inst,
                                  'order_in_turn': _order}, kind='unit_deployed')
        except Exception:                                # noqa: BLE001
            pass
        try:
            import turn_ledger as _tl_deploy
            _tl_deploy.record_deploy(self.gs, side, inst.inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 301（R53）：`coastwatchers`／`kawanishi_h8k` 的「部署：预报」——部署成功的公共位置。
        try:
            import weather_forecast as _wf_deploy
            _wf_deploy.on_deploy(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 314：`corps_command` 授予内层（部署也算使用）。
        # 轮 317：way_of_subjects 的使用时也覆盖部署。
        try:
            import persistent_grants_and_surcharge as _pgs_used2
            _pgs_used2.on_card_used(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        try:
            import hand_and_topdeck_choice as _htc_used2
            _htc_used2.on_card_used(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 323：`buffs`「被指令或部署指向时，获得 +1+1。」（deploy 路径）
        try:
            import state_trigger_family_round3 as _st3_targeted_dep
            if target is not None:
                _st3_targeted_dep.on_targeted(self, target, 'deploy')
        except Exception:                        # noqa: BLE001
            pass
        # 轮 315：black_prince 部署时使前线所有单位撤退。
        try:
            import static_caps_and_damage as _scd_deploy
            _scd_plan = _scd_deploy.plan_deploy_effect(self.gs.facts.effective_text(inst))
            if _scd_plan is not None:
                _scd_deploy.run_deploy_effect(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 327：`lublin_rxiii`「部署：揭示 1 个隐蔽单位。」
        try:
            import reveal_effects_round3 as _rer3_deploy
            _rer3_deploy.run_deploy(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 328：`t70_b`「下个友方回合结束时，消灭本单位。」
        try:
            import t70b_delayed_destroy as _t70b_dep
            _t70b_dep.on_deployed(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 327：`committed_crew`/`raf_ground_crew` 的「部署时获得 +N+N」。
        try:
            import cost_aura_round3 as _car3_dep
            _car3_dep.on_spitfire_deployed(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 333：`123s`（友方部署 ⇒ 本体转换为该单位并携带此效果）。
        try:
            import residual_family_d as _rfd_dep
            _rfd_dep.on_unit_deployed(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 333：`henschel_hs_129` 的部署战斗（`392nd_rifles` 由既有 `trigger_dispatch` 部署触发通道派发，不重复接）。
        try:
            if getattr(inst, 'card_id', None) == 'henschel_hs_129':
                import residual_family_c as _rfc_dep
                _rfc_dep.run_deploy(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 332：`hasty_reinforcements`「本回合友方单位部署/加入时随机 +1+1/blitz/ambush」。
        try:
            import residual_family_b as _rfb_dep
            _rfb_dep.on_unit_deployed(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 332：`light_detachment_15`（更高攻部署 ⇒ 本体 +1 攻）/`infantry_regiment_61`（被收缴单位部署 ⇒ +3+3）。
        try:
            import residual_family_a as _rfa_dep
            _rfa_dep.on_unit_deployed(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 330：`wolfhounds`（友方步兵部署/加入 +1+1）/`sissiosasto_5_d`（敌方部署 +1+1）。
        try:
            import deploy_observer_round3 as _dor3_dep
            _dor3_dep.on_deploy(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 330：`wirbelwind`／`type_96_aa_gun`「敌方空军进入战场时」观察者。
        try:
            import defensive_observer_round3 as _def3_air
            _def3_air.on_enemy_air_deployed(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 324：`3rd_maizuru_snlf`（山地部署）／`57th_rifles`（T-34 部署）／`fw_ta_152_vet`（敌方部署后压制）。
        try:
            import deploy_punish_family as _dpf_deploy
            _dpf_deploy.on_friendly_mountain_deployed(self, side, inst)
            _dpf_deploy.on_t34_deployed(self, side, inst)
            for _obs_side in ('self', 'opp'):
                _dpf_deploy.on_enemy_unit_deployed(self, _obs_side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 310：**回合内部署触发族**（`feldherrnhalle_rifles` / `wolfhounds_vet`）。
        try:
            import turn_order_counters as _toc_deploy
            _toc_deploy.on_deploy(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 305：**本回合部署账本**（`18e_rgiment`「本回合唯一部署的单位」）。
        try:
            _gs_dep = self.gs
            _db = getattr(_gs_dep, 'deploys_by_turn', None)
            if _db is None:
                _db = {}
                _gs_dep.deploys_by_turn = _db
            _key = (_gs_dep.turn, side)
            _db.setdefault(_key, []).append(getattr(inst, 'inst', None))
        except Exception:                            # noqa: BLE001
            pass
        # 轮 299：`g4m1_betty` 的「部署：随机弃 1 张牌」——部署成功的公共位置。
        try:
            import group_buff_and_discard_draw as _gbd_deploy
            _gbd_deploy.on_deploy(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 292：**本回合型部署规则**（`provence_landing` 移至前线／`rush_production` +2-1）。
        try:
            import turn_deploy_rules as _tdr_deploy
            _tdr_deploy.on_deploy(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 283：**「每回合友方部署第一个单位时」** producer（`somua_s35` 等）。
        try:
            import effects_trigger_dispatch as _td_first
            _first_order = _td_first.next_deploy_order(self.gs, side)
            if _first_order == 1:
                _td_first.fire_trigger(self, side,
                                       {'kind': 'first_deploy_this_turn', 'side': side,
                                        'inst': inst, 'data': {'order_in_turn': 1}},
                                       kind='first_deploy_this_turn')
        except Exception:                        # noqa: BLE001
            pass
        # 轮 277：**部署历史账本**（供「上回合友方部署过<筛选>」类条件；只记不读其它路径）。
        try:
            _hist = getattr(self.gs, 'deploy_history', None)
            if _hist is None:
                _hist = []
                self.gs.deploy_history = _hist
            _row_hist = self.gs.facts.get(inst.card_id)
            _hist.append({'turn': self.gs.turn, 'side': side, 'card_id': inst.card_id,
                          'type': _row_hist.get('type'),
                          'faction': _row_hist.get('faction')})
        except Exception:                        # noqa: BLE001
            pass
        # W-05（轮 127）：「敌方回合结束时，若敌方没有部署单位，…」（`fw_190_f9`）需要
        # "**该回合内谁部署过单位**"的历史谓词；部署的唯一成功写入点在这里，按回合号自键记账
        # （与 `gs.dead_by_turn` 同纪律：按回合自键、不需要显式清零）。
        try:
            ledger = getattr(self.gs, 'deployed_by_turn', None)
            if ledger is None:
                ledger = {}
                self.gs.deployed_by_turn = ledger
            ledger.setdefault(self.gs.turn, []).append(
                {'side': side, 'inst': inst.inst, 'card_id': inst.card_id, 'zone': zone})
        except Exception:                                    # noqa: BLE001
            pass
        # goal 第 20 批：**钳击配对**——部署时若指定了同伴，两者建立链接
        # （依据：客户端百科＋用户词条能力 30＋PLAYER-005/006；未指定则不链接＝无加成）
        if pincer_partner is not None:
            import pincer_rules
            _linked, _why = pincer_rules.link(self.gs, inst, pincer_partner)
            if not _linked:
                self.gs.log.append(('pincer_link_refused', side, inst.inst, _why))
        out = {'ok': True, 'cost': cost, 'index': placed, 'event': event}
        # goal 轮 77：**部署也算"使用手牌"** ⇒ 同一触发面（限频/阈值复用 `leftmost_trigger`）
        try:
            import leftmost_trigger as _lt2
            _lm2 = _lt2.fire(self, side, inst, deployed_leftmost)
            if _lm2:
                out['leftmost_trigger'] = _lm2
        except Exception:                                    # noqa: BLE001
            pass
        # goal 轮 80：**「友方部署其他攻击力不小于 N 的单位时」触发面**（`feldherrnhalle_rifles`）
        try:
            import promote_deploy_face as _pdf
            _ds = _pdf.fire_deploy_stat(self, side, inst)
            if _ds:
                out['deploy_stat_face'] = _ds
        except Exception:                                    # noqa: BLE001
            pass
        # goal 轮 82：**「使用某类牌时/后」触发面**（部署也是一张牌被使用）
        try:
            import used_card_face as _ucf
            _uc = _ucf.main_hook(self, side, inst)
            if _uc:
                out['used_card_face'] = _uc
        except Exception:                                    # noqa: BLE001
            pass
        return out

    def _apply_hq_grant_tail(self, side, text, result):
        """主句结算成功后挂**总部能力授予句**（部署/开发/回合开始三种总部计划）。

        与"编译不出整卡"路径的三个分支共用同一存储 `gs.hq_abilities`；已挂过（result 含 granted_to）则跳过，
        避免双挂。
        """
        gs = self.gs
        import grant_ability
        for planner in (grant_ability.plan_hq_deploy_grant,
                        grant_ability.plan_hq_develop_grant,
                        grant_ability.plan_hq_turn_start_grant):
            plan = planner(text)
            if plan is None:
                continue
            store = getattr(gs, 'hq_abilities', None)
            if store is None:
                store = {}
                gs.hq_abilities = store
            target_side = ('opp' if side == 'self' else 'self') \
                if plan.get('who') == '敌方' else side
            kind = plan['kind']
            if kind == 'hq_deploy_ability':
                entry = dict(plan['entry'])
            elif kind == 'hq_develop_ability':
                entry = {'trigger': 'friendly_develop', 'once_per_turn': True,
                         'card_name': plan['card_name'], 'inner': plan['inner'],
                         'template': 'hq_develop_draw', 'fired_this_turn': False}
            else:
                entry = {'trigger': 'friendly_turn_start', 'damage': plan['damage'],
                         'card_name': plan['card_name'], 'inner': plan['inner'],
                         'template': 'hq_turn_start', 'created': []}
            entry['assumption'] = plan.get('assumption')
            store.setdefault(target_side, []).append(entry)
            result['granted_to'] = target_side
            result['hq_grant'] = {'kind': kind, 'template': plan.get('template')}
            gs.log.append(('hq_grant_tail', side, kind, target_side))
            return True
        return False

    def _grant_to_target(self, target, planned):
        """把授予写进**玩家指定的那一个单位**（goal 第 33 批：`retribution_j` 的单体友方授予）。

        与 `_grant_to_board` 同一存储（`gs.granted_deathrattles`／`gs.granted_flags`），只是作用域不同；
        亡计类与翻倍类都支持。目标必须有 `inst`（真单位实例），否则如实拒绝。
        """
        gs = self.gs
        inst = getattr(target, 'inst', None)
        if inst is None:
            return []
        if planned['kind'] == 'deathrattle_multiplier':
            store = getattr(gs, 'granted_flags', None)
            if store is None:
                store = {}
                gs.granted_flags = store
            store.setdefault(inst, set()).add(planned['flag'])
            return [inst]
        if planned['kind'] == 'unit_ability':
            target.granted_ability_text.append(planned['inner'])
            return [inst]
        store = getattr(gs, 'granted_deathrattles', None)
        if store is None:
            store = {}
            gs.granted_deathrattles = store
        store.setdefault(inst, []).append({'template': planned['template'],
                                           'inner': planned['inner']})
        return [inst]

    def _grant_to_board(self, side, planned):
        """把授予写进**己方全体在场单位**（亡计类授予；存储放在 gs 上，避免改 Unit 的结构）。"""
        gs = self.gs
        if planned['kind'] == 'deathrattle_multiplier':
            store = getattr(gs, 'granted_flags', None)
            if store is None:
                store = {}
                gs.granted_flags = store
            receipts = []
            for unit in gs.players[side].units_on_board():
                store.setdefault(unit.inst, set()).add(planned['flag'])
                receipts.append(unit.inst)
            return receipts
        if planned['kind'] == 'unit_ability':
            # goal 第 34 批：**常驻/被动能力**授予 ⇒ 写进实例的 `granted_ability_text`
            # （消费者＝`CardFacts.grant_aware_text` 的指定读取方：auras／suppress_passives）
            receipts = []
            for unit in gs.players[side].units_on_board():
                unit.granted_ability_text.append(planned['inner'])
                receipts.append(unit.inst)
            return receipts
        store = getattr(gs, 'granted_deathrattles', None)
        if store is None:
            store = {}
            gs.granted_deathrattles = store
        receipts = []
        for unit in gs.players[side].units_on_board():
            store.setdefault(unit.inst, []).append({'template': planned['template'],
                                                    'inner': planned['inner']})
            receipts.append(unit.inst)
        return receipts

    def play_order(self, side, inst, target=None, choice=None):
        """从手牌**打出一张指令牌**：扣费 → 结算 → 置入弃牌 → 广播 `order_played`。

        依据与边界（不猜）：
          · 触发口径＝「指令/主动（打出即结算）」（effect_lang.ORDER_TRIGGER_BASIS）；
          · 费用＝官方费用 ＋ 实例花费修正，下限 0（与 match_session 同口径）；指挥点不足 → 拒绝；
          · 编译不出模板 → 拒绝（未知牌文不执行）；模板声明 requires_target 却没给 target → 拒绝；
          · 结算失败（result.ok=False）**不改状态**（不扣费、不弃牌）。
        """
        import effect_lang
        from facts import DISCARD
        gs = self.gs
        player = gs.players.get(side)
        if player is None:
            return {'ok': False, 'reason': '没有这一方'}
        opponent = 'opp' if side == 'self' else 'self'
        active_counters = [card for card in gs.players[opponent].hand
                           if card.counter_activated and
                           not turn_end_only_counter(gs.facts, card) and
                           not hq_damage_only_counter(gs.facts, card) and
                           not friendly_death_only_counter(gs.facts, card)]
        if any(card.card_id not in ORDER_COUNTER_TEXT or
               gs.facts.effective_text(card) != ORDER_COUNTER_TEXT.get(card.card_id)
               for card in active_counters):
            return {'ok': False, 'reason': '已激活反制的指令触发链尚未接入'}
        # 轮 178（`elusive_force`）：「下个敌方回合中，敌方无法使用指令。」——限时限制消费点。
        try:
            import timed_restriction as _tres
            if _tres.active(gs, side, 'no_orders'):
                return {'ok': False, 'reason': '本回合被限制使用指令（timed_restriction.no_orders）'}
        except Exception:                            # noqa: BLE001
            pass
        if inst not in player.hand:
            return {'ok': False, 'reason': '该指令不在手牌'}
        # goal 轮 75：**使用前**快照「它是不是手牌最左侧」——「友方使用最左侧手牌时」触发面需要这个事实
        played_leftmost = bool(player.hand) and player.hand[0] is inst
        # 轮 197：部署路径也记一份（供"若从手中最左侧部署"型部署效果读取；不写日志）。
        gs.deploy_context = {'leftmost': played_leftmost, 'turn': getattr(gs, 'turn', None)}

        row = gs.facts.get(inst.card_id)
        if row.get('type') != 'order':
            return {'ok': False, 'reason': '不是指令牌'}
        # goal 第 32 批：**指令自身**的计数型费用光环也要算（「每有 1 个友方X，具有 -N 花费。」
        # 这类牌的费用在**手牌**里计算 ⇒ 与部署费走同一入口 `auras.cost_delta`）。
        import auras as _auras
        # goal 轮 76：位次光环（「友方最左侧手牌具有 -N 花费，至少为 M」）声明下限 ⇒ 用 `max(floor, …)`
        # 轮 301（R53）：天气牌一方一回合只能使用一个（含预报生成的 `wx_*` 与入口牌）。
        try:
            import weather_forecast as _wf_gate
            if _wf_gate.is_weather_card(inst.card_id) and not _wf_gate.may_use_weather(gs, side):
                return {'ok': False,
                        'reason': '本回合已使用过天气牌（R53：一方一回合只能使用一个天气）'}
        except Exception:                            # noqa: BLE001
            pass
        cost = max(_auras.cost_floor(gs, inst),
                   max(0, int(row.get('cost') or 0) + int(getattr(inst, 'cost_delta', 0) or 0)
                       + _auras.cost_delta(gs, inst)))
        # goal 轮 109：**「每回合，敌方使用的第 1 张牌花费翻倍。」**（`a6m221_zero`）——
        # 与 `Instance.current_cost` **同一判定**（同一 helper），保证"显示费＝实际扣费"
        try:
            import static_rule_faces as _srf_first_cost
            if (_srf_first_cost.first_card_double_active(gs, side)
                    and _srf_first_cost.cards_played_this_turn(gs, side) == 0):
                cost *= 2
                gs.log.append(('first_card_doubled', side, inst.inst, cost))
        except Exception:                                # noqa: BLE001
            pass
        # 轮 325：`black_watch`「敌方指令具有 +2 花费。」——按打出方读实例。
        try:
            import cost_aura_round2 as _car_order
            _bw = _car_order.enemy_order_surcharge(gs, inst)
            if _bw:
                cost += _bw
                gs.log.append(('black_watch_surcharge', side, inst.inst, _bw, cost))
        except Exception:                        # noqa: BLE001
            pass
        # 轮 205（`raid`）：「下个敌方回合中，敌方手牌具有 +2 花费。」——手牌限时加费消费点
        try:
            import timed_restriction as _tres_hc
            _hc = _tres_hc.amount(gs, side, 'hand_cost_plus')
            if _hc:
                cost += _hc
                gs.log.append(('timed_hand_cost_plus', side, inst.inst, _hc, cost))
        except Exception:                            # noqa: BLE001
            pass
        # goal 第 26 批（族批探针）：`cannot_be_targeted_by_order` 此前**只编译无人读** ⇒
        # 「无法被敌方指令指向。」的单位照样能被指令指定。这里补**唯一消费点**：
        # 目标带该常驻限制时，指令选靶被拒（不扣费、不结算——拒绝路径零改动）。
        if target is not None and hasattr(target, 'card_id'):   # `target` 也可能是下标（int）
            import effects_restriction_conjunction as _restrictions
            if _restrictions.has_restriction(gs, target, '无法被敌方指令指向'):
                gs.log.append(('order_target_blocked', side, getattr(target, 'inst', None),
                               inst.inst))
                return {'ok': False,
                        'reason': '目标具有「无法被敌方指令指向」',
                        'blocked_by': 'cannot_be_targeted_by_order'}
        # goal 第 14 批：指令**指向**的目标若写着「敌方指向或攻击本单位时，+N 花费」⇒ 加费
        # 轮 258（Lead）：**被敌方指令指向时**的触发头（观察者＝目标单位持有者）。
        if (target is not None and hasattr(target, 'card_id')
                and getattr(target, 'zone', None) in ('support', 'frontline')):
            try:
                import effects_trigger_dispatch as _td_tgt
                _tgt_owner = getattr(target, 'owner', None)
                if _tgt_owner is not None:
                    _td_tgt.fire_trigger(self, _tgt_owner,
                                         {'kind': 'unit_targeted_by_enemy', 'inst': target,
                                          'data': {'by_side': side, 'by_kind': '指令'}},
                                         kind='unit_targeted_by_enemy')
            except Exception:                            # noqa: BLE001
                pass
        import targeting_surcharge
        _surcharge = targeting_surcharge.surcharge_for(gs, target)
        if _surcharge:
            cost += _surcharge
            gs.log.append(('targeting_surcharge', side, getattr(target, 'inst', None),
                           _surcharge, inst.inst))
        # goal 轮 52：**被敌方指向**触发的常驻能力（`decoy_tactics` 授予来的「敌方随机弃 1 张牌。」）
        if target is not None:
            import targeted_passives
            _targeted = targeted_passives.on_targeted(self, target, 'order', side)
            if _targeted is not None:
                target_first = _targeted
        if player.command_points < cost:
            return {'ok': False, 'reason': '指挥点不足（需要 %d）' % cost}
        friendly_unit = (target is not None and getattr(target, 'owner', None) == opponent
                         and getattr(target, 'zone', None) in (SUPPORT, FRONTLINE))
        last_turn_start = max((i for i, entry in enumerate(gs.log)
                               if entry[0] == 'turn_begin' and entry[1] == side),
                              default=-1)
        prior_orders = sum(1 for entry in gs.log[last_turn_start + 1:]
                           if entry[0] in ('play_order', 'order_choice') and entry[1] == side)
        eligible = [card for card in active_counters
                    if card.card_id in ('ultra', 'hms_sceptre', 'foiled_plans') or
                    (card.card_id == 'dowding_system' and cost >= 4) or
                    (card.card_id == 'lure' and prior_orders == 1) or
                    (card.card_id in ('close_call', 'interception', 'secret_operatives')
                     and friendly_unit)]
        if eligible:
            activation_order = {row[2]: index for index, row in enumerate(gs.log)
                                if row[0] == 'counter_activated'}
            eligible.sort(key=lambda card: activation_order.get(card.inst, -1))
            # If no cancellation follows, the original order must be executable
            # before the non-cancelling counter can change the real state.
            if all(card.card_id == 'foiled_plans' for card in eligible):
                order_text = gs.facts.effective_text(inst)
                compiled_order = effect_lang.compile_effect(order_text, row.get('type'))
                if compiled_order is None or (_UNMODELED_COND_RE.search(order_text or '') and
                    compiled_order['name'] not in _CONDITION_AWARE_TEMPLATES):
                    return {'ok': False, 'reason': '该指令的完整规则尚未接入（不猜）'}
                if compiled_order.get('requires_target') and target is None:
                    return {'ok': False, 'reason': '该指令需要指定目标'}
            for counter in eligible:
                owner = gs.players[opponent]
                if counter not in owner.hand or not counter.counter_activated:
                    continue
                if counter.card_id == 'foiled_plans':
                    owner.hand.remove(counter)
                    counter.move_to(DISCARD)
                    owner.discard.append(counter)
                    counter.counter_activated = False
                    counter.counter_paid = 0
                    gs.log.append(('counter_triggered', opponent, counter.inst,
                                   'foiled_plans', inst.inst))
                    from damage import damage_hq
                    damage_hq(self, side, cost, source='反制:轻虑浅谋')
                    self.drain_events()
                    continue
                owner.hand.remove(counter)
                counter.move_to(DISCARD)
                owner.discard.append(counter)
                counter.counter_activated = False
                counter.counter_paid = 0
                player.command_points -= cost
                player.hand.remove(inst)
                if counter.card_id == 'hms_sceptre':
                    inst.move_to('removed')
                    transformed = gs.new_instance('plan', side, HAND)
                    player.hand.append(transformed)
                    gs.log.append(('counter_convert_to_hand', counter.inst,
                                   inst.inst, transformed.inst, 'plan'))
                else:
                    inst.move_to(DISCARD)
                    player.discard.append(inst)
                gs.action_index += 1
                self.mutations.append(Mutation('play_order', inst, cost=cost,
                                               template='countered_by_' + counter.card_id))
                gs.log.append(('counter_triggered', opponent, counter.inst,
                               'cancel_order_effect', inst.inst))
                gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
                if counter.card_id == 'secret_operatives':
                    target.defense_delta += 2
                    self.mutations.append(Mutation('defense_delta', target, value=2,
                                                   source='反制:秘密特工'))
                if counter.card_id == 'ultra':
                    drawn = self.deck.draw(opponent, 1, self)
                    gs.log.append(('counter_draw', counter.inst, list(drawn['drawn']),
                                   drawn['fatigue_damage']))
                return {'ok': True, 'countered': True, 'cost': cost, 'played': inst.inst,
                        'template': 'countered_by_' + counter.card_id}
        text = gs.facts.effective_text(inst)
        shock_attack_text = '本回合，友方单位失去烟幕时，使其获得 +2+2。'
        shock_attack = inst.card_id == 'shock_attack' and text == shock_attack_text
        diversion_text = '使支援阵线 1 个非守护陆军获得烟幕，抽 1 张牌。'
        diversion = inst.card_id == 'diversion' and text == diversion_text
        shadow_text = '使 1 个友方单位获得冲击。回合结束时，使其获得烟幕。'
        shadow_strike = inst.card_id == 'shadow_strike' and text == shadow_text
        depth_text = '额外获得 1 个指挥点槽。使友方总部具有烟幕，直到下个友方回合开始。'
        depth_charges = inst.card_id == 'depth_charges' and text == depth_text
        supply_text = '使 1 个坦克或步兵获得 +4 防御力和守护，失去烟幕。'
        supply_drop = inst.card_id == 'supply_drop' and text == supply_text
        outmaneuver_text = '使 1 个日本单位的行动花费为 0，直到回合结束。若是烟幕单位，使其获得 +2+2。'
        outmaneuver = inst.card_id == 'outmaneuver' and text == outmaneuver_text
        magic_text = '抉择：完全修复 1 个单位 或 使 1 个单位失去守护、伏击和烟幕。'
        magic = inst.card_id == 'magic' and text == magic_text
        patrol_text = '使 1 个敌方单位失去守护、烟幕和亡计，对其造成 2 点伤害。'
        patrol = inst.card_id == 'patrol' and text == patrol_text
        # goal 轮 88：**消费端「若卡组顶是海军牌…」**——只放行这一种**已建模**条件：
        # 剥掉从句后用**主句文本**编译；其余「若/如果/否则」仍走下面的 fail-closed。
        import naval_condition_clause as _ncc
        naval_cond = _ncc.plan(text)
        compile_text = _ncc.strip(text) if naval_cond is not None else text
        compiled = None if (shock_attack or diversion or shadow_strike or depth_charges or supply_drop or outmaneuver or magic or patrol) else effect_lang.compile_effect(compile_text, row.get('type'))
        template = None
        # goal 轮 108：**「每回合每位玩家只能使用 1 张指令。」**（`60th_cavalry_regiment`）——
        # 在**任何状态改动之前**校验；生效时该方本回合已打出 ≥1 张 ⇒ 如实拒绝
        try:
            import static_rule_faces as _srf_order
            _limited, _order_sources = _srf_order.one_order_per_turn_active(gs)
            if _limited and _srf_order.orders_played_this_turn(gs, side) >= 1:
                return {'ok': False, 'reason': '每回合每位玩家只能使用 1 张指令（静态规则在场）',
                        'blocked_by': _order_sources}
        except Exception:                                    # noqa: BLE001
            pass
        # 轮 302（R53）：天气牌效果本体（预报生成的 `wx_*`）——未编译时的唯一执行入口。
        try:
            import weather_cards as _wx_cards
            _is_wx = _wx_cards.is_weather_card(inst.card_id)
        except Exception:                            # noqa: BLE001
            _is_wx = False
        if _is_wx:
            import weather_effects as _wx_fx
            _wx_result = _wx_fx.run(self, side, inst, target=target, choice=choice)
            if _wx_result is None:
                return {'ok': False, 'reason': '该天气牌效果尚未接入（不猜）'}
            if not _wx_result.get('ok'):
                return {'ok': False, 'reason': _wx_result.get('reason')}
            player.command_points -= cost
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            import weather_forecast as _wx_wf
            _wx_wf.mark_weather_used(gs, side)
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='weather_effect'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'weather_effect', 'result': _wx_result}
        # 轮 302（R53）：依赖预报的两张真卡（`task_force_44`／`us_weather_bureau`）。
        try:
            import weather_effects as _wx_special
            _wx_spec_plan = _wx_special.special_plan(text)
        except Exception:                            # noqa: BLE001
            _wx_spec_plan = None
        if _wx_spec_plan is not None:
            _wx_spec_result = _wx_special.play_special(self, side, inst, text,
                                                       target=target, choice=choice)
            if not _wx_spec_result.get('ok'):
                return {'ok': False, 'reason': _wx_spec_result.get('reason')}
            player.command_points -= cost
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='weather_special'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'weather_special', 'result': _wx_spec_result}
        # 轮 292：**本回合型部署规则**（`provence_landing`／`rush_production`）——先于 clause_chain 接管。
        try:
            import turn_deploy_rules as _tdr_order
            _tdr_plan = _tdr_order.plan(text)
        except Exception:                            # noqa: BLE001
            _tdr_plan = None
        if _tdr_plan is not None:
            _tdr_order.register(gs, side, _tdr_plan)
            player.command_points -= cost
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='turn_deploy_rule'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'turn_deploy_rule', 'plan': _tdr_plan}
        # 轮 297（R56）：**唯一最高攻击力**（`the_dagger_strikes`）。
        try:
            import order_unique_highest as _uh
            _uh_plan = _uh.plan(text)
        except Exception:                            # noqa: BLE001
            _uh_plan = None
        if _uh_plan is not None:
            _uh_result = _uh.run(self, side, text, target=target)
            if not _uh_result.get('ok'):
                return {'ok': False, 'reason': _uh_result.get('reason')}
            player.command_points -= cost
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='unique_highest_attack'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'unique_highest_attack', 'result': _uh_result}
        # 轮 296：**重复效果直到无消灭**（`crossfire`；R60 200 次护栏）。
        try:
            import effects_repeat_until_no_kill as _runkill
            _runkill_plan = _runkill.plan(text)
        except Exception:                            # noqa: BLE001
            _runkill_plan = None
        if _runkill_plan is not None:
            _runkill_result = _runkill.run(self, side, text)
            if not _runkill_result.get('ok'):
                return {'ok': False, 'reason': _runkill_result.get('reason')}
            player.command_points -= cost
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='repeat_until_no_kill'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'repeat_until_no_kill', 'result': _runkill_result}
        # 轮 292：**光环句 + 效果句**（如 `daring_strike`：常驻花费光环 + 一次性 2 伤）。
        try:
            import effects_order_aura_plus_effect as _oae_order
            _oae_plan = _oae_order.plan(text)
        except Exception:                            # noqa: BLE001
            _oae_plan = None
        if _oae_plan is not None:
            _oae_result = _oae_order.run(self, side, text, target=target, choice=choice)
            if not _oae_result.get('ok'):
                return {'ok': False, 'reason': _oae_result.get('reason'),
                        'aura_plus_effect': _oae_result}
            player.command_points -= cost
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='aura_plus_effect'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'aura_plus_effect', 'result': _oae_result}
        # 轮 289：**临时行动花费/群体临时修正**（4 张精确牌文）——先于 clause_chain 接管。
        try:
            import temporary_op_cost as _toc_order
            _toc_plan = _toc_order.plan(text)
        except Exception:                            # noqa: BLE001
            _toc_plan = None
        if _toc_plan is not None:
            _toc_result = _toc_order.run(self, side, text)
            if not _toc_result.get('ok'):
                return {'ok': False, 'reason': _toc_result.get('reason')}
            player.command_points -= cost
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='temporary_op_cost'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'temporary_op_cost', 'result': _toc_result}
        # 轮 309：**目标类型分派 / 最左条件 / 收缴 / 条件手牌花费订单**（sally/z_special_unit/
        # out_of_the_mist/naval_bombardment）。
        try:
            import order_target_dispatch as _otd
            _otd_plan = _otd.plan(text)
        except Exception:                            # noqa: BLE001
            _otd_plan = None
        if _otd_plan is not None:
            _otd_result = _otd.run(self, side, text, target=target, choice=choice,
                                   card_inst=inst)
            # 轮 351（W-16 边界矩阵实测）：模板可能返回 None（如缺目标分支）——
            # 必须 fail-closed 并给出显式理由，不得 AttributeError 崩溃。
            if _otd_result is None:
                return {'ok': False,
                        'reason': '目标分派模板未返回结果（可能缺目标/选择；fail-closed）'}
            if not _otd_result.get('ok'):
                return {'ok': False, 'reason': _otd_result.get('reason')}
            player.command_points -= cost
            # 轮 351：效果自身可能已把打出的牌移出手牌/置入弃牌（如 pact_of_steel 的弃牌分支），
            # 收尾移除必须幂等，否则会 ValueError 崩溃（实测）。
            if inst in player.hand:
                player.hand.remove(inst)
            inst.move_to(DISCARD)
            if inst not in player.discard:
                player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='target_dispatch'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'target_dispatch', 'result': _otd_result}
        # 轮 308：**按计数重复 / 双支抉择**（`case_blue`／`shock_tactics`）。
        try:
            import counted_repeat_and_choice as _crc
            _crc_plan = _crc.plan(text)
        except Exception:                            # noqa: BLE001
            _crc_plan = None
        if _crc_plan is not None:
            _crc_result = _crc.run(self, side, text, target=target, choice=choice)
            if not _crc_result.get('ok'):
                return {'ok': False, 'reason': _crc_result.get('reason')}
            player.command_points -= cost
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='counted_or_choice'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'counted_or_choice', 'result': _crc_result}
        # 轮 323：`buffs`「被指令或部署指向时，获得 +1+1。」（order 路径）
        try:
            import state_trigger_family_round3 as _st3_tgt_order
            if target is not None:
                _st3_tgt_order.on_targeted(self, target, 'order')
        except Exception:                        # noqa: BLE001
            pass
        # 轮 330：`whirlwind`「敌方指向或攻击本单位时，对其总部造成 3 点伤害。」（order 面）
        try:
            import defensive_observer_round3 as _def3_tgt
            if target is not None:
                _def3_tgt.on_targeted(self, side, target, 'order')
        except Exception:                        # noqa: BLE001
            pass
        # 轮 343（W-02）：具名“使用X时”观察者（`1081st_smolensk`「友方使用“爆破”时…」）。
        try:
            import named_use_observer as _nuo_order
            _nuo_order.on_order_played(self, side, inst)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 331：`royal_fusiliers`「友方使用指令后，将本单位的攻击力和行动花费交换。」
        try:
            import asw_and_fusiliers as _aaf_swap
            _aaf_swap.on_order_played(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 331：`type_95_hago`（双方出令 ⇒ 出令方总部 1 伤）。
        # `lysander_pl` 的敌方明牌已由既有 `effects_revealed_observer_batch` 实现 ⇒ 不重复接。
        try:
            import counter_observer_round4 as _cor4_order
            _cor4_order.on_order_used(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 332：`royal_sussex_regiment` 的三个令牌加成（计划多抽 1 / 生产多 +1 CP / 爆破多 1 伤）。
        try:
            import token_upgrade_round3 as _tur3_tok
            _tok_id = getattr(inst, 'card_id', None)
            if _tok_id == 'plan':
                _b = _tur3_tok.plan_draw_bonus(gs, side)
                if _b:
                    self.deck.draw(side, _b, self)
            elif _tok_id == 'production':
                _b = _tur3_tok.production_cp_bonus(gs, side)
                if _b:
                    gs.players[side].command_points += _b
            elif _tok_id == 'blast':
                _b = _tur3_tok.blast_damage_bonus(gs, side)
                if _b:
                    from damage import damage_hq, damage_unit
                    if target is None:
                        damage_hq(self, 'opp' if side == 'self' else 'self', _b, source='blast')
                    else:
                        damage_unit(self, target, _b, source='blast')
        except Exception:                        # noqa: BLE001
            pass
        # 轮 321：`75th_rifle_regiment`「被敌方效果指向时，将 1 个复制加入友方总部相邻处。」
        try:
            import copy_and_grant_consumers as _cgc_t
            if target is not None and getattr(target, 'owner', None) != side:
                _cgc_t.on_targeted_by_enemy_effect(self, target)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 275：**多子句/条件链**（通用）——文本含「若/如果/否则」且全量预检通过时接管：
        # 逐段执行（主句先、条件在前序段之后求值，R61），任一段不可映射则**不接管**、交回下面的 fail-closed。
        try:
            import clause_chain as _cc_order
            _chain_plan = None
            if (_UNMODELED_COND_RE.search(text or '')
                    and not (shock_attack or diversion or shadow_strike or depth_charges
                             or supply_drop or outmaneuver or magic or patrol)):
                # 轮 306：整卡已被“条件感知模板”完整承接时 clause_chain 不抢
                #（教训：surprise_attack 的“若其已压制”是**先前状态**，逐段求值会误判）。
                _whole = effect_lang.compile_effect(text, 'order')
                _whole_aware = bool(_whole) and _whole.get('name') in _CONDITION_AWARE_TEMPLATES
                _chain_plan = None if _whole_aware else _cc_order.plan(text, 'order')
        except Exception:                                # noqa: BLE001
            _chain_plan = None
        if _chain_plan is not None:
            _chain_result = None
            try:
                _chain_result = _cc_order.run(self, side, text, target=target,
                                              choice=choice, card_type='order',
                                              card_inst=inst)
            except Exception as _chain_exc:              # noqa: BLE001
                _chain_result = {'ok': False, 'reason': 'clause_chain 异常：%s' % _chain_exc}
            if not _chain_result.get('ok'):
                gs.log.append(('clause_chain_refused', side, inst.inst,
                               str(_chain_result.get('reason'))[:40]))
                return {'ok': False, 'reason': _chain_result.get('reason'),
                        'clause_chain': _chain_result}
            player.command_points -= cost
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            gs.action_index += 1
            gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
            gs.log.append(('clause_chain_order', side, inst.inst,
                           len(_chain_result.get('segments') or [])))
            self.mutations.append(Mutation('play_order', inst, cost=cost,
                                           template='clause_chain'))
            return {'ok': True, 'cost': cost, 'played': inst.inst,
                    'template': 'clause_chain', 'segments': _chain_result.get('segments')}
        # 第十一批：含未建模条件 → fail-closed（**在任何状态改动之前**返回）
        if not outmaneuver and _UNMODELED_COND_RE.search(compile_text or '') \
                and (compiled is None or compiled['name'] not in _CONDITION_AWARE_TEMPLATES):
            return {'ok': False, 'reason': '含未建模条件（若/如果/否则）→ fail-closed 不执行'}
        if shock_attack:
            gs.smoke_loss_orders[side].append(inst.inst)
            template = 'smokescreen_loss_this_turn'
            result = {'ok': True, 'duration': 'this_turn', 'source': inst.inst}
        elif diversion:
            if (target is None or target.owner != side or target.zone != SUPPORT
                    or target not in player.units_on_board()
                    or gs.facts.get(target.card_id)['type'] not in ('infantry', 'tank', 'artillery')
                    or 'guard' in gs.facts.effective_attributes(target)):
                return {'ok': False, 'reason': '转移目标需要友方支援阵线中的非守护陆军'}
            granted = effect_lang._grant_keyword(self, side, '使其获得烟幕', inst.card_id)['run'](
                self, side, target)
            drawn = self.deck.draw(side, 1, self)
            template = 'diversion_grant_smoke_draw'
            result = {'ok': True, 'grant': granted, 'draw': drawn}
        elif shadow_strike:
            if (target is None or target.owner != side
                    or target not in player.units_on_board()):
                return {'ok': False, 'reason': '暗影袭击需要友方在场单位'}
            granted = effect_lang._grant_keyword(self, side, '使其获得冲击', inst.card_id)['run'](
                self, side, target)
            gs.shadow_strike_pending[side].append(target.inst)
            template = 'shadow_strike_shock_then_smoke'
            result = {'ok': True, 'grant': granted, 'delayed_smoke_target': target.inst}
        elif depth_charges:
            from event_hooks import grant_hq_keyword
            slots = effect_lang._grant_cp_slot(self, side, '额外获得 1 个指挥点槽。', inst.card_id)['run'](
                self, side)
            grant_hq_keyword(gs, side, 'smokescreen')
            template = 'depth_charges_slot_and_hq_smoke'
            result = {'ok': True, 'slots': slots, 'hq_smokescreen': side}
        elif supply_drop:
            if (target is None or target.owner != side
                    or target not in player.units_on_board()
                    or gs.facts.get(target.card_id)['type'] not in ('tank', 'infantry')):
                return {'ok': False, 'reason': '物资空投需要友方在场坦克或步兵'}
            import keywords
            target.defense_delta += 4
            target.granted_keywords.add('guard')
            lost_smoke = keywords.lose_smokescreen(gs.facts, target)
            if lost_smoke:
                self.drain_events(Event('smokescreen_lost', side=side, inst=target))
            template = 'supply_drop_defense_guard_lose_smoke'
            result = {'ok': True, 'target': target.inst, 'defense': 4,
                      'guard': True, 'lost_smokescreen': lost_smoke}
        elif outmaneuver:
            if (target is None or target.owner != side
                    or target not in player.units_on_board()
                    or gs.facts.get(target.card_id)['faction'] != 'Japan'):
                return {'ok': False, 'reason': '以智取胜需要友方在场日本单位'}
            base_cost = gs.facts.get(target.card_id)['operation_cost']
            if type(base_cost) is not int:
                return {'ok': False, 'reason': '目标没有官方行动花费'}
            temporary_delta = -max(0, base_cost + target.action_cost_delta)
            target.action_cost_delta += temporary_delta
            gs.temporary_action_costs[side].append((target.inst, temporary_delta))
            smoke = ('smokescreen' in gs.facts.effective_attributes(target)
                     and not target.lost_smokescreen)
            if smoke:
                target.attack_delta += 2
                target.defense_delta += 2
            template = 'outmaneuver_cost_and_smoke_bonus'
            result = {'ok': True, 'target': target.inst, 'temporary_action_cost': 0,
                      'smokescreen_bonus': smoke}
        elif magic:
            if choice not in (0, 1) or target is None or target.zone not in (SUPPORT, FRONTLINE):
                return {'ok': False, 'reason': '魔法需要选择分支及在场单位目标'}
            if choice == 0:
                healed = target.damage
                target.damage = 0
                result = {'ok': True, 'target': target.inst, 'healed': healed, 'choice': choice}
            else:
                from keywords import remove_keywords
                removed = remove_keywords(self, target, ('guard', 'ambush', 'smokescreen'))
                result = {'ok': True, 'target': target.inst, 'removed': removed, 'choice': choice}
            template = 'magic_choice_repair_or_strip'
        elif patrol:
            if (target is None or target.owner != opponent or
                    target not in gs.players[opponent].units_on_board()):
                return {'ok': False, 'reason': '巡逻需要敌方在场单位目标'}
            from keywords import remove_keywords
            from damage import damage_unit
            removed = remove_keywords(self, target, ('guard', 'smokescreen', 'deathrattle'))
            dealt = damage_unit(self, target, 2, source='巡逻')
            result = {'ok': True, 'target': target.inst, 'removed': removed, 'damage': dealt}
            template = 'patrol_strip_then_damage'
        elif compiled is not None:
            # 轮 301（R53）：天气牌（含预报生成的 `wx_*`）一方一回合只能使用一个。
            try:
                import weather_forecast as _wf_use
                if _wf_use.is_weather_card(inst.card_id) and not _wf_use.may_use_weather(gs, side):
                    return {'ok': False, 'reason': '本回合已使用过天气牌（R53：一方一回合只能使用一个天气）'}
            except Exception:                        # noqa: BLE001
                pass
            if compiled.get('requires_target') and target is None:
                return {'ok': False, 'reason': '该指令需要指定目标'}
            # 轮 300（R62）：隐蔽单位不能被指令指定（除非牌文写「隐蔽」或「揭示」）。
            try:
                import reveal_covert as _reveal_order
                if not _reveal_order.order_may_target(gs, target, text):
                    return {'ok': False,
                            'reason': '隐蔽单位不能被指令指定（R62；除非牌文写揭示/隐蔽）'}
            except Exception:                            # noqa: BLE001
                pass
            kwargs = {}
            # goal 第 36 批：把**正在结算的这张指令**告诉**接受它**的模板（`resolving`）。
            # 起因：`redeployment` 的「将所有手牌洗入卡组」把正在结算的牌一起洗走，随后本函数
            # `player.hand.remove(inst)` 抛 ValueError（族批实测）。
            # **只按签名传**：固定签名的模板收到未知关键字会 TypeError。
            try:
                import inspect as _inspect
                _params = _inspect.signature(compiled['run']).parameters
                _variadic = any(param.kind == param.VAR_KEYWORD for param in _params.values())
            except (TypeError, ValueError):
                _params, _variadic = {}, False
            if target is not None and ('target' in _params or _variadic):
                kwargs['target'] = target
            if choice is not None and ('choice' in _params or _variadic):
                kwargs['choice'] = choice
            if 'resolving' in _params or _variadic:
                kwargs['resolving'] = inst
            try:
                # goal 轮 90：暴露"正在打出的实例"⇒ 模板（如 `the_tide_turns` 洗手牌）可排除它，
                # 避免与 `play_order` 结尾的 `player.hand.remove(inst)` 冲突
                self.playing_inst = inst
                # 轮 132（W-03 余量）：暴露"本指令的应付费用"——`firebomb` 的「剩余指挥点数」判定需要
                # （扣费发生在模板 run **之后**，模板内看不到扣费结果）。
                self.playing_order_cost = cost
                try:
                    self.gs.resolving_order_side = side
                    result = compiled['run'](self, side, **kwargs)
                finally:
                    self.gs.resolving_order_side = None
            except Exception as exc:
                return {'ok': False, 'reason': '%s: %s' % (type(exc).__name__, exc)}
            template = compiled['name']
            # 轮 145（W-02 收官）：主句编译成功时，**总部能力授予句**也要挂上（contest_doctrine）。
            if result.get('ok') and 'granted_to' not in result:
                self._apply_hq_grant_tail(side, text, result)
        else:
            # 第三十三批：授予引号内限制（compile_effect 会 strip 掉授予句，故走 raw 文本卡片规则）
            import grant_ability
            # 轮 140（W-02 余量）：**主句＋总部部署能力授予**（contest_doctrine／feigned_retreat）也走本路径，
            # 计划 kind='hq_deploy_ability'（分支见下）。
            planned = (grant_ability.plan_grant(text) or grant_ability.plan_hq_grant(text)
                       or grant_ability.plan_hq_deploy_grant(text)
                       or grant_ability.plan_hq_develop_grant(text)
                       or grant_ability.plan_hq_turn_start_grant(text))
            if planned is None:
                return {'ok': False, 'reason': '该指令的完整规则尚未接入（不猜）'}
            if planned['kind'] == 'restriction':
                if target is None:
                    return {'ok': False, 'reason': '该指令需要指定目标（授予限制）'}
                for flag in planned['flags']:
                    target.protect_flags.add(flag)
                template = 'grant_restriction'
                result = {'ok': True, 'granted': planned['flags'], 'target': target.inst,
                          'consumers': planned['consumers']}
            elif planned['kind'] == 'hq_damage_threshold':
                target_side = ('opp' if side == 'self' else 'self') if planned['who'] == '敌方' else side
                store = getattr(gs, 'hq_abilities', None)
                if store is None:
                    store = {}
                    gs.hq_abilities = store
                store.setdefault(target_side, []).append(
                    {'trigger': 'damage_threshold', 'threshold': planned['threshold'],
                     'inner': planned['inner'], 'accumulated': 0, 'fired_this_turn': False,
                     'body_plan': planned.get('body_plan'),
                     'assumption': planned['assumption']})
                template = 'grant_' + planned['kind']
                result = {'ok': True, 'granted_to': target_side, 'threshold': planned['threshold'],
                          'template': template, 'consumers': planned['consumers'],
                          'assumption': planned['assumption']}
            elif planned['kind'] == 'hq_turn_start_ability':
                # 轮 144（W-02 余量）：总部回合开始能力（front_formation）——存进 gs.hq_abilities，
                # 由 turn_flow.begin／end 派发。
                store = getattr(gs, 'hq_abilities', None)
                if store is None:
                    store = {}
                    gs.hq_abilities = store
                target_side = ('opp' if side == 'self' else 'self') \
                    if planned['who'] == '敌方' else side
                store.setdefault(target_side, []).append(
                    {'trigger': 'friendly_turn_start', 'damage': planned['damage'],
                     'card_name': planned['card_name'], 'inner': planned['inner'],
                     'template': 'hq_turn_start', 'created': [],
                     'assumption': planned['assumption']})
                template = 'grant_hq_turn_start'
                result = {'ok': True, 'granted_to': target_side,
                          'template': template, 'consumers': planned['consumers'],
                          'assumption': planned['assumption']}
            elif planned['kind'] == 'hq_develop_ability':
                # 轮 143（W-02 余量）：总部开发触发能力（yank）——存进 gs.hq_abilities，
                # 由 effects_develop_event.after_resolve 在开发成功后派发。
                store = getattr(gs, 'hq_abilities', None)
                if store is None:
                    store = {}
                    gs.hq_abilities = store
                target_side = ('opp' if side == 'self' else 'self') \
                    if planned['who'] == '敌方' else side
                store.setdefault(target_side, []).append(
                    {'trigger': 'friendly_develop', 'once_per_turn': True,
                     'card_name': planned['card_name'], 'inner': planned['inner'],
                     'template': 'hq_develop_draw', 'fired_this_turn': False,
                     'assumption': planned['assumption']})
                template = 'grant_hq_develop'
                result = {'ok': True, 'granted_to': target_side,
                          'template': template, 'consumers': planned['consumers'],
                          'assumption': planned['assumption']}
            elif planned['kind'] == 'hq_deploy_ability':
                # 轮 140（W-02 余量）：主句＋总部部署能力授予（contest_doctrine／feigned_retreat）。
                # 主句逐句编译执行（任一失败即整条拒绝、零状态改动），再把能力写进 gs.hq_abilities。
                self.playing_inst = inst   # 「弃掉全部手牌」类主句需排除正在结算的这张指令
                import effect_lang as _lang_hq
                executed = []
                for sentence in [part.strip()
                                 for part in (planned.get('main') or '').split('。')
                                 if part.strip()]:
                    compiled_main = _lang_hq.compile_effect(
                        sentence, gs.facts.get(getattr(inst, 'card_id', None)).get('type'))
                    if compiled_main is None:
                        return {'ok': False,
                                'reason': '主句子句尚未接入（不猜）：%s' % sentence[:20]}
                    outcome = compiled_main['run'](self, side, choice=choice) if choice is not None \
                        else compiled_main['run'](self, side)
                    executed.append({'template': compiled_main['name'],
                                     'result': outcome})
                    if not outcome.get('ok'):
                        return {'ok': False,
                                'reason': '主句执行失败：%s' % outcome.get('reason')}
                store = getattr(gs, 'hq_abilities', None)
                if store is None:
                    store = {}
                    gs.hq_abilities = store
                target_side = ('opp' if side == 'self' else 'self') \
                    if planned['who'] == '敌方' else side
                store.setdefault(target_side, []).append(dict(planned['entry']))
                template = 'grant_hq_deploy'
                result = {'ok': True, 'main': executed, 'granted_to': target_side,
                          'template': template, 'consumers': planned['consumers'],
                          'assumption': planned['assumption']}
            elif planned.get('targets') == 'one_friendly':
                # goal 第 33 批：**单体友方**授予（`retribution_j`）——挂到玩家指定的那个单位
                if target is None:
                    return {'ok': False, 'reason': '该指令需要指定目标（单体友方授予）'}
                receipts = self._grant_to_target(target, planned)
                if not receipts:
                    return {'ok': False, 'reason': '授予目标不是有效单位实例'}
                template = 'grant_' + planned['kind']
                result = {'ok': True, 'granted_to': receipts, 'template': template,
                          'consumers': planned['consumers']}
            else:
                # 亡计类授予：作用于**己方全体在场单位**
                receipts = self._grant_to_board(side, planned)
                template = 'grant_' + planned['kind']
                result = {'ok': True, 'granted_to': receipts,
                          'template': template, 'consumers': planned['consumers']}
        # goal 轮 58：**实例授予**（「…，获得：“亡计：…”」）——挂到**主句刚创建的那批实例**上
        # （`7075_aluminium` 把手牌里的 3 张新实例各挂一条亡计）。授予文本要从**原文**取：
        # `compile_effect` 已 strip 掉它，模板只能看到「，获得：」残句。
        if result.get('ok'):
            try:
                import grant_ability as _ga2
                _inst_grant = _ga2.plan_instance_grant(text)
            except Exception:                                # noqa: BLE001
                _inst_grant = None
            if _inst_grant is not None and _inst_grant['kind'] == 'deathrattle':
                _added = list(result.get('added') or [])
                if _added:
                    _store = getattr(gs, 'granted_deathrattles', None)
                    if _store is None:
                        _store = {}
                        gs.granted_deathrattles = _store
                    for _iid in _added:
                        _store.setdefault(_iid, []).append(
                            {'template': 'deathrattle', 'inner': _inst_grant['inner']})
                    result['instance_grant'] = {'kind': 'deathrattle', 'granted': _added,
                                                'inner': _inst_grant['inner'],
                                                'assumption': _inst_grant['assumption']}
                else:
                    gs.log.append(('instance_grant_no_targets', getattr(inst, 'card_id', None),
                                   _inst_grant['inner'][:28]))
        # goal 轮 64：**实例代价修正**（「使其花费(和行动花费)为 0」作用于**主句刚创建的实例**）
        if result.get('ok'):
            try:
                import instance_cost_zero as _icz
                _entries = _icz.apply_to_instances(
                    self, gs.facts.effective_text(inst) or '', result)
            except Exception:                                # noqa: BLE001
                _entries = []
            if _entries:
                result['instance_cost_zero'] = _entries
        # goal 轮 66：**延迟指挥点损失**（「下个友方回合开始时，失去 N 个指挥点。」）
        if result.get('ok'):
            try:
                import delayed_destroy as _dd2
                _raw2 = gs.facts.effective_text(inst) or ''
                _cp_plan = _dd2.plan_cp_loss(_raw2)
                if _cp_plan is not None:
                    _cp_entry = _dd2.schedule_cp_loss(self, side, _cp_plan['amount'])
                    result['delayed_cp_loss'] = {'amount': _cp_entry['amount'],
                                                 'scheduled_turn': _cp_entry['scheduled_turn']}
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 72：**实例从句**（`ijn_akagi` 刚抽的牌本回合 -2 花费／`audacity` 刚加入单位的随机攻击力伤害）
        if result.get('ok'):
            try:
                import instance_clause as _ic
                _ic_out = _ic.apply(self, side, gs.facts.effective_text(inst) or '', result)
                if _ic_out:
                    result['instance_clause'] = _ic_out
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 75：**「使用最左侧手牌」触发面**（`the_silent_seventh`）
        if result.get('ok'):
            try:
                import leftmost_trigger as _lt
                _lm = _lt.fire(self, side, inst, played_leftmost)
                if _lm:
                    result['leftmost_trigger'] = _lm
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 88：**消费端「若卡组顶是海军牌…」的追加效果**（条件真才追加；假则零追加）
        if result.get('ok') and naval_cond is not None:
            try:
                _nc = _ncc.apply(self, side, text, result, target=target, compiled=compiled)
                if _nc:
                    result['naval_condition'] = _nc
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 87：**"使卡组顶的牌算作是海军"授予从句**（`rm_roma` 的限时授予；所有者口径第 2 条）
        if result.get('ok'):
            try:
                import naval_grant_clause as _ngc
                _ng = _ngc.apply(self, side, gs.facts.effective_text(inst) or '')
                if _ng:
                    result['naval_grant'] = _ng
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 82：**「使用某类牌时/后」触发面**（`the_holy_boys` 中立牌／`thunder_division` 情报牌）
        if result.get('ok'):
            try:
                import used_card_face as _ucf
                _uc = _ucf.main_hook(self, side, inst)
                if _uc:
                    result['used_card_face'] = _uc
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 65：**延迟消灭**（「下个友方回合结束时，将其消灭。」）——把主句创建的实例登记进延迟账本
        if result.get('ok'):
            try:
                import delayed_destroy as _dd
                import instance_cost_zero as _icz2
                _raw = gs.facts.effective_text(inst) or ''
                if _dd.plan(_raw) is not None:
                    _ids = _icz2.instance_ids(result)
                    _entry = _dd.schedule(self, side, _ids)
                    if _entry is not None:
                        result['delayed_destroy'] = {'kind': _entry['kind'],
                                                     'instances': _entry['instances'],
                                                     'scheduled_turn': _entry['scheduled_turn'],
                                                     'assumption': _entry['assumption']}
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 55：**额外句**（多句正文里整段模板没认领的句子）——只跑**显式允许清单**内的卡
        # （审计 `tools/analysis/multi_sentence_audit.py` 实测 66 张，逐张核实后再入清单）。
        if result.get('ok'):
            import order_extra_sentences as _extra
            _entries = _extra.run_extras(self, getattr(inst, 'card_id', None), side)
            if _entries:
                result['extra_sentences'] = _entries
        # goal 轮 68：**带时限的限制**（「下个敌方回合开始时，敌方无法增加指挥点槽或抽牌。」）
        if result.get('ok'):
            try:
                import timed_restriction as _tres3
                _flags = _tres3.plan(gs.facts.effective_text(inst) or '')
                if _flags is not None:
                    _t_entry = _tres3.add(self, side, _flags)
                    result['timed_restriction'] = {'target_side': _t_entry['target_side'],
                                                   'no_slot_gain': _t_entry['no_slot_gain'],
                                                   'no_draw': _t_entry['no_draw'],
                                                   'scheduled_turn': _t_entry['scheduled_turn']}
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 67：**延迟弃牌**（「下个友方回合结束时，将其弃掉。」）——「其」＝**刚抽到的那张牌**
        # （知识包 EN："Discard it at the end of your next turn."）。登记必须放在**额外句之后**：
        # `dark_deeds` 的抽牌在第二句（额外句执行器）里发生。
        if result.get('ok'):
            try:
                import delayed_destroy as _dd4
                _raw4 = gs.facts.effective_text(inst) or ''
                if _dd4.plan_discard(_raw4) is not None:
                    _drawn = list(result.get('drawn') or [])
                    for _e in (result.get('extra_sentences') or []):
                        _drawn.extend(_e.get('drawn') or [])
                    _d_entry = _dd4.schedule_discard(self, side, _drawn)
                    if _d_entry is not None:
                        result['delayed_discard'] = {'instances': _d_entry['instances'],
                                                     'scheduled_turn': _d_entry['scheduled_turn']}
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 47：**授予尾句**（「…，且：“…”」）——主句**成功结算后**再挂限制。
        # 此前该形状只在 `compile_effect` 失败时才走授予分支 ⇒ 主句成功时尾句被 strip 掉、永不执行。
        if result.get('ok'):
            try:
                import grant_ability as _ga
                tail = _ga.plan_grant_tail(text)
            except Exception:                                # noqa: BLE001
                tail = None
            if tail is None:
                # goal 轮 50：**具名作用域**授予（「使所有友方“X”获得：“…”」）——只挂到牌名匹配的友方单位
                _named = None
                try:
                    import grant_ability as _ga2
                    _named = _ga2.plan_grant_named_scope(text)
                except Exception:                            # noqa: BLE001
                    _named = None
                if _named is not None:
                    import auras as _auras
                    receipts = []
                    for unit in gs.players[side].units_on_board():
                        if _auras._family_name_matches(gs.facts.get(unit.card_id).get('name') or '',
                                                       _named['name_filter']):
                            unit.granted_ability_text.append(_named['inner'])
                            receipts.append(unit.inst)
                    result['granted_tail'] = {'scope': 'named', 'name_filter': _named['name_filter'],
                                              'granted': receipts,
                                              'consumers': _named['consumers']}
                    tail = None
            if tail is None:
                # goal 轮 48：**主句之后的授予句**（如 `special_attack` 的第二句）也走同一挂载逻辑
                embedded = _ga.plan_embedded_grant(text)
                if embedded is not None:
                    _sentence, plan, _targets = embedded
                    if plan.get('targets') == 'one_friendly' or _targets == 'one_friendly':
                        if target is None:
                            return {'ok': False, 'reason': '该指令需要指定目标（授予句）'}
                        receipts = self._grant_to_target(target, plan)
                        result['granted_tail'] = {'flags': plan.get('flags'),
                                                  'scope': 'one_friendly', 'granted': receipts,
                                                  'consumers': plan.get('consumers')}
                    else:
                        receipts = self._grant_to_board(side, plan)
                        result['granted_tail'] = {'flags': plan.get('flags'),
                                                  'scope': 'board', 'granted': receipts,
                                                  'consumers': plan.get('consumers')}
                    tail = None
            if tail is not None:
                _main, plan = tail
                granted = []
                if plan.get('kind') == 'unit_ability':
                    # goal 轮 51：**触发型授予**——把内层写进目标的 `granted_ability_text`
                    # （消费者＝`event_hooks._compiled` 的逐片编译）。
                    if plan['scope'] == 'board':
                        targets = list(gs.players[side].units_on_board())
                    else:
                        if target is None:
                            return {'ok': False, 'reason': '该指令需要指定目标（触发型授予）'}
                        targets = [target]
                    for unit in targets:
                        unit.granted_ability_text.append(plan['inner'])
                        granted.append(getattr(unit, 'inst', None))
                    result['granted_tail'] = {'scope': plan['scope'],
                                              'trigger_head': plan.get('trigger_head'),
                                              'granted': granted,
                                              'consumers': plan.get('consumers'),
                                              'assumption': plan.get('assumption')}
                else:
                    # 限制分句（`CLAUSE_FLAGS`）路径
                    if plan['scope'] == 'board':
                        for unit in gs.players[side].units_on_board():
                            for flag in plan['flags']:
                                unit.protect_flags.add(flag)
                            granted.append(unit.inst)
                    else:
                        if target is None:
                            return {'ok': False, 'reason': '该指令需要指定目标（授予尾句）'}
                        for flag in plan['flags']:
                            target.protect_flags.add(flag)
                        granted.append(getattr(target, 'inst', None))
                    result['granted_tail'] = {'flags': plan['flags'], 'scope': plan['scope'],
                                              'granted': granted, 'consumers': plan['consumers'],
                                              'assumption': plan['assumption']}
        # 失败必须在**任何状态改动之前**返回（扣费/弃牌/进弃牌堆都不能发生）
        if not result.get('ok'):
            return result
        player.command_points -= cost
        player.hand.remove(inst)
        inst.move_to(DISCARD)
        player.discard.append(inst)
        gs.action_index += 1
        self.mutations.append(Mutation('play_order', inst, cost=cost, template=template))
        # 轮 143（W-02 余量）：开发成功后的总部触发能力（yank 等）。
        try:
            import effects_develop_event as _devev
            _devev.after_resolve(self, side, result, template)
        except Exception:                            # noqa: BLE001
            pass
        gs.log.append(('play_order', side, inst.inst, inst.card_id, cost))
        # goal 轮 108：登记"该方本回合打出了一张指令"（供「每回合至多 1 张指令」判定）
        try:
            import static_rule_faces as _srf_note
            if isinstance(result, dict) and result.get('ok') and not result.get('countered'):
                _srf_note.note_order_played(gs, side)
                # goal 轮 109：同时登记"本回合打出了一张牌"（供「敌方首张牌双倍费」判定）
                _srf_note.note_card_played(gs, side)
        except Exception:                                    # noqa: BLE001
            pass
        # 广播：观察者（使用指令时/后）由 order_played 规则派发
        self.drain_events(Event('order_played', side=side, inst=inst, card_id=inst.card_id))
        # 轮 314：`corps_command` 授予的「使用时，随机消灭 1 个敌方单位。」
        # 轮 317：`way_of_subjects` 授予的「使用时，使友方总部获得 +1 防御力。」
        try:
            import persistent_grants_and_surcharge as _pgs_used
            _pgs_used.on_card_used(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        try:
            import hand_and_topdeck_choice as _htc_used
            _htc_used.on_card_used(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 329：`the_biscuit_boys`（友方中立牌 ⇒ 总部 +1 防）/`no_10_commando`（友方英国指令 ⇒ 随机 1 伤）。
        try:
            import commonwealth_and_order_observers as _cao_obs
            _cao_obs.on_friendly_neutral_card(self, side, inst)
            _cao_obs.on_friendly_british_order(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 331：`universal_carrier`「友方使用“计划”时，将 1 张“爆破”加入手中」。
        try:
            if getattr(inst, 'card_id', None) == 'plan':
                import token_upgrade_round3 as _tur3_plan
                _tur3_plan.on_plan_used(self, side)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 323：`crusader_mk_ii`「友方使用英国指令时，抽 1 张牌。」
        try:
            import trigger_family_round3 as _tf3_order
            _tf3_order.on_order_used(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 310：**指令计数族**记账（唯一成功点，紧随 order_played 广播）。
        try:
            import turn_order_counters as _toc_orders
            _toc_orders.note_order_played(self, side, inst, cost)
        except Exception:                        # noqa: BLE001
            pass
        return dict(result, cost=cost, played=inst.inst, template=template)

    def retreat(self, side, inst):
        """撤退：**先查 `无法撤退`（挡一切）**，再按官方去向迁移并发出 `leave_board`。"""
        attributes = self.gs.facts.effective_attributes(inst)
        if 'alpine' in attributes:
            self.mutations.append(Mutation('retreat_blocked', inst, flag='alpine'))
            self.gs.log.append(('retreat_blocked', side, inst.inst, 'alpine'))
            return {'ok': False, 'reason': '山地：不受撤退类效果影响', 'event': None}
        # goal 第 26 批（族批实测）：常驻「无法撤退」此前只看 `protect_flags`，而并列禁制层的
        # 标志并非每条执行路径都会写入（实测 `10th_guards_regiment` 部署后标志为空、撤退成功）
        # ⇒ 与 `Instance.pin` 同口径：**查询时读牌文**，标志仍作为"被效果授予"的通道。
        import effects_restriction_conjunction as _restrictions
        if _restrictions.has_restriction(self.gs, inst, CANNOT_RETREAT):
            self.mutations.append(Mutation('retreat_blocked', inst, flag=CANNOT_RETREAT))
            self.gs.log.append(('retreat_blocked', side, inst.inst))
            return {'ok': False, 'reason': CANNOT_RETREAT, 'event': None}
        player = self.gs.players[side]
        origin = player.remove_from_board(inst)
        if origin is None:
            raise Undecidable('要撤退的单位不在场上', 'missing:retreat-origin')
        destination = self.retreat_destination(player, origin)
        if destination == HAND:
            player.hand.append(inst)
            inst.move_to(HAND)
        else:
            player.place(inst, SUPPORT)
        self.mutations.append(Mutation('retreat', inst, origin=origin, destination=destination))
        self.gs.log.append(('retreat', side, inst.inst, origin, destination))
        # 轮 330：`typhoon_mk_ib`「陆军撤退时，抽 1 张牌。」
        try:
            import defensive_observer_round3 as _def3_ret
            _def3_ret.on_unit_retreated(self, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 326：`sapporo_regiment`「单位不因消灭离开战场时，本单位获得 +1+1 和 1 个随机对战词条。」
        # 已接线的非消灭离场路径＝撤退（`leave_board`）；弹回手牌/卡组按历史口径不排空该事件。
        try:
            import damage_state_family_round3 as _dsf_left
            _dsf_left.on_unit_left_without_destroy(self, side, inst)
        except Exception:                        # noqa: BLE001
            pass
        event = Event('leave_board', side=side, inst=inst, reason='撤退', destination=destination)
        # 第四十五批（实测缺陷）：撤退此前**只返回事件、从不排空**，于是 `leave_board` 的逐卡规则
        # （`triggers.LeaveBoardPayoffRule`）只在测试里被驱动：`effect_lang.retreat_one`／
        # `_retreat_target`、`effects_targeting` 四处调用方都忽略返回的事件 → 生产路径 0 次派发。
        # 这里补上唯一排空点（与 `play_order` 排空 `order_played` 同一模式）；返回体仍带 `event`
        # 供既有调用方/测试读取，但 `Event.dispatched` 保证**同一事件对象不会被结算两次**。
        self.drain_events(event)
        # 第 27 轮（所有者裁定 R27 第 2 条）：**撤退出场**（回手牌）也算来源失去 ⇒ 触发延迟返回。
        # 从前线退回支援阵线不算失去（仍在场上），故只在 destination 为手牌时触发。
        if destination == HAND:
            try:
                import removal_rules as _rr
                _rr.on_source_lost(self, inst)
            except Exception:                                  # noqa: BLE001
                pass
        return {'ok': True, 'destination': destination, 'event': event}

    def retreat_destination(self, player, origin):
        """撤退去向（官方 Wiki，2026-10-06 由所有者纠正读法）：

        - **从支援阵线撤退 → 一律回手牌**（"支援阵线已满"只约束**从前线撤退**的落点，与此无关）
        - 从前线撤退 → 支援阵线；若支援阵线满员 → 回手牌
        """
        if origin == SUPPORT:
            if self.retreat_mode == 'always_support' and player.free_slots(SUPPORT) > 0:
                return SUPPORT
            return HAND
        if origin == FRONTLINE:
            return SUPPORT if player.free_slots(SUPPORT) > 0 else HAND
        raise Undecidable('未知的撤退起点：%s' % origin, 'missing:retreat-origin-rule')

    def move_zone(self, side, inst, zone, index=None):
        """把单位从场上一个战线移到另一个（用于前线占领等，M1 暂只支持场内战线上移动）。"""
        player = self.gs.players[side]
        if player.remove_from_board(inst) is None:
            raise Undecidable('要移动的单位不在场上', 'missing:move-origin')
        if player.place(inst, zone, index) is None:
            raise Undecidable('目标战线满员，未建模"移动失败"的官方处理', 'missing:move-lane-full')
        self.mutations.append(Mutation('move', inst, to=zone))
        # goal 轮 69：**移动观察者**（「移至前线时，<从句>」触发面；白名单卡）
        moved = {'ok': True, 'zone': zone}
        try:
            import move_observer as _mo
            _fired = _mo.on_move(self, side, inst, zone)
            if _fired is not None:
                moved['move_observer'] = _fired
        except Exception:                                    # noqa: BLE001
            pass
        return moved

    def act(self, side, inst, extra_cost=0):
        """单位行动（移动／攻击的抽象）：扣行动费 → 发出 `act` 事件。

        行动费取官方 `operation_cost`；未记录行动费的单位抛 `Undecidable`
        （宁可报「不可判定」，不默认成 1）。

        `extra_cost`（goal 第 14 批）：**指向/攻击加费**——攻击目标的牌面写着
        「敌方指向或攻击本单位时，+N 花费」时由 `combat.Combat.attack` 传入（见 `targeting_surcharge`）。
        """
        if inst.suppressed:
            return {'ok': False, 'reason': '被压制的单位不能移动或攻击'}
        player = self.gs.players[side]
        facts = self.gs.facts.get(inst.card_id)
        op_cost = facts.get('operation_cost')
        if type(op_cost) is not int:
            raise Undecidable('该单位没有官方行动费记录（无法判定行动成本）',
                              'missing:operation-cost')
        # 行动费修正（第 30 步兵团等），**最低 0**（所有者 2026-10-06：「会减到0」）
        # goal 第 10 批：再叠加**棋盘光环**（「友方坦克具有 -1 行动花费」等，判定集中在
        # `action_cost_auras`，与实例级 delta 同一处计算、同一处下限）。
        import action_cost_auras
        aura_delta, aura_sources = action_cost_auras.delta_for(self.gs, inst)
        # goal 第 41 批：**分组光环的行动费**（`auras` 的 `op_cost` 槽，支持卡名前缀等筛选）。
        # 同一处相加、同一处下限 0（下面 `max(0, …)`）——不另写第二份行动费口径。
        import auras as _auras
        group_delta, group_sources = _auras.op_cost_delta(self.gs, inst)
        if group_delta:
            aura_delta += group_delta
            aura_sources = list(aura_sources or []) + list(group_sources)
        if aura_delta:
            self.gs.log.append(('action_cost_aura', side, inst.inst, aura_delta, aura_sources))
        # goal 第 20 批：钳击配对加成的行动费（`pincer_rules`，同一处相加、同一处下限 0）
        import pincer_rules
        pincer_op = pincer_rules.action_cost_delta(self.gs, inst)
        # 轮 289：**临时行动花费**（「…获得 ±N 行动花费，直到回合结束」）——只对当回合生效。
        try:
            import temporary_op_cost as _toc_act
            _temp_op = _toc_act.total_op_cost(self.gs, inst)
        except Exception:                            # noqa: BLE001
            _temp_op = 0
        # 轮 290：条件型「行动花费为 0」（`6th_marine_regiment`）。
        try:
            import temporary_op_cost as _toc_zero
            if _toc_zero.op_cost_is_zero(self.gs, inst):
                op_cost = 0
        except Exception:                            # noqa: BLE001
            pass
        # 轮 316：`snowstorm`「所有单位行动花费为 4」⇒ 覆盖值。
        try:
            import turn_action_mods as _tam_cost
            _override = _tam_cost.op_cost_override(self.gs, inst)
            if _override is not None:
                op_cost = int(_override)
                self.gs.log.append(('op_cost_overridden', side, inst.inst, op_cost))
        except Exception:                            # noqa: BLE001
            pass
        op_cost = max(0, op_cost + inst.action_cost_delta + aura_delta + pincer_op + _temp_op)
        # goal 第 14 批：**指向/攻击加费**（在「下限 0」之后相加，属额外费用）
        if extra_cost:
            op_cost += int(extra_cost)
            self.gs.log.append(('targeting_surcharge', side, inst.inst, int(extra_cost)))
        # goal 第 11 批：「本回合（其）行动花费为 0」——按实例登记、回合号自键（`action_cost_auras`）。
        if action_cost_auras.is_action_cost_zero(self.gs, inst):
            op_cost = 0
            self.gs.log.append(('action_cost_zero_applied', side, inst.inst))
        if op_cost > player.command_points:
            return {'ok': False, 'reason': '指挥点不足', 'cost': op_cost,
                    'available': player.command_points}
        player.command_points -= op_cost
        inst.action_used = (inst.action_used if isinstance(inst.action_used, int) else 0) + 1
        self.gs.action_index += 1
        self.mutations.append(Mutation('act', inst, cost=op_cost))
        self.gs.log.append(('act', side, inst.inst, op_cost))
        # 轮 324：`fw_ta_152_vet`「敌方单位行动或部署后，将其压制」。
        try:
            import deploy_punish_family as _dpf_act
            for _obs_side2 in ('self', 'opp'):
                _dpf_act.on_enemy_unit_acted(self, _obs_side2, inst)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 322：`2nd_michigan`「行动花费不小于 3 的友方单位移动或攻击时，获得 2 个指挥点。」
        try:
            import observer_family_round2 as _ofr_act
            _has_2m = any(x is not None and x.card_id == '2nd_michigan'
                          for x in self.gs.players[side].units_on_board())
            if _has_2m:
                _ofr_act.on_action_paid(self, side, inst, op_cost)
        except Exception:                        # noqa: BLE001
            pass
        # 轮 316：`claim_objective`「单位行动每花费过 1 个指挥点 ⇒ 全体友方 +1 攻」。
        try:
            import turn_action_mods as _tam_claim
            _tam_claim.note_action_cost(self, side, op_cost)
        except Exception:                        # noqa: BLE001
            pass
        try:
            import promotion_producers as _pp_act
            _pp_act.check(self.gs)
        except Exception:                                # noqa: BLE001
            pass
        try:
            import turn_ledger as _tl_act
            _tl_act.record_act_cost(self.gs, side, op_cost)
        except Exception:                        # noqa: BLE001
            pass
        return {'ok': True, 'cost': op_cost,
                'event': Event('act', side=side, inst=inst, cost=op_cost)}

    # ── 事件队列 ────────────────────────────────────────────
    def queue_event(self, event):
        if event is not None:
            self.event_queue.append(event)

    def drain_events(self, event=None):
        """可重入的广度优先队列；规则内部产生事件留给外层继续结算。"""
        self.queue_event(event)
        if self._draining:
            return []
        emitted = []
        pending_deploy_counters = []
        self._draining = True
        try:
            while self.event_queue or pending_deploy_counters:
                if not self.event_queue:
                    deploy_event, counter_ids = pending_deploy_counters[0]
                    if not counter_ids:
                        pending_deploy_counters.pop(0)
                        continue
                    counter_id = counter_ids.pop(0)
                    self._resolve_post_deploy_counter(deploy_event, counter_id)
                    continue
                current = self.event_queue.pop(0)
                if current.dispatched:
                    # 第四十五批：同一个事件对象被第二次排队（例如规则把收到的事件回传、或调用方
                    # 又排空一次）时**不重复结算**。双倍结算在本项目已出现过多次，这里从机制上堵死。
                    continue
                current.dispatched = True
                emitted.append(current)
                self.gs.log.append(('event', current.kind, current.side,
                                    current.inst.inst if current.inst else None, dict(current.data)))
                if current.kind == 'destroyed':
                    self.resolve_friendly_death_counters(current)
                    from death_rules import resolve_death
                    resolve_death(self, current)
                for follow in self._apply_rules(current):
                    self.queue_event(follow)
                if current.kind == 'deploy' and current.data.get('post_deploy_counters'):
                    pending_deploy_counters.append(
                        (current, list(current.data['post_deploy_counters'])))
        finally:
            self._draining = False
        # 轮 217（`kurume_regiment`「亡计：结束回合」）：死亡批次内**排队**的结束回合在
        # 外层事件队列排空后消费（嵌套安全；`pending_end_turn_consuming` 防重入）。
        pending_side = getattr(self.gs, 'pending_end_turn', None)
        if pending_side and not getattr(self.gs, 'pending_end_turn_consuming', False):
            self.gs.pending_end_turn = None
            self.gs.pending_end_turn_consuming = True
            try:
                import turn_flow as _tf_end
                _tf_end.TurnFlow(self.gs, self).end(pending_side)
                self.gs.log.append(('pending_end_turn_consumed', pending_side))
            except Exception as _exc:                 # noqa: BLE001
                self.gs.log.append(('pending_end_turn_error', pending_side,
                                    '%s: %s' % (type(_exc).__name__, _exc)))
            finally:
                self.gs.pending_end_turn_consuming = False
        return emitted

    def _resolve_post_deploy_counter(self, deploy_event, counter_id):
        """One counter, then the queue drains damage/death before the next."""
        from damage import damage_unit
        from random_ops import effect_rng

        unit = deploy_event.inst
        if unit.zone not in (SUPPORT, FRONTLINE):
            return  # PLAYER-034/041: recheck the current scene
        owner_side = 'opp' if deploy_event.side == 'self' else 'self'
        owner = self.gs.players[owner_side]
        counter = next((card for card in owner.hand
                        if card.inst == counter_id and card.counter_activated), None)
        if counter is None:
            return
        card_id = counter.card_id
        if card_id not in POST_DEPLOY_COUNTER_TEXT:
            return
        if card_id == 'airstrike' and len(self.gs.players[deploy_event.side].hand) >= 9:
            raise Undecidable('空袭目标所有者手牌已满，返回手牌无法确定')
        owner.hand.remove(counter)
        counter.move_to(DISCARD)
        owner.discard.append(counter)
        counter.counter_activated = False
        counter.counter_paid = 0
        self.gs.log.append(('counter_triggered', owner_side, counter.inst,
                            card_id, unit.inst))
        if card_id == 'careless_talk':
            damage_unit(self, unit, 3, source='反制:无心漫谈')
            return
        if card_id in ('hit_the_drop_point', 'ski_troops'):
            # Shared deploy-counter primitive: inhibit the deployed unit after
            # its own deploy effect, including units whose covert is removed.
            was_covert = 'covert' in self.gs.facts.effective_attributes(unit)
            unit.inhibit()
            self.mutations.append(Mutation('inhibit', unit, source='反制:' + card_id))
            self.gs.log.append(('counter_inhibit', counter.inst, unit.inst,
                                was_covert))
            if card_id == 'ski_troops':
                made = None
                if owner.free_slots(SUPPORT) > 0:
                    made = self.gs.new_instance('sissi', owner_side, SUPPORT)
                    owner.place(made, SUPPORT)
                self.gs.log.append(('counter_add_unit', counter.inst, 'sissi',
                                    made.inst if made else None))
            return
        if card_id == 'km_prinz_eugen':
            # The transformed card is a fresh instance: deployed unit state
            # (damage, buffs, action use) must not leak into the deck order.
            deployer = self.gs.players[deploy_event.side]
            if deployer.remove_from_board(unit) is None:
                raise Undecidable('KM 欧根亲王号：被转换的部署单位不在战场')
            unit.move_to('removed')
            made = self.gs.new_instance('production', deploy_event.side, 'deck')
            deployer.deck.insert(0, made)
            self.mutations.append(Mutation('convert_to_deck_top', unit,
                                           result=made.inst, card_id='production'))
            self.gs.log.append(('counter_convert_to_deck_top', counter.inst,
                                unit.inst, made.inst, 'production'))
            # Conversion removes the old board instance. Dispatch leave-board
            # observers before resolving the next activated deploy counter.
            import removal_rules
            removal_rules.on_source_lost(self, unit)
            self.queue_event(Event('leave_board', side=deploy_event.side,
                                   inst=unit, reason='反制:KM 欧根亲王号',
                                   destination='deck'))
            return
        if card_id == 'from_the_deep':
            from damage import destroy_unit
            destroy_unit(self, unit, reason='反制:来自深渊')
            return
        if card_id == 'night_hunters':
            from damage import destroy_unit
            destroy_unit(self, unit, reason='反制:夜间猎手')
            drawn = self.deck.draw(owner_side, 1, self)
            self.gs.log.append(('counter_draw', counter.inst, list(drawn['drawn']),
                                drawn['fatigue_damage']))
            return
        if card_id == 'stranglehold':
            deployer = self.gs.players[deploy_event.side]
            lost = deployer.command_points
            deployer.command_points = 0
            self.mutations.append(Mutation('lose_cp', None, side=deploy_event.side,
                                           amount=lost, source='反制:扼杀'))
            self.gs.log.append(('counter_cp_lost', counter.inst, deploy_event.side,
                                lost))
            return
        if card_id == 'lost_convoy':
            before = unit.current_stats(self.gs.facts, self.gs)['attack']
            unit.attack_delta -= 2
            after = unit.current_stats(self.gs.facts, self.gs)['attack']
            self.mutations.append(Mutation('attack_delta', unit, value=-2,
                                           source='反制:失落船队'))
            self.gs.log.append(('counter_attack_down', counter.inst, unit.inst,
                                before, after))
            return
        if card_id == 'radar_alert':
            deploy_cost = self.gs.facts.get(unit.card_id)['cost']
            pool = sorted(cid for cid, raw in self.gs.facts.catalog.cards.items()
                          if raw.get('collectible') and raw.get('faction') == 'Britain'
                          and raw.get('type') in ('fighter', 'bomber')
                          and type(self.gs.facts.get(cid)['cost']) is int)
            if not pool:
                raise Undecidable('雷达警报：卡池没有可选英国空军')
            nearest = min(abs(self.gs.facts.get(cid)['cost'] - deploy_cost)
                          for cid in pool)
            candidates = [cid for cid in pool
                          if abs(self.gs.facts.get(cid)['cost'] - deploy_cost) == nearest]
            chosen = effect_rng(self).choose(candidates)
            made = None
            if owner.free_slots(SUPPORT) > 0:
                made = self.gs.new_instance(chosen, owner_side, SUPPORT)
                owner.place(made, SUPPORT)
            self.gs.log.append(('counter_random_add', counter.inst, chosen,
                                nearest, made.inst if made else None))
            return
        if card_id == 'aerial_reconnaissance':
            changed = []
            for hand_card in owner.hand:
                raw = self.gs.facts.get(hand_card.card_id)
                if raw.get('type') != 'order':
                    continue
                base = int(raw.get('cost') or 0)
                next_delta = max(1 - base, hand_card.cost_delta - 1)
                if next_delta == hand_card.cost_delta:
                    continue
                hand_card.cost_delta = next_delta
                self.mutations.append(Mutation('cost_delta', hand_card,
                                               source='反制:空中侦察', value=-1))
                changed.append(hand_card.inst)
            self.gs.log.append(('counter_hand_cost_delta', counter.inst, changed))
            return
        # AIRSTRIKE: return first, then choose one from the now-current hand.
        from effect_lang import _bounce
        result = _bounce(self, unit, 'hand')
        if not result.get('ok'):
            raise Undecidable('空袭返回手牌未能结算：' + result.get('reason', '未知原因'))
        target_player = self.gs.players[deploy_event.side]
        if target_player.hand:
            chosen = effect_rng(self).choose(target_player.hand)
            target_player.hand.remove(chosen)
            chosen.move_to(DISCARD)
            target_player.discard.append(chosen)
            self.mutations.append(Mutation('discard', chosen, reason='airstrike'))
            self.gs.log.append(('counter_random_discard', counter.inst, chosen.inst))

    def _apply_rules(self, event):
        """匹配规则并按"主动方优先 → 场上次序"结算（所有者 Q3）。"""
        out = []
        if event.kind == 'deploy':
            # goal 第 2 批：`petlyakov_pe2ft`「双方部署无法触发。」——**任一方在场**即屏蔽
            # 全部 deploy 类规则的触发（判据集中在 deploy_trigger_modifiers，不在这里重写）。
            import deploy_trigger_modifiers
            source = deploy_trigger_modifiers.suppression_source(self.gs)
            if source is not None:
                self.gs.log.append(('deploy_triggers_suppressed', event.side, source))
                return out
        for rule in self.rules.get(event.kind, []):
            if event.kind == 'deploy' and event.data.get('cancel_deploy_effect') \
                    and type(rule).__name__ in ('DeployEffectRule', 'DeployInfantryDiscount',
                                                'ActionCpPayoff'):
                continue  # PLAYER-041：单位已入场，但本单位部署效果不执行
            if not rule.matches(self.gs, event):
                continue
            for produced in rule.apply(self, event):
                if produced is not None:
                    out.append(produced)
        return out

    def other_be4_on_field(self, side, exclude):
        """场上的**其他**减费件（所有者 Q3：部署者自己不触发）。"""
        return [i for i in self.cost_reducers_on_field(side, '友方单位具有') if i is not exclude]


class Event:
    __slots__ = ('kind', 'side', 'inst', 'data', 'dispatched')

    def __init__(self, kind, side=None, inst=None, **data):
        self.kind = kind
        self.side = side
        self.inst = inst
        self.data = data
        # 第四十五批：同一事件对象只派发一次（见 `drain_events` 的说明）
        self.dispatched = False

    def __repr__(self):
        return '<Event %s %s %s>' % (self.kind, self.inst.inst if self.inst else '-', self.data)


def _cost_values(text):
    import re
    return [int(n) for n in re.findall(r'友方单位具有 *-(\d+) *花费', text)]
