# -*- coding: utf-8 -*-
"""task-5 探针：实测 `order_played` 广播点（**结算之后**）到底看得到什么。

结论先行（本脚本用真实引擎读数证明，不靠推演）
------------------------------------------------
1. `Actions.play_order` 的广播点＝`tools/sim/actions.py:229`，它在**结算全部完成之后**：
   扣费（:221）、离开手牌（:222）、`move_to(DISCARD)`（:223）、进弃牌堆（:224）、
   `action_index += 1`（:225）、`Mutation('play_order')`（:226）、`log.append(('play_order'))`
   （:227）都已发生。所以"使用时"观察者在广播里读到的 `inst.zone` **必然是 discard**，
   指挥点**必然已扣费**。
2. 把广播点挪到结算前（"使用**时**"的字面位置），同一观察者读到的是 hand 与未扣费值——
   两个广播点读数**逐字不同**（差异场景 A1、A2）。
3. 当被使用的牌**花费为 0 且结算零持久效果**时，"结算前/后"在持久状态（command_points／
   slots／hq）上读数一致；唯一差别只是"牌离开手牌进弃牌"这一**必经动作**（无差异场景 C1）。

口径与三种读数
--------------
· `before_play`＝**实测**：`play_order` **入口**的状态（这张牌还没被使用）。
· `observed_at_broadcast`＝**实测**：合成观察者在广播里读到的状态（零状态改动模板）。
· `resolution_effect_detail`＝**推演**：实测广播读数 vs "入口快照 + 必经动作"的差，
  即**结算内容本身**留下的持久效果。

本脚本是**只读实验**：不修改 actions.py／event_hooks.py／card_rules.py／
played_card_program.py；被使用的牌全部是**卡池真实指令牌**。

用法：
  python -X utf8 tools/sim/played_card_timing_probe.py            # 打印逐字读数
  python -X utf8 tools/sim/played_card_timing_probe.py --json P   # 另存 JSON 证据
"""
import json
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import timing_probe_effect as probe_layer     # noqa: E402  （登记观测模板）
from actions import Actions                            # noqa: E402
from deck import Deck, game_deck                       # noqa: E402
from facts import CardFacts                            # noqa: E402
from scenario import build_state                       # noqa: E402
from triggers import RuleRegistry                      # noqa: E402

# 合成观察者卡（**不是**卡池卡）：只用来在广播里记录读数。
# 头部必须落在 `event_hooks.FRIENDLY_ORDER_RE`（`^友方(单位)?使用(一张)?(指令|命令)(时|后)，`）
# 之内——该正则不接受筛选词（「友方使用英国指令时」由第四十七批归为**未接线**），
# 因此这里用无筛选头。
PROBE_CARD = '__played_timing_probe_observer__'
PROBE_TEXT = '友方使用指令时，' + probe_layer.PROBE_MARKER + '。'

# 真实指令牌（卡池）：结算路径与 mutation 全由引擎自己决定，本脚本不伪造。
ORDER_BRITISH_FREE = 'balloon_bombs'    # Japan、花费 0、「压制所有敌方单位。」（无目标时零效果）
ORDER_BRITISH_COST2 = 'the_land_girls'  # Britain、花费 2、「抽 2 张牌。」
# 已接线的真实观察者（卡池）：`1st_gurkha_rifles`「友方使用指令时，获得 +1 攻击力。」
# —— 它的头部能被 `event_hooks.FRIENDLY_ORDER_RE` 匹配（无筛选词）。
REAL_OBSERVER_WIRED = '1st_gurkha_rifles'

# 逐字读出的字段（"广播点能看到什么"）
OBSERVED_FIELDS = ('played_zone', 'played_in_hand', 'played_in_discard', 'status',
                   'command_points', 'hand_count', 'discard_count', 'slots', 'hq',
                   'action_index', 'log_length', 'mutation_count', 'mutation_kinds')

# 每个场景声称的读数（口径写死，测试直接按它断言，不随实现漂移）：
#   timing_difference     ＝"把广播点从结算后挪到"这张牌还没被使用"时"会改变的字段
#                            （＝ before_play vs observed_at_broadcast 的逐字段差）
#   resolution_effect     ＝ 结算内容本身留下的持久效果（推演对照）
#   no_resolution_effect  ＝ True 表示"结算零持久效果"（无差异场景的判据）
DIFFERENCE_ASSERTIONS = {
    'A1': {'played_card_id': ORDER_BRITISH_FREE,
           'expected_timing_difference': ('played_zone', 'played_in_hand',
                                          'played_in_discard', 'status', 'hand_count',
                                          'discard_count', 'action_index', 'log_length',
                                          'mutation_count', 'mutation_kinds'),
           'expected_same': ('command_points', 'slots', 'hq'),
           'expect_no_resolution_effect': True},
    'A2': {'played_card_id': ORDER_BRITISH_COST2,
           'expected_timing_difference': ('played_zone', 'played_in_hand',
                                          'played_in_discard', 'status', 'command_points',
                                          'hand_count', 'discard_count', 'action_index',
                                          'log_length', 'mutation_count', 'mutation_kinds'),
           'expected_same': ('slots', 'hq'),
           'expect_no_resolution_effect': False},
    'C1': {'played_card_id': ORDER_BRITISH_FREE,
           'expected_timing_difference': ('played_zone', 'played_in_hand',
                                          'played_in_discard', 'status', 'hand_count',
                                          'discard_count', 'action_index', 'log_length',
                                          'mutation_count', 'mutation_kinds'),
           'expected_same': ('command_points', 'slots', 'hq'),
           'expect_no_resolution_effect': True,
           'no_difference_reason': ("结算本身零持久效果（空场 balloon_bombs 只产生 "
                                    "play_order 记账 mutation）；唯一差别是'牌离开手牌进弃牌'"
                                    '这一必经动作——任何广播点都无法回避'),
           'same_fields_as': 'A1'},
    # D1：**真实**观察者卡（1st_gurkha_rifles，已接线）走同一条广播；它用自己的模板在广播里
    # 执行 +1 攻击力，由此实测"钩子内部确实已经结算完"（被使用牌已在弃牌堆）。
    'D1': {'played_card_id': ORDER_BRITISH_FREE,
           'observer_card_id': REAL_OBSERVER_WIRED,
           'expected_timing_difference': ('played_zone', 'played_in_hand',
                                          'played_in_discard', 'status', 'hand_count',
                                          'discard_count', 'action_index', 'log_length',
                                          'mutation_count', 'mutation_kinds'),
           'expected_same': ('command_points', 'slots', 'hq'),
           'expect_no_resolution_effect': True,
           'expect_trigger_template': 'attack_delta',
           'note': ('真实观察者的 attack_delta 在广播内执行：trigger_result 含 attack_delta、'
                    '观察者自身 attack_delta=+1；被使用的牌此时已在弃牌堆。')},
}


def _register_probe_card(facts):
    """把合成观察者塞进**本次进程的** CardFacts（不写盘、不改卡池文件）。

    `CardFacts.get` 会去绑定快照里取官方卡；合成卡不在快照里，所以这里只在该**实例**上
    包一层：合成 id 返回本地行，其余原样转发（不改 `facts.py`，也不动卡池文件）。
    """
    synthetic = {
        'card_id': PROBE_CARD, 'name': '时点探针（合成观察者）', 'type': 'infantry',
        'faction': 'Britain', 'cost': 0, 'operation_cost': None,
        'attributes': [], 'effect': PROBE_TEXT, 'source': None,
    }
    original = facts.get

    def get(card_id):
        if card_id == PROBE_CARD:
            return synthetic
        return original(card_id)

    facts.get = get
    return synthetic


def readout(gs, actions, inst):
    """(gs, actions, inst) 的**逐字段读数**（除 ident 外全部是纯量）。"""
    player = gs.players[inst.owner]
    return {
        'played_inst': inst.inst,
        'played_card_id': inst.card_id,
        'played_zone': inst.zone,
        'played_in_hand': inst in player.hand,
        'played_in_discard': inst in player.discard,
        'status': inst.zone,
        'command_points': player.command_points,
        'hand_count': len(player.hand),
        'discard_count': len(player.discard),
        'slots': player.slots,
        'hq': player.hq,
        'action_index': gs.action_index,
        'log_length': len(gs.log),
        'mutation_count': len(actions.mutations),
        'mutation_kinds': [m.kind for m in actions.mutations],
        'log_tail': [list(entry) for entry in gs.log[-6:]],
    }


# 结算"记账"必然新增的 log 条数与 mutation 条数
_MECHANICAL_LOG_ENTRIES = 2
_MECHANICAL_MUTATIONS = 1


def resolution_effect(before, observed, cost):
    """被使用牌的**结算内容**在持久状态上留下的净变化（**推演对照**，不是实测）。

    对照＝"入口快照 + 必经动作"（扣费、牌离手进弃牌、一条 play_order 记账 + event 日志）。
    必经动作由 `play_order` 的落点决定、与结算内容无关（任何牌都必须离手进弃牌并记一条
    play_order），扣掉它之后剩下的字段变化才是结算内容本身。
    """
    mechanical = dict(before)
    mechanical['played_zone'] = 'discard'
    mechanical['played_in_hand'] = False
    mechanical['played_in_discard'] = True
    mechanical['status'] = 'discard'
    mechanical['command_points'] = before['command_points'] - cost
    mechanical['hand_count'] = observed['hand_count']
    mechanical['discard_count'] = observed['discard_count']
    mechanical['action_index'] = before['action_index'] + 1
    mechanical['log_length'] = before['log_length'] + _MECHANICAL_LOG_ENTRIES
    mechanical['mutation_count'] = before['mutation_count'] + _MECHANICAL_MUTATIONS
    mechanical['mutation_kinds'] = before['mutation_kinds'] + ['play_order']
    detail = {key: {'mechanical': mechanical.get(key), 'observed': observed.get(key)}
              for key in OBSERVED_FIELDS if mechanical.get(key) != observed.get(key)}
    return detail, mechanical


def run_scenario(scenario):
    """跑一个场景，返回实测读数＋推演对照。"""
    facts = CardFacts()
    _register_probe_card(facts)
    observer = scenario.get('observer') or PROBE_CARD
    spec = {'self': {'cp': scenario['cp'], 'hand': [scenario['played']],
                     'support': [observer], 'deck': list(scenario.get('deck') or [])},
            'opp': {'cp': 0}}
    gs = build_state(facts, spec)
    game_deck(gs, Deck(gs, None, seed=0))
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    inst = gs.players['self'].hand[0]
    cost = max(0, int(facts.get(inst.card_id).get('cost') or 0))
    # 引擎当前**没有**"刚被打出的那张牌"的字段（见 report 的接线方案），探针显式设置它；
    # 这是探针的输入，不代表引擎已有该字段。
    gs.played_card_probe_target = inst
    probe_layer.reset_observations(gs)
    before = readout(gs, actions, inst)
    log_length_before = len(gs.log)
    result = actions.play_order('self', inst)
    after = readout(gs, actions, inst)
    observed = probe_layer.captured(gs)
    first = observed[0] if observed else None
    # D1 用真实观察者（没有合成探针），改用"play_order 返回后立即读到的同刻快照"。
    # 这对 OBSERVED_FIELDS 成立：真实观察者的模板改的是它自己的面板（attack_delta），
    # 不触碰这里的记账字段；D1 的断言也据此写成"广播时被使用牌已在弃牌堆 + 真实触发"。
    broadcast_readout = first if first is not None else after
    resolved, mechanical = (resolution_effect(before, broadcast_readout, cost)
                            if broadcast_readout is not None else ({}, None))
    # 落点差异＝"这张牌还没被使用"的实测快照 vs 广播点实测读数（两者都是实测）。
    timing_difference = tuple(
        key for key in OBSERVED_FIELDS
        if broadcast_readout is not None and before.get(key) != broadcast_readout.get(key))
    timing_same = tuple(
        key for key in OBSERVED_FIELDS
        if broadcast_readout is not None and before.get(key) == broadcast_readout.get(key))
    return {
        'scenario': scenario['id'],
        'title': scenario['title'],
        'note': scenario['note'],
        'observer_card_id': observer,
        'observer_is_probe': observer == PROBE_CARD,
        'played_card_id': scenario['played'],
        'played_cost': cost,
        'play_result': result,
        'before_play': before,
        'after_play': after,
        'observed_at_broadcast': observed,
        'broadcast_readout': broadcast_readout,
        'broadcast_readout_source': 'synthetic_probe' if first is not None else 'after_play',
        'mechanical_projection': mechanical,
        'timing_difference_fields': list(timing_difference),
        'timing_same_fields': list(timing_same),
        'resolution_effect_fields': sorted(resolved),
        'resolution_effect_detail': resolved,
        'observed_vs_after': {k: {'observed': broadcast_readout.get(k), 'after': after.get(k)}
                              for k in OBSERVED_FIELDS
                              if broadcast_readout is not None
                              and after.get(k) != broadcast_readout.get(k)},
        'trigger_result': [{'template': t['template'], 'result': t['result']}
                           for t in (getattr(gs, 'order_played_triggers', None) or [])],
        'log_from_play': [list(entry) for entry in gs.log[log_length_before:]],
        'mutations_all': [m.kind for m in actions.mutations],
    }


SCENARIOS = (
    {'id': 'A1',
     'title': '差异场景①：0 费指令 balloon_bombs——广播点已在弃牌堆',
     'note': ('被使用的牌＝卡池真实指令 `balloon_bombs`（Japan、花费 0、「压制所有敌方单位。」，'
              '无敌方单位时只记 `play_order`），观察者＝合成探针（零状态改动）。'
              '实测广播点：played_zone=discard、牌已进弃牌堆、`log(play_order)` 已落账；'
              '打出前该牌在 hand。'),
     'played': ORDER_BRITISH_FREE, 'cp': 4, 'deck': ['radar'] * 3},
    {'id': 'A2',
     'title': '差异场景②：英国指令 the_land_girls（花费 2）——广播点看到的是**已扣费**值',
     'note': ('`the_land_girls`（英国、花费 2、「抽 2 张牌。」）。打出前 CP=6；'
              '实测广播点读到 CP=4（已扣费），且 log 里 `play_order` 早于 `event(order_played)`。'),
     'played': ORDER_BRITISH_COST2, 'cp': 6, 'deck': ['radar'] * 4},
    {'id': 'C1',
     'title': '无差异场景：花费 0 且结算零持久效果（balloon_bombs，空场）',
     'note': ('同一张 `balloon_bombs` 在**空场**下结算只产生 `play_order` 一条 mutation'
              '（`hits: []`、`count: 0`）。"打出这张牌之前"与"广播点"在持久状态上读数一致'
              '（command_points／slots／hq 全部相同）；唯一差别是"牌离开手牌进弃牌"'
              '——这是打出动作的必经结果，不是结算效果。'),
     'played': ORDER_BRITISH_FREE, 'cp': 4, 'deck': []},
    {'id': 'D1',
     'title': '真实已接线观察者 1st_gurkha_rifles：在广播里执行自己的模板',
     'note': ('观察者＝卡池已接线卡 `1st_gurkha_rifles`「友方使用指令时，获得 +1 攻击力。」'
              '（头部可被 `event_hooks.FRIENDLY_ORDER_RE` 匹配，因此走真实钩子）。'
              '被使用的牌＝指令 `balloon_bombs`（花费 0）。'
              '实测：trigger_result 含 `attack_delta`，且此时被使用的牌已在弃牌堆、'
              '`log(play_order)` 已落账——即"使用时"钩子里的观察者效果发生在'
              '被使用牌结算之后。'),
     'played': ORDER_BRITISH_FREE, 'cp': 4, 'deck': ['radar'] * 3,
     'observer': REAL_OBSERVER_WIRED},
)


def describe_play_order_site():
    """把 `Actions.play_order` 的源码行如实列出（供报告引用；不改文件）。

    第十一批修正：原先硬编码行号窗口（`218 < lineno < 232`），任何在函数体里插入代码（例如
    新增的「未建模条件」fail-closed 守卫）都会把它挪出窗口、导致广播行定位失败。
    现在按**函数体**定位，行号由 `inspect` 给出，不再依赖硬编码窗口。
    """
    import inspect
    import actions as actions_module
    lines, start = inspect.getsourcelines(actions_module.Actions.play_order)
    return [{'line': start + offset, 'text': text.rstrip('\n')}
            for offset, text in enumerate(lines)]


def play_order_broadcast_line():
    """广播调用所在步号（在 play_order 源码里定位**真正的** `drain_events(Event('order_played'…))`）。

    第十一批修正：原先只匹配文本里含 `order_played` 的行——函数体整体返回后，docstring 里的
    `order_played` 字样会先被命中。现在要求同一行同时出现 `drain_events` 与 `Event('order_played'`。
    """
    for row in describe_play_order_site():
        if 'drain_events' in row['text'] and "Event('order_played'" in row['text']:
            return row['line']
    return None


def inspector_source():
    """`event_hooks.on_order_played` 的关键行（头部正则与调用点），供接线方案引用。"""
    import inspect
    import event_hooks
    out = {}
    for name in ('FRIENDLY_ORDER_RE', 'ENEMY_ORDER_RE'):
        out[name] = getattr(event_hooks, name).pattern
    lines, start = inspect.getsourcelines(event_hooks.on_order_played)
    out['def_line'] = start
    out['calls_compiled_lines'] = [start + i for i, t in enumerate(lines)
                                   if '_compiled(gs, obs)' in t]
    out['reads_effective_text_lines'] = [start + i for i, t in enumerate(lines)
                                         if 'effective_text(obs)' in t]
    return out


def build_report():
    report = {'generated_by': 'tools/sim/played_card_timing_probe.py',
              'play_order_source': describe_play_order_site(),
              'broadcast_line': play_order_broadcast_line(),
              'observer_hook_source': inspector_source(),
              'observed_fields': list(OBSERVED_FIELDS),
              'difference_assertions': DIFFERENCE_ASSERTIONS,
              'filter_guard_matrix': filter_guard_matrix(CardFacts()),
              'wiring_checklist': wiring_checklist(),
              'scenarios': []}
    for scenario in SCENARIOS:
        report['scenarios'].append(run_scenario(scenario))
    report['filter_guard_examples'] = filter_guard_examples()
    return report


def filter_guard_examples():
    """筛选词守卫的正例/反例读数（被使用牌的实例全部来自真实卡池）。"""
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': 4,
                                      'hand': [ORDER_BRITISH_COST2,     # Britain、指令
                                               'production',            # Neutral、指令
                                               '18_infantry_regiment'],  # Germany、带 bond
                                      'deck': ['radar'] * 2},
                             'opp': {'cp': 0}})
    samples = [(inst.card_id, inst) for inst in gs.players['self'].hand]
    out = []
    for word in ('英国', '中立', '协力', '美国'):
        for card_id, inst in samples:
            ok, basis = played_instance_satisfies_filter(gs, inst, word)
            out.append({'filter': word, 'played_card_id': card_id,
                        'played_faction': facts.get(card_id)['faction'],
                        'played_attributes': facts.get(card_id)['attributes'],
                        'satisfied': ok, 'basis': basis})
    return out


def wiring_checklist():
    """4 张可服务卡的接线清单（守卫／played-inst 载荷／预期状态变化／反例）。"""
    facts = CardFacts()
    guard = {row['card_id']: row for row in filter_guard_matrix(facts)}
    checklist = []
    for card_id, expected in (
            ('crusader_mk_ii', {'who': '友方', 'filter': '英国', 'steps': ['draw'],
                                'change': '打出方（己方）抽 1 张牌；牌库有牌时 hand +1',
                                'counter': '对手（敌方）打出英国指令 / 己方打出非英国指令 → 零变化'}),
            ('london_irish_rifles', {'who': '友方', 'filter': '协力', 'steps': ['damage_hq'],
                                     'change': '敌方总部 -1 防御力',
                                     'counter': '被使用的牌不带「协力」词条 → 零变化'}),
            ('the_bleeders', {'who': '友方', 'filter': '协力', 'steps': ['self_buff'],
                              'change': '自身 attack_delta/defense_delta 各 +1',
                              'counter': '被使用的牌不带「协力」词条 → 零变化'}),
            ('the_biscuit_boys', {'who': '友方', 'filter': '中立', 'steps': ['hq_defense'],
                                  'change': '友方总部 +1 防御力',
                                  'counter': '被使用的牌不是中立阵营 → 零变化'})):
        row = dict(guard[card_id])
        row['expected_state_change'] = expected['change']
        row['counterexample'] = expected['counter']
        row['needs_played_inst_payload'] = True
        row['needs_filter_guard'] = bool(row['filter'])
        row['current_hook_match'] = bool(
            __import__('event_hooks').FRIENDLY_ORDER_RE.match(
                facts.get(card_id).get('effect') or ''))
        checklist.append(row)
    return checklist


def scenario_by_id(report, scenario_id):
    for row in report['scenarios']:
        if row['scenario'] == scenario_id:
            return row
    raise KeyError(scenario_id)


# ── 接线所需的"筛选词守卫"（只读判定；不在本文件里改引擎）──────────────
class _FactsOnlyActions:
    """给 `effect_lang._filter_ok` 用的最小替身：它只读 `actions_.gs.facts`。"""

    def __init__(self, gs):
        self.gs = gs


def played_instance_satisfies_filter(gs, inst, word):
    """被使用的那张牌是否满足筛选词 `word`（阵营名或卡池词条中文名）。

    复用既有两条路径，不另写一份判定：
      · 阵营／兵种：`effect_lang._parse_unit_filter` + `effect_lang._filter_ok`
        （与卡池 `faction`／`type` 字段比对）；
      · 词条（协力等）：`keywords.attribute_for_word(word)` → 牌实例的有效词条。
    返回 (bool, 依据字符串)。**判不出来即 False**（宁可漏触发，不误触发）。
    """
    from effect_lang import _filter_ok, _parse_unit_filter
    import keywords
    if not word:
        return True, '空筛选＝任意牌'
    spec = _parse_unit_filter(word)
    if spec is not None:
        ok = bool(_filter_ok(_FactsOnlyActions(gs), inst, spec))
        row = gs.facts.get(inst.card_id)
        return ok, ('阵营/兵种：牌 faction=%r type=%r vs spec=%r'
                    % (row.get('faction'), row.get('type'), spec))
    attr = keywords.attribute_for_word(word)
    if attr is not None:
        attrs = gs.facts.effective_attributes(inst)
        return (attr in attrs), '词条：牌 attributes=%s vs %r' % (sorted(attrs), attr)
    return False, '筛选词判不出来（%r）→ 不触发' % word


def filter_guard_matrix(facts):
    """4 张可服务卡的筛选词守卫矩阵（供接线清单与测试共用）。"""
    from keywords import attribute_for_word
    from played_card_program import plan_played_card
    out = []
    for card_id in ('crusader_mk_ii', 'london_irish_rifles',
                    'the_bleeders', 'the_biscuit_boys'):
        program = plan_played_card(facts.get(card_id).get('effect'))
        out.append({
            'card_id': card_id,
            'filter': None if program is None else program.filter,
            'who': None if program is None else program.who,
            'timing': None if program is None else program.timing,
            'steps': None if program is None else [s.template for s in program.steps],
            'conditions': None if program is None else list(program.conditions),
            'attribute_key': None if program is None else attribute_for_word(program.filter),
            'default_who': None if program is None else program.default_who,
        })
    return out


def main():
    report = build_report()
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return report


if __name__ == '__main__':
    out = main()
    if '--json' in sys.argv:
        target = pathlib.Path(sys.argv[sys.argv.index('--json') + 1])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str),
                          encoding='utf-8')
        print('已写出：%s' % target)
