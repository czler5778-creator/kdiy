"""通用「部署时」执行器（ITEM-0091 第五十一批，主线"先接线"第二类）。

背景：`card_rules.rules_for_variant()['deploy']` 里只有**逐卡手写**的规则
（`DeployRetreatRule` 只服务"别-4"、`DeployInfantryDiscount` 只服务一个减费件），
所以"部署：抽 1 张牌""部署：使所有友方 +1+1"这类**已经编译成功**的效果，
在单位真正入场时**没有人执行**——这正是第二把尺报的"缺接线"。

本模块补的就是这一个通用能力：单位部署事件到达 → 取该实例的牌文 → 用 `effect_lang` 编译 →
若这张牌的效果确实以「部署：」起头，就执行它。

设计约束（沿用本会话纪律）：
  · 只执行**本实例自己**的部署效果，不代管其它触发；
  · 编译不出 / 需要目标或抉择而调用方没给 → `run` 自带拒绝，**零状态改动**；
  · 执行结果逐条记录到 `gs.deploy_triggers`，与其它触发记录分开，便于验证方区分；
  · 单个实例执行异常**不得**中断部署流程（记 error 后继续）。
"""
import re

import effect_lang
from triggers import CARD_TEXT

# 部署效果的句首标记（KARDS 用「部署：」；战吼为同义写法，保守起见一并接受）
DEPLOY_HEAD_RE = re.compile(r'^\s*(?:部署|战吼)\s*[：:]')
# 第十批（ITEM-0091-PARTIAL-COMPILE-CLAUSE-DROP）：**未建模条件**的 fail-closed 守卫。
# 依据 task-16 的逐卡行为裁定：本层此前**没有**这个守卫（`turn_flow`／`event_hooks`／`death_rules`
# 都有），于是「部署：压制 1 个敌方单位。若是坦克，抽 1 张牌。」会被编译成次句的 `draw` 并
# **无条件抽牌**（`17_pounder`／`15th_wolves_regiment`／`62nd_armored_infantry`／`yokosuka_e14y`
# 四张实测：条件真/假两支效果面完全相同）。宁可 fail-closed 也不许执行错的效果。
_UNMODELED_COND_RE = re.compile(r'若|如果|否则')



class _DeploySuppressed(Exception):
    """内部哨兵：部署效果被 `petlyakov_pe2ft` 封印（不写状态）。"""

class DeployEffectRule:
    """`deploy` kind 的通用执行器：跑被部署单位自己的「部署：…」效果。"""

    kind = 'deploy'
    basis = CARD_TEXT

    def matches(self, gs, event):
        inst = event.inst
        if inst is None:
            return False
        return bool(DEPLOY_HEAD_RE.match(gs.facts.effective_text(inst) or ''))

    def _other_deploy_rule(self, actions, event):
        """是否有**别的** deploy 规则接管这张卡的部署效果（互斥）。

        第 14 轮实测：`panzer_35t`「部署：若有友方步兵，获得 -1 行动花费。」同时被
        逐卡窄规则 `DeployInfantryDiscount` 与本通用执行器命中 ⇒ 减费被应用**两次**（−2）。
        这正是第 6 轮 `dispatch-mutex` 安全网预言过的形态「窄路＋plan 并存 → 计数 2」。
        修法：**窄路优先**——只要有别的 deploy 规则 `matches`，本执行器就让位（零状态改动）。
        """
        rules = getattr(actions, 'rules', None) or {}
        for rule in rules.get('deploy', []) or []:
            if rule is self:
                continue
            try:
                if rule.matches(actions.gs, event):
                    return type(rule).__name__
            except Exception:                                   # noqa: BLE001
                continue
        return None

    def apply(self, actions, event):
        inst = event.inst
        gs = actions.gs
        text = gs.facts.effective_text(inst) or ''
        card_type = gs.facts.get(inst.card_id).get('type')
        compiled = effect_lang.compile_effect(text, card_type)
        record = {'source': inst.inst, 'card_id': inst.card_id, 'template': None, 'result': None}
        owner_rule = self._other_deploy_rule(actions, event)
        if owner_rule is not None:
            record['result'] = {'ok': False, 'reason': '由逐卡规则接管（互斥让位）：%s' % owner_rule}
            record['dispatched_to'] = owner_rule
            produced = getattr(gs, 'deploy_triggers', None)
            if produced is None:
                produced = []
                gs.deploy_triggers = produced
            produced.append(record)
            gs.log.append(('deploy_effect_skipped', event.side, inst.inst, owner_rule))
            return ()
        # 轮 139（W-05）：`132nd_omsk`「部署：每有 1 个对战词条数不小于 2 的友方单位，获得一次 +1+1。」
        # —— 这是"按对战词条计数"的部署自增益，整句模板编译不出（compile 为 None），
        # 由 `effects_combat_keywords` 的部署计划在此派发（与 `plan_deploy` 族并列的第四种计划）。
        try:
            import effects_combat_keywords as _eck
            _kw_plan = _eck.plan_deploy_buff_by_keyword_count_units(text)
        except Exception:                                    # noqa: BLE001
            _kw_plan = None
        if _kw_plan is not None:
            _kw_applied = _eck.apply_deploy_buff_by_keyword_count_units(
                actions, inst.owner, inst)
            record['template'] = _kw_plan['template']
            record['result'] = _kw_applied
            produced = getattr(gs, 'deploy_triggers', None)
            if produced is None:
                produced = []
                gs.deploy_triggers = produced
            produced.append(record)
            gs.log.append(('deploy_effect_applied', event.side, inst.inst,
                           _kw_plan['template']))
            return ()
        # 轮 195：`44th_silesia`——与上面 buff 计划**对称**的「计数抽牌」计划（修半执行）。
        try:
            _draw_plan = _eck.plan_deploy_draw_by_keyword_count_units(text)
        except Exception:                                # noqa: BLE001
            _draw_plan = None
        if _draw_plan is not None:
            _draw_applied = _eck.apply_deploy_draw_by_keyword_count_units(
                actions, inst.owner, inst)
            record['template'] = _draw_plan['template']
            record['result'] = _draw_applied
            produced = getattr(gs, 'deploy_triggers', None)
            if produced is None:
                produced = []
                gs.deploy_triggers = produced
            produced.append(record)
            gs.log.append(('deploy_effect_applied', event.side, inst.inst,
                           _draw_plan['template']))
            return ()
        # 第 14 轮（条件槽 v1）：先把"能识别的盘面谓词条件"接成**真执行**，
        # 只有识别不了的才回到 fail-closed（见 condition_slot 的范围声明）。
        # goal 轮 89：先识别**已建模的部署条件形状**（条件即全部效果）
        _nc_plan = None
        _nc_applied = None
        try:
            import naval_condition_clause as _ncc_deploy
            _nc_plan = _ncc_deploy.plan_deploy(text)
            if _nc_plan is not None:
                _nc_applied = _ncc_deploy.apply_deploy(actions, inst.owner, text, inst)
        except Exception:                                    # noqa: BLE001
            _nc_plan = None
            _nc_applied = None
        conditional = None
        if _UNMODELED_COND_RE.search(text):
            import condition_slot
            conditional = condition_slot.plan_deploy_conditional(text, card_type)
        if conditional is not None:
            steps = list(conditional['main'])
            ok, basis = condition_slot.evaluate(conditional['condition'], gs.facts, gs,
                                                inst.owner, actions, actor=inst)
            executed = []
            main_result = condition_slot.run_steps(actions, inst.owner, steps, inst, executed) \
                if steps else {'ok': True, 'steps': []}
            consequent_result = None
            if ok:
                consequent_result = condition_slot.run_steps(
                    actions, inst.owner, conditional['consequent'], inst, executed)
            record['template'] = conditional['consequent'][0][0] if conditional['consequent'] else None
            record['condition'] = {'text': conditional['condition'].text,
                                   'basis': conditional['condition'].basis(),
                                   'verdict': ok, 'reading': basis,
                                   'kind': conditional['kind']}
            record['result'] = {'ok': bool(main_result.get('ok')) and
                                      (consequent_result is None or consequent_result.get('ok')),
                                'main': main_result, 'consequent': consequent_result,
                                'steps': executed}
        elif (lambda _t: _t is not None)(_nc_plan):
            # goal 轮 89：**部署侧"条件即全部效果"**（`1st_san_marco`：若卡组顶是海军牌，获得 +2+2 和闪击）
            record['template'] = 'deploy_naval_condition'
            record['result'] = {'ok': True,
                                'naval_deploy_condition': _nc_applied}
        elif _UNMODELED_COND_RE.search(text) and not (compiled or {}).get('condition_modeled'):
            # goal 轮 120：「条件**已建模**」的模板放行（与 `actions._CONDITION_AWARE_TEMPLATES` 同一先例）——
            # 模板自己声明 `condition_modeled=True` 并在 run 里求值（如 `hummel`／`list_regiment`
            # 的「若有友方坦克／若友方占领了前线，使 1 个敌方单位撤退」）；未声明的一律继续 fail-closed。
            # goal 轮 84：**协力条件分支**（`kings_african_rifles`）——在 fail-closed **之前**接管这一条形状：
            # 「选择手中的 1 张<类>。若其具有协力，+A+A，否则 +B+B 和协力。」
            _bond = None
            try:
                import bond_choice_clause as _bcc
                _bond = _bcc.apply(actions, inst.owner, text,
                                   (getattr(event, 'data', None) or {}).get('choice'))
            except Exception:                                # noqa: BLE001
                _bond = None
            if _bond:
                record['template'] = 'bond_choice_branch'
                record['result'] = {'ok': True, 'bond_branch': _bond}
            else:
                # fail-closed：含未建模条件（若/如果/否则）→ **零状态改动**并如实记录
                # （与 turn_flow／event_hooks／death_rules 同一口径；见 task-16 裁定）
                record['result'] = {'ok': False,
                                    'reason': '含未建模条件（若/如果/否则）→ fail-closed 不执行'}
        elif compiled is None:
            record['result'] = {'ok': False, 'reason': '部署效果未能编译（不猜）'}
        else:
            record['template'] = compiled['name']
            # goal 第 2 批：`b26_marauder`「友方非指向部署触发两次。」——该方在场且有来源、
            # 且本单位这句是**非指向**时，效果体结算两次（判据集中在 deploy_trigger_modifiers）。
            import deploy_trigger_modifiers
            # 轮 334：`petlyakov_pe2ft`「双方部署无法触发。」——任一方在场即屏蔽本部署效果。
            _pe2ft_source = deploy_trigger_modifiers.suppression_source(gs)
            if _pe2ft_source is not None:
                gs.log.append(('deploy_effect_suppressed', inst.owner, getattr(inst, 'inst', None),
                               _pe2ft_source))
                record['result'] = {'ok': False, 'blocked': 'petlyakov_pe2ft',
                                    'suppression_source': _pe2ft_source}
                record['template'] = 'suppressed_by_petlyakov'
                sources = None
                times = 0
            else:
                sources = deploy_trigger_modifiers.doubling_sources(gs, inst.owner)
                times = 2 if (sources and deploy_trigger_modifiers.is_non_targeted(compiled)) else 1
            if sources:
                record['doubling_sources'] = sources
                record['doubled'] = times == 2
            try:
                if not times:
                    raise _DeploySuppressed()
                # 第 16 轮：**自指实例约定**——形如 `buff_self_by_spent_cp`／`self_buff_scaled`
                # 的模板作用于"被部署的本单位"，它们声明 `self_instance: True`，
                # 由本执行器把卡本体当 target 传入（否则这些卡永远停在"该效果需要自身实例"）。
                kwargs = {}
                if compiled.get('self_instance'):
                    kwargs['target'] = inst
                # 第 24 轮：部署侧的**抉择**——选择随 `deploy` 事件传进来（`Actions.deploy(choice=…)`）。
                # 模板声明 `requires_choice` 而没有选择时，模板自身会如实拒绝（不半执行）。
                if compiled.get('requires_choice'):
                    # `Event` 把额外字段放在 `.data` 里（不是属性）——必须从 data 取，否则恒为 None
                    kwargs['choice'] = (getattr(event, 'data', None) or {}).get('choice')
                # 第 29 轮：部署侧的**自选目标**与**来源实例**
                #   · `requires_target`（且不属自指约定）：目标由玩家选，随 deploy 事件传来；
                #   · `requires_source`：来源＝**被部署的本单位**（「直到本单位离开战场」里的"本单位"）。
                data = getattr(event, 'data', None) or {}
                if compiled.get('player_target'):
                    kwargs['target'] = data.get('target')
                if compiled.get('requires_source'):
                    kwargs['source'] = inst
                results = []
                for _ in range(times):
                    results.append(compiled['run'](actions, inst.owner, **kwargs))
                record['result'] = results[0] if len(results) == 1 else {
                    'ok': all(row.get('ok') for row in results), 'times': len(results),
                    'runs': results, 'boundary': deploy_trigger_modifiers.BOUNDARY}
            except _DeploySuppressed:
                pass
            except Exception as exc:                      # 单个实例失败不影响部署流程
                record['result'] = {'ok': False,
                                    'error': '%s: %s' % (type(exc).__name__, exc)}
        # goal 轮 66：部署牌的**延迟指挥点损失**（「部署：下个友方回合开始时，失去 N 个指挥点。」）
        if isinstance(record.get('result'), dict) and record['result'].get('ok'):
            try:
                import delayed_destroy as _dd3
                _cp_plan2 = _dd3.plan_cp_loss(text)
                if _cp_plan2 is not None:
                    _entry2 = _dd3.schedule_cp_loss(actions, inst.owner, _cp_plan2['amount'])
                    record['delayed_cp_loss'] = {'amount': _entry2['amount'],
                                                 'scheduled_turn': _entry2['scheduled_turn']}
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 57：**额外句**（多句牌文里整段模板没认领的句子）——与指令路径同一执行器、
        # 同一允许清单（审计 `tools/analysis/multi_sentence_audit.py`）。
        if isinstance(record.get('result'), dict) and record['result'].get('ok'):
            import order_extra_sentences as _extra
            _entries = _extra.run_extras(actions, inst.card_id, inst.owner)
            if _entries:
                record['extra_sentences'] = _entries
        # goal 轮 67：部署牌的**延迟弃牌**（「部署：抽 1 张牌。下个友方回合结束时，将其弃掉。」）
        # 「其」＝**刚抽到的那张牌**（知识包 EN）。登记放在**额外句之后**。
        if isinstance(record.get('result'), dict) and record['result'].get('ok'):
            try:
                import delayed_destroy as _dd5
                if _dd5.plan_discard(text) is not None:
                    _drawn2 = list(record['result'].get('drawn') or [])
                    for _e2 in (record['result'].get('extra_sentences') or []):
                        _drawn2.extend(_e2.get('drawn') or [])
                    _entry4 = _dd5.schedule_discard(actions, inst.owner, _drawn2)
                    if _entry4 is not None:
                        record['delayed_discard'] = {'instances': _entry4['instances'],
                                                     'scheduled_turn': _entry4['scheduled_turn']}
            except Exception:                                # noqa: BLE001
                pass
        # goal 轮 73：**计数从句**（`maus` 每消灭 1 个 ⇒ 2 点伤害；`jet_prototype` 每有 1 张偶数花费 ⇒ -1 行动花费）
        if isinstance(record.get('result'), dict) and record['result'].get('ok'):
            try:
                import counted_clause as _cc
                _cc_out = _cc.apply(actions, inst.owner, text, record['result'],
                                    source_inst=inst)
                if _cc_out:
                    record['counted_clause'] = _cc_out
            except Exception:                                # noqa: BLE001
                pass
        produced = getattr(gs, 'deploy_triggers', None)
        if produced is None:
            produced = []
            gs.deploy_triggers = produced
        produced.append(record)
        gs.log.append(('deploy_effect', event.side, inst.inst, record['template']))
        return ()
