"""L2 老兵晋升（promotion）：`BecomesVeteran:<vet_id>` / `VeteranOf:<base_id>` 是**数据字段**，
给出确定性的晋升映射，因此可以真正实现。

实现语义（依据牌文＋数据字段）：
- 单位的 `attributes` 含 `BecomesVeteran:<vet_id>` → 满足**牌文触发条件**时晋升；
- 晋升＝**替换为老兵卡**：使用老兵卡的攻防、行动费与效果文本；
- **已受伤的单位晋升后保留伤害**（否则等于治疗，会改变胜负）；
- 老兵卡若还带 `BecomesVeteran` 则视为可再次晋升（本项目按数据判断，不硬编码层级）。
"""
from sources import CARD_TEXT, Sourced

# 轮 284：条件晋升**已核验白名单**（真实回合开始实测：互相具名条件 / 槽数条件）。
CONDITIONAL_PROMOTION_VERIFIED = {'119_grenadier', '35_grenadier', 'cedar_division'}

SOURCE_PROMOTION = Sourced(
    '老兵晋升：BecomesVeteran:<id> 指向老兵卡，晋升后使用老兵卡的攻防/行动费/效果，已受伤保留伤害',
    CARD_TEXT, '官方卡数据字段 BecomesVeteran／VeteranOf ＋ 牌文"升为老兵"')


def veteran_target(facts, inst, raw_attributes=None):
    """返回该单位晋升后的老兵卡 id（无则 None）。"""
    attrs = raw_attributes if raw_attributes is not None else _raw_attributes(facts, inst.card_id)
    for attr in attrs:
        if isinstance(attr, str) and attr.startswith('BecomesVeteran:'):
            return attr.split(':', 1)[1]
    return None


def veteran_of(facts, inst, raw_attributes=None):
    """该单位是否是某张卡的老兵版本（返回基础卡 id 或 None）。"""
    attrs = raw_attributes if raw_attributes is not None else _raw_attributes(facts, inst.card_id)
    for attr in attrs:
        if isinstance(attr, str) and attr.startswith('VeteranOf:'):
            return attr.split(':', 1)[1]
    return None


def promotion_trigger(facts, inst):
    """从牌文解析晋升触发条件（只识别有确切文本的三种）。

    返回 (trigger, detail)：
      ('action', None)     行动后升为老兵
      ('turn_start', None) 友方回合开始时升为老兵
      ('conditional', '第 35 掷弹兵团')  有指定友方单位时升为老兵
      (None, None)         未识别 → 调用方不得擅自晋升
    """
    text = facts.effective_text(inst)
    if '升为老兵' not in text:
        return None, None
    if '行动后' in text and '升为老兵' in text:
        return 'action', None
    if '回合开始时' in text and '升为老兵' in text:
        return 'turn_start', None
    import re
    match = re.search(r'若有友方[“"]([^”"]+)[”"]，升为老兵', text)
    if match:
        return 'conditional', match.group(1)
    if text.strip().startswith('若有') and '升为老兵' in text:
        return 'conditional', None
    # 轮 284：**通用条件形态**「若<条件>，升为老兵」——条件由调用方用子句链谓词求值。
    if text.strip().startswith('若') and '升为老兵' in text:
        return 'conditional', None
    return None, None


class Promotion:
    def __init__(self, gs):
        self.gs = gs
        self.raw = getattr(gs.facts, 'raw_attributes', None) or {}

    def can_promote(self, inst):
        """(可否, 原因/老兵卡 id)。"""
        target = veteran_target(self.gs.facts, inst, self.raw.get(inst.card_id))
        if not target:
            return False, '该单位没有老兵版本'
        if target not in getattr(self.gs.facts.catalog, 'cards', {}):
            return False, '老兵卡 %s 不在卡池中' % target
        return True, target

    def promote(self, inst):
        """执行晋升：换成老兵卡，保留伤害与修正。"""
        ok, target = self.can_promote(inst)
        if not ok:
            return {'ok': False, 'reason': target}
        from_card_id = inst.card_id
        before = self.gs.facts.get(inst.card_id)
        old_damage = inst.damage
        inst.card_id = target
        after = self.gs.facts.get(target)
        # 已受伤保留伤害（否则等于免费治疗）
        inst.damage = old_damage
        self.gs.log.append(('promote', inst.owner, inst.inst, before['name'], after['name'],
                            old_damage))
        # 轮 339（owner 裁定）：`panzer_ib_vet` 升为老兵时加 1 张基础版「一号坦克 B 型」。
        try:
            import owner_rulings_round339 as _orr39_promo
            _orr39_promo.on_promoted_to_vet(self.gs, inst)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 326：`green_howards`「单位升为老兵时，抽 1 张牌。」
        try:
            from actions import actions_for_gs as _afg_promo2
            import promotion_and_kill_draw as _pkd_promo
            _pkd_promo.on_unit_promoted(_afg_promo2(self.gs), inst)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 323：`49th_karachev`「敌方单位升为老兵时，对其造成 2 点伤害。」
        try:
            _observer_side = 'opp' if inst.owner == 'self' else 'self'
            _has_49 = any(u is not None and u.card_id == '49th_karachev'
                          for u in self.gs.players[_observer_side].units_on_board())
            if _has_49:
                import observer_family_round2 as _ofr_promo
                from actions import actions_for_gs as _afg
                _ofr_promo.on_unit_promoted(_afg(self.gs), inst)
        except Exception:                            # noqa: BLE001
            pass
        from actions import actions_for_gs, Event
        actions = actions_for_gs(self.gs)
        on_board = inst in self.gs.players[inst.owner].units_on_board()
        context = ('attached' if on_board else 'offboard') if actions is not None else 'missing_actions'
        promote_fired = []
        if actions is not None and on_board:
            actions.drain_events(Event('promoted', side=inst.owner, inst=inst,
                                       from_card_id=from_card_id, card_id=target,
                                       effective_text=self.gs.facts.effective_text(inst) or ''))
            # goal 轮 80：**「友方单位升为老兵时」触发面**（`heinkel_he_59`）——所有晋升路径的唯一出口
            try:
                import promote_deploy_face as _pdf
                promote_fired = _pdf.fire_promote(actions, inst.owner, promoted=inst)
            except Exception:                                # noqa: BLE001
                promote_fired = []
        elif actions is None and (self.gs.facts.effective_text(inst) or '').startswith('升为老兵时'):
            self.gs.log.append(('promoted_effect_missing_actions', inst.owner, inst.inst, target))
        out = {'ok': True, 'trigger_context': context, 'from': before['name'], 'to': after['name'],
               'stats': inst.current_stats(self.gs.facts, self.gs),
               'damage_preserved': old_damage,
               'note': '晋升后使用老兵卡的攻防与效果；已受伤保留伤害'}
        if promote_fired:
            out['promote_face'] = promote_fired
        return out

    def on_action(self, inst):
        """行动后触发的晋升（牌文"行动后，升为老兵"）。"""
        trigger, _ = promotion_trigger(self.gs.facts, inst)
        if trigger != 'action':
            return None
        return self.promote(inst)

    def on_turn_start(self, side, include_turn_start=True):
        """友方回合开始时触发的晋升。

        轮 284：除「回合开始时」外，还评估 **「若<条件>，升为老兵」** 的条件形态：
          · 具名形态「若有友方“X”」→ 场上是否有该名友方单位；
          · 谓词形态「若<可求值条件>」→ 交给 `clause_chain.predicate`（如 `<条件>不大于 4`／`<side>先手`）。
        **两阶段**：先对全部候选求值，再统一晋升（避免「互相作为条件」的两张卡因顺序只升一张）。
        """
        import re
        candidates = []
        for inst in self.gs.players[side].units_on_board():
            trigger, detail = promotion_trigger(self.gs.facts, inst)
            # 「（友方）回合开始时，升为老兵」由既有 `turn_begin` 派发负责（唯一 producer）；
            # 本入口只补 **条件形态**，且只对**已逐卡核验**的卡生效（白名单，避免改变其它卡的既有行为）。
            if trigger == 'turn_start':
                if include_turn_start:
                    candidates.append(inst)
                continue
            if trigger != 'conditional' or inst.card_id not in CONDITIONAL_PROMOTION_VERIFIED:
                continue
            text = self.gs.facts.effective_text(inst) or ''
            if detail:
                named = detail
            else:
                match = re.match(r'^若(.+?)[，,]升为老兵', text.strip())
                if match is None:
                    continue
                condition = match.group(1).strip()
                try:
                    import clause_chain as _cc_prom
                    value = _cc_prom.predicate(self.gs, self.gs.facts, side, inst, condition)
                except Exception:                        # noqa: BLE001
                    value = None
                if value is True:
                    candidates.append(inst)
                continue
            # 具名形态
            if any(named in (self.gs.facts.get(unit.card_id).get('name') or '')
                   for unit in self.gs.players[side].units_on_board() if unit is not None):
                candidates.append(inst)
        results = []
        for inst in candidates:
            ok, _target = self.can_promote(inst)
            if ok:
                results.append(self.promote(inst))
        return results


def _raw_attributes(facts, card_id):
    raw = getattr(facts, 'raw_attributes', None)
    if raw and card_id in raw:
        return raw[card_id]
    return []
