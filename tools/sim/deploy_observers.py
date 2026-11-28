"""部署观察者族（第五批，口径 A 第 3 轮）：复用**已有的 `deploy` 事件**，只补观察者规则。

为什么是这个族（实测）：缺接线里牌文含「部署时」的卡最多（29 张量级），而 `deploy` 事件
**已经有生产派发点**（`Actions.deploy` 构造、`turn_flow._execute` 与 `match_session` 排空），
此前只有两张逐卡规则（别-4 的「友方部署单位时，本单位撤退」、35(t) 的「部署：…」自身减费）
和通用 `DeployEffectRule`（只认「部署：」前缀）——**观察者型整类没接**。

本规则把牌文交给 `event_program.plan_deploy`（整句匹配的有限 IR），由它给出
「谁（友方/其他友方/敌方）→ 筛选词 → 目标绑定（none/source/actor）」的显式计划；
未知句式、筛选词判不出来、多子句一律**不匹配**（宁缺勿错）。
"""
from sources import CARD_TEXT

# 候选前缀（第二把尺用它找候选，真正是否接线由 `serves` 判定）。
# **多候选**：同一个头有四种语序——「…单位部署时」「…单位加入或部署时」「…单位部署或加入时」
# 「…单位或部署时」；第十一批（第 13 轮）追加「部署时」以覆盖**省略"单位"的兵种写法**
# （实测 `pak_36`「敌方坦克部署时，对其造成 1 点伤害。」）。
# 注意：用「部署时」而**不是**「部署」——后者会把 300+ 张「部署：」卡扫进待办清单（第四轮踩过）。
# 本规则 `wide_pattern=True`：粗筛命中但 `serves()` 为假只进 `wide_candidates` 待办，不算"规则未实现"。
DEPLOY_MARKERS = ('单位部署时', '单位加入或部署时', '单位部署或加入时', '单位或部署时', '部署时',
                  # goal 第 12 批：「…部署或加入**后**」同形状（实测 `1st_infantry_regiment`）
                  '单位部署或加入后', '单位加入或部署后')


def _hq_deploy_entries(gs, side):
    """持有方 `side` 的「友方部署时」总部能力条目（`gs.hq_abilities`，轮 140）。"""
    store = getattr(gs, 'hq_abilities', None) or {}
    return [entry for entry in (store.get(side) or [])
            if isinstance(entry, dict) and entry.get('trigger') == 'friendly_deploy']


def _apply_hq_deploy_entry(actions, event, entry):
    """结算一条总部部署能力：只对**部署方自己的友方**部署生效；按 filter/效果分派。"""
    inst = event.inst
    if inst is None or getattr(inst, 'owner', None) != event.side:
        return None
    gs = actions.gs
    if getattr(inst, 'zone', None) not in ('support', 'frontline'):
        return None
    filter_ = entry.get('filter')
    if filter_ and (gs.facts.get(inst.card_id).get('type') or '') != filter_:
        return {'ok': True, 'skipped': 'filter', 'filter': filter_, 'actor': inst.inst}
    if 'attack' in entry or 'defense' in entry:
        attack = int(entry.get('attack') or 0)
        defense = int(entry.get('defense') or 0)
        inst.attack_delta += attack
        inst.defense_delta += defense
        from actions import Mutation
        actions.mutations.append(Mutation('stat_delta', inst, attack=attack,
                                          defense=defense, source='总部部署能力'))
        gs.log.append(('hq_deploy_buff', entry.get('inner'), inst.inst, attack, defense))
        return {'ok': True, 'applied': {'attack': attack, 'defense': defense},
                'actor': inst.inst}
    if 'draw' in entry:
        drawn = actions.deck.draw(event.side, int(entry['draw']), actions)
        gs.log.append(('hq_deploy_draw', entry.get('inner'), inst.inst,
                       list(drawn['drawn']), drawn['fatigue_damage']))
        return {'ok': True, 'drawn': list(drawn['drawn']),
                'fatigue_damage': drawn['fatigue_damage'], 'actor': inst.inst}
    return None


class DeployObserverProgramRule:
    """`deploy` kind 的通用观察者：被部署单位触发，由**另一个**在场单位结算。"""

    kind = 'deploy'
    basis = CARD_TEXT
    # 仍声明为"粗筛标记"（多候选）：未覆盖的句式进 `wide_candidates` 待办清单，
    # 不计入 `not_served_by_rule` 缺口。
    text_pattern = DEPLOY_MARKERS
    wide_pattern = True

    def serves(self, text):
        """该牌文是否属于本规则能完整执行的形状（与运行时同一个 `plan_deploy`）。

        轮 137（W-05）：`coastal_battalion_7` 的「按对战词条数 +N/+N」是**第二种计划**
        （`effects_combat_keywords.plan_deploy_keyword_count_buff`），与本规则同派发点。
        轮 138（W-05）：`77th_guards` 的「给其他友方部署单位 1 个随机对战词条」是**第三种计划**。
        """
        from event_program import plan_deploy
        if plan_deploy(text) is not None:
            return True
        import effects_combat_keywords
        return (effects_combat_keywords.plan_deploy_keyword_count_buff(text) is not None
                or effects_combat_keywords.plan_deploy_random_keyword(text) is not None)

    def matches(self, gs, event):
        if event.inst is None:
            return False
        from event_program import plan_deploy
        import effects_combat_keywords
        # 轮 140（W-02 余量）：**总部部署触发能力**（gs.hq_abilities，trigger=friendly_deploy）——
        # contest_doctrine／feigned_retreat 授予后，本规则也负责派发（部署方=能力持有方的友方单位）。
        if _hq_deploy_entries(gs, event.side):
            return True
        for p in gs.players.values():
            for i in p.units_on_board():
                if i is event.inst:
                    continue
                text = gs.facts.effective_text(i)
                if plan_deploy(text) is not None:
                    return True
                if effects_combat_keywords.plan_deploy_keyword_count_buff(text) is not None:
                    return True
                if effects_combat_keywords.plan_deploy_random_keyword(text) is not None:
                    return True
        return False

    def apply(self, actions, event):
        from event_program import plan_deploy, execute_program
        import effects_combat_keywords
        gs = actions.gs
        produced = []
        for owner in ('self', 'opp'):
            for source in list(gs.players[owner].units_on_board()):
                if source is event.inst:
                    continue
                text = gs.facts.effective_text(source)
                program = plan_deploy(text)
                if program is not None:
                    result = execute_program(actions, event, program, source=source)
                    produced.append({'source': source.inst, 'card_id': source.card_id,
                                     'actor': event.inst.inst,
                                     'template': program.steps[0].template,
                                     'result': result})
                    continue
                keyword_plan = effects_combat_keywords.plan_deploy_keyword_count_buff(text)
                if keyword_plan is not None:
                    result = effects_combat_keywords.apply_deploy_keyword_count_buff(
                        actions, source, event.inst)
                    produced.append({'source': source.inst, 'card_id': source.card_id,
                                     'actor': event.inst.inst,
                                     'template': keyword_plan['template'],
                                     'result': result})
                    continue
                random_plan = effects_combat_keywords.plan_deploy_random_keyword(text)
                if random_plan is not None:
                    result = effects_combat_keywords.apply_deploy_random_keyword(
                        actions, source, event.inst)
                    produced.append({'source': source.inst, 'card_id': source.card_id,
                                     'actor': event.inst.inst,
                                     'template': random_plan['template'],
                                     'result': result})
        # 轮 140（W-02 余量）：**总部部署触发能力**结算（只在部署方＝能力持有方时生效）。
        for entry in _hq_deploy_entries(gs, event.side):
            applied = _apply_hq_deploy_entry(actions, event, entry)
            if applied is not None:
                produced.append({'source': None, 'card_id': None,
                                 'actor': event.inst.inst,
                                 'template': entry.get('template', 'hq_deploy_ability'),
                                 'result': applied, 'hq_ability': True})
        if produced:
            store = getattr(gs, 'deploy_observer_triggers', None)
            if store is None:
                store = []
                gs.deploy_observer_triggers = store
            store.extend(produced)
            gs.log.append(('deploy_observer', event.side, event.inst.inst,
                           [p['template'] for p in produced]))
        return ()
