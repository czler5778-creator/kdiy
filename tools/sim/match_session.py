"""无界面对局动作会话：已核对的抉择指令、部分单位动作与具名反制原语。

这不是全卡引擎；未知规则拒绝使用。观察隐藏对手手牌与双方牌库；
动作在隔离状态上执行，成功才提交，失败不消耗费用或改变随机/历史。
"""
import copy
import re
import hashlib
import json

from actions import Actions, ORDER_COUNTER_TEXT
from triggers import RuleRegistry
from deck import Deck
from effect_lang import compile_effect
from facts import DISCARD, CardFacts
from scenario import build_state
from turn_flow import TurnFlow


from choice_registry import CHOICE_CARD_TEXTS


def _canonical(value):
    """把回放结果里的 Event/实例转成**可比摘要**（Event 无 __eq__，deepcopy 后实例身份会变）。

    轮 353（W-21）：合法卡组批量实测 seed 19/23 的回放在"带 target 的 deploy"处误报不一致——
    实际行为一致，只是结果里嵌了 Event/实例对象。比较前统一规范化。
    """
    from actions import Event as _Event
    if isinstance(value, _Event):
        data = {k: _canonical(v) for k, v in (value.data or {}).items()}
        return {'event': value.kind, 'side': value.side,
                'inst': getattr(value.inst, 'inst', value.inst), 'data': data}
    if hasattr(value, 'inst') and hasattr(value, 'card_id') and hasattr(value, 'zone'):
        return {'inst': value.inst, 'card_id': value.card_id, 'zone': value.zone}
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(v) for v in value]
    return value


def _json_hash(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(encoded.encode('utf-8')).hexdigest()


# 未接线从句头的判据
_CLAUSE_HEAD = re.compile(r'^\s*[^，。]{1,18}?(?:时|后)\s*[，,]')
# 第四十七批（L1，所有者口径 A）：**只有"打牌类"从句头**才可能在「打出指令」时被触发。
# 实测（`scratch/measure_guard.py`）：现状"任何从句头都挡"会让 **389** 张卡在场时锁死全部指令，
# 其中真正与打牌有关（含 指令／命令／使用“引文”／使用…牌／打出）的只有 **25** 张；
# 其余 364 张的从句头是 行动后／回合开始时／移至前线时／总部获得防御力时／部署时／升为老兵时…
# 这些触发**不可能**由打出指令引起，却被一起挡掉（拒绝合法动作）。
# 判据按**整段牌文**搜索（不只看句首），偏保守：只要牌文里出现打牌类词，就仍按未接线处理。
_ORDER_CHAIN_CLAUSE_RE = re.compile(r'(指令|命令|使用\s*[“"]|使用[^，。]{0,8}牌|打出)')
SESSION_DIRECT_ORDER_TEXT = {'blade_of_the_samurai': '消灭 1 个敌方单位。'}


ATTACK_UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')


def _attack_capable(facts, inst):
    """W-33：真实连锁动作面——凡有攻击兵种的单位都可作为攻击者/目标。

    不再以「无牌文/无属性」为前置；攻击时的观察者/亡计/反制由引擎链负责，
    完整性由攻击后的 `unsupported_board` 与回归测试兜底。
    """
    return facts.get(inst.card_id).get('type') in ATTACK_UNIT_TYPES


def _simple_attack_unit(facts, inst):
    """Vanilla units with reviewed type combat and no other active ability."""
    if (inst.card_id == 'sissi' and
            facts.effective_text(inst) == '消灭受到本单位对战伤害的单位。' and
            not facts.effective_attributes(inst)):
        return True
    return (facts.get(inst.card_id).get('type') in
            ('infantry', 'tank', 'artillery', 'fighter', 'bomber') and
            not (facts.effective_text(inst) or '') and
            not facts.effective_attributes(inst))


class SimulationSession:
    """从机器场景初始化；仅枚举并执行当前已完整接入的动作。

    scenario是测试初态，不冒充合法39张卡组初始化/换牌。模式/版本绑定
    供回放拒绝漂移，整局回合和剩余卡牌动作需要后续实现。
    """
    def __init__(self, scenario, *, facts=None, seed=0, mode='standard', shuffle_deck=False):
        if mode not in ('standard', 'classic'):
            raise ValueError('模式必须是 standard 或 classic')
        if type(seed) is not int:
            raise ValueError('随机种子必须是整数')
        self.facts = facts or CardFacts()
        self.initial = copy.deepcopy(scenario or {})
        # 数量元组经JSON会成为列表；初态统一展开成官方ID序列再构建状态。
        initial_active = self.initial.get('active', 'self')
        if initial_active not in ('self', 'opp'):
            raise ValueError('初态行动方必须是self或opp')
        for side, block in self.initial.items():
            if side == 'active':
                continue
            for key in ('hand', 'deck'):
                if key not in block:
                    continue
                expanded = []
                for item in block[key] or []:
                    if isinstance(item, (tuple, list)) and len(item) == 2:
                        cid, count = item
                        if type(count) is not int or count < 0:
                            raise ValueError('初态卡牌数量必须是非负整数')
                    else:
                        cid, count = item, 1
                    if not isinstance(cid, str) or cid not in self.facts.catalog.cards:
                        raise ValueError('初态卡牌必须使用官方卡池ID')
                    expanded.extend([cid] * count)
                block[key] = expanded
        self.seed, self.mode = seed, mode
        self.gs = build_state(self.facts, self.initial)
        self.gs.active = initial_active
        self.deck = Deck(self.gs, None, seed=seed)
        # 第十一批（task-17 结论 #1/#2）：默认路径**不洗牌**——`build_state` 按 spec 顺序造牌，
        # 于是 `deck.rng.calls == 0`、`seed` 是惰性字段，任何"引擎 seeded 确定性"的宣称都无从谈起。
        # `shuffle_deck=True` 才会真正消费引擎 RNG（`Deck.load(..., rng.shuffle)` 同源），
        # 让"同一 seed 同一牌序"成为**引擎级**可验证的性质；批量对局走这条路。
        # 默认保持 False 以不改变既有场景语义（既有测试按 spec 顺序断言抽牌）。
        self.deck_shuffled = False
        if shuffle_deck:
            for side, player in self.gs.players.items():
                player.deck = self.deck.rng.shuffle(list(player.deck))
            self.deck_shuffled = True
        self.history = []
        # 绑定整个事实快照，避免牌面/费用变化后仍声称同一次回放。
        self.pool_hash = _json_hash(self.facts.catalog.cards)
        # 轮 345（W-20）：起手换牌只在 `from_deck` 的整副牌对局里开放；场景初态不开放（不改既有语义）。
        self.mulligan_open = False
        self.mulligan_done = {'self': False, 'opp': False}
        self.deck_start = None

    def _compiled(self, inst):
        expected = CHOICE_CARD_TEXTS.get(inst.card_id)
        row = self.facts.get(inst.card_id)
        if expected is None or row['type'] != 'order' or row['effect'] != expected:
            return None
        # 官方生成关系明确 active_sonar；冻结中文牌文写“声纳”，卡名写“声呐”。
        # 仅在确切ID关系仍匹配时使用该别名，不能全池模糊匹配卡名。
        if inst.card_id == 'advanced_royal_research':
            raw = self.facts.catalog.cards[inst.card_id]
            if set(raw.get('can_create') or []) != {'active_sonar', 'bletchley_park'}:
                return None
            if self.facts.get('active_sonar')['name'] != '主动声呐':
                return None
            expected = expected.replace('“主动声纳”', '“主动声呐”')
        compiled = compile_effect(expected, row['type'])
        return compiled if compiled and not compiled.get('partial') else None

    @staticmethod
    def _card(inst):
        return {'inst': inst.inst, 'card_id': inst.card_id, 'zone': inst.zone}

    def observe(self, viewer):
        if viewer not in self.gs.players:
            raise ValueError('未知观察方')
        players = {}
        for side, p in self.gs.players.items():
            visible_cp = (p.command_points if side == viewer else
                          p.command_points + self.gs.counter_hidden_spend[side])
            players[side] = {'hq': p.hq, 'cp': visible_cp, 'slots': p.slots,
                'hand': [dict(self._card(c), counter_activated=c.counter_activated)
                         for c in p.hand] if side == viewer else {'count': len(p.hand)},
                'deck': {'count': len(p.deck)}, 'discard': [self._card(c) for c in p.discard],
                'support': [self._card(c) if c else None for c in p.support],
                'frontline': [self._card(c) if c else None for c in p.frontline]}
        return {'active': self.gs.active, 'turn': self.gs.turn, 'players': players, 'outcome': self.outcome(),
                'mode': self.mode, 'pool_hash': self.pool_hash,
                'scope': '抉择指令、核准单位动作、反制激活/撤销及规避动作取消部署效果；场景初态，尚非全卡整局引擎'}

    def _compiled_for_deploy(self, inst):
        """该单位部署效果的编译结果（用于判断是否需要显式选分支）；编译不出返回 None。"""
        import effect_lang
        text = self.gs.facts.effective_text(inst) or ''
        return effect_lang.compile_effect(text, self.gs.facts.get(inst.card_id).get('type'))

    def legal_actions(self, side):
        if side not in self.gs.players or side != self.gs.active or self.outcome():
            return []
        requests = []
        if self.mulligan_open and not self.history:
            if not self.mulligan_done.get(side):
                return [{'kind': 'mulligan', 'side': side}]
            return []
        for inst in self.gs.players[side].hand:
            if self.gs.facts.get(inst.card_id).get('type') != 'countermeasure':
                continue
            kind = 'deactivate_counter' if inst.counter_activated else 'activate_counter'
            request = {'kind': kind, 'inst': inst.inst}
            if self._attempt(side, request)[0]['ok']:
                requests.append(request)
        for inst in self.gs.players[side].hand:
            if not self._compiled(inst):
                continue
            for choice in (0, 1):
                request = {'kind': 'play_order', 'inst': inst.inst, 'choice': choice}
                # 同一个事务路径验证费用/容量/选择，枚举和执行不会漂移。
                if self._attempt(side, request)[0]['ok']:
                    requests.append(request)
        opponent = 'opp' if side == 'self' else 'self'
        for inst in self.gs.players[side].hand:
            if (inst.card_id not in SESSION_DIRECT_ORDER_TEXT or
                    self.facts.effective_text(inst) != SESSION_DIRECT_ORDER_TEXT[inst.card_id]):
                continue
            for target in self.gs.players[opponent].units_on_board():
                request = {'kind': 'play_order', 'inst': inst.inst, 'target': target.inst}
                if self._attempt(side, request)[0]['ok']:
                    requests.append(request)
        for inst in self.gs.players[side].hand:
            if self.gs.facts.get(inst.card_id).get('type') not in (
                    'infantry', 'tank', 'artillery', 'fighter', 'bomber'):
                continue
            # 第 15 轮（第③步）：单位部署。`index` 省略 ⇒ 由 `place` 选第一个空位；
            # 只要任一阵线可放，就作为合法动作暴露（真正可否由同一个 `_attempt` 判定）。
            # 第 24 轮：**部署侧抉择**卡要逐个分支各暴露一条（否则 AI 无法打带分支的部署）。
            # 第 29 轮：部署侧**自选目标**的效果要逐个合法目标各暴露一条（上限＝对方场上单位数，≤9）。
            compiled_deploy = self._compiled_for_deploy(inst)
            needs_choice = bool(compiled_deploy and compiled_deploy.get('requires_choice'))
            choices = (0, 1) if needs_choice else (None,)
            if compiled_deploy and compiled_deploy.get('player_target'):
                opponent = 'opp' if side == 'self' else 'self'
                targets = [u.inst for u in self.gs.players[opponent].units_on_board()]
            else:
                targets = (None,)
            for zone in ('support', 'frontline'):
                for branch in choices:
                    for target in targets:
                        request = {'kind': 'deploy', 'inst': inst.inst, 'zone': zone}
                        if branch is not None:
                            request['choice'] = branch
                        if target is not None:
                            request['target'] = target
                        if self._attempt(side, request)[0]['ok']:
                            requests.append(request)
        for inst in self.gs.players[side].units_on_board():
            if inst.zone != 'support':
                continue
            for index in range(5):
                request = {'kind':'move', 'inst':inst.inst, 'zone':'frontline', 'index':index}
                if self._attempt(side, request)[0]['ok']:
                    requests.append(request)
        for inst in self.gs.players[side].units_on_board():
            if not _attack_capable(self.facts, inst):
                continue
            request = {'kind': 'attack', 'inst': inst.inst, 'face': True}
            if self._attempt(side, request)[0]['ok']:
                requests.append(request)
            for target in self.gs.players[opponent].units_on_board():
                request = {'kind': 'attack', 'inst': inst.inst, 'target': target.inst}
                if self._attempt(side, request)[0]['ok']:
                    requests.append(request)
        if self._attempt(side, {'kind': 'end_turn'})[0]['ok']:
            requests.append({'kind': 'end_turn'})
        return requests

    def outcome(self):
        defeated = [side for side, player in self.gs.players.items() if player.hq <= 0]
        if len(defeated) == 2:
            # PLAYER-026: current turn player loses. This is a versioned owner
            # report, not a captured official-client replay.
            return {'winner': 'opp' if self.gs.active == 'self' else 'self',
                    'reason': 'simultaneous_hq_defeat', 'source': 'PLAYER-026',
                    'evidence_level': 'owner_reported', 'client_version': '1.60.27292',
                    'officially_verified': False}
        if defeated:
            return {'winner': 'opp' if defeated[0] == 'self' else 'self', 'reason': 'hq_defeated'}
        return None

    def _clone(self):
        return copy.deepcopy((self.gs, self.deck), {id(self.facts): self.facts})

    def _attempt(self, side, request):
        def rejected(reason):
            return {'ok': False, 'reason': reason}, None, None
        if side not in self.gs.players or side != self.gs.active:
            return rejected('不是当前行动方')
        if self.outcome():
            return rejected('对局已终止或同时总部归零待核实')
        if isinstance(request, dict) and request.get('kind') in (
                'activate_counter', 'deactivate_counter'):
            if set(request) != {'kind', 'inst'} or not isinstance(request['inst'], str):
                return rejected('反制动作字段无效')
            candidate, candidate_deck = self._clone()
            card = next((c for c in candidate.players[side].hand
                         if c.inst == request['inst']), None)
            if card is None:
                return rejected('反制不在行动方手牌')
            actions = Actions(candidate, RuleRegistry().as_actions_rules())
            result = (actions.activate_counter(side, card) if request['kind'] == 'activate_counter'
                      else actions.deactivate_counter(side, card))
            return (result, candidate, candidate_deck) if result['ok'] else (result, None, None)
        if isinstance(request, dict) and request == {'kind': 'end_turn'}:
            opponent = 'opp' if side == 'self' else 'self'
            from turn_flow import pending_turn_end_counters, TURN_END_COUNTER_TEXT
            if any(self.gs.facts.effective_text(card) != TURN_END_COUNTER_TEXT.get(card.card_id)
                   for card in pending_turn_end_counters(self.gs, side)):
                return rejected('敌方回合结束时触发的反制尚未接线')
            from machine_turn_support import unsupported_board
            if unsupported_board(self.gs):
                return rejected('场上单位完整回合触发尚未接入')
            candidate, candidate_deck = self._clone()
            flow = TurnFlow(candidate, Actions(candidate, RuleRegistry().as_actions_rules()),
                            deck=candidate_deck)
            ended = flow.end(side)
            opponent = 'opp' if side == 'self' else 'self'
            begun = flow.begin(opponent)
            return {'ok': True, 'ended': ended, 'begun': begun}, candidate, candidate_deck
        if isinstance(request, dict) and request.get('kind') == 'deploy':
            # 第 15 轮（口径 A 第③步）：把**单位部署**纳入机器会话的动作面，
            # 让批量对局不再只有"打指令／移动／结束回合"。
            # 保守口径：字段严格校验；`index` 可省（由 `place` 选第一个空位）；
            # 先 clone 再执行，失败时不留痕；成功后**排空** deploy 事件（部署效果/观察者在此运行）。
            # 第 24 轮：`choice` 可省——部署侧抉择卡（如 `5th_rangers`）需要显式选分支；
            # 未给分支时模板会如实拒绝（不半执行）。字段仍严格校验。
            # 第 29 轮：`target` 可省——部署侧**自选目标**的效果（如 `kyoto_regiment`
            # 「部署：移除 1 个敌方单位，直到本单位离开战场。」）需要目标实例 id。
            allowed = ({'kind', 'inst', 'zone'}
                       | ({'index'} if 'index' in request else set())
                       | ({'choice'} if 'choice' in request else set())
                       | ({'target'} if 'target' in request else set()))
            if (set(request) != allowed or request['zone'] not in ('support', 'frontline')
                    or not isinstance(request['inst'], str)
                    or ('index' in request and (type(request['index']) is not int
                                                or request['index'] not in range(5)))
                    or ('choice' in request and (type(request['choice']) is not int
                                                 or request['choice'] not in (0, 1)))
                    or ('target' in request and not isinstance(request['target'], str))):
                return rejected('部署字段或阵线位置无效')
            candidate, candidate_deck = self._clone()
            inst = next((i for i in candidate.players[side].hand
                         if i.inst == request['inst']), None)
            if inst is None:
                return rejected('要部署的卡不在该方手牌')
            card_type = candidate.facts.get(inst.card_id).get('type')
            if card_type == 'order':
                return rejected('指令牌不能部署（请用 play_order）')
            if card_type not in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
                return rejected('反制牌不能作为单位部署；反制激活尚未接入')
            actions = Actions(candidate, RuleRegistry().as_actions_rules())
            actions.deck = candidate_deck
            # 第 29 轮：把目标 id 解析成**克隆态**里的实例（拒绝未知目标，不给跨局面引用）
            target_obj = None
            if request.get('target') is not None:
                target_obj = next((u for u in candidate.all_instances()
                                   if u.inst == request['target']), None)
                if target_obj is None:
                    return rejected('指定的目标不存在于当前局面')
            result = actions.deploy(side, inst, request['zone'], request.get('index'),
                                    choice=request.get('choice'), target=target_obj)
            if not result.get('ok'):
                return result, None, None
            try:
                actions.drain_events(result['event'])
            except Exception as exc:
                from sources import Undecidable
                if isinstance(exc, Undecidable):
                    return rejected(str(exc))
                raise
            # 第 15 轮：会话只暴露**能让对局继续推进**的动作——若这次部署会让场上出现
            # 未接入的完整回合触发，`end_turn` 之后必然被拒，对局会停在"无合法动作"。
            # 因此这里就拒绝（并给出逐字理由），而不是先放行再卡住。
            from machine_turn_support import unsupported_board
            blocked_before = set(unsupported_board(self.gs) or [])
            blocked_after = set(unsupported_board(candidate) or [])
            newly = sorted(blocked_after - blocked_before)
            if newly:
                # task-23 独立核的建议：判据按**本次放进场的实例**（含其部署效果产生的 token）
                # 判定，而不是"整块棋盘有没有 unsupported"——用集合差把归因做准。
                return rejected('部署会让场上出现未接入的完整回合触发：%s' % newly[:4])
            if blocked_after:
                # 盘面本来就不 supported（与本次部署无关）：会话已无法推进，同样不放行，
                # 但理由必须如实——不得把责任归给这次部署。
                return rejected('场上已有未接入的完整回合触发（与本次部署无关）：%s'
                                % sorted(blocked_after)[:4])
            # 回放契约要求结果**可比**：`Event` 对象没有 `__eq__`，同一动作重放出来的
            # Event 永不相等 ⇒ 会误报"回放动作或结果不一致"（第 15 轮实测 6 局里 5 局假红）。
            # 事件已经在上面排空，这里只回传可比字段＋事件摘要。
            public = {key: value for key, value in result.items() if key != 'event'}
            event = result.get('event')
            if event is not None:
                public['event'] = {'kind': getattr(event, 'kind', None),
                                   'side': getattr(event, 'side', None),
                                   'inst': getattr(getattr(event, 'inst', None), 'inst', None),
                                   'data': dict(getattr(event, 'data', {}) or {})}
            return public, candidate, candidate_deck
        if isinstance(request, dict) and request.get('kind') == 'move':
            opponent = 'opp' if side == 'self' else 'self'
            from actions import counter_ignores_unit_action
            from movement import known_frontline_counter
            if any(card.counter_activated and
                   not counter_ignores_unit_action(self.facts, card) and
                   not known_frontline_counter(self.facts, card)
                   for card in self.gs.players[opponent].hand):
                return rejected('已激活反制的移动触发链尚未接入')
            if (set(request) != {'kind','inst','zone','index'} or request['zone'] != 'frontline'
                    or type(request['index']) is not int or request['index'] not in range(5)
                    or not isinstance(request['inst'],str)):
                return rejected('移动字段或前线位置无效')
            from machine_action_support import unsupported_move_board
            if unsupported_move_board(self.gs):
                return rejected('场上单位完整移动触发尚未接入')
            candidate, candidate_deck = self._clone()
            inst = next((i for i in candidate.players[side].units_on_board()
                         if i.inst == request['inst']), None)
            if inst is None or inst.zone != 'support':
                return rejected('移动单位不在己方支援阵线')
            from movement import Movement
            actions = Actions(candidate, RuleRegistry().as_actions_rules())
            actions.deck = candidate_deck
            result = Movement(actions).move(side,inst,'frontline',request['index'])
            if not result['ok']:
                return result,None,None
            return result,candidate,candidate_deck
        if isinstance(request, dict) and request.get('kind') == 'attack':
            if (set(request) not in ({'kind', 'inst', 'face'}, {'kind', 'inst', 'target'})
                    or not isinstance(request['inst'], str)):
                return rejected('攻击字段或目标尚未接入')
            face = 'face' in request
            if face and request['face'] is not True:
                return rejected('攻击字段或目标尚未接入')
            if not face and not isinstance(request['target'], str):
                return rejected('攻击字段或目标尚未接入')
            actor = next((u for u in self.gs.players[side].units_on_board()
                          if u.inst == request['inst']), None)
            if actor is None or not _attack_capable(self.facts, actor):
                return rejected('该单位没有可攻击的兵种')
            opponent = 'opp' if side == 'self' else 'self'
            target = None
            if not face:
                target = next((u for u in self.gs.players[opponent].units_on_board()
                               if u.inst == request['target']), None)
                if target is None or not _attack_capable(self.facts, target):
                    return rejected('目标单位不能作为攻击目标')
            candidate, candidate_deck = self._clone()
            attacker = next(u for u in candidate.players[side].units_on_board()
                            if u.inst == request['inst'])
            candidate_target = (next(u for u in candidate.players[opponent].units_on_board()
                                     if u.inst == request['target']) if target is not None else None)
            from combat import Combat
            actions = Actions(candidate, RuleRegistry().as_actions_rules())
            actions.deck = candidate_deck
            try:
                result = Combat(actions).attack(side, attacker, target=candidate_target,
                                                face=face)
            except Exception as exc:
                from sources import Undecidable
                if isinstance(exc, (Undecidable, ValueError)):
                    return rejected(str(exc))
                raise
            if not result.get('ok'):
                return rejected(result.get('reason', '攻击未能结算'))
            from machine_turn_support import unsupported_board
            if unsupported_board(candidate):
                return rejected('攻击后场上仍有未接入完整回合能力的单位')
            return result, candidate, candidate_deck
        # ITEM-0020: countered orders have no effect to compile. This narrow
        # route accepts only an actually triggered, exact-text order counter;
        # other orders continue through the existing choice-card gate below.
        if isinstance(request, dict) and request.get('kind') == 'play_order':
            opponent = 'opp' if side == 'self' else 'self'
            from actions import (turn_end_only_counter, hq_damage_only_counter,
                                 friendly_death_only_counter)
            active = [c for c in self.gs.players[opponent].hand
                      if c.counter_activated and not turn_end_only_counter(self.facts, c)
                      and not hq_damage_only_counter(self.facts, c)
                      and not friendly_death_only_counter(self.facts, c)]
            if active:
                if (not {'kind', 'inst'} <= set(request) or
                        set(request) - {'kind', 'inst', 'target', 'choice'} or
                        not isinstance(request['inst'], str) or
                        ('target' in request and not isinstance(request['target'], str)) or
                        ('choice' in request and (type(request['choice']) is not int or
                                                  request['choice'] not in (0, 1)))):
                    return rejected('指令字段无效')
                if any(c.card_id not in ORDER_COUNTER_TEXT or
                       self.facts.effective_text(c) != ORDER_COUNTER_TEXT.get(c.card_id)
                       for c in active):
                    return rejected('已激活反制的指令触发链尚未接入')
                if any(_ORDER_CHAIN_CLAUSE_RE.search(self.facts.effective_text(unit) or '')
                       for player in self.gs.players.values()
                       for unit in player.units_on_board()):
                    return rejected('场上指令连锁与反制的相对顺序尚未接入')
                candidate, candidate_deck = self._clone()
                order = next((c for c in candidate.players[side].hand
                              if c.inst == request['inst']), None)
                if order is None or candidate.facts.get(order.card_id)['type'] != 'order':
                    return rejected('指令不在行动方手牌')
                target = None
                if 'target' in request:
                    target = next((u for u in candidate.players[opponent].units_on_board()
                                   if u.inst == request['target']), None)
                    if target is None:
                        return rejected('反制目标不在反制方战场')
                actions = Actions(candidate, RuleRegistry().as_actions_rules())
                actions.deck = candidate_deck
                result = actions.play_order(side, order, target=target,
                                            choice=request.get('choice'))
                if not result.get('ok'):
                    return rejected(result.get('reason', '指令规则未接入'))
                direct_supported = (order.card_id in SESSION_DIRECT_ORDER_TEXT and
                                    self.facts.effective_text(order) ==
                                    SESSION_DIRECT_ORDER_TEXT[order.card_id])
                if not result.get('countered') and self._compiled(order) is None \
                        and not direct_supported:
                    return rejected('反制条件未满足，指令完整规则尚未接入')
                return result, candidate, candidate_deck
        if isinstance(request, dict) and request.get('kind') == 'play_order' \
                and set(request) == {'kind', 'inst', 'target'}:
            if not all(isinstance(request[key], str) for key in ('inst', 'target')):
                return rejected('指令字段无效')
            order = next((c for c in self.gs.players[side].hand
                          if c.inst == request['inst']), None)
            if (order is None or order.card_id not in SESSION_DIRECT_ORDER_TEXT or
                    self.facts.effective_text(order) != SESSION_DIRECT_ORDER_TEXT[order.card_id]):
                return rejected('该非抉择指令尚未列入会话直接执行清单')
            opponent = 'opp' if side == 'self' else 'self'
            if not any(u.inst == request['target']
                       for u in self.gs.players[opponent].units_on_board()):
                return rejected('指令目标不在敌方战场')
            if any(_ORDER_CHAIN_CLAUSE_RE.search(self.facts.effective_text(unit) or '')
                   for player in self.gs.players.values()
                   for unit in player.units_on_board()):
                return rejected('场上指令连锁与直接指令的相对顺序尚未接入')
            candidate, candidate_deck = self._clone()
            card = next(c for c in candidate.players[side].hand
                        if c.inst == request['inst'])
            target = next(u for u in candidate.players[opponent].units_on_board()
                          if u.inst == request['target'])
            actions = Actions(candidate, RuleRegistry().as_actions_rules())
            actions.deck = candidate_deck
            result = actions.play_order(side, card, target=target)
            if not result.get('ok'):
                return rejected(result.get('reason', '直接指令未能结算'))
            return result, candidate, candidate_deck
        if not isinstance(request, dict) or set(request) != {'kind', 'inst', 'choice'}:
            return rejected('动作字段缺失或未知')
        if request['kind'] != 'play_order':
            return rejected('动作尚未实现')
        opponent = 'opp' if side == 'self' else 'self'
        from actions import (turn_end_only_counter, hq_damage_only_counter,
                             friendly_death_only_counter)
        if any(card.counter_activated and not turn_end_only_counter(self.facts, card)
               and not hq_damage_only_counter(self.facts, card)
               and not friendly_death_only_counter(self.facts, card)
               for card in self.gs.players[opponent].hand):
            return rejected('已激活反制的指令触发链尚未接入')
        # 「场上单位的指令连锁触发」的**逐张判定**（第三十一批；第四十五批起与第二把尺同源；
        # 第四十七批起只挡**打牌类**从句头）：
        # · 已接线者＝「（友方|敌方）使用指令时/后」观察者（event_hooks.on_order_played）
        #   **或**逐卡规则层已接线的卡（`card_rule_layer.wired_card_ids`——唯一派生源）；
        # · 含「反制」者**一律仍拒绝**——counter 未建模，放行会让"该被反制的指令照常结算"（行为错误）；
        # · 其余**从句头**里，只有牌文含打牌类词（指令／命令／使用“引文”／使用…牌／打出）的算未接线 → 拒绝；
        #   与打牌无关的从句头（行动后／回合开始／移至前线／升为老兵…）不再阻塞打出指令。
        # 例：`1005th_rifles`「被敌方指令指向时」、`crusader_mk_ii`「友方使用英国指令时」、
        # `22nd_marines`「使用海军牌时」→ 仍拒绝；`102_grenadier`「行动后，升为老兵。」→ 放行。
        import event_hooks as _eh
        from card_rule_layer import wired_card_ids
        wired = wired_card_ids(self.facts)
        blocking = []
        for _p in self.gs.players.values():
            for _u in _p.units_on_board():
                _text = self.facts.effective_text(_u) or ''
                if '反制' in _text:
                    blocking.append(_u.inst)
                    continue
                if _eh.FRIENDLY_ORDER_RE.match(_text) or _eh.ENEMY_ORDER_RE.match(_text):
                    continue   # 已接线：使用指令观察者（event_hooks.on_order_played）
                if _u.card_id in wired:
                    continue   # 已接线：逐卡规则层（与第二把尺同一个派生源）
                if _CLAUSE_HEAD.match(_text) and _ORDER_CHAIN_CLAUSE_RE.search(_text):
                    blocking.append(_u.inst)
        if blocking:
            return rejected('场上单位的指令连锁触发尚未接入（%d 张）' % len(blocking))
        inst = next((c for c in self.gs.players[side].hand if c.inst == request['inst']), None)
        if inst is None:
            return rejected('指令不在行动方手牌')
        compiled = self._compiled(inst)
        if compiled is None:
            return rejected('该牌完整规则尚未接入或牌文版本已变化')
        choice = request['choice']
        if type(choice) is not int or choice not in (0, 1):
            return rejected('选择必须为整数0或1')
        raw_cost = self.facts.get(inst.card_id)['cost']
        if type(raw_cost) is not int:
            return rejected('缺官方指令费用')
        cost = max(0, raw_cost + inst.cost_delta)
        if cost > self.gs.players[side].command_points:
            return rejected('指挥点不足')
        # 不复制只读卡池；只复制可变状态及随机/牌库计数。
        candidate, candidate_deck = self._clone()
        card = next(c for c in candidate.players[side].hand if c.inst == inst.inst)
        player = candidate.players[side]
        player.hand.remove(card)
        player.command_points -= cost
        actions = Actions(candidate, RuleRegistry().as_actions_rules())
        actions.deck = candidate_deck
        result = compiled['run'](actions, side, choice=choice)
        if not result['ok']:
            return rejected(result['reason'])
        card.move_to(DISCARD)
        player.discard.append(card)
        candidate.action_index += 1
        candidate.log.append(('order_choice', side, card.inst, card.card_id, choice, cost))
        # 「（友方|敌方）使用指令时/后」观察者：指令结算**之后**广播（第三十一批）
        order_triggers = _eh.on_order_played(actions, side)
        return dict(result, cost=cost, played=card.inst,
                    order_triggers=order_triggers), candidate, candidate_deck

    def execute(self, side, request):
        if isinstance(request, dict) and request.get('kind') == 'mulligan':
            replace = request.get('insts')
            if replace is None:
                replace = [inst.inst for inst in self.gs.players.get(side, object()).hand] if hasattr(self.gs.players.get(side, None), 'hand') else []
            insts = []
            for ident in replace:
                hit = self.gs.find(ident) if hasattr(self.gs, 'find') else None
                if hit is None:
                    for inst in self.gs.players[side].hand:
                        if inst.inst == ident:
                            hit = inst
                            break
                if hit is not None:
                    insts.append(hit)
            result = self.mulligan(side, insts)
            if result.get('ok'):
                self.history.append({'side': side, 'request': copy.deepcopy(request),
                                     'result': copy.deepcopy(result)})
            return copy.deepcopy(result)
        result, state, deck = self._attempt(side, request)
        if result['ok']:
            self.gs, self.deck = state, deck
            self.history.append({'side': side, 'request': copy.deepcopy(request),
                                 'result': copy.deepcopy(result)})
        public = copy.deepcopy(result)
        if result['ok'] and request['kind'] == 'end_turn':
            begun = public['begun']
            begun['drawn_count'] = len(begun.pop('drawn'))
            begun.pop('card_id', None)
        return public

    # ── W-20：合法牌组开局 + 起手换牌 ──────────────────────────
    @classmethod
    def from_deck(cls, main='Germany', opp_main='Soviet', ally=None, seed=0,
                  mode='standard', facts=None):
        """用合法 39 张卡组开局（W-19）并发起手（先手 4／后手 5＋1 指挥点，见 deck.py），
        随后可各自换牌一次（W-20）。"""
        import deckbuilder
        self_payload = deckbuilder.build_deck(main, ally=ally, mode=mode, seed=seed)
        opp_payload = deckbuilder.build_deck(opp_main, mode=mode, seed=seed + 1000)
        # 轮 364（W-27）：模式差异 fail-closed——卡组必须符合该模式的卡池/构筑规则。
        import mode_rules as _mode_rules
        for _label, _payload in (("self", self_payload), ("opp", opp_payload)):
            _verdict = _mode_rules.validate_deck_mode(_payload, mode)
            if not _verdict["ok"]:
                raise ValueError("卡组不符合 %s 模式（%s）：%s"
                                 % (mode, _label, _verdict["issues"]))
        players = deckbuilder.scenario_players(self_payload, opp_payload)
        session = cls({'self': dict(players['self'], hand=[]),
                       'opp': dict(players['opp'], hand=[]), 'active': 'self'},
                      facts=facts, seed=seed, mode=mode, shuffle_deck=True)
        session.deck_start = {'main': main, 'opp_main': opp_main, 'ally': ally}
        session.mulligan_open = True
        session.deck.draw('self', 4)
        session.deck.draw('opp', 5)
        session.gs.players['opp'].command_points += 1
        session.gs.log.append(('starting_hands', {'self': 4, 'opp': 5}))
        return session

    def mulligan(self, side, replace_insts):
        """换牌：每方一次、仅在对局开始（未执行任何动作）时可用；被换牌回库洗牌并抽等量。"""
        if side not in self.gs.players:
            return {'ok': False, 'reason': '未知行动方'}
        if not self.mulligan_open:
            return {'ok': False, 'reason': '该对局未开放起手换牌（仅 from_deck 开局）'}
        if self.mulligan_done.get(side):
            return {'ok': False, 'reason': '该方已使用过换牌机会（官方：每方一次）'}
        if self.history:
            return {'ok': False, 'reason': '对局已开始，不能再换牌'}
        result = self.deck.mulligan(side, replace_insts)
        if result.get('ok'):
            self.mulligan_done[side] = True
            self.gs.log.append(('mulligan', side, result['replaced'], result['drawn']))
            if all(self.mulligan_done.values()):
                self.mulligan_open = False
        return result

    def deck_signature(self):
        """洗牌后牌序的签名（task-18 发现的漏洞：`replay()` 原先不校验它）。"""
        return _json_hash({side: [inst.card_id for inst in self.gs.players[side].deck]
                           for side in sorted(self.gs.players)})

    def state_signature(self):
        """终局/当前状态的签名（观察面哈希；不含对手隐藏手牌内容）。"""
        return _json_hash(self.observe('self'))

    def export_replay(self):
        """可信本地回放资料含初态隐藏信息；不得作为玩家观察发给对手。

        `shuffle_deck` 必须进契约：它决定引擎 RNG 是否消费、进而决定牌序与整局走向，
        缺了它回放就会与原始对局不一致（第十一批实测：补上洗牌后一开始 4/4 回放全失败）。
        `deck_signature`／`state_signature` 是 task-18 指出的另一处缺口：只逐步校验动作不够，
        0/1 动作的短记录里 `seed`／`shuffle_deck` 的**值**被篡改后，动作序列可能仍然一致而放行。
        """
        record = {'schema': 1, 'pool_hash': self.pool_hash, 'mode': self.mode,
            'seed': self.seed, 'initial': self.initial, 'shuffle_deck': self.deck_shuffled,
            'deck_signature': self.deck_signature(), 'state_signature': self.state_signature(),
            'actions': self.history}
        # 轮 345：只有整副牌开局的记录才写 `deck_start`（兼容既有记录/批量哈希）。
        if self.deck_start is not None:
            record['deck_start'] = self.deck_start
        return copy.deepcopy(record)

    def reset(self):
        """复位到开局（ITEM-0029 要求 reset 接口）：场景局重放初态；from_deck 局重新发牌。"""
        if getattr(self, "deck_start", None):
            fresh = type(self).from_deck(
                main=self.deck_start["main"], opp_main=self.deck_start["opp_main"],
                ally=self.deck_start.get("ally"), seed=self.seed, mode=self.mode,
                facts=self.facts)
        else:
            fresh = type(self)(copy.deepcopy(self.initial), facts=self.facts,
                               seed=self.seed, mode=self.mode,
                               shuffle_deck=self.deck_shuffled)
        self.__dict__.update(fresh.__dict__)
        return self.observe('self')

    def checkpoint(self):
        """序列化断点：导出**可 JSON 往返**的回放记录（当前进度）。

        `export_replay()` 的 history 结果里嵌 Event/实例对象（不可 JSON 直存），
        这里逐动作规范化为可比摘要；`from_checkpoint()` 用同一 `replay()` 重建当前状态。
        """
        record = self.export_replay()
        record['actions'] = [{**row, 'result': _canonical(row.get('result'))}
                             for row in record['actions']]
        return {'schema': 1, 'kind': 'checkpoint', 'steps': len(record['actions']),
                'record': record}

    @classmethod
    def from_checkpoint(cls, checkpoint, *, facts=None):
        """从断点恢复（序列化往返后也可）：重建到断点时的状态，可继续执行。"""
        schema = checkpoint.get('schema')
        if type(schema) is not int or schema != 1:
            raise ValueError('断点schema不兼容（必须是整数 1，收到 %r）' % (schema,))
        record = checkpoint.get('record')
        if not isinstance(record, dict):
            raise ValueError('断点缺少 record')
        return cls.replay(copy.deepcopy(record), facts=facts)

    @classmethod
    def replay(cls, record, *, facts=None):
        # 独立验证 IND-0091-004：`!= 1` 会因 True == 1 放行布尔值；
        # schema 是**整数版本契约**，必须显式排除 bool 与其它类型。
        schema = record.get('schema')
        if type(schema) is not int or schema != 1:
            raise ValueError('回放schema不兼容（必须是整数 1，收到 %r）' % (schema,))
        # 第十批（task-17 对抗性验证 #3）：`seed` 原来只在构造时透传、**从未被校验**，
        # 于是把记录里的 seed 改成任意值仍能回放成功。seed 是记录契约的一部分，必须校验类型。
        # 注意（如实）：本会话路径上 deck 的 seeded RNG **目前没有被消费**（见 `rng_calls`），
        # 所以这里校验的是**契约完整性**，不是"引擎 seeded 确定性"——后者仍未验证。
        seed = record.get('seed')
        if type(seed) is not int:
            raise ValueError('回放seed必须是整数（收到 %r）' % (seed,))
        # `shuffle_deck` 是**影响确定性的契约字段**：缺省 False 兼容旧记录（旧记录本就没洗牌）。
        shuffle_deck = record.get('shuffle_deck', False)
        if type(shuffle_deck) is not bool:
            raise ValueError('回放shuffle_deck必须是布尔（收到 %r）' % (shuffle_deck,))
        deck_start = record.get('deck_start')
        if deck_start:
            # 轮 345（W-20）：整副牌开局的对局从卡组参数重建（起手/换牌依赖它），不重放初始场景。
            sim = cls.from_deck(main=deck_start['main'], opp_main=deck_start['opp_main'],
                                ally=deck_start.get('ally'), seed=seed,
                                mode=record['mode'], facts=facts)
        else:
            sim = cls(record['initial'], facts=facts, seed=seed, mode=record['mode'],
                      shuffle_deck=shuffle_deck)
        if sim.pool_hash != record['pool_hash']:
            raise ValueError('回放卡池快照不兼容')
        for row in record['actions']:
            result = sim.execute(row['side'], row['request'])
            if not result['ok'] or _canonical(sim.history[-1]['result']) != _canonical(row['result']):
                raise ValueError('回放动作或结果不一致')
        # task-18 结论：只逐步校验动作不够——0/1 动作的短记录里，`seed`／`shuffle_deck` 的**值**
        # 被篡改后动作序列仍可能一致而放行（长记录只是"某个动作结果恰好依赖该差异"的巧合性防御）。
        # 因此校验**洗牌后牌序签名**与**终局状态签名**；缺字段的旧记录跳过（向后兼容）。
        if 'deck_signature' in record and sim.deck_signature() != record['deck_signature']:
            raise ValueError('回放牌序不一致（洗牌/seed 被改动？）')
        if 'state_signature' in record and sim.state_signature() != record['state_signature']:
            raise ValueError('回放终局状态不一致')
        return sim
