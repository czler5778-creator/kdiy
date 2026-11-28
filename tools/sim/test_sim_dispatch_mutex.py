# -*- coding: utf-8 -*-
"""派发互斥安全网：**逐卡触发计数**（ITEM-0091 / task-10）。

用途：Lead 准备把攻击事件头接上（`attacked` / `attacked_by_self`）。引擎里已经有四条
"按模板名直查"的攻击窄路（`event_hooks.on_unit_attacks` / `on_unit_attacked` /
`on_friendly_unit_attacked` / `on_unit_killed`，由 `combat.attack` 在固定四点调用）。
若新接线**叠加**在窄路上而不退掉它，同一张卡的同一能力会在一次攻击里结算两次——
`event_hooks.py:125-128` 记录过同类事故（触发 28 != 24 被迫撤下）。

本测试构造真实攻击场景、逐卡数**执行次数**，把"每次攻击恰好一次"钉住：
  · 不变量一：任何卡的执行次数 **≤ 1**（互斥，这是安全网本体）；
  · 不变量二：今天确实在结算的那批卡必须 **== 1**（防"计数机制悄悄失效"导致 0==0 假通过）；
  · 不变量三：条件未建模被拒的卡必须 **== 0**（fail-closed 语义不得被顺手放开）；
  · 自证：故意制造"双派发"，断言本测试**确实会读到 2**（证明网能红，不是空转）。

「执行次数」的测量方式：包装 `effect_lang.compile_effect` 返回的 `run`，统计**调用**
（不是编译）。所有经 `compile_effect` 的派发路径都会经过这里——event_hooks 四条窄路、
`event_program.execute_program`、`act_effects` 等；并对 `sys.modules` 里**已直接绑定**
该函数的模块一起打补丁（如 `death_clause` / `match_session`），补丁在退出时还原。

写域：本文件只新增；不改任何既有文件。证据落
`artifacts/sim/dispatch-mutex-20261008/`（可用 KARDS_SIM_EVIDENCE_DIR 覆盖）。
跑：python -X utf8 tools/sim/test_sim_dispatch_mutex.py
"""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang                                                        # noqa: E402
import event_hooks                                                        # noqa: E402
from actions import Actions                                              # noqa: E402
from combat import Combat                                                # noqa: E402
from facts import CardFacts                                              # noqa: E402
from scenario import build_state                                         # noqa: E402
from triggers import RuleRegistry                                        # noqa: E402

import attack_program                                                    # noqa: E402

EVIDENCE_DIR = pathlib.Path(
    os.environ.get('KARDS_SIM_EVIDENCE_DIR', 'artifacts/sim/dispatch-mutex-20261008'))

_ORIG_COMPILE = effect_lang.compile_effect

# 四条既有攻击窄路（引用 event_hooks 的**实际正则对象**，不复制字面量 → 不会漂移）
NARROW_REGEXES = (
    ('ATTACK_CLAUSE', event_hooks.ATTACK_CLAUSE_RE),
    ('ATTACK_AFTER', event_hooks.ATTACK_AFTER_RE),
    ('FRIENDLY_ATTACKED', event_hooks.FRIENDLY_ATTACKED_RE),
    ('KILL_CLAUSE', event_hooks.KILL_CLAUSE_RE),
)
# 四条窄路各自的触发记录列表（event_hooks 会在派发时追加）
RECORD_LISTS = ('attack_clause_triggers', 'attack_after_triggers',
                'friendly_attacked_triggers', 'kill_clause_triggers')

# `event_program.execute_program` **今天已实现**的守卫（用于红队模拟 Lead 的 plan 派发；
# 新守卫尚未实现，红队只保留既有守卫）。漂移由 test_event_program_guards_unchanged 钉住。
EVENT_PROGRAM_GUARDS = frozenset({
    'source_on_board', 'source_owner', 'source_actor', 'actor_owner', 'actor_on_board',
    'paid_cost', 'positive_damage', 'actor_friendly', 'actor_enemy', 'actor_other_friendly',
    'actor_matches_filter', 'source_own_turn_end', 'source_enemy_turn_end', 'turn_end_any',
})

# ── 角色 → 场景 ────────────────────────────────────────────────
ROLE_BY_WHO = {
    'self_attacker': 'attacker',                        # 该卡发起攻击
    'self_defender': 'target',                          # 该卡是被攻击/被指向的目标
    'observer_enemy_attacker': 'observer_defender_side',  # 该卡观察"敌方单位攻击"
    'observer_friendly_attacker': 'observer_attacker_side',
    'observer_friendly_defender': 'observer_defender_side',
}

# ── 金丝雀：每条窄路各留 1~2 张"今天确实在结算"的卡 ──────────────
# 它们的执行次数必须**恰好 1**。作用是防"计数机制悄悄失效"（全 0 时的假通过）。
# 只钉这 8 张（覆盖四条窄路＋两种攻击相位），**不写死完整"已接线"集合**——
# 完整集合一律用运行时读数（见 evidence 里的 runtime_firing_set），
# 以遵守 Lead 的口径："引用已接线卡集合请用运行时读数，不要写死旧数字"。
CANARIES = {
    'f6f3_hellcat': 'ATTACK_CLAUSE（本单位攻击时）',
    'a36_apache': 'ATTACK_CLAUSE（本单位攻击时，群体增益）',
    'heinkel_he_115': 'ATTACK_AFTER（本单位攻击后）',
    'heinkel_he_111': 'ATTACK_AFTER（本单位攻击后）',
    'ki30_ann': 'ATTACK_CLAUSE（本单位攻击时，打总部）',
        'entanglement': 'FRIENDLY_ATTACKED（观察者效果会改动阵线）',
    '7_schtzen': 'KILL_CLAUSE（本单位攻击并消灭时）',
}
# 运行时非空性下界（今天 max==1 的卡实测 18 张；下界留余量）
MIN_FIRING_CARDS = 15
# 条件未建模 → 引擎 **fail-closed 拒绝**（牌文含「若」）。这属于有意拒绝，不得悄悄变成 1。
CONDITION_GATED = ('stubborn_defense',)
# task-8 清单（运行时读取；不在则跳过相关断言）。用于回答"19 张现在各触发几次"。
TASK8_INVENTORY = pathlib.Path('artifacts/sim/attack-heads-20261008/inventory.json')


def task8_double_fire_risk():
    """从 task-8 的 artifact **运行时**读出 19 张双触发风险卡（不写死）。"""
    if not TASK8_INVENTORY.exists():
        return None
    payload = json.loads(TASK8_INVENTORY.read_text(encoding='utf-8'))
    rows = payload.get('narrow_path_collision', {}).get('double_fire_risk', [])
    return sorted(row['card_id'] for row in rows)


def _norm(text):
    return (text or '').replace('\r', '').strip()


def narrow_hits(text):
    """该牌文命中哪几条既有攻击窄路（按正则）。"""
    stripped = (text or '').strip()
    return tuple(label for label, pattern in NARROW_REGEXES if pattern.match(stripped))


class ExecutionCounter:
    """包装 `compile_effect` 返回的 `run`，统计**执行**次数（不是编译次数）。

    **必须同时认两种编译文本**（实测踩到的坑）：
      · 既有四条窄路编译的是**整卡牌文**（`gs.facts.effective_text(inst)`）；
      · Lead 的 plan 派发走 `event_program.execute_program`，它编译的是 **`step.body`（子句）**。
    只按整卡文本匹配会**漏计 plan 派发**，安全网就会放过"窄路＋plan 叠加"这一正是要抓的形态。
    因此 `acceptable` 同时收整卡文本与 `plan_attack_event(text)` 的每个 step.body。

    `duplicate=n` 仅供自证测试使用：让每次执行真的跑 n 次，用来证明"网能读到 2"。
    """

    def __init__(self, wanted_text, duplicate=1, extra_texts=()):
        self.wanted = _norm(wanted_text)
        self.acceptable = {self.wanted} | {_norm(t) for t in extra_texts if _norm(t)}
        self.duplicate = duplicate
        self.executions = []
        self.patched_modules = []

    def __enter__(self):
        counter = self

        def patched(text, card_type=None):
            compiled = _ORIG_COMPILE(text, card_type)
            if compiled is None or not callable(compiled.get('run')):
                return compiled
            if _norm(text) not in counter.acceptable:
                return compiled
            inner = compiled['run']

            def run(*args, **kwargs):
                results = []
                for _ in range(counter.duplicate):
                    counter.executions.append({'card_type': card_type, 'text': _norm(text)})
                    results.append(inner(*args, **kwargs))
                return results[-1]

            out = dict(compiled)
            out['run'] = run
            return out

        # 覆盖所有**已直接绑定** compile_effect 的模块（module 属性访问的天然被覆盖）
        for name, module in list(sys.modules.items()):
            if module is None:
                continue
            if getattr(module, 'compile_effect', None) is _ORIG_COMPILE:
                setattr(module, 'compile_effect', patched)
                counter.patched_modules.append(name)
        assert 'effect_lang' in counter.patched_modules, '补丁没装到 effect_lang 上'
        return self

    def __exit__(self, *exc):
        for name in self.patched_modules:
            setattr(sys.modules[name], 'compile_effect', _ORIG_COMPILE)
        return False


# ── 无副作用靶子/打手卡（自身牌文不触发任何窄路、也编译不出模板）──────
def _inert_unit(facts, types):
    for cid in sorted(facts.catalog.cards):
        row = facts.get(cid)
        if row.get('type') not in types:
            continue
        text = _norm(row.get('effect'))
        if not text or narrow_hits(text):
            continue
        if effect_lang.compile_effect(text, row.get('type')) is not None:
            continue
        if type(row.get('operation_cost')) is not int:
            continue
        if '部署' in text or '：' in text:
            continue
        return cid
    return None


class Scenario:
    """一次攻击的可复现构造（4 格阵线，避免"相邻守护"误挡）。"""

    def __init__(self, gs, actions, combat, attacker, target, wanted_text, face=False):
        self.gs = gs
        self.actions = actions
        self.combat = combat
        self.attacker = attacker
        self.target = target
        self.wanted_text = wanted_text
        self.face = face


def role_for(card_id, text, facts):
    """该卡在本族里的角色（优先用 attack_program 的头表，其次用窄路口径）。"""
    matched = attack_program.match_head(text)
    if matched:
        return ROLE_BY_WHO.get(matched[3], 'attacker'), matched[0]
    if attack_program._KILL_HEAD_RE.match(text):
        return 'attacker_kill', 'kill_compound'
    hits = narrow_hits(text)
    if 'KILL_CLAUSE' in hits:
        return 'attacker_kill', 'kill_compound'
    if 'FRIENDLY_ATTACKED' in hits:
        return 'observer_defender_side', 'narrow_only'
    if 'ATTACK_CLAUSE' in hits or 'ATTACK_AFTER' in hits:
        return 'attacker', 'narrow_only'
    return None, None


def build_scenario(card_id, role, facts, ground, air, mode='unit'):
    """构造真实攻击场景；返回 Scenario 或 (None, 原因)。

    `mode`：攻击方角色专用——`'unit'` 打单位、`'face'` 打敌方总部。
    两种都要测，因为 `combat.attack` 的 face 分支与打单位分支**各有一次**
    `on_unit_attacked` 调用（`combat.py:110` / `:176`，见该文件第 108-109 行的历史缺陷注释），
    任何一处被重复接线都会表现为双触发。
    """
    row = facts.get(card_id)
    text = _norm(row.get('effect'))
    if role in ('attacker', 'attacker_kill'):
        if type(row.get('operation_cost')) is not int:
            return None, 'no_operation_cost（Combat.attack→Actions.act 会抛 Undecidable）'
        target_list = [ground, None, None, None]
        spec = {'self': {'slots': 12, 'cp': 30, 'support': [card_id, None, None, None]},
                'opp': {'slots': 12, 'cp': 30, 'support': target_list}}
    elif role == 'target':
        attacker_card = air if row.get('type') in ('fighter', 'bomber') else ground
        spec = {'self': {'slots': 12, 'cp': 30, 'support': [attacker_card, None, None, None]},
                'opp': {'slots': 12, 'cp': 30, 'support': [card_id, None, None, None]}}
    elif role == 'observer_defender_side':
        # 观察者与被攻击单位都放受击方，且**互不相邻**：观察者的效果可能往支援阵线里
        # 塞一个带「守护」的单位（如 entanglement 的“卫戍”），若塞在靶子旁边，
        # 随后的 `targeting.can_target`（在观察者派发之后才跑）会拒绝这次攻击。
        attacker_card = air if row.get('type') in ('fighter', 'bomber') else ground
        spec = {'self': {'slots': 12, 'cp': 30, 'support': [attacker_card, None, None, None]},
                'opp': {'slots': 12, 'cp': 30, 'support': [card_id, None, None, ground]}}
    elif role == 'observer_attacker_side':
        spec = {'self': {'slots': 12, 'cp': 30, 'support': [ground, card_id, None, None]},
                'opp': {'slots': 12, 'cp': 30, 'support': [ground, None, None, None]}}
    else:
        return None, 'unknown_role:%s' % role

    gs = build_state(facts, spec)
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    combat = Combat(actions)
    if role in ('attacker', 'attacker_kill'):
        attacker = gs.players['self'].units_on_board()[0]
        target = gs.players['opp'].units_on_board()[0]
    elif role == 'target':
        attacker = gs.players['self'].units_on_board()[0]
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == card_id)
    elif role == 'observer_defender_side':
        attacker = gs.players['self'].units_on_board()[0]
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id != card_id)
    else:                                     # observer_attacker_side：被观察的攻击者是别人
        attacker = next(i for i in gs.players['self'].units_on_board() if i.card_id != card_id)
        target = gs.players['opp'].units_on_board()[0]
    if facts.get(attacker.card_id)['type'] in ('infantry', 'tank'):
        gs.players['self'].remove_from_board(attacker)
        gs.players['self'].place(attacker, 'frontline', 0)
    if role == 'attacker_kill':
        target.damage = target.current_stats(facts)['base_defense']    # 一击必杀
    watched = next(i for i in (gs.players['self'].units_on_board()
                              + gs.players['opp'].units_on_board()) if i.card_id == card_id)
    wanted = _norm(gs.facts.effective_text(watched))
    face = bool(role == 'attacker' and mode == 'face')
    return Scenario(gs, actions, combat, attacker, target, wanted, face), None


def acceptable_texts(wanted):
    """整卡文本 ＋ `plan_attack_event(text)` 的每个 step.body（plan 派发编译的是子句）。"""
    extra = []
    plan = attack_program.plan_attack_event(wanted)
    if plan is not None:
        extra.extend(step.body for step in plan.steps)
    return extra


def measure(card_id, role, facts, ground, air, duplicate=1, mode='unit'):
    """跑一次攻击并返回逐卡读数（执行次数＋旁证通道）。**异常路径也保留已发生的执行次数**。"""
    scenario, why = build_scenario(card_id, role, facts, ground, air, mode=mode)
    if scenario is None:
        return {'scenario': 'not_constructible', 'why': why, 'mode': mode}
    gs, actions = scenario.gs, scenario.actions
    with ExecutionCounter(scenario.wanted_text, duplicate=duplicate,
                          extra_texts=acceptable_texts(scenario.wanted_text)) as counter:
        error = None
        result = None
        try:
            result = scenario.combat.attack('self', scenario.attacker,
                                            target=scenario.target, face=scenario.face)
        except Exception as exc:                                          # noqa: BLE001
            error = '%s: %s' % (type(exc).__name__, exc)
        execution_count = len(counter.executions)
        patched = list(counter.patched_modules)
    records = []
    for name in RECORD_LISTS:
        for entry in getattr(gs, name, []) or []:
            records.append({'list': name, 'template': entry.get('template'),
                            'source': entry.get('source')})
    return {
        'scenario': 'exception' if error else 'constructed',
        'mode': mode,
        'why': error,
        'attack_ok': None if result is None else result.get('ok'),
        'attack_reason': None if result is None else result.get('reason'),
        'execution_count': execution_count,
        'patched_modules': patched,
        'narrow_record_count': len(records),
        'narrow_records': records,
        'log': [list(row) for row in gs.log],
        'mutation_kinds': [m.kind for m in actions.mutations],
        'hq': {'self': gs.players['self'].hq, 'opp': gs.players['opp'].hq},
        'hand': {'self': len(gs.players['self'].hand), 'opp': len(gs.players['opp'].hand)},
    }


def measure_all(card_id, role, facts, ground, air):
    """一个卡在**全部**适用场景下的读数（攻击方角色测 unit＋face 两种）。"""
    if role in ('attacker', 'attacker_kill'):
        modes = ('unit', 'face') if role == 'attacker' else ('unit',)
    else:
        modes = ('unit',)
    return {mode: measure(card_id, role, facts, ground, air, mode=mode) for mode in modes}


class DispatchInventoryMixin:
    """共用的候选集与逐卡读数（一次算好，多个测试共用）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.ground = _inert_unit(cls.facts, ('infantry', 'tank', 'artillery'))
        cls.air = _inert_unit(cls.facts, ('fighter', 'bomber'))
        assert cls.ground and cls.air, '需要一张无副作用的地面单位卡与一张空军卡做靶子'
        cls.cards = {}
        for cid in sorted(cls.facts.catalog.cards):
            text = _norm(cls.facts.get(cid).get('effect'))
            if not text:
                continue
            hits = narrow_hits(text)
            matched = attack_program.match_head(text)
            in_attack_family = bool(matched) or bool(attack_program._KILL_HEAD_RE.match(text))
            if not hits and not in_attack_family:
                continue
            role, head_id = role_for(cid, text, cls.facts)
            cls.cards[cid] = {
                'card_id': cid,
                'name': cls.facts.get(cid)['name'],
                'type': cls.facts.get(cid)['type'],
                'text': text,
                'narrow_hits': list(hits),
                'head_id': head_id,
                'role': role,
                'compile_today': (effect_lang.compile_effect(text, cls.facts.get(cid).get('type'))
                                  or {}).get('name'),
            }
        cls.readings = {cid: measure_all(cid, meta['role'], cls.facts, cls.ground, cls.air)
                        for cid, meta in cls.cards.items()}

    # ── 读数聚合工具（mode -> reading；取"最坏"值做断言）──
    def _modes(self, cid):
        return self.readings[cid]

    def _max_exec(self, cid):
        return max((r.get('execution_count') or 0) for r in self._modes(cid).values())

    def _mode_with_max(self, cid):
        modes = self._modes(cid)
        return max(modes.items(), key=lambda kv: (kv[1].get('execution_count') or 0))


class DispatchMutexTests(DispatchInventoryMixin, unittest.TestCase):
    """安全网本体。"""

    def test_inventory_covers_narrow_paths_and_attack_heads(self):
        """候选集＝四条窄路命中的卡 ∪ 攻击事件头族卡；两者都必须在册。"""
        self.assertGreaterEqual(len(self.cards), 30, '窄路候选不应少于 30 张')
        narrow = [c for c, m in self.cards.items() if m['narrow_hits']]
        self.assertGreaterEqual(len(narrow), 30, '四条窄路命中的真实卡实测 30 张')
        for cid in list(CANARIES) + list(CONDITION_GATED) + ['panther_d', 'katyusha',
                                                             'kingfisher', 'sniped',
                                                             'pb4y2_privateer']:
            self.assertIn(cid, self.cards, '候选集漏了 %s' % cid)
        risk = task8_double_fire_risk()
        if risk is not None:
            # 219 迁移：已改为非反制的卡（tactical_retreat）不再要求出现在反制候选集
            risk = [cid for cid in risk
                    if self.facts.get(cid).get('type') == 'countermeasure']
            missing = [cid for cid in risk if cid not in self.cards]
            self.assertEqual(missing, [], 'task-8 双触发风险卡不在候选集：%s' % missing)

    def test_every_card_executes_at_most_once_per_attack(self):
        """**安全网本体**：任何卡的同一能力，在一次攻击里最多结算 1 次。

        对攻击方角色同时测「打单位」与「打总部」两种场景（两者的派发点不同）。
        红了＝出现双派发（窄路与新接线叠加）。修法见
        artifacts/sim/dispatch-mutex-20261008/WIRING-SAFETY.md。
        """
        constructed = 0
        offenders = []
        for cid, modes in sorted(self.readings.items()):
            for mode, reading in sorted(modes.items()):
                if reading['scenario'] != 'constructed':
                    continue
                constructed += 1
                if (reading['execution_count'] or 0) > 1:
                    offenders.append('%s [%s] exec=%d hits=%s text=%s'
                                     % (cid, mode, reading['execution_count'],
                                        '+'.join(self.cards[cid]['narrow_hits']) or 'attack_head',
                                        self.cards[cid]['text']))
        self.assertGreater(constructed, 25, '可构造场景太少，安全网覆盖不足：%d' % constructed)
        self.assertEqual(offenders, [], '检测到双派发（同一次攻击结算 >1 次）：\n  '
                         + '\n  '.join(offenders))

    def test_narrow_path_records_at_most_once(self):
        """旁证通道：event_hooks 四条窄路的触发记录也必须 ≤ 1（同一次攻击）。"""
        offenders = []
        for cid, modes in sorted(self.readings.items()):
            for mode, reading in sorted(modes.items()):
                if reading['scenario'] != 'constructed':
                    continue
                if (reading['narrow_record_count'] or 0) > 1:
                    offenders.append('%s [%s] narrow_records=%d %s'
                                     % (cid, mode, reading['narrow_record_count'],
                                        reading['narrow_records']))
        self.assertEqual(offenders, [], '窄路触发记录出现重复：\n  ' + '\n  '.join(offenders))

    def test_canary_cards_fire_exactly_once(self):
        """金丝雀（每条窄路各 1~2 张）：必须**恰好 1 次**。

        变 2 → 双派发；变 0 → 该条窄路的派发被弄丢。也防"计数机制全 0"的假通过。
        """
        problems = []
        for cid, channel in CANARIES.items():
            self.assertIn(cid, self.cards, '金丝雀不在候选集：%s' % cid)
            modes = self._modes(cid)
            if all(m['scenario'] != 'constructed' for m in modes.values()):
                problems.append('%s（%s）全部场景未构造：%s'
                                % (cid, channel, {k: v.get('why') for k, v in modes.items()}))
                continue
            best = self._max_exec(cid)
            if best != 1:
                mode, reading = self._mode_with_max(cid)
                problems.append('%s（%s）最大执行=%d（应为 1）[%s] why=%s'
                                % (cid, channel, best, mode, reading.get('why')))
        self.assertEqual(problems, [], '\n  '.join(problems))

    def test_firing_set_is_non_vacuous(self):
        """运行时非空性：今天 max==1 的卡必须达到下界（否则可能是计数器坏了）。"""
        firing = sorted(cid for cid in self.cards if self._max_exec(cid) == 1)
        self.assertGreaterEqual(
            len(firing), MIN_FIRING_CARDS,
            '今天能结算的卡只有 %d 张（下界 %d），计数器可能失效。实测集合=%s'
            % (len(firing), MIN_FIRING_CARDS, firing))

    def test_task8_double_fire_risk_cards_never_double(self):
        """直接回答 task-10 的问题：task-8 列出的双触发风险卡，现在各触发几次。

        断言：全部出现在候选集里、且**没有一张 >1**（今天没有真缺陷）。
        """
        risk = task8_double_fire_risk()
        if risk is None:
            self.skipTest('task-8 清单不存在：%s' % TASK8_INVENTORY)
        offenders = []
        counts = {}
        for cid in risk:
            if cid not in self.cards:
                continue  # 219 迁移：tactical_retreat 改指令，已不在候选集
            counts[cid] = self._max_exec(cid)
            if counts[cid] > 1:
                mode, reading = self._mode_with_max(cid)
                offenders.append('%s max=%d [%s]' % (cid, counts[cid], mode))
        self.assertEqual(offenders, [], 'task-8 风险卡出现双触发：\n  ' + '\n  '.join(offenders))
        print('\n[dispatch-mutex] task-8 双触发风险 %d 张的执行次数：%s'
              % (len(risk), json.dumps(counts, ensure_ascii=False)))

    def test_condition_gated_card_stays_refused(self):
        """fail-closed：牌文含未建模条件（「若」）的卡必须仍然 0 次，不得被顺手放开。"""
        for cid in CONDITION_GATED:
            modes = self._modes(cid)
            self.assertTrue(all(m['scenario'] == 'constructed' for m in modes.values()),
                            {k: v.get('why') for k, v in modes.items()})
            self.assertEqual(self._max_exec(cid), 0,
                             '%s 含未建模条件却结算了：%s' % (cid, self.cards[cid]['text']))

    def test_not_yet_dispatchable_cards_do_not_fire_twice(self):
        """今天编译不出模板的卡不得**多次**结算（0→1 属正常推进，不算失败）。"""
        offenders = [cid for cid, meta in sorted(self.cards.items())
                     if meta['compile_today'] is None and self._max_exec(cid) > 1]
        self.assertEqual(offenders, [], '未编译出模板却多次结算：%s' % offenders)

    def test_counter_observes_real_dispatch_and_net_can_go_red(self):
        """自证①：网不是空转——同一场景下故意双派发必须被读成 2。"""
        probe = 'f6f3_hellcat'
        role = self.cards[probe]['role']
        single = measure(probe, role, self.facts, self.ground, self.air, duplicate=1)
        doubled = measure(probe, role, self.facts, self.ground, self.air, duplicate=2)
        self.assertEqual(single['execution_count'], 1, '基线应为 1')
        self.assertEqual(doubled['execution_count'], 2,
                         '故意双派发必须被读成 2，否则安全网是空转的')
        for value in (single, doubled):
            self.assertIn('effect_lang', value['patched_modules'])

    def test_net_catches_doubled_narrow_path_dispatch(self):
        """自证②（红队）：把窄路执行器**真的调用两次**（＝新旧派发叠加的真实故障形态），
        网必须读到 2，且窄路记录也必须是 2。这一条失败＝安全网失灵。
        """
        orig = event_hooks.on_unit_attacks
        dispatcher_calls = []

        def doubled(actions, attacker):
            dispatcher_calls.append(getattr(attacker, 'inst', None))
            first = orig(actions, attacker)      # 旧窄路
            second = orig(actions, attacker)     # 模拟"新接线叠加"的第二次派发
            return list(first) + list(second)

        event_hooks.on_unit_attacks = doubled
        try:
            reading = measure('f6f3_hellcat', 'attacker', self.facts, self.ground, self.air)
        finally:
            event_hooks.on_unit_attacks = orig
        self.assertEqual(len(dispatcher_calls), 1,
                         '红队注入未生效（combat.py 未走模块属性调用？）')
        self.assertEqual(reading['execution_count'], 2,
                         '窄路被调用两次时，执行计数必须是 2（网必须能红）')
        self.assertEqual(reading['narrow_record_count'], 2,
                         '窄路记录通道也必须读到 2')
        # 还原后基线仍是 1（证明红队注入没有留下副作用）
        after = measure('f6f3_hellcat', 'attacker', self.facts, self.ground, self.air)
        self.assertEqual(after['execution_count'], 1)

    # ── 红队③④：模拟 Lead 的两种接线形态 ──────────────────────
    @staticmethod
    def _plan_dispatch(actions, attacker, event_kind, timing):
        """按 Lead 的接线形态做一次 plan 派发（只保留**既有**守卫，新守卫尚未实现）。"""
        import event_program
        from actions import Event
        text = actions.gs.facts.effective_text(attacker)
        program = attack_program.plan_attack_event(text)
        if program is None or program.event != event_kind or program.timing != timing:
            return None
        executable = event_program.Program(
            program.event, program.body, program.steps,
            tuple(g for g in program.conditions if g in EVENT_PROGRAM_GUARDS))
        event = Event(event_kind, side=attacker.owner, inst=attacker,
                      phase=timing, to_hq=False, damage=0)
        return event_program.execute_program(actions, event, executable, source=attacker)

    def test_net_catches_plan_dispatch_stacked_on_narrow_path(self):
        """红队③：模拟"窄路＋plan 派发**并存**"（Lead 最可能的误接），网必须读到 2。"""
        orig = event_hooks.on_unit_attacks

        def stacked(actions, attacker):
            out = list(orig(actions, attacker))                     # 旧窄路
            self._plan_dispatch(actions, attacker, 'attacked_by_self', 'on')   # 新接线
            return out

        event_hooks.on_unit_attacks = stacked
        try:
            reading = measure('f6f3_hellcat', 'attacker', self.facts, self.ground, self.air)
        finally:
            event_hooks.on_unit_attacks = orig
        self.assertEqual(reading['execution_count'], 2,
                         '窄路与 plan 派发并存时必须读成 2（否则网漏判 Lead 的误接）')
        self.assertEqual(reading['narrow_record_count'], 1,
                         '窄路本身只派发 1 次，多出来的那 1 次来自 plan 派发')

    def test_net_stays_green_when_narrow_path_replaced_by_plan_dispatch(self):
        """红队④：模拟"**替换**窄路为 plan 派发"（正确改法），网必须保持 1（不误报）。"""
        orig = event_hooks.on_unit_attacks
        results = []

        def replaced(actions, attacker):
            result = self._plan_dispatch(actions, attacker, 'attacked_by_self', 'on')
            results.append(result)
            return [] if result is None else [result]

        event_hooks.on_unit_attacks = replaced
        try:
            reading = measure('f6f3_hellcat', 'attacker', self.facts, self.ground, self.air)
        finally:
            event_hooks.on_unit_attacks = orig
        self.assertEqual(reading['execution_count'], 1,
                         '替换窄路后必须仍是 1（网不得对正确改法误报）')
        self.assertEqual(reading['narrow_record_count'], 0,
                         '窄路已被替换，不应再有窄路记录')
        self.assertTrue(results and results[0] and results[0].get('ok'),
                        'plan 派发本身应执行成功：%s' % (results,))

    def test_patch_is_restored_after_measurement(self):
        """测量不得污染引擎：退出后 compile_effect 必须还原。"""
        self.assertIs(effect_lang.compile_effect, _ORIG_COMPILE)

    def test_event_program_guards_unchanged(self):
        """防漂移：红队模拟用的 `EVENT_PROGRAM_GUARDS` 必须与 execute_program 源码一致。"""
        import inspect
        import event_program
        source = inspect.getsource(event_program.execute_program)
        for guard in sorted(EVENT_PROGRAM_GUARDS):
            self.assertTrue(("'%s'" % guard) in source or ('"%s"' % guard) in source,
                            'execute_program 未处理该守卫：%s' % guard)

    def test_readings_are_deterministic(self):
        """同一场景跑两次读数一致（长腿汤姆等含随机，也必须同 seed 可复现）。"""
        for cid in ('long_tom', 'f6f3_hellcat', 'ki30_ann'):  # 219 迁移：tactical_retreat 改指令
            role = self.cards[cid]['role']
            first = measure_all(cid, role, self.facts, self.ground, self.air)
            second = measure_all(cid, role, self.facts, self.ground, self.air)
            for mode in first:
                self.assertEqual(first[mode]['execution_count'],
                                 second[mode]['execution_count'], '%s [%s]' % (cid, mode))
                self.assertEqual(first[mode]['log'], second[mode]['log'],
                                 '%s [%s] 的 log 两次不一致' % (cid, mode))

    def test_evidence_written(self):
        """把逐卡读数落盘（含不可构造清单与原因），供 Lead 复核。"""
        rows = []
        for cid, meta in sorted(self.cards.items()):
            modes = {mode: {k: v for k, v in reading.items() if k != 'log'}
                     for mode, reading in self._modes(cid).items()}
            row = dict(meta)
            row.update({
                'max_execution_count': self._max_exec(cid),
                'modes': modes,
                'is_canary': cid in CANARIES,
                'condition_gated_pinned': cid in CONDITION_GATED,
                'classification': _classify(self.cards[cid], self._max_exec(cid)),
            })
            rows.append(row)
        breakdown = {}
        for row in rows:
            key = row['classification']
            breakdown[key] = breakdown.get(key, 0) + 1
        payload = {
            'artifact': 'dispatch-mutex-counts',
            'source': 'tools/sim/test_sim_dispatch_mutex.py',
            'date': '2026-10-08',
            'method': '包装 effect_lang.compile_effect 返回的 run，统计**执行**次数；'
                      '并对 sys.modules 中已直接绑定该函数的模块一起打补丁',
            'attack_modes': "攻击方角色测 'unit'（打单位）与 'face'（打总部）两种；"
                            "其余角色只测 'unit'",
            'narrow_regexes': {label: pattern.pattern for label, pattern in NARROW_REGEXES},
            'vanilla_units': {'ground': self.ground, 'air': self.air},
            'candidate_count': len(self.cards),
            'constructed_scenario_count': sum(
                1 for r in rows for m in r['modes'].values() if m['scenario'] == 'constructed'),
            'not_constructible': [{'card_id': r['card_id'], 'modes': r['modes']}
                                  for r in rows if all(m['scenario'] != 'constructed'
                                                       for m in r['modes'].values())],
            'canaries': dict(CANARIES),
            'condition_gated_pinned': list(CONDITION_GATED),
            'execution_histogram': _histogram(rows),
            'classification_breakdown': breakdown,
            'runtime_firing_set': sorted(cid for cid in self.cards if self._max_exec(cid) == 1),
            'runtime_zero_set': sorted(cid for cid in self.cards if self._max_exec(cid) == 0),
            'task8_double_fire_risk': {cid: self._max_exec(cid)
                                       for cid in (task8_double_fire_risk() or [])
                                       if cid in self.cards and
                                       self.facts.get(cid).get('type') == 'countermeasure'},
            'double_execution': [r['card_id'] for r in rows
                                 if (r['max_execution_count'] or 0) > 1],
            'rows': rows,
        }
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        (EVIDENCE_DIR / 'dispatch-mutex-counts.json').write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        print('\n[dispatch-mutex] 候选 %d 张、场景 %d 个；最大执行次数直方图 %s；双派发 %s'
              % (payload['candidate_count'], payload['constructed_scenario_count'],
                 payload['execution_histogram'], payload['double_execution'] or '无'))
        print('[dispatch-mutex] 分类：%s'
              % json.dumps(breakdown, ensure_ascii=False))
        self.assertGreater(payload['constructed_scenario_count'], 25)
        self.assertEqual(payload['double_execution'], [],
                         '落盘时发现双派发：%s' % payload['double_execution'])


def _classify(meta, max_exec):
    """给每张卡一个"今天为什么是这个次数"的机读分类（便于 Lead 按类推进）。"""
    if max_exec and max_exec > 1:
        return 'double_dispatch'
    if max_exec == 1:
        return 'dispatched_now'
    if meta['card_id'] in CONDITION_GATED:
        return 'condition_gated_fail_closed'
    if meta['compile_today'] is None:
        return 'compile_none_not_dispatchable'
    if not meta['narrow_hits']:
        return 'attack_head_without_dispatch_site'
    return 'narrow_hit_but_gated'


def _histogram(rows):
    out = {}
    for row in rows:
        key = str(row['max_execution_count'])
        out[key] = out.get(key, 0) + 1
    return out


if __name__ == '__main__':
    unittest.main(verbosity=2)
