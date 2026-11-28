"""L2 牌库与抽牌流程（官方规则，来源标注）。

官方依据（项目规则手册／官方 Wiki）：
- 每副牌 **39 张常规牌 ＋ 1 张总部**；起手 **4 张**（先手 4、后手 5＋1 指挥点，本项目按可配置）；
- **手牌上限 9 张**：回合结束时超出的牌被弃掉；
- 抽牌时若**牌库为空**，改为受到**疲劳伤害**（每抽一次对总部造成递增伤害，第 1 次 1 点、第 2 次 2 点…）；
- 洗牌必须**确定性可复现**（本层用 `Rng(seed)`，见 `randomness.Rng`）。
"""
from facts import HAND
from randomness import Rng
from sources import OFFICIAL, Sourced

SOURCE_DECK = Sourced(
    '39 张常规牌＋总部；起手 4 张；手牌上限 9（回合结束弃超）；牌库空时抽牌改为递增疲劳伤害',
    OFFICIAL, '项目规则手册·牌库与手牌；官方 Wiki 游戏知识')

DECK_SIZE = 39
HAND_LIMIT = 9
START_HAND = 4
FATIGUE_BASE = 1


class Deck:
    """牌库与抽牌。所有随机来自 `Rng(seed)`，同一 seed 可复现。"""

    def __init__(self, gs, build_fn, seed=0, start_hand=START_HAND):
        self.gs = gs
        self.rng = Rng(seed)
        self.build_fn = build_fn
        self.start_hand = start_hand
        self.fatigue = {}          # {side: 已疲劳次数}
        self.used = False
        self.drawn = {}            # {side: 累计抽牌数}

    # ── 初始化 ──────────────────────────────────────────────
    def load(self, side, card_ids):
        """放入牌库并洗牌（确定性）。"""
        player = self.gs.players[side]
        player.deck = [self.gs.new_instance(cid, side, 'deck') for cid in card_ids]
        player.deck = self.rng.shuffle(player.deck)
        self.drawn.setdefault(side, 0)
        return len(player.deck)

    def deal_starting_hands(self):
        out = {}
        for side in self.gs.players:
            out[side] = [self.draw(side)['card_id'] for _ in range(self.start_hand)]
        return out

    # ── 重新调度（起手换牌）────────────────────────────────
    def mulligan(self, side, replace_insts, actions=None):
        """官方（客户端百科 CLIENT-mulligan）：「对局开始时…一次更换起始卡牌的机会。
        选择不想要的手牌并点击确认，然后抽取等量的卡牌替换。」

        实现：被换下的牌回到牌库→确定性洗牌→抽等量。替换牌**可能**被重新抽到（洗回牌库后同池）。
        只允许一次/方；由 `SimulationSession` 校验时机。
        """
        player = self.gs.players[side]
        replaced = []
        for inst in list(replace_insts or []):
            if inst not in player.hand:
                return {'ok': False, 'reason': '要换的牌不在手牌中：%s' % getattr(inst, 'inst', inst)}
            player.hand.remove(inst)
            inst.zone = 'deck'
            player.deck.append(inst)
            replaced.append(inst.card_id)
        if not replaced:
            # 官方口径：可以一张不换、直接确认（保留全部起始手牌）。
            return {'ok': True, 'replaced': [], 'drawn': [],
                    'hand_size': len(player.hand), 'deck_size': len(player.deck),
                    'kept_all': True,
                    'basis': '官方客户端百科 CLIENT-mulligan：选择不想要的手牌（可为空）并确认'}
        player.deck = self.rng.shuffle(player.deck)
        drawn = []
        for _ in range(len(replaced)):
            row = self.draw(side, 1, actions)
            drawn.extend(row['drawn'])
        if actions is not None:
            actions.gs.log.append(('mulligan', side, replaced, list(drawn)))
        return {'ok': True, 'replaced': replaced, 'drawn': list(drawn),
                'hand_size': len(player.hand), 'deck_size': len(player.deck),
                'basis': '官方客户端百科 CLIENT-mulligan：一次更换机会，抽等量替换'}

    # ── 抽牌 ────────────────────────────────────────────────
    def draw(self, side, count=1, actions=None, normal_turn_draw=False):
        if count > 0:self.used=True
        player = self.gs.players[side]
        result = {'side': side, 'drawn': [], 'fatigue_damage': 0, 'overflow': 0,
                  'card_id': None}
        for _ in range(count):
            if not player.deck:
                # 疲劳：第 1 次 1 点、第 2 次 2 点…
                self.fatigue[side] = self.fatigue.get(side, 0) + 1
                damage = FATIGUE_BASE * self.fatigue[side]
                active_actions = actions
                if active_actions is None:
                    from actions import actions_for_gs
                    active_actions = actions_for_gs(self.gs)
                if active_actions is not None:
                    from damage import damage_hq
                    actual = damage_hq(active_actions, side, damage, source='疲劳')
                else:
                    actual = damage
                    player.hq -= actual
                    self.gs.hq_damage = getattr(self.gs, 'hq_damage', {})
                    self.gs.hq_damage[side] = self.gs.hq_damage.get(side, 0) + actual
                result['fatigue_damage'] += actual
                self.gs.log.append(('fatigue', side, actual, player.hq))
                continue
            inst = player.deck.pop(0)
            if len(player.hand) >= HAND_LIMIT:
                player.discard.append(inst)
                inst.move_to('discard')
                result['overflow'] += 1
                self.gs.log.append(('draw_overflow_discard', side, inst.inst))
                continue
            player.hand.append(inst)
            inst.move_to(HAND)
            result['drawn'].append(inst.inst)
            result['card_id'] = inst.card_id
            self.drawn[side] = self.drawn.get(side, 0) + 1
            self.gs.log.append(('draw', side, inst.inst, inst.card_id))
            # 轮 322：`27_fsiliers`「德国单位加入手牌时，使其获得 -1 花费」 + `colossus` 授予的「抽 1 张牌。」
            _active = actions if actions is not None else None
            # 轮 328：`sd_kfz_2509`「抽 1 张牌时，具有 +2 攻击力，直到回合结束。」
            try:
                _has_2509 = any(u is not None and u.card_id == 'sd_kfz_2509'
                                for _s in ('self', 'opp')
                                for u in self.gs.players[_s].units_on_board())
                if _active is not None and _has_2509:
                    import static_aura_round3 as _sa3_draw
                    _sa3_draw.on_friendly_draw(_active, side)
            except Exception:                    # noqa: BLE001
                pass
            # 轮 326：`m3a3_honey`「友方抽 1 张牌时，使友方总部获得 +1 防御力。」
            try:
                _has_m3a3 = any(u is not None and u.card_id == 'm3a3_honey'
                                for _s in ('self', 'opp')
                                for u in self.gs.players[_s].units_on_board())
                if _active is not None and _has_m3a3:
                    import draw_trigger_family as _dtf_draw
                    _dtf_draw.on_friendly_draw(_active, side)
            except Exception:                    # noqa: BLE001
                pass
            try:
                import observer_family_round2 as _ofr_hand
                _has_27 = any(u is not None and u.card_id == '27_fsiliers'
                              for u in self.gs.players['self'].units_on_board()) or \
                          any(u is not None and u.card_id == '27_fsiliers'
                              for u in self.gs.players['opp'].units_on_board())
                if _active is not None and _has_27:
                    _ofr_hand.on_card_added_to_hand(_active, side, inst)
            except Exception:                        # noqa: BLE001
                pass
            try:
                import copy_family_round2 as _cfr_draw
                _granted = getattr(inst, 'granted_ability_text', None) or []
                if '抽 1 张牌。' in _granted and _active is not None:
                    _granted.remove('抽 1 张牌。')
                    self.draw(side, 1, _active, normal_turn_draw=False)
                    self.gs.log.append(('granted_inner_draw', side, inst.inst))
            except Exception:                        # noqa: BLE001
                pass
            # 轮 258（Lead）：**敌方抽到「抵抗」时**触发头（观察者＝抽牌方的对手）。
            try:
                _res_name = self.gs.facts.get(inst.card_id).get('name') or ''
                if '抵抗' in _res_name:
                    import effects_trigger_dispatch as _td_res
                    _other_side = 'opp' if side == 'self' else 'self'
                    _td_res.fire_trigger(actions, _other_side,
                                         {'kind': 'card_drawn', 'inst': inst,
                                          'data': {'card_id': inst.card_id}},
                                         kind='card_drawn')
            except Exception:                            # noqa: BLE001
                pass
        # 第三十二批：「敌方每抽 N 张牌」——只有传了 actions 才派发（不传即旧行为，零副作用）
        # 第三十五批：有规则注册表时走统一派发（排队 drawn 事件），否则回退直调。
        if actions is None and (result['drawn'] or result['overflow']):
            # 第三十八批：调用方没传 actions（验证方 harness 与部分引擎路径就是如此）→ 反查
            from actions import actions_for_gs
            actions = actions_for_gs(self.gs)
        if actions is not None and (result['drawn'] or result['overflow']):
            from event_hooks import notify_draw
            notify_draw(actions, side, len(result['drawn']),
                        extra=not normal_turn_draw, overflow=result['overflow'],
                        cards=result['drawn'])
        # 轮 280：**手牌被动**（「若在手中，敌方每抽 N 张牌，获得 ±M 花费」）事件账本。
        try:
            import effects_hand_passive as _hp_draw
            _hp_draw.note(self.gs, 'opp_draw', side, len(result['drawn']))
        except Exception:                            # noqa: BLE001
            pass
        return result

    def end_of_turn_discard(self, side):
        """回合结束：手牌超过上限的弃掉（官方手牌上限 9）。"""
        player = self.gs.players[side]
        # goal 轮 92：**「友方手牌无法被弃掉」**（`finnish_boys`）⇒ 该方手牌不因溢出被弃
        import static_rule_faces as _srf_discard
        _blocked, _sources = _srf_discard.hand_discard_blocked(self.gs, side)
        if _blocked:
            self.gs.log.append(('hand_discard_blocked', side, _sources, len(player.hand)))
            return []
        discarded = []
        while len(player.hand) > HAND_LIMIT:
            inst = player.hand.pop()
            player.discard.append(inst)
            inst.move_to('discard')
            discarded.append(inst.inst)
        if discarded:
            self.gs.log.append(('end_turn_discard', side, *discarded))
        return discarded

    def fatigue_count(self, side):
        return self.fatigue.get(side, 0)

    def state(self, side):
        player = self.gs.players[side]
        return {'deck': len(player.deck), 'hand': len(player.hand),
                'discard': len(player.discard), 'fatigue': self.fatigue_count(side),
                'drawn': self.drawn.get(side, 0)}


def game_deck(gs, candidate=None):
    """同一整局共用抽牌计数；允许初始化时绑定显式牌库，禁止抹除已用上下文。"""
    current=getattr(gs,'_draw_deck',None)
    if candidate is not None:
        if not isinstance(candidate,Deck) or candidate.gs is not gs:
            raise ValueError('牌库必须绑定同一GameState')
        if current is not None and candidate is not current and current.used:
            raise ValueError('不能替换已使用的整局抽牌上下文')
        gs._draw_deck=candidate
    elif current is None:
        gs._draw_deck=Deck(gs,None,seed=0)
    return gs._draw_deck
