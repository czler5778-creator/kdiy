"""L1 机制执行器的机器接口（M4）：供 AI／程序查询"某牌组的某组合能不能循环、代价与断链点"。

这是 ITEM-0018 的目的所在——模拟器是 **AI 的工具**，不是给人看的报表。
所有输出都带规则来源；含未确认规则时显式标注。

示例：
    from interface import Simulator
    sim = Simulator()
    result = sim.run(deck={'cards': [...]}, loop_card_id='beriev_be4', max_iter=12)
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import CANNOT_RETREAT, Actions  # noqa: E402
from engines import detect, detect_action_cp, SLOT_ACTION_CP, SLOT_DEPLOY_RETREAT  # noqa: E402
from facts import HAND, CardFacts  # noqa: E402
from measure import run_action_loop, run_deploy_loop, state_fingerprint  # noqa: E402
from scenario import build_state, describe  # noqa: E402
from sources import collect_sources  # noqa: E402
from triggers import RuleRegistry, VARIANTS  # noqa: E402


class Simulator:
    def __init__(self, facts=None):
        self.facts = facts or CardFacts()

    def session(self, scenario, *, seed=0, mode='standard'):
        """返回机器动作会话；当前支持抉择指令、核准单位移动及回合推进。"""
        from match_session import SimulationSession
        return SimulationSession(scenario, facts=self.facts, seed=seed, mode=mode)

    # ── 只做材料判定，不执行 ────────────────────────────────
    def inspect(self, counts, kind=None):
        """识别可执行引擎。默认两类都查：部署-撤退循环／动作回蓝循环。"""
        found = []
        for engine in (detect(None, self.facts, counts), detect_action_cp(self.facts, counts)):
            if kind is None or engine['kind'] == kind:
                found.append(engine)
        if kind is not None:
            return found[0] if found else {'kind': kind, 'available': False, 'missing': [
                {'key': 'unknown', 'label': '未知引擎类型 %s' % kind, 'hint': '可用：%s／%s'
                 % (SLOT_DEPLOY_RETREAT, SLOT_ACTION_CP)}]}
        return found

    def inspect_one(self, counts, kind):
        return self.inspect(counts, kind=kind)

    # ── 执行 ────────────────────────────────────────────────
    def run(self, deck, loop_card_id, max_iter=12, side='self', put_on_field=True,
            protect_first=True, cp=12, variant='default', opponent_hq=20, units_on_field=None,
            garrison=0, hand_copies=None):
        """deck: {'cards': [{'card_id','count'}...]} 或 {card_id: count}

        返回结构化结论：能否循环、迭代次数、每轮代价与伤害、断链条件、规则来源与置信度。
        """
        counts = _normalize(deck)
        engines_found = self.inspect(counts)
        action_engine = next((e for e in engines_found
                              if e['kind'] == SLOT_ACTION_CP and loop_card_id in e['loop_card_ids']), None)
        if action_engine is not None:
            return self._run_action_loop(deck, counts, loop_card_id, action_engine,
                                         max_iter=max_iter, side=side,
                                         units_on_field=units_on_field, cp=cp,
                                         opponent_hq=opponent_hq, garrison=garrison)
        engine = next((e for e in engines_found if e['kind'] == SLOT_DEPLOY_RETREAT),
                      engines_found[0] if engines_found else {'kind': None, 'available': False,
                                                              'missing': []})
        if loop_card_id not in counts:
            return {'status': 'not_in_deck', 'verdict': '该牌不在此卡组中',
                    'engine': engine, 'scope': _scope()}
        if not engine['available'] and engine['kind'] == SLOT_DEPLOY_RETREAT:
            return {'status': 'engine_unavailable', 'verdict': engine['verdict'],
                    'engine': engine, 'missing': engine['missing'], 'scope': _scope(),
                    'note': '缺件时**不猜测**能否循环；请先补齐材料或改用其它引擎判定'}
        registry = RuleRegistry(variant=variant)
        # 场上：循环件 1 张（可被保护）＋ **离场收益牌**（否则撤退不产生伤害，结论会失真）
        payoff_ids = list(engine.get('payoff_card_ids') or [])
        on_field = ([loop_card_id] + payoff_ids)[:4] if put_on_field else []
        spec = {'self': {'slots': cp, 'cp': cp,
                         'hand': [(loop_card_id, hand_copies or counts[loop_card_id])],
                         'support': on_field}}
        if put_on_field and protect_first:
            spec['self']['protect'] = {0: [CANNOT_RETREAT]}
        gs = build_state(self.facts, spec)
        if opponent_hq != 20:
            gs.players['opp'].hq = opponent_hq
        actions = Actions(gs, registry.as_actions_rules(),
                         retreat_mode=registry.variant_cfg.get('retreat_mode', 'wiki'))
        summary = run_deploy_loop(actions, side, loop_card_id, max_iter=max_iter)
        detail = summary['iterations_detail']
        per_leave = _leave_damage(self.facts, engine.get('payoff_card_ids') or [])
        on_field_units = sum(1 for cell in gs.players[side].support if cell is not None)
        observed = {
            'first_iteration_cost': detail[0]['cost'] if detail else None,
            'all_zero_after_first': all(row['cost'] == 0 for row in detail[1:]) if len(detail) > 1 else None,
            'damage_per_leave': per_leave,
            'damage_per_iteration': sorted({row['retreats'] * per_leave
                                            for row in detail if row['retreats']}),
            'hq_damage': summary['hq_damage'],
            'stop_reason': summary['stop_reason'],
            'protected_stays_on_field': all(row['support_used'] == on_field_units
                                            for row in detail[1:]) if len(detail) > 1 else None,
            'on_field_units_baseline': on_field_units,
        }
        sources = collect_sources(registry.sources)
        return {
            'status': 'ok',
            'kind': engine['kind'],
            'verdict': _verdict(observed, counts),
            'observed': observed,
            'iterations': detail,
            'stop_reason': summary['stop_reason'],
            'engine': engine,
            'rule_sources': sources,
            'confidence': ('规则全部有来源' if sources['trustworthy']
                           else '含 %d 条未确认规则，结论须视为暂定' % sources['unconfirmed']),
            'variant': variant,
            'scope': _scope(),
        }


    # ── 第二类引擎：动作回蓝循环 ────────────────────────────
    def _run_action_loop(self, deck, counts, loop_card_id, engine, max_iter=12,
                         side='self', units_on_field=None, cp=12, opponent_hq=20, garrison=0):
        """虎王坦克式：先部署，再反复行动，看每轮净收益是否 ≥ 0。

        `garrison`：额外在场的德国单位数（放前线，避免受支援阵线 4 格限制）。
        可用 `units_on_field` 指定总规模（默认 1＋garrison）。
        """
        registry = RuleRegistry()
        # 场上：回蓝单位自己 ＋ 其余同国部队（数量影响回蓝量）
        allies = [cid for cid in counts if cid != loop_card_id
                  and self.facts.get(cid)['faction'] == 'Germany']
        want = units_on_field if units_on_field is not None else 1 + garrison
        extra = max(0, want - 1)
        # 填充单位：优先用卡组里其它德国单位；不够就重复回蓝单位本身（只作规模占位）
        pool = allies or [loop_card_id]
        fill_ids = [pool[k % len(pool)] for k in range(extra)]
        # 按容量分配：支援阵线 4 格（回蓝单位占第 1 格），其余放前线（5 格）
        support = ([loop_card_id] + fill_ids)[:4]
        frontline = fill_ids[len(support) - 1:][:5]
        spec = {'self': {'slots': cp, 'cp': cp,
                         'support': support, 'frontline': frontline}}
        gs = build_state(self.facts, spec)
        if opponent_hq != 20:
            gs.players['opp'].hq = opponent_hq
        actions = Actions(gs, registry.as_actions_rules(), retreat_mode='wiki')
        inst = gs.players[side].support[0]
        if inst is None or inst.card_id != loop_card_id:
            return {'status': 'setup_failed', 'verdict': '回蓝单位未在场（执行器无法开始）',
                    'engine': engine, 'scope': _scope()}
        summary = run_action_loop(actions, side, inst, max_iter=max_iter)
        rows = summary['iterations_detail']
        gains = sorted({row['cp_gain'] for row in rows})
        nets = summary['net_per_iteration']
        german = sum(1 for i in gs.players[side].units_on_board()
                     if self.facts.get(i.card_id)['faction'] == 'Germany')
        repeatable = bool(nets) and nets[0] >= 0
        observed = {
            'action_cost': rows[0]['action_cost'] if rows else None,
            'cp_gain_per_action': gains,
            'net_per_iteration': nets,
            'german_units_counted': german,
            'repeatable_within_turn': repeatable,
            'stop_reason': summary['stop_reason'],
            'deploy_cost': self.facts.get(loop_card_id)['cost'],
        }
        if repeatable:
            verdict = ('可反复行动：每轮行动费 %s、回蓝 %s（%s 个德国单位 ×2/个）→ 净 %+d，'
                       '**同回合内可继续**（只受回合时限约束）'
                       % (observed['action_cost'],
                          observed['cp_gain_per_action'][0] if gains else '?', german, nets[0]))
        else:
            verdict = ('行动**不划算**：每轮行动费 %s、回蓝 %s → 净 %s，'
                       '指挥点会逐轮减少，循环次数受指挥点约束'
                       % (observed['action_cost'],
                          observed['cp_gain_per_action'][0] if gains else '?', nets))
        return {
            'status': 'ok', 'kind': engine['kind'],
            'verdict': verdict,
            'observed': observed,
            'iterations': rows,
            'stop_reason': summary['stop_reason'],
            'engine': engine,
            'rule_sources': collect_sources(registry.sources),
            'confidence': ('规则全部有来源' if collect_sources(registry.sources)['trustworthy']
                           else '含未确认规则，结论须视为暂定'),
            'variant': 'default',
            'scope': _scope(),
        }

    def variants_scan(self, deck, loop_card_id, max_iter=12, **kwargs):
        """敏感性扫描：换判据口径重跑，报告**哪些观测会翻**。"""
        rows = []
        for name, variant in VARIANTS.items():
            result = self.run(deck, loop_card_id, max_iter=max_iter, variant=name, **kwargs)
            rows.append({'variant': name, 'variant_note': variant['note'],
                         'status': result['status'],
                         'observed': result.get('observed'),
                         'verdict': result.get('verdict')})
        baseline = next(r for r in rows if r['variant'] == 'default')
        flips = {}
        for row in rows:
            if row['variant'] == 'default' or row['observed'] is None or baseline['observed'] is None:
                continue
            for key, value in row['observed'].items():
                if baseline['observed'].get(key) != value:
                    flips.setdefault(row['variant'], []).append(
                        {'field': key, 'default': baseline['observed'].get(key), 'variant': value})
        return {'rows': rows, 'flips': flips,
                'stable': not flips,
                'scope': '敏感性扫描只改"判据口径"，不改牌文；翻动项表示结论对该判据敏感，'
                         '不得当作稳定结论'}


def _normalize(deck):
    if isinstance(deck, dict) and 'cards' in deck:
        return {row['card_id']: row['count'] for row in deck['cards']}
    if isinstance(deck, dict):
        return dict(deck)
    raise TypeError('deck 需要 {"cards": [...]} 或 {card_id: count}')


def _leave_damage(facts, payoff_card_ids):
    """离场收益牌每次触发对总部的伤害（读牌文，不写死）。"""
    import re
    best = 0
    for card_id in payoff_card_ids:
        text = facts.get(card_id)['effect']
        for value in re.findall(r'对敌方总部造成 *(\d+) *点伤害', text):
            best = max(best, int(value))
    return best


def _verdict(observed, counts):
    if observed['stop_reason'] == 'no_copy_in_hand':
        return '循环未能开始：手上没有可部署的同名件'
    if observed['first_iteration_cost'] is None:
        return '未产生任何迭代'
    per_round = observed['damage_per_iteration'][0] if observed['damage_per_iteration'] else '?'
    if observed['all_zero_after_first']:
        tail = ('已回到同一状态（真环，可无限重复，仅受回合时限约束）'
                if observed['stop_reason'] == 'loop'
                else '到安全阀（%s）仍在继续 → **未证明有限**' % observed['stop_reason'])
        return ('可重复循环：首轮 %s 费，此后 0 费；每轮 %s 点伤害；%s'
                % (observed['first_iteration_cost'], per_round, tail))
    return ('可重复但**每轮有代价**（首轮 %s 费、后续非 0），循环次数受指挥点约束'
            % observed['first_iteration_cost'])


def _scope():
    return ('机制级执行：状态迁移＋触发结算＋state hash 循环检测；'
            'MAX_ITER 是安全阀（不代表循环有限）；不产出胜率或强度，'
            '未建模牌文一律抛"不可判定"')
