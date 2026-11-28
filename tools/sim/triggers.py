"""L1 规则层：把牌文编译成（事件 → 条件 → 动作）。

只实现**所有者已背书**的牌与判据；任何未建模牌文由 `actions` 抛 `Undecidable`。
来源标注见 `sources`：牌文原文（读牌文可得）／所有者实测（口述判据）。
"""
from facts import HAND, SUPPORT
from damage import damage_hq
from sources import CARD_TEXT, OWNER, Sourced
import re

# 判据来源
SOURCE_SELF_TRIGGER = Sourced(
    '单位部署时只触发**场上其他**同效果单位，不含刚部署的这张；被"无法撤退"保护者结算但不产生离场',
    OWNER, '所有者答复 Q3：「部署时，自己不触发，其他都触发（但其中一个被贴，不能撤退）」')

RETREAT_ON_FRIENDLY_DEPLOY = '友方部署单位时，本单位撤退'
LEAVE_PAYOFF = '不因消灭离开战场时'
LEAVE_PAYOFF_ONCE = '一回合一次'
# 第四十五批：`LeaveBoardPayoffRule`**已实现**的子句（唯一来源：apply 与本清单用同一组正则）
LEAVE_PAYOFF_DAMAGE_RE = re.compile(r'对敌方总部造成 *(\d+) *点伤害')
LEAVE_PAYOFF_HQ_DEFENSE_RE = re.compile(r'总部获得 *\+?(\d+) *(?:点)?防御力')
LEAVE_PAYOFF_CP_RE = re.compile(r'获得 *(\d+) *个指挥点(?!槽)')
LEAVE_PAYOFF_DRAW_RE = re.compile(r'抽 *(\d+) *张牌')
# 「不因消灭离开战场时，<正文>」→ 正文（用于逐子句匹配：每一句都必须能实现）
LEAVE_PAYOFF_BODY_RE = re.compile(re.escape(LEAVE_PAYOFF) + r'[，,]\s*(.+)')


class DeployRetreatRule:
    """`别-4`：友方部署单位时，本单位撤退（所有者 Q3 的触发口径）。

    口径变体（供敏感性扫描，不改变牌文）：
      trigger_self       部署者是否也触发自己（默认 False；所有者 Q3）
      protect_mode       'blocks'（默认：被贴者永不撤退）／'consumed'（只挡一次）／'ignored'
    """

    kind = 'deploy'
    basis = CARD_TEXT
    text_pattern = RETREAT_ON_FRIENDLY_DEPLOY

    def __init__(self, trigger_self=False, protect_mode='blocks'):
        self.trigger_self = trigger_self
        self.protect_mode = protect_mode
        self.consumed = set()

    def matches(self, gs, event):
        if event.inst is None:
            return False
        return any(self.text_pattern in gs.facts.effective_text(inst)
                   for inst in gs.players[event.side].units_on_board()
                   if self.trigger_self or inst is not event.inst)

    def _candidates(self, actions, event):
        out = []
        for other in actions.other_be4_on_field(event.side, exclude=event.inst):
            if self.text_pattern in gs_text(actions, other):
                out.append(other)
        if self.trigger_self and self.text_pattern in gs_text(actions, event.inst):
            out.append(event.inst)
        return out

    def apply(self, actions, event):
        out = []
        for other in self._candidates(actions, event):
            if self.protect_mode == 'ignored':
                other.protect_flags.discard('无法撤退')
            elif self.protect_mode == 'consumed' and other.inst in self.consumed:
                other.protect_flags.discard('无法撤退')
            result = actions.retreat(event.side, other)
            if result.get('event') is not None:
                out.append(result['event'])
                if self.protect_mode == 'consumed':
                    self.consumed.add(other.inst)
        return out


class LeaveBoardPayoffRule:
    """`金泽联队`／`道尼尔 Do 17Z`／`札幌联队`：单位不因消灭离开战场时，结算该卡正文里的子句。

    已实现的子句（`IMPLEMENTED_CLAUSES`，与 `apply` 用同一组正则——不写第二份真相）：
      · `对敌方总部造成 N 点伤害`（金泽）
      · `使友方总部获得 +N 防御力`（金泽；复用 `effect_lang` 的 `hq_defense` 原语）
      · `获得 N 个指挥点`（道尼尔；复用 `grant_cp` 原语）
      · `抽 N 张牌`（道尼尔；复用 `draw` 原语，含抽牌惩罚通知）
      · 前缀 `一回合一次` → 由 `once_per_turn` 共享入口限制（**全池 15 张带此前缀，此前无人实现限额**）

    `serves(text)` 采用**全部子句都必须可实现**的判据：只要该卡正文里有一句没实现，就整条不宣称接线
    （`sapporo_regiment` 的「获得 +1+1 和 1 个随机对战词条」因此仍留在缺口里）。

    **未核实口径（登记在台账）**：牌文写的是光杆「单位不因消灭离开战场时」，本实现读作
    "任一友方单位离场即由**在场**持有该句的单位结算"，另一种读法是"本单位自己离场时"。
    伤害仍按**所有持有者求和后一次结算**（沿用原口径），其余子句按持有者逐个结算。
    """

    kind = 'leave_board'
    basis = CARD_TEXT
    text_pattern = LEAVE_PAYOFF
    IMPLEMENTED_CLAUSES = (LEAVE_PAYOFF_DAMAGE_RE, LEAVE_PAYOFF_HQ_DEFENSE_RE,
                           LEAVE_PAYOFF_CP_RE, LEAVE_PAYOFF_DRAW_RE)

    @classmethod
    def _body(cls, text):
        match = LEAVE_PAYOFF_BODY_RE.search(text or '')
        return match.group(1).strip() if match else ''

    @classmethod
    def _clauses(cls, text):
        """把正文切成子句并逐句匹配已实现句式；**任何一句没实现 → 返回 None**（整条不结算）。"""
        body = cls._body(text)
        if not body:
            return None
        out = []
        for part in (p.strip() for p in re.split(r'[，,]', body)):
            if not part:
                continue
            for kind, pattern in (('damage_hq', LEAVE_PAYOFF_DAMAGE_RE),
                                  ('hq_defense', LEAVE_PAYOFF_HQ_DEFENSE_RE),
                                  ('grant_cp', LEAVE_PAYOFF_CP_RE),
                                  ('draw', LEAVE_PAYOFF_DRAW_RE)):
                match = pattern.search(part)
                if match:
                    out.append((kind, int(match.group(1)), part))
                    break
            else:
                return None
        return out or None

    @classmethod
    def serves(cls, text):
        return cls._clauses(text) is not None

    def matches(self, gs, event):
        """任一友方单位离场即触发（离场原因不限：撤退／回手／移除）。"""
        return event.inst is not None

    def apply(self, actions, event):
        import once_per_turn
        gs = actions.gs
        side = event.side
        opponent = 'opp' if side == 'self' else 'self'
        damage_total = 0
        per_holder = []
        for inst in gs.players[side].units_on_board():
            text = gs.facts.effective_text(inst)
            if self.text_pattern not in text:
                continue
            clauses = self._clauses(text)
            if clauses is None:
                gs.log.append(('leave_clause_refused', side, event.inst.inst, inst.inst))
                continue
            if LEAVE_PAYOFF_ONCE in text and not once_per_turn.allow_instance(
                    gs, inst, 'leave_board'):
                gs.log.append(('leave_once_skipped', side, event.inst.inst, inst.inst, gs.turn))
                continue
            for kind, value, part in clauses:
                if kind == 'damage_hq':
                    damage_total += value
                else:
                    per_holder.append((inst, kind, value, part))
        if damage_total:
            damage_total = damage_hq(actions, opponent, damage_total, source='离场效果')
            actions.mutations.append(_mutation('leave_damage', event.inst, damage=damage_total))
            gs.log.append(('leave_damage', side, event.inst.inst, damage_total))
        for inst, kind, value, part in per_holder:
            self._run_clause(actions, gs, side, event, inst, kind, value, part)
        return []

    @staticmethod
    def _run_clause(actions, gs, side, event, inst, kind, value, part):
        """复用既有原语执行子句（合成一句可编译的短句，走 `effect_lang` 的同一实现）。"""
        import effect_lang
        if kind == 'hq_defense':
            clause = '使友方总部获得 +%d 防御力。' % value
        elif kind == 'grant_cp':
            clause = '获得 %d 个指挥点。' % value
        elif kind == 'draw':
            clause = '抽 %d 张牌。' % value
        else:
            raise AssertionError('未实现的离场子句：%s' % kind)
        compiled = effect_lang.compile_effect(clause, 'order')
        if not compiled or compiled['name'] != kind:
            gs.log.append(('leave_clause_refused', side, event.inst.inst, inst.inst, kind))
            return
        result = compiled['run'](actions, side)
        actions.mutations.append(_mutation('leave_%s' % kind, event.inst if event.inst else inst,
                                           value=value, source=inst.inst, result=result))
        gs.log.append(('leave_%s' % kind, side, event.inst.inst, inst.inst, value))


def gs_text(actions, inst):
    return actions.gs.facts.effective_text(inst)


def _damage_values(text):
    import re
    return [int(n) for n in re.findall(r'对敌方总部造成 *(\d+) *点伤害', text)]


def _mutation(kind, inst, **detail):
    from actions import Mutation
    return Mutation(kind, inst, **detail)


# 判据口径变体（只用于敏感性扫描：改口径、不改牌文）
VARIANTS = {
    'default': {'note': '所有者口径（Q2 挡一切／Q3 自己不触发）',
                'trigger_self': False, 'protect_mode': 'blocks', 'retreat_mode': 'wiki'},
    'self_triggers': {'note': '若部署者也触发自己（Q3 的反面）',
                      'trigger_self': True, 'protect_mode': 'blocks', 'retreat_mode': 'wiki'},
    'protect_consumed': {'note': '若"无法撤退"只挡一次',
                         'trigger_self': False, 'protect_mode': 'consumed', 'retreat_mode': 'wiki'},
    'protect_ignored': {'note': '若保护完全无效（对照）',
                        'trigger_self': False, 'protect_mode': 'ignored', 'retreat_mode': 'wiki'},
    'retreat_to_support': {'note': '若支援阵线撤退也回支援阵线（我最初的误读）',
                           'trigger_self': False, 'protect_mode': 'blocks',
                           'retreat_mode': 'always_support'},
}


def default_rules(variant='default'):
    """所有者背书的规则集（按事件类型分组）。

    口径旋钮在本模块（VARIANTS），**具体牌规则**在 `card_rules`（含动作回蓝型引擎）；
    两处合并，避免"加了新规则却没人注册"（本轮就踩过：`act` 规则没被接上）。
    """
    import card_rules
    return card_rules.rules_for_variant(variant)


class DamagedTriggerRule:
    """`damaged`：某单位受伤后派发"本单位受到伤害时"。

    第三十五批把伤害触发纳入统一派发：`damage.damage_unit` 只负责**排队事件**，
    真正的查表与执行交给本规则（实现仍在 `event_hooks`，避免两处逻辑分叉）。
    把结果写回 `gs.damage_triggers`，让"有注册表／无注册表"两条路径可直接比对。
    """

    kind = 'damaged'
    basis = CARD_TEXT

    def matches(self, gs, event):
        return event.inst is not None and event.data.get('amount')

    def apply(self, actions, event):
        import event_hooks
        results = event_hooks.on_unit_damaged(actions, event.inst, event.data.get('amount'))
        if results:
            actions.gs.damage_triggers = results
        return ()


class OrderPlayedRule:
    """`order_played`：某方从手牌打出指令后，派发「（友方|敌方）使用指令时/后」。

    第三十二批（ITEM-0091）：引擎此前**没有通用出牌路径**（只有 match_session 的 18 张抉择指令会话），
    本规则配合 `Actions.play_order` 建立引擎级路径；观察者实现仍在 event_hooks.on_order_played，
    避免两处逻辑分叉（与 damaged／drawn 同构）。
    """

    kind = 'order_played'
    basis = CARD_TEXT

    def matches(self, gs, event):
        return event.side is not None and event.inst is not None

    def apply(self, actions, event):
        import event_hooks
        event_hooks.on_order_played(actions, event.side)
        return ()


class DrawnTriggerRule:
    """`drawn`：派发敌方抽牌观察者，并结算刚抽到卡自身的“抽取：”子句。"""

    kind = 'drawn'
    basis = CARD_TEXT

    def matches(self, gs, event):
        return event.side is not None and event.data.get('count')

    def apply(self, actions, event):
        import event_hooks
        results = event_hooks.on_cards_drawn(actions, event.side, event.data.get('count'))
        import drawn_card_effects
        card_results = []
        for inst_id in event.data.get('cards') or ():
            inst = actions.gs.find(inst_id)
            if inst is None or inst.owner != event.side or inst.zone != HAND:
                continue
            result = drawn_card_effects.resolve(actions, event.side, inst)
            if result is not None:
                card_results.append(result)
        if card_results:
            actions.gs.drawn_card_triggers = (
                list(getattr(actions.gs, 'drawn_card_triggers', ()) or ()) + card_results)
        combined = list(results or ()) + card_results
        if combined:
            actions.gs.draw_triggers = (
                list(getattr(actions.gs, 'draw_triggers', ()) or ()) + combined)
        return ()


class DealtDamageTriggerRule:
    """`dealt_damage`：某单位造成伤害后派发"本单位造成伤害时"。"""

    kind = 'dealt_damage'
    basis = CARD_TEXT

    def matches(self, gs, event):
        return event.inst is not None and event.data.get('amount')

    def apply(self, actions, event):
        import event_hooks
        results = event_hooks.on_unit_dealt_damage(actions, event.inst,
                                                   event.data.get('amount'),
                                                   to_hq=event.data.get('to_hq'))
        if results:
            actions.gs.dealt_damage_triggers = results
        return ()


class HqDefenseGainedRule:
    """`hq_defense_gained`：某方总部获得防御力后，派发观察者（111th_indian_brigade／51st_recon）。"""

    kind = 'hq_defense_gained'
    basis = CARD_TEXT

    def matches(self, gs, event):
        # 独立验证 IND-0091-005（P2，直接 Event 入口）：amount 必须是非负**整数**。
        # bool 是 int 子类须显式排除；0 不派发（零增量不触发）。
        amount = event.data.get('amount')
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            return False
        return event.side is not None

    def apply(self, actions, event):
        import event_hooks
        results = event_hooks.on_hq_defense_gained(actions, event.side,
                                                    event.data.get('amount'))
        if results:
            actions.gs.hq_defense_triggers = results
        return ()


class RuleRegistry:
    """规则登记：记录每条规则的来源，供输出标注"结论基于哪些规则、几条未确认"。"""

    def __init__(self, rules=None, variant='default'):
        self.variant = variant
        self.variant_cfg = VARIANTS.get(variant, VARIANTS['default'])
        self.rules = rules if rules is not None else default_rules(variant)
        self.sources = []
        for group in self.rules.values():
            for rule in group:
                self.sources.append(Sourced(rule.__class__.__name__, rule.basis,
                                            getattr(rule, 'text_pattern', '')))
        self.sources.append(SOURCE_SELF_TRIGGER)

    def as_actions_rules(self):
        return self.rules
