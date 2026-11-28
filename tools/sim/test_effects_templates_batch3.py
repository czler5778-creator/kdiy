"""`effects_templates_batch3` 的正反用例（task-12 / worker L：P3 编译批 3）。

证明（逐条对应任务硬要求）：
  ① **7 张真实卡**编译到本层模板（审计 ③ 段 unmatched 最短列表）；
  ② **掩码形态必须命中**：`effect_lang._matches` 对原文与 `mask_trigger_clauses` 后的形态都给出本层模板；
  ③ **不吞近邻**：全池 1553 张改前/改后快照比对——只有这 7 张变化（None → 本层模板），其余一张不变；
  ④ **真实引擎可观察**：每张卡跑一次真实写点（`actions.deploy`／`damage_hq`／`Instance.pin`／
     牌库顶写入／`cost_delta`／`claim_frontline`＋`place`），断言状态真的变了；
  ⑤ **正反例**：缺目标／单位不在手牌或场上／不是空军／前线被占／数量为 0 等一律 `ok=False` 且**零改动**；
  ⑥ 零 skip。
"""
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from actions import Actions                                  # noqa: E402
from effect_lang import _matches, mask_trigger_clauses       # noqa: E402
from facts import CardFacts, FRONTLINE                      # noqa: E402
from scenario import build_state                             # noqa: E402
from triggers import RuleRegistry                            # noqa: E402

import effect_lang                                           # noqa: E402
import effect_registry                                       # noqa: E402
import effects_templates_batch3 as layer                     # noqa: E402

CONNECTED = {
    '5th_wilno_brigade': 'self_convert_to_target_unit',
    't28': 'pincer_self_death_to_owner_deck_top',
    'type_95_hago': 'bilateral_order_hq_damage',
    'type_89_chiro': 'hq_defense_gain_to_self_damage',
    '4th_guards_rifles': 'in_hand_cost_delta_per_enemy_draw',
    'pz_befehlswagen_35t': 'hand_self_to_frontline_on_claim',
    'wirbelwind': 'pin_enemy_air_on_deploy_while_frontline',
}

NEAR_MISS_TEXTS = (
    '将本单位转换为“溃军”。',                     # 具名转化 → 归既有 convert_* 层
    '将本单位转换为 1 个单位。',                   # 无「部署：」⇒ R59 计划器拒绝
    '返回所有者卡组顶。',                          # 无触发头 ⇒ 不是 t28 形状
    '钳击：本单位被消灭时，返回所有者手牌。',          # 目的地不同
    '双方使用指令时，对其总部造成 2 点伤害。',        # 数值不同
    '对其总部造成 1 点伤害。',                     # 无触发头
    '改为受到等量伤害。',                          # 无触发头
    '敌方每抽 1 张牌，获得 -1 花费。',              # 缺「若在手牌中」条件头
    '若本单位在手中，将其加入前线。',                # 缺「占领前线时」头
    '敌方空军进入战场时会被压制。',                  # 缺「本单位在前线时」头
    '本单位在前线时，敌方陆军进入战场时会被压制。',    # 不是空军
)


def _plan_text(name, text):
    builder = effect_registry.BY_NAME.get(name)
    return None if builder is None else builder(None, None, text, None)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_connected_cards_compile_to_this_layer(self):
        for card_id, template in CONNECTED.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                found = _matches(entry['effect'].strip())
                names = [item['name'] for item in found]
                self.assertIn(template, names, '%s -> %s' % (card_id, names))

    def test_masked_form_also_matches(self):
        """硬要求②：掩码形态（句首从句→〇）必须仍然命中本层模板。"""
        for card_id, template in CONNECTED.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                text = entry['effect'].strip()
                masked = mask_trigger_clauses(text)
                names = [item['name'] for item in _matches(masked)]
                self.assertIn(template, names, 'masked=%r -> %s' % (masked, names))
                self.assertIsNotNone(_plan_text(template, masked))

    def test_near_miss_texts_are_not_swallowed(self):
        for text in NEAR_MISS_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in _matches(text)]
                self.assertFalse([n for n in names if n in layer.MINE],
                                 '%s -> %s' % (text, names))

    def test_near_neighbour_shibata_keeps_its_own_template(self):
        """「敌方使用指令时」的近邻卡不得被本层「双方」模板吞掉。"""
        import effect_lang
        entry = self.facts.get('shibata_regiment')
        compiled = effect_lang.compile_effect(entry['effect'].strip(), entry['type'])
        self.assertIsNotNone(compiled, entry['effect'])
        self.assertEqual(compiled['name'], 'damage_enemy_hq_on_enemy_order')

    def test_no_neighbour_is_swallowed_full_pool(self):
        """硬要求③：全池改前/改后比对——只有这 7 张的选中模板变化。"""
        after = {cid: (effect_lang.compile_effect(
            (self.facts.get(cid).get('effect') or '').strip(), self.facts.get(cid).get('type'))
            or {}).get('name') for cid in self.facts.catalog.cards}

        saved_patterns = [(n, b) for n, b in effect_lang.PATTERNS if n in layer.MINE]
        saved_by_name = {n: effect_registry.BY_NAME[n] for n in layer.MINE
                         if n in effect_registry.BY_NAME}
        saved_priority = [n for n in effect_registry._PRIORITY_EXTRA if n in layer.MINE]
        effect_lang.PATTERNS[:] = [(n, b) for n, b in effect_lang.PATTERNS
                                   if n not in layer.MINE]
        for name in layer.MINE:
            effect_registry.BY_NAME.pop(name, None)
        effect_registry._PRIORITY_EXTRA[:] = [n for n in effect_registry._PRIORITY_EXTRA
                                             if n not in layer.MINE]
        try:
            before = {cid: (effect_lang.compile_effect(
                (self.facts.get(cid).get('effect') or '').strip(),
                self.facts.get(cid).get('type')) or {}).get('name')
                for cid in self.facts.catalog.cards}
        finally:
            effect_lang.PATTERNS.extend(saved_patterns)
            effect_registry.BY_NAME.update(saved_by_name)
            effect_registry._PRIORITY_EXTRA.extend(saved_priority)

        changed = {cid for cid in after if after[cid] != before[cid]}
        expected = {cid for cid in CONNECTED
                    if after[cid] == CONNECTED[cid] and before[cid] is None}
        self.assertEqual(changed, expected, '改判集合必须恰好是这 7 张（前=%s）'
                         % {cid: before[cid] for cid in changed - expected})
        for card_id, template in CONNECTED.items():
            with self.subTest(card_id=card_id):
                self.assertIsNone(before[card_id], '改前应为未匹配')
                self.assertEqual(after[card_id], template)

    def test_templates_registered_with_priority(self):
        order = list(effect_registry.effect_order())
        for name in layer.PRIORITY:
            with self.subTest(template=name):
                self.assertIn(name, effect_registry.BY_NAME)
                self.assertIn(name, order)
        indexes = [order.index(name) for name in layer.PRIORITY]
        self.assertEqual(indexes, sorted(indexes), 'declare_priority 顺序必须被遵守')
        head = effect_registry.state()['priority_head']
        last_head = max(order.index(name) for name in head)
        self.assertGreater(min(indexes), last_head, '本层不得插到历史头之前')

    def test_dispatch_refs_are_documented(self):
        for card_id, template in CONNECTED.items():
            with self.subTest(card_id=card_id):
                compiled = _plan_text(template, self.facts.get(card_id)['effect'].strip())
                self.assertIsNotNone(compiled)
                self.assertTrue(compiled.get('dispatch_ref') or compiled.get('player_target'),
                                '%s 必须写明执行派发点' % template)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, card_id):
        entry = self.facts.get(card_id)
        return effect_lang.compile_effect(entry['effect'].strip(), entry['type'])

    # ── ① 5th_wilno_brigade：真实 deploy 路径转化 ────────────────
    def test_wilno_brigade_converts_into_target_unit_via_real_deploy(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['5th_wilno_brigade'],
                                            'support': ['mito_regiment']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        card = gs.players['self'].hand[0]
        target = gs.players['self'].support[0]
        result = actions.deploy('self', card, target=target)
        self.assertTrue(result.get('event'), '部署必须发出事件')
        actions.drain_events(result['event'])
        self.assertTrue(result.get('ok'), result)
        board = gs.players['self'].units_on_board()
        self.assertEqual(len(board), 2, [i.card_id for i in board])
        self.assertIn(target.inst, [i.inst for i in board], '被指向的单位仍在场')
        converted = [i for i in board if i.inst != target.inst]
        self.assertEqual(converted[0].card_id, 'mito_regiment', '本单位转化为被指向单位的卡号')
        self.assertFalse([i for i in gs.players['self'].units_on_board()
                          if i.card_id == '5th_wilno_brigade'])

    def test_wilno_brigade_refuses_without_target(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['5th_wilno_brigade'],
                                            'support': ['mito_regiment']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        plan = self._plan('5th_wilno_brigade')
        missing_source = plan['run'](actions, 'self')
        self.assertFalse(missing_source['ok'], missing_source)
        self.assertIn('source', missing_source['reason'])
        player = gs.players['self']
        me = player.hand[0]
        player.hand.remove(me)
        slot = player.place(me, 'support')
        outcome = plan['run'](actions, 'self', source=me)
        self.assertFalse(outcome['ok'], outcome)
        self.assertIn('需要指定目标', outcome['reason'])
        player.remove_from_board(me)
        player.hand.append(me)
        self.assertEqual([i.card_id for i in gs.players['self'].units_on_board()],
                         ['mito_regiment'])

    # ── ② t28：钳击死亡 → 所有者卡组顶 ─────────────────────────
    def test_t28_puts_self_on_owner_deck_top(self):
        gs, actions = self._setup({'self': {'cp': 30, 'deck': ['t28', 'production_order']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        player = gs.players['self']
        me = player.deck.pop(0)
        player.discard.append(me)
        me.move_to('discard')
        outcome = self._plan('t28')['run'](actions, 'self', source=me)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(gs.players['self'].deck[0].inst, me.inst, '真的在牌库顶')
        self.assertNotIn(me, gs.players['self'].discard)
        self.assertEqual(me.zone, 'deck')

    def test_t28_refuses_when_already_in_deck_or_no_source(self):
        gs, actions = self._setup({'self': {'cp': 30, 'deck': ['t28']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        plan = self._plan('t28')
        me = gs.players['self'].deck[0]
        outcome = plan['run'](actions, 'self', source=me)
        self.assertFalse(outcome['ok'], outcome)
        self.assertEqual(len(gs.players['self'].deck), 1, '零改动')
        no_source = plan['run'](actions, 'self')
        self.assertFalse(no_source['ok'], no_source)

    # ── ③ type_95_hago：出令方总部 1 点伤害 ────────────────────
    def test_type_95_damages_the_order_giver_hq(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['type_95_hago']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        before = (gs.players['self'].hq, gs.players['opp'].hq)
        outcome = self._plan('type_95_hago')['run'](actions, 'self', played_side='opp')
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(gs.players['opp'].hq, before[1] - 1, '出令方总部真的掉 1 点')
        self.assertEqual(gs.players['self'].hq, before[0], '另一方总部不受影响')

    def test_type_95_refuses_without_played_side(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['type_95_hago']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        before = (gs.players['self'].hq, gs.players['opp'].hq)
        outcome = self._plan('type_95_hago')['run'](actions, 'self')
        self.assertFalse(outcome['ok'], outcome)
        self.assertEqual((gs.players['self'].hq, gs.players['opp'].hq), before, '零改动')

    # ── ④ type_89_chiro：总部获得防御力 → 等量伤害 ─────────────
    def test_type_89_deals_equal_damage_to_the_hq(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['type_89_chiro']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        before = gs.players['self'].hq
        outcome = self._plan('type_89_chiro')['run'](actions, 'self', amount=3)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(gs.players['self'].hq, before - 3)

    def test_type_89_refuses_on_non_positive_amount(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['type_89_chiro']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        before = gs.players['self'].hq
        for amount in (0, -2, None, True):
            with self.subTest(amount=amount):
                outcome = self._plan('type_89_chiro')['run'](actions, 'self', amount=amount)
                self.assertFalse(outcome['ok'], outcome)
        self.assertEqual(gs.players['self'].hq, before, '零改动')

    # ── ⑤ 4th_guards_rifles：在手牌中被抽牌减费 ───────────────
    def test_4th_guards_rifles_cuts_cost_per_enemy_draw(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['4th_guards_rifles']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        me = gs.players['self'].hand[0]
        outcome = self._plan('4th_guards_rifles')['run'](actions, 'self', source=me, drawn=2)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(me.cost_delta, -2)
        again = self._plan('4th_guards_rifles')['run'](actions, 'self', source=me, drawn=1)
        self.assertTrue(again['ok'], again)
        self.assertEqual(me.cost_delta, -3)

    def test_4th_guards_rifles_refuses_outside_hand(self):
        gs, actions = self._setup({'self': {'cp': 30, 'deck': ['4th_guards_rifles']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        me = gs.players['self'].deck[0]
        plan = self._plan('4th_guards_rifles')
        outcome = plan['run'](actions, 'self', source=me, drawn=1)
        self.assertFalse(outcome['ok'], outcome)
        self.assertEqual(me.cost_delta, 0, '零改动')
        zero = plan['run'](actions, 'self', source=me, drawn=0)
        self.assertFalse(zero['ok'], zero)

    # ── ⑥ pz_befehlswagen_35t：占线 → 手牌本体落前线 ───────────
    def test_pz_befehlswagen_adds_self_from_hand_to_frontline(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['pz_befehlswagen_35t']},
                                   'opp': {'cp': 30, 'deck': ['production_order']}})
        me = gs.players['self'].hand[0]
        outcome = self._plan('pz_befehlswagen_35t')['run'](actions, 'self', source=me)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(me.zone, FRONTLINE)
        self.assertEqual(gs.players['self'].frontline[outcome['slot']].inst, me.inst)
        self.assertNotIn(me, gs.players['self'].hand)
        self.assertTrue(gs.players['self'].occupied_frontline, '占线被登记')

    def test_pz_befehlswagen_refuses_when_frontline_taken_or_not_in_hand(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['pz_befehlswagen_35t']},
                                   'opp': {'cp': 30, 'frontline': ['1_infantry_regiment'],
                                           'deck': ['production_order']}})
        me = gs.players['self'].hand[0]
        outcome = self._plan('pz_befehlswagen_35t')['run'](actions, 'self', source=me)
        self.assertFalse(outcome['ok'], outcome)
        self.assertIn(me, gs.players['self'].hand, '零改动：仍在手牌')
        self.assertEqual([i for i in gs.players['self'].frontline if i], [])

        gs2, actions2 = self._setup({'self': {'cp': 30, 'deck': ['pz_befehlswagen_35t']},
                                     'opp': {'cp': 30, 'deck': ['production_order']}})
        not_in_hand = self._plan('pz_befehlswagen_35t')['run'](
            actions2, 'self', source=gs2.players['self'].deck[0])
        self.assertFalse(not_in_hand['ok'], not_in_hand)

    # ── ⑦ wirbelwind：前线在场时压制进场敌方空军 ───────────────
    def test_wirbelwind_pins_enemy_air_unit(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['wirbelwind']},
                                   'opp': {'cp': 30, 'support': ['f4f3_wildcat'],
                                           'deck': ['production_order']}})
        me = gs.players['self'].frontline[0]
        air = gs.players['opp'].support[0]
        outcome = self._plan('wirbelwind')['run'](actions, 'self', source=me, target=air)
        self.assertTrue(outcome['ok'], outcome)
        self.assertTrue(air.suppressed, '敌方空军真的被压制')
        self.assertEqual(self.facts.get(air.card_id)['type'], 'fighter')

    def test_wirbelwind_refuses_wrong_source_or_target(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['wirbelwind']},
                                   'opp': {'cp': 30, 'support': ['f4f3_wildcat',
                                                                 '1_infantry_regiment'],
                                           'deck': ['production_order']}})
        plan = self._plan('wirbelwind')
        me = gs.players['self'].support[0]
        not_front = plan['run'](actions, 'self', source=me,
                                target=gs.players['opp'].support[0])
        self.assertFalse(not_front['ok'], not_front)
        self.assertIn('不在前线', not_front['reason'])
        gs2, actions2 = self._setup({'self': {'cp': 30, 'frontline': ['wirbelwind']},
                                     'opp': {'cp': 30, 'support': ['1_infantry_regiment'],
                                             'deck': ['production_order']}})
        me2 = gs2.players['self'].frontline[0]
        ground = plan['run'](actions2, 'self', source=me2,
                             target=gs2.players['opp'].support[0])
        self.assertFalse(ground['ok'], ground)
        self.assertIn('不是空军', ground['reason'])
        self.assertFalse(gs2.players['opp'].support[0].suppressed, '零改动')


if __name__ == '__main__':
    unittest.main(verbosity=2)
