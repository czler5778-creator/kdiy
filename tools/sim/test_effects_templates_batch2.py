"""`effects_templates_batch2` 的正反用例（task-9 / P3 编译批 2 / worker I）。

本层文件是 `effects_` 前缀 ⇒ `import effect_lang` 时已被 `discover()` 自动加载，进程内拿不到
「import 前」的状态。因此：

  · **持久基线**：`scratch/r268-workerI.json` 保存「摘表复位（=改前）／装回（=改后）」两份全池快照；
  · **进程内 A/B**：测试再摘一次表复算「改前」，与当前「改后」逐卡比对 ⇒ 对本仓其它 worker 的并行
    改动**免疫**（只关心本层引入的差异）。

硬要求覆盖：① 六张真实卡编译到本层模板；② `effect_lang._matches` 在**原文与掩码形态**都命中；
③ 命中集只有这 6 张（不吞近邻）；④ 真实引擎可观察（部署观察者／移动触发／指令／反制／时限限制）
＋ 逐条反例（零改动）。
"""
import json
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
if (_HERE / 'effect_lang.py').exists():
    _TOOLS_SIM = _HERE
else:
    _TOOLS_SIM = _HERE.parent / 'tools' / 'sim'
sys.path.insert(0, str(_TOOLS_SIM))

import effect_lang as el                       # noqa: E402  导入即 discover() 本层
import effect_registry as er                   # noqa: E402
import timed_restriction                       # noqa: E402
from actions import Actions                    # noqa: E402
from facts import FRONTLINE, SUPPORT           # noqa: E402
from facts import CardFacts                    # noqa: E402
from movement import Movement                  # noqa: E402
from scenario import build_state               # noqa: E402
from triggers import RuleRegistry              # noqa: E402

FACTS = CardFacts()

MY_TEMPLATES = ('deploy_move_other_friendly_to_frontline',
                'deck_units_attack_on_frontline_move',
                'remove_target_until_next_friendly_turn',
                'cancel_deploy_effect_counter',
                'bounce_deploy_to_deck_top_counter',
                'no_draw_next_enemy_turn_on_frontline_move')

TARGETS = {
    'dornier_do_18g': 'deploy_move_other_friendly_to_frontline',
    'm3_lee': 'deck_units_attack_on_frontline_move',
    'isolation': 'remove_target_until_next_friendly_turn',
    'evasive_action': 'cancel_deploy_effect_counter',
    'km_prinz_eugen': 'bounce_deploy_to_deck_top_counter',
    'panther_a': 'no_draw_next_enemy_turn_on_frontline_move',
}

_BASELINE_CANDIDATES = (
    pathlib.Path('scratch/r268-workerI.json'),
    _TOOLS_SIM.parents[1] / 'scratch' / 'r268-workerI.json',
    _TOOLS_SIM / 'scratch' / 'r268-workerI.json',
)
BASELINE = None
for _candidate in _BASELINE_CANDIDATES:
    if _candidate.exists():
        BASELINE = json.loads(_candidate.read_text(encoding='utf-8'))
        break
assert BASELINE is not None, '缺少持久基线 scratch/r268-workerI.json'


def _snapshot():
    """逐卡：(compile_all 模板名集合, 选中模板名)。"""
    rows = {}
    for cid in sorted(FACTS.catalog.cards):
        text = (FACTS.get(cid) or {}).get('effect') or ''
        if not text.strip():
            rows[cid] = ((), None)
            continue
        chosen = (el.compile_effect(text, FACTS.get(cid).get('type')) or {}).get('name')
        rows[cid] = (tuple(sorted(m['name'] for m in el.compile_all(text))), chosen)
    return rows


def _snapshot_without_layer():
    """摘表复位（=改前）后取快照，随后原样装回。"""
    saved = list(er.PATTERNS)
    saved_by_name = {name: er.BY_NAME[name] for name in MY_TEMPLATES if name in er.BY_NAME}
    saved_extra = list(er._PRIORITY_EXTRA)
    try:
        er.PATTERNS[:] = [(n, b) for n, b in er.PATTERNS if n not in MY_TEMPLATES]
        for name in MY_TEMPLATES:
            er.BY_NAME.pop(name, None)
            while name in er._PRIORITY_EXTRA:
                er._PRIORITY_EXTRA.remove(name)
        return _snapshot()
    finally:
        er.PATTERNS[:] = saved
        er.BY_NAME.update(saved_by_name)
        er._PRIORITY_EXTRA[:] = saved_extra


def _names(text):
    return tuple(sorted(item['name'] for item in el.compile_all(text or '')))


def _matched_names(text):
    """`effect_lang._matches`（含掩码守卫）返回的模板名——硬要求要的就是这一层。"""
    return tuple(sorted(item['name'] for item in el._matches(text or '')))


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = FACTS

    def arena(self, spec):
        gs = build_state(self.facts, spec, hq_defense=20)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def compiled(self, card_id):
        row = self.facts.get(card_id)
        plan = el.compile_effect((row['effect'] or '').strip(), row['type'])
        self.assertIsNotNone(plan, row['effect'])
        return plan

    def by_card(self, gs, card_id, side='self'):
        for inst in gs.players[side].units_on_board():
            if inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)


class CompileRulerTests(_Base):
    def test_persisted_baseline_is_the_pre_merge_reading(self):
        """持久基线＝改前（摘表复位）的全池读数：unmatched 95 / complete 1457（审计③段同口径）。"""
        before = BASELINE['summary_before']
        self.assertEqual(before, {'cards_with_text': 1553, 'complete': 1457,
                                  'partial': 1, 'unmatched': 95})
        self.assertEqual(BASELINE['summary_after']['unmatched'], 92)
        self.assertEqual(sorted(BASELINE['changed_cards']), sorted(TARGETS))

    def test_targets_were_all_unmatched_before(self):
        for cid in TARGETS:
            self.assertIsNone(BASELINE['before'][cid]['chosen'], cid)
            self.assertEqual(BASELINE['before'][cid]['ns'], [], cid)

    def test_after_merge_maps_to_this_layer(self):
        for cid, template in TARGETS.items():
            with self.subTest(cid=cid):
                self.assertEqual(self.compiled(cid)['name'], template)
                self.assertEqual(BASELINE['after'][cid]['chosen'], template)
                self.assertIn(template, MY_TEMPLATES)

    def test_only_the_six_cards_change_in_process(self):
        """进程内 A/B（摘表 vs 当前）：本层只改这 6 张，一张不多。"""
        before = _snapshot_without_layer()
        after = _snapshot()
        changed = sorted(cid for cid in after if before[cid] != after[cid])
        self.assertEqual(changed, sorted(TARGETS))
        for cid in TARGETS:
            self.assertIsNone(before[cid][1], cid)
            self.assertEqual(after[cid][1], TARGETS[cid], cid)

    def test_priority_declared_after_every_historical_template(self):
        order = list(er.effect_order())
        historical = list(el.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        last = len(historical) - 1
        extra = er.state()['priority_extra']
        for name in MY_TEMPLATES:
            with self.subTest(template=name):
                self.assertIn(name, order)
                self.assertGreater(order.index(name), last)
                self.assertIn(name, extra)

    def test_templates_registered_exactly_once(self):
        names = [name for name, _ in er.PATTERNS]
        self.assertEqual(len(names), len(set(names)))
        for name in MY_TEMPLATES:
            self.assertEqual(names.count(name), 1, name)


class MaskRulerTests(_Base):
    def test_each_target_hits_under_original_and_masked(self):
        """硬要求②：`_matches` 对**原文**与**掩码形态**都必须返回本层模板。

        注：这里**只**断言 `_matches`。不用 `compile_effect(masked)` 的胜者做判据——
        既有的 `hq_defense_gain_watch` 有一条「守卫掩码形态」分支（`^〇+[，,]? *rest$`），
        它会命中**任何** 〇 开头的掩码文本并在择优里胜出（与本层无关的既有行为）；
        而 `_matches` 的掩码守卫要的是「掩码后本模板仍命中」，这正是本测试的判据。
        """
        for cid, template in TARGETS.items():
            with self.subTest(cid=cid):
                text = (self.facts.get(cid)['effect'] or '').strip()
                masked = el.mask_trigger_clauses(text)
                self.assertIn(template, _matched_names(text), '原文未命中：%s' % text)
                self.assertIn(template, _matched_names(masked), '掩码未命中：%s' % masked)
                self.assertEqual(el.compile_effect(text)['name'], template, text)

    def test_masked_forms_are_nontrivial_where_expected(self):
        for cid in ('dornier_do_18g', 'm3_lee', 'evasive_action',
                    'km_prinz_eugen', 'panther_a'):
            with self.subTest(cid=cid):
                text = (self.facts.get(cid)['effect'] or '').strip()
                masked = el.mask_trigger_clauses(text)
                self.assertNotEqual(masked, text, cid)
                self.assertIn('〇', masked, cid)
        iso = (self.facts.get('isolation')['effect'] or '').strip()
        self.assertEqual(el.mask_trigger_clauses(iso), iso, '该卡无触发从句，掩码应等于原文')


class NeighborTests(_Base):
    def test_my_templates_hit_only_the_six_cards(self):
        hits = {}
        for cid in self.facts.catalog.cards:
            text = (self.facts.get(cid) or {}).get('effect') or ''
            if not text.strip():
                continue
            for name in _names(text):
                if name in MY_TEMPLATES:
                    hits.setdefault(name, set()).add(cid)
        self.assertEqual(hits, {template: {cid} for cid, template in TARGETS.items()})

    def test_neighbor_real_cards_keep_their_owner(self):
        """同形状近邻仍由各自既有模板承接（本层不抢）：移前线族／移除返回族。"""
        expected = {
            '5e_chasseurs': 'move_target_to_frontline',
            'chasing_shadows': 'move_target_to_frontline',
            '18_infantry_regiment': 'move_self_to_frontline',
            '74th_silesian_regiment': 'suppress_target',
            'careless_talk': 'damage_any_unit',
        }
        for cid, template in expected.items():
            with self.subTest(cid=cid):
                plan = el.compile_effect((self.facts.get(cid)['effect'] or '').strip(),
                                         self.facts.get(cid).get('type'))
                self.assertIsNotNone(plan, cid)
                self.assertEqual(plan['name'], template, cid)
                self.assertNotIn(plan['name'], MY_TEMPLATES)

    def test_neighbor_wording_is_refused(self):
        texts = (
            '其他敌方单位部署时，使其移至前线。',                 # 阵营不符
            '其他友方单位部署时，使其移至前线并抽 1 张牌。',        # 多子句
            '使其移至前线。',                                    # 缺触发头（既有模板的地盘）
            '移至前线时，使卡组中的所有单位获得 +1 防御力。',       # 不是攻击力
            '移至前线时，使卡组中的所有单位获得 +2+2。',           # 攻防双修
            '移除 1 个单位，下个敌方回合开始时，将其返回战场。',     # 时机不符
            '移除 2 个单位，下个友方回合开始时，将其返回战场。',     # 多目标未建模
            '移除 1 个单位，直到回合结束。',                      # 另一族
            '敌方单位部署时，将其返回手牌。',                      # 不是卡组顶＋转换
            '敌方部署单位部署时，反制其打出。',                    # 动词不符
            '移至前线时，下个友方回合开始时，敌方无法抽牌。',        # 时限归属不符
        )
        for text in texts:
            with self.subTest(text=text):
                self.assertFalse(set(_matched_names(text)) & set(MY_TEMPLATES), text)


class RunTests(_Base):
    # ── dornier：部署观察者程序把**被部署单位**推上前线 ──────────────────
    def test_dornier_deploy_observer_moves_the_deployed_unit(self):
        gs, actions = self.arena({'self': {'cp': 30, 'support': ['dornier_do_18g'],
                                           'hand': ['102nd_rifles']},
                                  'opp': {'cp': 20}})
        unit = gs.players['self'].hand[0]
        result = actions.deploy('self', unit, SUPPORT)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        self.assertEqual(unit.zone, FRONTLINE, '被部署单位应被推到前线')
        self.assertTrue(any(row[0] == 'move' and row[2] == unit.inst for row in gs.log))

    def test_dornier_absent_means_no_move(self):
        gs, actions = self.arena({'self': {'cp': 30, 'hand': ['102nd_rifles']},
                                  'opp': {'cp': 20}})
        unit = gs.players['self'].hand[0]
        result = actions.deploy('self', unit, SUPPORT)
        actions.drain_events(result['event'])
        self.assertEqual(unit.zone, SUPPORT, '没有 dornier ⇒ 不得移动（反例）')

    def test_dornier_direct_run_moves_the_target(self):
        gs, actions = self.arena({'self': {'cp': 30,
                                           'support': ['dornier_do_18g', '102nd_rifles']},
                                  'opp': {'cp': 20}})
        movable = self.by_card(gs, '102nd_rifles')
        plan = self.compiled('dornier_do_18g')
        self.assertIn('deploy_program', str(plan.get('dispatch_ref')))
        out = plan['run'](actions, 'self', target=movable)
        self.assertTrue(out.get('ok'), out)
        self.assertEqual(movable.zone, FRONTLINE)

    # ── m3_lee：移至前线 ⇒ 卡组全体**单位** +1 攻击 ──────────────────────
    def test_m3_lee_buffs_deck_units_only_on_frontline_move(self):
        gs, actions = self.arena({'self': {'cp': 30, 'support': ['m3_lee'],
                                           'deck': ['102nd_rifles', 'production_order',
                                                    '2nd_infantry_regiment']},
                                  'opp': {'cp': 20}})
        lee = self.by_card(gs, 'm3_lee')
        moved = Movement(actions).move('self', lee, FRONTLINE)
        self.assertTrue(moved.get('ok'), moved)
        deck = {inst.card_id: inst for inst in gs.players['self'].deck}
        self.assertEqual(deck['102nd_rifles'].attack_delta, 1)
        self.assertEqual(deck['2nd_infantry_regiment'].attack_delta, 1)
        self.assertEqual(deck['production_order'].attack_delta, 0, '非单位牌不动')
        records = [r for r in getattr(gs, 'move_clause_triggers', [])
                   if r.get('template') == 'deck_units_attack_on_frontline_move']
        self.assertEqual(len(records), 1, getattr(gs, 'move_clause_triggers', []))

    def test_m3_lee_without_the_move_changes_nothing(self):
        gs, actions = self.arena({'self': {'cp': 30, 'support': ['m3_lee'],
                                           'deck': ['102nd_rifles']},
                                  'opp': {'cp': 20}})
        self.assertEqual(gs.players['self'].deck[0].attack_delta, 0)
        self.assertEqual(getattr(gs, 'move_clause_triggers', []), [])

    # ── isolation：移除 → 所有者的下个回合开始返回（最右侧）───────────────
    def test_isolation_removes_and_returns_at_next_friendly_turn(self):
        gs, actions = self.arena({'self': {'cp': 30, 'hand': ['isolation']},
                                  'opp': {'cp': 20, 'support': ['2nd_infantry_regiment']}})
        card = gs.players['self'].hand[0]
        victim = gs.players['opp'].lane(SUPPORT)[0]
        result = actions.play_order('self', card, target=victim)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(victim.zone, 'removed')
        import removal_rules
        pending = removal_rules.pending(gs, rule=removal_rules.RETURN_NEXT_FRIENDLY_TURN)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].card_id, '2nd_infantry_regiment')
        gs.start_turn('opp')                    # 记录所有者＝opp ⇒ 它的下个回合开始
        lane = gs.players['opp'].lane(SUPPORT)
        self.assertIsNotNone(lane[-1], 'R27：回支援阵线最右侧')
        self.assertEqual(lane[-1].card_id, '2nd_infantry_regiment')
        self.assertNotEqual(lane[-1].inst, victim.inst, 'R28：新建同名实例')
        self.assertEqual(lane[-1].deployed_turn, gs.turn, 'R28：未行动')

    def test_isolation_refuses_without_target(self):
        gs, actions = self.arena({'self': {'cp': 30, 'hand': ['isolation']},
                                  'opp': {'cp': 20, 'support': ['2nd_infantry_regiment']}})
        card = gs.players['self'].hand[0]
        victim = gs.players['opp'].lane(SUPPORT)[0]
        result = actions.play_order('self', card)
        self.assertFalse(result.get('ok'), result)
        self.assertIn(victim, gs.players['opp'].units_on_board(), '拒绝时零改动')
        self.assertIn(card, gs.players['self'].hand, '未结算不得弃牌')

    # ── evasive_action：激活后取消本次部署的「部署：」效果 ────────────────
    def test_evasive_action_cancels_the_deploy_effect(self):
        gs, actions = self.arena({'self': {'cp': 30, 'hand': ['bl_4_5_medium_gun']},
                                  'opp': {'cp': 30, 'hand': ['evasive_action']}})
        gs.active = 'opp'
        counter = gs.players['opp'].hand[0]
        self.assertTrue(actions.activate_counter('opp', counter).get('ok'))
        gs.active = 'self'
        unit = gs.players['self'].hand[0]
        result = actions.deploy('self', unit, SUPPORT)
        self.assertTrue(result.get('ok'), result)
        self.assertTrue(result['event'].data.get('cancel_deploy_effect'), '部署效果应被取消')
        self.assertIn(counter, gs.players['opp'].discard, '反制应被消耗')
        actions.drain_events(result['event'])
        self.assertEqual([row for row in gs.log if row[0] == 'deploy_effect'], [],
                         '被取消的部署效果不得结算')

    def test_evasive_action_without_activation_does_not_cancel(self):
        gs, actions = self.arena({'self': {'cp': 30, 'hand': ['bl_4_5_medium_gun']},
                                  'opp': {'cp': 30}})
        unit = gs.players['self'].hand[0]
        result = actions.deploy('self', unit, SUPPORT)
        self.assertTrue(result.get('ok'), result)
        self.assertFalse(result['event'].data.get('cancel_deploy_effect'))

    # ── km_prinz_eugen：被部署单位回卡组顶并转换为「生产」─────────────────
    def test_km_prinz_eugen_bounces_and_converts(self):
        gs, actions = self.arena({'self': {'cp': 30, 'hand': ['102nd_rifles']},
                                  'opp': {'cp': 30, 'hand': ['km_prinz_eugen']}})
        gs.active = 'opp'
        counter = gs.players['opp'].hand[0]
        self.assertTrue(actions.activate_counter('opp', counter).get('ok'))
        gs.active = 'self'
        unit = gs.players['self'].hand[0]
        result = actions.deploy('self', unit, SUPPORT)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        self.assertEqual(unit.zone, 'removed', '被部署单位应离开战场')
        self.assertEqual(gs.players['self'].deck[0].card_id, 'production', '卡组顶应是转换牌')
        self.assertTrue(any(row[0] == 'counter_convert_to_deck_top' for row in gs.log))

    # ── panther_a：移至前线 ⇒ 对手下个回合无法抽牌（时限账本）─────────────
    def test_panther_a_adds_the_no_draw_window(self):
        gs, actions = self.arena({'self': {'cp': 30, 'support': ['panther_a']},
                                  'opp': {'cp': 20}})
        pan = self.by_card(gs, 'panther_a')
        self.assertFalse(timed_restriction.active(gs, 'opp', 'no_draw'))
        moved = Movement(actions).move('self', pan, FRONTLINE)
        self.assertTrue(moved.get('ok'), moved)
        entries = [row for row in getattr(gs, 'timed_restrictions', [])
                   if row.get('no_draw')]
        self.assertEqual(len(entries), 1, getattr(gs, 'timed_restrictions', []))
        self.assertEqual(entries[0]['target_side'], 'opp')
        self.assertFalse(timed_restriction.active(gs, 'opp', 'no_draw'),
                         '登记回合本身不应生效（「下个」敌方回合）')
        gs.turn += 1
        gs.start_turn('opp')
        self.assertTrue(timed_restriction.active(gs, 'opp', 'no_draw'),
                        '对手的下一个回合应被禁止抽牌')

    def test_panther_a_without_the_move_has_no_window(self):
        gs, actions = self.arena({'self': {'cp': 30, 'support': ['panther_a']},
                                  'opp': {'cp': 20}})
        self.assertEqual(getattr(gs, 'timed_restrictions', []), [])

    # ── 引擎调用形状 ──────────────────────────────────────────────────
    def test_run_accepts_the_engine_call_shapes(self):
        gs, actions = self.arena({'self': {'cp': 30, 'support': ['102nd_rifles']},
                                  'opp': {'cp': 20}})
        unit = self.by_card(gs, '102nd_rifles')
        for cid in TARGETS:
            plan = self.compiled(cid)
            run = plan['run']
            with self.subTest(cid=cid):
                out = run(actions, 'self', target=unit, amount=3, choice=0)
                self.assertIsInstance(out, dict)
                self.assertIn('ok', out)
        plan = self.compiled('dornier_do_18g')
        self.assertFalse(plan['run'](None, 'self')['ok'], '缺上下文必须如实拒绝')


if __name__ == '__main__':
    unittest.main(verbosity=2)
