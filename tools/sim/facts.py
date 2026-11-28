"""L1 事实层：卡定义（只读绑定卡池）＋ 卡实例（区／费用修正／状态）。

事实来源：本项目绑定的官方快照（218 / 1646 张），通过 `engine.Catalog` 读取。
卡实例是执行器自己的对象——**每次部署/回手都会改变区**，这正是 L0 静态分析看不到的东西
（也是"别4 OTK 被读成单体循环"的根因）。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _sub in ('mvp', 'deck_rules', 'provenance'):
    _p = str(ROOT / 'tools' / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from engine import Catalog  # noqa: E402
from sources import CARD_TEXT, OFFICIAL, Sourced  # noqa: E402

# 区（zone）
DECK = 'deck'
HAND = 'hand'
DISCARD = 'discard'
SUPPORT = 'support'     # 支援阵线（4 格）
FRONTLINE = 'frontline'  # 前线（5 格）
# 第 27 轮（所有者裁定 R27）：「移除」的单位进**移除区**——不在场上、不在手牌/卡组/弃牌堆，
# 只有带返回描述的效果才会把它带回来（见 `removal_rules`）。
REMOVED = 'removed'
ZONES = (DECK, HAND, DISCARD, SUPPORT, FRONTLINE, REMOVED)
ON_BOARD = (SUPPORT, FRONTLINE)

# 容量（官方文档）
LANE_CAPACITY = {SUPPORT: 4, FRONTLINE: 5}
SOURCE_LANE_CAPACITY = Sourced(LANE_CAPACITY, OFFICIAL, '官方 Wiki 游戏知识：支援阵线 4 格、前线 5 格')
HAND_LIMIT = Sourced(9, OFFICIAL, '官方：手牌上限 9，超出自动弃掉')


class CardFacts:
    """只读卡定义（薄封装 Catalog，不复制数据）。"""

    def __init__(self, catalog=None):
        self.catalog = catalog or Catalog()
        self._cache = {}

    @property
    def raw_attributes(self):
        """{card_id: [原始词条字符串]}。

        精炼后的卡会丢掉 `BecomesVeteran:<id>` / `VeteranOf:<id>` / `bond` 等**数据字段**词条，
        而老兵晋升必须靠它们，所以这里直接暴露原始 attributes。
        """
        if not hasattr(self, '_raw_attrs'):
            self._raw_attrs = {cid: list(card.get('attributes') or [])
                               for cid, card in self.catalog.cards.items()}
        return self._raw_attrs

    def get(self, card_id):
        if card_id not in self._cache:
            if card_id not in self.catalog.cards:
                # 轮 301（R53）：预报生成的天气变体是**卡组外虚拟卡**（`wx_*`）⇒ 回退到 weather_cards 表。
                virtual = None
                try:
                    import weather_cards as _wc_get
                    virtual = _wc_get.by_id(card_id)
                except Exception:                        # noqa: BLE001
                    virtual = None
                if virtual is None:
                    raise KeyError('卡池里没有这张卡：%s' % card_id)
                self._cache[card_id] = {
                    'card_id': card_id,
                    'name': virtual['name'],
                    'type': virtual['type'],
                    'faction': virtual['faction'],
                    'cost': virtual['cost'],
                    'attack': None,
                    'defense': None,
                    'operation_cost': None,
                    'attributes': [],
                    'effect': virtual['effect'],
                    'source': CARD_TEXT,
                }
                return self._cache[card_id]
            raw = self.catalog.cards[card_id]
            facts = self.catalog.official_details(card_id)
            self._cache[card_id] = {
                'card_id': card_id,
                'name': raw.get('name'),
                'type': raw.get('type'),
                'faction': raw.get('faction'),
                'cost': facts.get('cost'),
                'attack': facts.get('attack'),
                'defense': facts.get('defense'),
                'operation_cost': facts.get('operation_cost'),
                'attributes': list(raw.get('attributes') or []),
                'effect': raw.get('effect') or '',
                'source': CARD_TEXT,
            }
            # 轮 257：**行动花费回填**（release JSON 无 operationCost，官方 sqlite 的 operation_cost 列有值；
            # 指令/反制为 NULL ⇒ 保持 None）。只读、不改快照。
            if self._cache[card_id].get('operation_cost') is None:
                try:
                    import operation_costs as _opcost
                    _value = _opcost.cost_for(card_id)
                except Exception:                        # noqa: BLE001
                    _value = None
                if _value is not None:
                    self._cache[card_id]['operation_cost'] = _value
        return self._cache[card_id]

    def effective_attributes(self, inst):
        """实例能力：抑制屏蔽原属性，之后授予的关键词仍可使用。"""
        original = set() if getattr(inst, 'inhibited', False) else set(self.get(inst.card_id)['attributes'])
        active = original | set(getattr(inst, 'granted_keywords', ()))
        active.difference_update(getattr(inst, 'removed_keywords', ()))
        if getattr(inst, 'lost_smokescreen', False):
            active.discard('smokescreen')
        if getattr(inst, 'shock_spent', False):
            active.discard('shock')
        return active

    def effective_text(self, inst):
        return '' if getattr(inst, 'inhibited', False) else self.get(inst.card_id)['effect']

    def grant_aware_text(self, inst):
        """印刷文本 ＋ **被授予的能力原文**（goal 第 34 批）。

        **只给指定消费者用**（`auras` 的光环来源文本、`suppress_passives` 的被动来源文本，
        以及后续按批切换的事件钩子）。刻意**不**并入 `effective_text`：那会让授予内容在部署/编译
        判定里被当成印刷能力（风险大且与本仓库"授予 ≠ 印刷"的口径冲突）。
        被抑制时与 `effective_text` 同口径返回空串。
        """
        if getattr(inst, 'inhibited', False):
            return ''
        base = self.get(inst.card_id)['effect'] or ''
        granted = [part for part in (getattr(inst, 'granted_ability_text', None) or []) if part]
        if not granted:
            return base
        return base + ' ' + ' '.join(granted)

    def is_unit(self, card_id):
        return self.get(card_id)['type'] in ('infantry', 'tank', 'artillery', 'fighter', 'bomber')

    def is_order(self, card_id):
        return self.get(card_id)['type'] == 'order'


class Instance:
    """卡实例：执行器的最小单位。`inst` 唯一标识同一张卡的不同副本。"""

    __slots__ = ('inst', 'card_id', 'zone', 'owner', 'cost_delta', 'protect_flags',
                 'action_used', 'move_used', 'attack_used', 'damage', 'action_cost_delta', 'attack_delta',
                 'defense_delta', 'deployed_turn', 'lost_smokescreen',
                 'granted_keywords', 'removed_keywords', 'lost_deathrattle', 'suppressed', 'inhibited', 'immunity', 'temporary_buffs', 'pin_expires_turn', 'immunity_until',
                 'counter_activated', 'counter_paid', 'shock_spent', 'deck_entered_turn',
                 'revealed_turn',
                 'granted_passives',
              'granted_ability_text', 'temporary_keywords')   # goal 轮 170：临时词条账（(回合, keyword)，到期回收

    def __init__(self, inst, card_id, owner, zone=HAND):
        self.inst = inst
        self.card_id = card_id
        self.owner = owner
        self.zone = zone
        self.cost_delta = 0          # 部署费修正（减费为负）
        self.action_cost_delta = 0   # 行动费修正（减费为负；最低 0）
        self.attack_delta = 0        # 面板攻击力修正（蓝色军团／第 3 装甲掷弹兵团等）
        self.defense_delta = 0       # 面板防御力修正
        self.deployed_turn = None    # 部署回合（用于"召唤失调"：无闪击当回合不能行动）
        self.lost_smokescreen = False  # 行动后是否已失去烟幕
        self.granted_keywords = set()  # 由效果临时获得的词条（闪击/守护/烟幕…）
        self.removed_keywords = set()  # 效果剥夺的原生或授予词条；再次授予可恢复
        self.lost_deathrattle = False
        self.suppressed = False        # 是否被压制（Pin：不能移动或攻击）
        self.inhibited = False         # 是否被抑制（Suppress：与"压制"是两个不同机制，分开存）
        self.immunity = False          # 是否具有免疫（**只登记状态，尚未接入伤害结算**）
        self.protect_flags = set()   # 例如 {'无法撤退', '无法被抑制'}
        self.granted_passives = {}   # goal 第 17 批：{模板名: 规格}，由抉择分支登记（`120mm_m1_gun`）
        # goal 第 34 批：**被授予的能力原文**（`grant_ability` 的 `unit_ability` 作用域）。
        # 只有「指定消费者」能看到（`CardFacts.grant_aware_text`）：光环／被动／事件钩子；
        # 全局 `effective_text` **不**包含它——否则授予的能力会在部署/编译判定里被当成印刷能力。
        self.granted_ability_text = []
        # goal 轮 170（W-08）：临时词条账——`(授予回合, keyword)`；到期由 `expire_temporary_buffs` 同一处回收
        self.temporary_keywords = []
        self.action_used = 0         # 本回合已行动次数（狂热＝每回合 2 次）
        self.move_used = 0           # PLAYER-036：坦克移动和攻击分别有额度
        self.attack_used = 0         # 奋战允许本回合第二次攻击
        self.damage = 0              # 已受伤害（M1 用）
        self.immunity_until = None   # 独立临时免疫到期，不覆盖永久免疫
        self.pin_expires_turn = None # 压制到所有者下个回合结束
        self.temporary_buffs = []    # (到期回合, 攻击增量, 防御增量)，与永久修正区分
        self.counter_activated = False  # 反制激活后仍在手牌；效果触发另由反制规则层实现
        self.counter_paid = 0          # 主动取消时退还本次激活的实际支付额
        self.shock_spent = False       # PLAYER-044：冲击是一份可用一次的对战伤害豁免

    def current_cost(self, facts, base=None, gs=None):
        """当前费用＝基础费 ＋ 实例修正 ＋（可选）**场上计数型费用光环**。

        `gs` 可选：**不传时行为与拆分前完全一致**（零光环、零副作用），因此既有调用方不受影响；
        传入时才向 `tools/sim/auras.py` 查询费用光环（goal 第 31 批：`每有 1 个友方X，具有 -N 花费`）。
        """
        if base is None:
            base = facts.get(self.card_id)['cost'] or 0
        aura_cost = 0
        floor = 0
        if gs is not None:
            import auras                    # 延迟导入：与 current_stats 同一理由（避免循环导入）
            aura_cost = auras.cost_delta(gs, self)
            # goal 轮 76：手牌位次光环声明的**费用下限**（「…，至少为 1」）
            floor = auras.cost_floor(gs, self)
        # goal 轮 91：**「友方手牌花费为 N」**（`big_red_one`）⇒ 固定费用覆盖（只在手牌、且拥有者场上有该单位）
        if gs is not None:
            import static_rule_faces as _srf_cost
            _override = _srf_cost.hand_cost_override(gs, self)
            if _override is not None:
                return _override
        cost = max(floor, max(0, base + self.cost_delta + aura_cost))
        # goal 轮 109：**「每回合，敌方使用的第 1 张牌花费翻倍。」**（`a6m221_zero`）——
        # 只在该牌**拥有者的对手**场上有该单位、且该方本回合**尚未打出任何牌**时生效；
        # 在费用计算的**唯一出口**处理 ⇒ 指令与单位（部署）两条路径都自动覆盖。
        if gs is not None:
            try:
                import static_rule_faces as _srf_first
                if (_srf_first.first_card_double_active(gs, getattr(self, 'owner', None))
                        and _srf_first.cards_played_this_turn(
                            gs, getattr(self, 'owner', None)) == 0):
                    cost *= 2
            except Exception:                            # noqa: BLE001
                pass
        return cost

    def current_stats(self, facts, gs=None):
        """当前面板攻防＝官方基础值 ＋ 实例修正 ＋（可选）**场上静态光环**。

        `gs` 是可选参数：**不传时行为与拆分前完全一致**（零光环、零副作用），
        因此既有调用方与测试不受影响。传入游戏状态时，才向 `tools/sim/auras.py`
        查询场上来源提供的群体光环（"所有友方步兵具有 +1 攻击力"这类**静态**加成）。
        返回里单独给出 `aura_attack`/`aura_delta` 分量，便于回执区分"写回的加成"与"光环"。
        """
        base = facts.get(self.card_id)
        attack = base['attack'] if type(base['attack']) is int else 0
        defense = base['defense'] if type(base['defense']) is int else 0
        aura_attack = aura_defense = 0
        pincer_attack = pincer_defense = 0
        if gs is not None:
            import auras          # 延迟导入：facts ← auras 只在真正查光环时发生
            aura_attack = auras.attack_delta(gs, self)
            aura_defense = auras.defense_delta(gs, self)
            # goal 第 20 批：**钳击配对加成**（`pincer_rules`，依据客户端百科＋能力 30＋PLAYER-005/006）
            import pincer_rules
            pincer_attack = pincer_rules.attack_delta(gs, self)
            pincer_defense = pincer_rules.defense_delta(gs, self)
        return {'attack': max(0, attack + self.attack_delta + aura_attack + pincer_attack),
                'defense': defense + self.defense_delta + aura_defense + pincer_defense,
                'base_attack': base['attack'], 'base_defense': base['defense'],
                'attack_delta': self.attack_delta, 'defense_delta': self.defense_delta,
                'aura_attack': aura_attack, 'aura_defense': aura_defense}

    def inhibit(self):
        """重置指定三属性、移除现有能力；保留伤害、部署费及压制状态。"""
        self.inhibited = True
        self.attack_delta = self.defense_delta = self.action_cost_delta = 0
        self.temporary_buffs.clear()
        self.granted_keywords.clear()
        self.immunity = False
        self.immunity_until = None
        self.protect_flags.clear()

    def pin(self, gs):
        """归档词条：所有者下个回合结束解除；再次压制不能缩短期限。

        goal 第 21 批：「钳击：无法被压制。」在配对生效时免疫（消费点唯一在这里）。
        """
        import pincer_rules
        if pincer_rules.immune_to_pin(gs, self):
            gs.log.append(('pin_immuned_by_pincer', self.inst))
            return
        # goal 第 24 批：**永久「无法被压制」**（`protect_flags`，与「无法被抑制」的消费者同口径）；
        # 牌文「无法被压制。」此前**没有任何消费者**（族批上报 B 项）。
        import effects_restriction_conjunction as _restrictions
        text = gs.facts.effective_text(self) or ''
        # 「钳击：无法被压制。」是**门控**能力：只有配对生效时才免疫（上面 `immune_to_pin` 已处理）。
        # 因此按牌文兜底时排除钳击牌文，否则未配对也会免疫（`test_sim_pincer` 立刻抓到）。
        if ('无法被压制' in (getattr(self, 'protect_flags', None) or set())
                or (_restrictions.has_restriction(gs, self, '无法被压制')
                    and '钳击：' not in text)):
            # 常驻禁制：牌文直接写着「无法被压制。」（`tiger_ih`／`252nd_rifles_vet`），
            # 以及被效果授予标志的情形（`protect_flags`）——两者同一判定，都不需要"先执行一次效果"。
            gs.log.append(('pin_immuned_by_flag', self.inst))
            return
        expires = gs.turn + (2 if gs.active == self.owner else 1)
        self.suppressed = True
        self.pin_expires_turn = max(self.pin_expires_turn or expires, expires)
        # 轮 323：`cromwell_mk_iv`「敌方单位被压制时，将其抑制。」
        try:
            from actions import actions_for_gs as _afg_pin
            _actions_pin = _afg_pin(gs)
            if _actions_pin is not None:
                import trigger_family_round3 as _tf3_pin
                _observer_side = 'self' if self.owner == 'opp' else 'opp'
                _tf3_pin.on_enemy_unit_pinned(_actions_pin, _observer_side, self)
        except Exception:                            # noqa: BLE001
            pass

    def unpin(self):
        """立即解除压制（goal 第 24 批，族批上报 C 项）。

        `expire_pin(turn)` 是**到期回收**；「解除压制」类效果需要立即版：清 `suppressed`
        与 `pin_expires_turn`。返回是否真的解除了压制（幂等）。
        """
        if not self.suppressed and self.pin_expires_turn is None:
            return False
        self.suppressed = False
        self.pin_expires_turn = None
        return True

    def expire_pin(self, turn):
        if self.pin_expires_turn is not None and self.pin_expires_turn <= turn:
            self.suppressed = False
            self.pin_expires_turn = None
            return True
        return False

    def expire_temporary_buffs(self, turn):
        expired = [buff for buff in self.temporary_buffs if buff[0] <= turn]
        self.attack_delta -= sum(buff[1] for buff in expired)
        self.defense_delta -= sum(buff[2] for buff in expired)
        self.temporary_buffs = [buff for buff in self.temporary_buffs if buff[0] > turn]
        # goal 轮 170（W-08 临时词条）：与临时面板修正**同一到期点**回收「直到回合结束」的词条，
        # 避免在热文件 turn_flow 另加调用点（`temporary_keywords` 只做记账/回收，读取走 granted_keywords）。
        try:
            import temporary_keywords as _temp
            keyword_expired = _temp.expire(self, turn)
        except Exception:                                # noqa: BLE001
            keyword_expired = False
        return bool(expired) or keyword_expired

    def set_attack_delta(self, value):
        """重设攻击修正同时取消旧临时攻击账；独立防御到期照常执行。"""
        self.attack_delta = value
        self.temporary_buffs = [(turn, 0, defense)
                                for turn, _, defense in self.temporary_buffs if defense]

    def move_to(self, zone):
        if zone not in ZONES:
            raise ValueError('未知的区：%s' % zone)
        self.zone = zone

    def __repr__(self):
        return '<%s %s(%s) owner=%s delta=%+d flags=%s>' % (
            self.inst, self.card_id, self.zone, self.owner, self.cost_delta,
            ','.join(sorted(self.protect_flags)) or '-')
