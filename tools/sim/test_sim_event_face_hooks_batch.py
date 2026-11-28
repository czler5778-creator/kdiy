"""`effects_event_face_hooks_batch` 的正反用例（ITEM-0091 触发器面第二批）。

覆盖：
  ① `wakamatsu_regiment`「亡计：消灭所有友方“马坦尼考守备队”。」——
     整卡牌文与**亡计正文**都编译到 `destroy_all_friendly_named`，并用**真实亡计入口**
     （`damage.destroy_unit` → `drained 'destroyed'` → `actions.drain_events` → `death_rules.resolve_death`）
     验证；当前共享白名单未放行 ⇒ 该路径**如实零改动**并记 `unwired_death_ability`
     （`template_not_allowed_in_death`），白名单一旦落地（Lead 一行）同一路径即生效——两种状态都断言。
  ② `salamander`「本单位攻击后，移除本单位，直到下个友方回合开始。」——模板与副作用（移除＋
     `RETURN_NEXT_FRIENDLY_TURN` 由 `gs.start_turn` 归还）都可用；但现有「攻击后」派发
     （`event_hooks.on_unit_attacked`）**不按模板自描述传实例** ⇒ 真实攻击路径当前如实拒绝、零改动
     （记录在 `gs.attack_after_triggers` 里），Lead 一行后即生效——同样两种状态都断言。
  ③ `463rd_battalion` 打总部缺口的**只读最小复现**：face 路径的既有派发＝`combat.py:323`
     （在 `if face:` 之前 ⇒ 打总部也会跑），打总部时该钩子恰好 **1 次**且触发句**真的结算**；
     再手动调一次同一钩子 ⇒ 同一张牌执行 **2 次**（`f6f3_hellcat` +1 → +2）——这就是「在 face 分支
     再加一行」会双触发的原因。源码形状用只读断言钉住（不修改任何文件）。
  ④ 本模块名不是 `effects_` 前缀 ⇒ `effect_registry.discover()` 不加载它：测试**显式 import**
     （见文件头），并把「加载缺口」作为 `NEEDS_LEAD` 一条钉住。
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang                        # noqa: E402  先导入：历史 PRIORITY 头 + discover 各层
import effects_event_face_hooks_batch             # noqa: E402  显式 import 才注册本层模板（非 effects_ 前缀）
import death_clause                       # noqa: E402
import event_hooks                        # noqa: E402
import removal_rules                      # noqa: E402
from actions import Actions               # noqa: E402
from combat import Combat                 # noqa: E402
from damage import destroy_unit           # noqa: E402
from facts import CardFacts               # noqa: E402
from scenario import build_state          # noqa: E402
from triggers import RuleRegistry         # noqa: E402

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_event_face_hooks_batch.py'
COMBAT_PATH = pathlib.Path(__file__).resolve().parent / 'combat.py'

MINE = ('destroy_all_friendly_named', 'remove_self_until_next_friendly_turn')

PINNED_HITS = {
    'destroy_all_friendly_named': {'wakamatsu_regiment'},
    'remove_self_until_next_friendly_turn': {'salamander'},
}

# 合成反例：不是本层的形状（敌方具名／单体具名／无引号／第二个具名／时机不同）
UNKNOWN_SHAPES = (
    '消灭所有敌方“马坦尼考守备队”。',
    '消灭 1 个友方“马坦尼考守备队”。',
    '消灭所有友方单位。',
    '消灭所有友方“马坦尼考守备队”和“轻步兵”。',
    '本单位攻击后，移除本单位。',
    '本单位攻击后，移除本单位，直到回合结束。',
    '本单位攻击时，移除本单位，直到下个友方回合开始。',
)

# 会命中「本单位攻击时」钩子的四张真实牌（Lead 实测：face 分支再加一行 ⇒ 双触发）
ATTACK_CLAUSE_CARDS = ('f6f3_hellcat', 'a36_apache', 'ki30_ann', '155mm_1918_model')


def _names(text):
    return [item['name'] for item in effect_lang.compile_all(text)]


def _guard_present():
    """共享白名单是否已放行本层亡计模板（Lead 一行）。"""
    return 'destroy_all_friendly_named' in death_clause.DEATH_TEMPLATE_GUARDS


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '')
                     for cid in cls.facts.catalog.cards}

    def _chosen(self, card_id):
        entry = self.facts.get(card_id)
        return effect_lang.compile_effect(entry['effect'].strip(), entry['type'])

    # ── ① 真实牌正例 ──────────────────────────────────────────
    def test_module_registers_both_templates_though_not_discovered(self):
        import effect_registry
        names = effect_registry.state()['names']
        for name in MINE:
            self.assertIn(name, names)
        # **goal 通道级（2026-10-17，Lead 整合）**：加载缺口已闭合——文件已改名为 `effects_` 前缀，
        # 因此 `discover()` 现在**会**加载本层（原文断言"不被发现"描述的是整合前的缺口）。
        self.assertTrue(MODULE_PATH.name.startswith('effects_'),
                        'Lead 已按 NEEDS_LEAD 第 1 条改名')
        self.assertIn('effects_event_face_hooks_batch',
                      effect_registry.state()['discovered_modules'],
                      '改名后必须真的被 discover() 加载（否则模板仍不生效）')

    def test_wakamatsu_lands_on_the_named_destroy(self):
        compiled = self._chosen('wakamatsu_regiment')
        self.assertIsNotNone(compiled, self.texts['wakamatsu_regiment'])
        self.assertEqual(compiled['name'], 'destroy_all_friendly_named')
        self.assertEqual(compiled['named'], '马坦尼考守备队')
        self.assertFalse(compiled['requires_target'])
        # 亡计正文（死亡路径真正编译的那段）也要命中：有无句号都收
        for body in ('消灭所有友方“马坦尼考守备队”。', '消灭所有友方“马坦尼考守备队”'):
            with self.subTest(body=body):
                self.assertEqual((effect_lang.compile_effect(body) or {}).get('name'),
                                 'destroy_all_friendly_named', body)

    def test_salamander_lands_on_the_remove_self_template(self):
        compiled = self._chosen('salamander')
        self.assertIsNotNone(compiled, self.texts['salamander'])
        self.assertEqual(compiled['name'], 'remove_self_until_next_friendly_turn')
        self.assertTrue(compiled.get('self_instance'), '自指（本单位）必须声明 self_instance')
        self.assertTrue(compiled.get('not_wired'),
                        '现有「攻击后」派发拿不到实例 ⇒ 如实标 not_wired')
        self.assertIn('event_hooks', compiled.get('needs_lead', ''))

    def test_masked_forms_still_match(self):
        # `wakamatsu_regiment` 无触发从句 ⇒ 掩码＝原文；`salamander` 的触发头会被掩成 〇〇〇…
        waka = self.texts['wakamatsu_regiment']
        self.assertEqual(effect_lang.mask_trigger_clauses(waka), waka)
        sala = self.texts['salamander']
        masked = effect_lang.mask_trigger_clauses(sala)
        self.assertNotEqual(masked, sala, '该牌含触发从句，掩码必然改变原文')
        self.assertTrue(masked.lstrip('〇').lstrip('，').startswith('移除本单位'), masked)
        for text in (waka, sala, masked):
            with self.subTest(text=text):
                self.assertTrue(set(_names(text)) & set(MINE), text)

    def test_hit_sets_are_pinned(self):
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                hits = {cid for cid, text in self.texts.items()
                        if text.strip() and template in _names(text)}
                self.assertEqual(hits, set(card_ids))

    def test_unknown_shapes_are_left_as_none(self):
        for text in UNKNOWN_SHAPES:
            with self.subTest(text=text):
                self.assertFalse(set(_names(text)) & set(MINE), text)

    def test_needs_lead_lines_are_machine_visible(self):
        keys = {row[0] for row in effects_event_face_hooks_batch.NEEDS_LEAD}
        self.assertEqual(keys, {'module_load', 'death_whitelist', 'attack_after_self', 'face_path'})
        for key, path, line in effects_event_face_hooks_batch.NEEDS_LEAD:
            with self.subTest(key=key):
                self.assertTrue((pathlib.Path(path)).exists(), path)
        rows = {row[0]: row for row in effects_event_face_hooks_batch.NEEDS_LEAD}
        self.assertIn('destroy_all_friendly_named', rows['death_whitelist'][2])
        self.assertIn('needs_self', rows['attack_after_self'][2])
        self.assertIn('combat.py:323', rows['face_path'][2])

    def test_logic_has_no_card_ids_and_no_python_random(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        tree = ast.parse(source)
        lines = source.splitlines()
        head = tree.body[0] if tree.body else None
        if (isinstance(head, ast.Expr) and isinstance(head.value, ast.Constant)
                and isinstance(head.value.value, str)):
            del lines[head.lineno - 1:head.end_lineno]
        logic = '\n'.join(line for line in lines if not line.lstrip().startswith('#'))
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                self.assertNotIn(card_id, logic, '不得硬编码卡号：%s' % card_id)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')

    def test_assumption_is_reported_by_every_template(self):
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                for item in effect_lang.compile_all(self.texts[card_id]):
                    if item['name'] in MINE:
                        with self.subTest(card_id=card_id, template=item['name']):
                            self.assertTrue(item.get('assumption'))


class RealDeathEntryTests(unittest.TestCase):
    """`wakamatsu_regiment`：走**真实亡计入口**（destroy_unit → drain_events → resolve_death）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _two_copies(self):
        return self._arena({'self': {'cp': 20, 'support': ['wakamatsu_regiment',
                                                          'wakamatsu_regiment',
                                                          '102nd_rifles']},
                            'opp': {'cp': 20, 'support': ['wakamatsu_regiment']}})

    def test_death_plan_stage_is_past_no_template(self):
        """本层把亡计正文从「没有模板」推进到"只差共享白名单"这一关（可核对）。"""
        text = self.facts.get('wakamatsu_regiment')['effect']
        plan = death_clause.death_plan('wakamatsu_regiment', text)
        refusal = plan['refusal']
        reason = refusal if isinstance(refusal, str) else (refusal or {}).get('reason')
        self.assertNotEqual(reason, 'no_template', plan)
        if _guard_present():
            self.assertTrue(plan['supported'], plan)
            self.assertEqual(plan['steps'][0]['template'], 'destroy_all_friendly_named', plan)
        else:
            self.assertEqual(reason, 'template_not_allowed_in_death', plan)
            self.assertEqual(refusal.get('template'), 'destroy_all_friendly_named', plan)

    def test_real_death_entry_outcome_matches_the_shared_gate(self):
        """真实入口的两种状态都断言：白名单在 ⇒ 其余同名友方被消灭；不在 ⇒ 零改动并如实记录。"""
        gs, actions = self._two_copies()
        copies = [u for u in gs.players['self'].units_on_board()
                  if u.card_id == 'wakamatsu_regiment']
        bystander = next(u for u in gs.players['self'].units_on_board()
                         if u.card_id == '102nd_rifles')
        enemy_copy = gs.players['opp'].lane('support')[0]
        destroy_unit(actions, copies[0], reason='测试:触发亡计')     # 真实入口（内含 drain_events）
        self.assertIn(bystander, gs.players['self'].units_on_board(), '不同名者不许被牵连')
        self.assertIn(enemy_copy, gs.players['opp'].units_on_board(), '敌方同名者不许被牵连')
        if _guard_present():
            self.assertNotIn(copies[1], gs.players['self'].units_on_board(),
                             '白名单已放行 ⇒ 其余友方同名单位必须被消灭')
            self.assertTrue(any(row[0] == 'death_effect' and row[3] == 'destroy_all_friendly_named'
                                for row in gs.log), '死亡效果应记录本层模板')
        else:
            self.assertIn(copies[1], gs.players['self'].units_on_board(),
                          '白名单未放行 ⇒ 零改动（不是静默半执行）')
            rows = [row for row in gs.log if row[0] == 'unwired_death_ability']
            self.assertEqual(len(rows), 1, rows)
            self.assertEqual(rows[0][3], 'template_not_allowed_in_death', rows)

    def test_direct_clause_destroys_every_friendly_copy(self):
        """子句级证明（与上面的入口级证明互补）：一次结算消灭**全部**友方同名副本。"""
        gs, actions = self._two_copies()
        plan = effect_lang.compile_effect('消灭所有友方“马坦尼考守备队”。')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['named_ids'], ['wakamatsu_regiment'])
        # 亡计白名单放行后（Lead 整合第 2 条）：第一条副本死亡时**它自己的亡计**会级联消灭其余副本，
        # 因此本次子句返回的 `count` 是"本次子句消灭数"；**终态**才是判据（下面断言两张全灭）。
        self.assertGreaterEqual(result['count'], 1, result)
        self.assertEqual([u.card_id for u in gs.players['self'].units_on_board()],
                         ['102nd_rifles'])
        self.assertIn(gs.players['opp'].lane('support')[0].card_id, ('wakamatsu_regiment',),
                      '「友方」＝本次结算方，不含敌方')

    def test_unknown_name_is_refused_with_zero_change(self):
        gs, actions = self._two_copies()
        plan = effect_lang.compile_effect('消灭所有友方“不存在的卡”。')
        self.assertIsNotNone(plan)
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('卡池里没有', result['reason'])
        self.assertEqual(len(gs.players['self'].units_on_board()), 3, '零改动')

    def test_non_unit_name_is_refused(self):
        non_unit = next(raw['name'] for cid, raw in self.facts.catalog.cards.items()
                        if not self.facts.is_unit(cid) and raw.get('name'))
        gs, actions = self._two_copies()
        plan = effect_lang.compile_effect('消灭所有友方“%s”。' % non_unit)
        self.assertIsNotNone(plan, non_unit)
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('不是单位', result['reason'])
        self.assertEqual(len(gs.players['self'].units_on_board()), 3, '零改动')


class SalamanderTests(unittest.TestCase):
    """`salamander`：副作用可用；现有「攻击后」派发拿不到实例 ⇒ 当前如实拒绝（Lead 一行后生效）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_effect_removes_self_and_returns_at_next_friendly_turn(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['salamander']},
                                   'opp': {'cp': 20}})
        unit = gs.players['self'].lane('support')[0]
        plan = effect_lang.compile_effect(self.facts.get('salamander')['effect'], 'fighter')
        result = plan['run'](actions, 'self', target=unit)
        self.assertTrue(result['ok'], result)
        self.assertEqual(unit.zone, 'removed', '移除进移除区（唯一写点）')
        self.assertEqual(result['return_rule'], removal_rules.RETURN_NEXT_FRIENDLY_TURN)
        self.assertEqual(result['destination'], removal_rules.DEST_SUPPORT)
        gs.start_turn('self')                       # 真实归还入口（state.start_turn → on_turn_start）
        lane = gs.players['self'].lane('support')
        self.assertIsNotNone(lane[-1], 'R27：回支援阵线最右侧')
        self.assertEqual(lane[-1].card_id, 'salamander')
        self.assertEqual(lane[-1].deployed_turn, gs.turn, 'R28：新建同名实例、未行动')

    def test_real_attack_path_reports_the_missing_dispatch(self):
        """走真实攻击：记录里能看到本层模板的裁决；接线状态决定是否真的移除。"""
        gs, actions = self._arena({'self': {'cp': 20, 'frontline': ['salamander']},
                                   'opp': {'cp': 20, 'support': ['irish_guards']}})
        unit = gs.players['self'].units_on_board()[0]
        victim = gs.players['opp'].lane('support')[0]
        outcome = Combat(actions).attack('self', unit, target=victim)
        self.assertTrue(outcome.get('ok'), outcome)
        records = [row for row in getattr(gs, 'attack_after_triggers', [])
                   if row['template'] == 'remove_self_until_next_friendly_turn']
        self.assertEqual(len(records), 1, records)
        result = records[0]['result']
        if result.get('ok'):
            # Lead 补上 needs_self 之后走这里
            self.assertEqual(unit.zone, 'removed', '接线后必须真的移除')
            self.assertEqual(result['return_rule'], removal_rules.RETURN_NEXT_FRIENDLY_TURN)
        else:
            # 现状：派发不传实例 ⇒ 如实拒绝、零改动（并给出需要的那一行）
            self.assertIn('需要本单位实例', result['reason'], result)
            self.assertIn('event_hooks', result['needs_lead'])
            self.assertIn(unit, gs.players['self'].units_on_board(), '零改动')
            self.assertEqual(removal_rules.removals(gs), [], '不得留下移除记录')

    def test_missing_context_is_refused(self):
        plan = effect_lang.compile_effect(self.facts.get('salamander')['effect'], 'fighter')
        result = plan['run'](None, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('缺少对局上下文', result['reason'])


class FacePathAnalysisTests(unittest.TestCase):
    """`463rd_battalion` 打总部缺口的**只读**最小复现（不修改任何文件）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_face_path_already_dispatches_the_attack_clause_exactly_once(self):
        """face 路径已有一处派发（`combat.py:323`，在 `if face:` 之前）⇒ 打总部也会跑触发句。"""
        calls = []
        original = event_hooks.on_unit_attacks

        def spy(actions, attacker):
            calls.append(getattr(attacker, 'inst', None))
            return original(actions, attacker)

        event_hooks.on_unit_attacks = spy
        try:
            gs, actions = self._arena({
                'self': {'cp': 30, 'frontline': ['463rd_battalion']},
                'opp': {'cp': 30, 'frontline': ['4th_guards_rifles'],
                        'support': ['irish_guards']}})
            attacker = gs.players['self'].units_on_board()[0]
            same_lane = gs.players['opp'].lane('frontline')[0]
            other_lane = gs.players['opp'].lane('support')[0]
            outcome = Combat(actions).attack('self', attacker, face=True)
            self.assertTrue(outcome.get('ok'), outcome)
        finally:
            event_hooks.on_unit_attacks = original
        self.assertEqual(calls, [attacker.inst], '打总部时该钩子恰好 1 次（来自 323）')
        self.assertEqual(same_lane.damage, 1, '缺口的实证：打总部也结算了「同一阵线 1 点」')
        self.assertEqual(other_lane.damage, 0, '另一阵线不受影响')

    def test_a_second_dispatch_would_double_fire(self):
        """再调一次同一钩子（模拟"在 `if face:` 分支加一行"）⇒ 同一张牌执行 2 次。"""
        gs, actions = self._arena({'self': {'cp': 30, 'frontline': ['f6f3_hellcat']},
                                   'opp': {'cp': 30}})
        attacker = gs.players['self'].units_on_board()[0]
        self.assertEqual((effect_lang.compile_effect(
            self.facts.get('f6f3_hellcat')['effect']) or {}).get('name'), 'self_buff')
        Combat(actions).attack('self', attacker, face=True)
        after_one = attacker.attack_delta
        self.assertEqual(after_one, 1, '一次攻击 ⇒ +1+1 一次')
        event_hooks.on_unit_attacks(actions, attacker)          # ← 模拟"多加的那一行"
        self.assertEqual(attacker.attack_delta, 2, '同一钩子跑两次 ⇒ 双触发（exec=2）')

    def test_all_four_cards_hit_the_attack_clause_hook(self):
        """Lead 点名的四张都会经该钩子执行 ⇒ 任何 face 分支的重复调用都会让它们各跑两次。"""
        for card_id in ATTACK_CLAUSE_CARDS:
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect']
                self.assertRegex(text, r'^本单位攻击时[，,]', card_id)
                self.assertTrue(_names(text), card_id)

    def test_source_shape_of_the_face_path(self):
        """只读钉住结论：`combat.py` 里 `on_unit_attacks` **只有一处**调用，且在 `if face:` 之前。"""
        lines = COMBAT_PATH.read_text(encoding='utf-8').splitlines()
        hits = [index for index, line in enumerate(lines)
                if 'event_hooks.on_unit_attacks(' in line]
        self.assertEqual(len(hits), 1,
                         '既有派发只有一处（第 %s 行）；再加一处会让四次调用变双触发'
                         % ([index + 1 for index in hits],))
        face_line = next(index for index, line in enumerate(lines) if line.strip() == 'if face:')
        self.assertLess(hits[0], face_line,
                        '这处派发在 `if face:` 之前 ⇒ 打单位与打总部都会跑')
        self.assertTrue(any('on_unit_attacked(self.actions, attacker, target_hq=face)' in line
                            for line in lines), 'face 分支里有「攻击后」派发（带 target_hq）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
