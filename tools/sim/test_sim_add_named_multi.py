"""「将 X 张“A”和 Y 张“B”加入手牌/手中」——多张具名加入（ITEM-0091 第 31 轮）。

**为什么先写这套测试**：`effect_lang._add_named` 的正则只吃**单个**具名项，于是同一句里两张具名的
真实牌文整卡编译为 `[]`。本轮把该模板扩到"逐项解析"，并把口径钉死在测试里：

  1. 依据 **R8**（加入＝凭空造牌，不依赖牌库）与**词条规则第 10 项**（手牌满后无法增加）；
  2. **全有或全无**：任一项在卡池里找不到 ⇒ 整句拒绝、**零状态改动**（不允许"加了一半"）；
  3. 反例：项目符号缺数量（「和“计划”」）不得命中；**跨句**的两段加入（如 `air_strips`
     「将 1 张“布雷达 Ba.65”加入手中，将 1 张“RM 罗马号”置于卡组顶。」）不得被并成"一次加两张"；
  4. **延迟观察者保持拒绝**：`do_or_die`「本回合，友方单位被消灭时，将 1 张“爆破”和 1 张“生产”加入手中。」
     是"本回合 ＋ 时/后从句"，不是"打出即结算"；事件钩子与持续账本接入前整卡拒绝，
     否则它会以"打出立刻加两张"的错误语义被执行（如实拒绝，不是漏做，承接另记）。

跑：python -X utf8 tools/sim/test_sim_add_named_multi.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from effect_lang import compile_all, compile_effect  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


def card_of(facts, card_id):
    for cid, card in facts.catalog.cards.items():
        if cid == card_id:
            return card
    raise AssertionError('卡池里没有这张卡：%s' % card_id)


class MultiNamedAddTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, c in cls.facts.catalog.cards.items()
                            if c.get('type') == 'infantry')

    def fixture(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': [self.infantry, None, None, None]},
            'opp': {'support': [self.infantry, None, None, None]}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ── 正例：真实牌文编译 ─────────────────────────────────────────────
    def test_real_multi_named_cards_compile(self):
        """三张真实牌（两张部署、一张指令）此前整卡编译为 []，现在必须是 add_named_to_hand。"""
        for card_id in ('20_panzergrenadier', 'no_46_commando', 'protected_convoy'):
            text = card_of(self.facts, card_id).get('effect') or ''
            names = [item['name'] for item in (compile_all(text) or [])]
            self.assertIn('add_named_to_hand', names,
                          '%s 仍未编译：%s（%s）' % (card_id, names, text))

    # ── 正例：行为＝逐项各加各的数量 ─────────────────────────────────
    def test_each_item_is_added_with_its_own_count(self):
        gs, actions = self.fixture()
        before = len(gs.players['self'].hand)
        compiled = compile_effect('将 2 张“爆破”和 1 张“计划”加入手中。')
        self.assertIsNotNone(compiled, '多张具名加入未编译')
        self.assertEqual(compiled['name'], 'add_named_to_hand')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(len(gs.players['self'].hand), before + 3)
        names = sorted(gs.facts.get(inst.card_id)['name'] for inst in gs.players['self'].hand)
        self.assertEqual(names.count('爆破'), 2)
        self.assertEqual(names.count('计划'), 1)

    def test_real_card_run_adds_both_named_cards(self):
        """真卡（护送航运）跑一遍：手里真的多出“生产”和“计划”。"""
        gs, actions = self.fixture()
        text = card_of(self.facts, 'protected_convoy').get('effect') or ''
        compiled = compile_effect(text)
        self.assertIsNotNone(compiled, text)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result.get('reason'))
        names = [gs.facts.get(inst.card_id)['name'] for inst in gs.players['self'].hand]
        self.assertIn('生产', names)
        self.assertIn('计划', names)

    # ── 反例：全有或全无 ─────────────────────────────────────────────
    def test_unknown_item_refuses_whole_sentence_without_state_change(self):
        gs, actions = self.fixture()
        before = [inst.inst for inst in gs.players['self'].hand]
        compiled = compile_effect('将 1 张“爆破”和 1 张“不存在的卡”加入手中。')
        self.assertIsNotNone(compiled, '整句仍应编译（拒绝发生在运行时，理由可打印）')
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('不存在的卡', result['reason'])
        self.assertEqual([inst.inst for inst in gs.players['self'].hand], before,
                         '任一项找不到时不得"加了一半"')

    def test_item_without_count_is_refused(self):
        self.assertEqual(compile_all('将 1 张“爆破”和“计划”加入手中。'), [],
                         '缺数量的项不得被当成具名项命中')

    def test_cross_sentence_clauses_are_not_merged(self):
        """air_strips 是两句：只有第一句是"加入手中"，跑一次只加 1 张。"""
        gs, actions = self.fixture()
        text = card_of(self.facts, 'air_strips').get('effect') or ''
        compiled = compile_effect(text)
        self.assertIsNotNone(compiled, text)
        self.assertEqual(compiled['name'], 'add_named_to_hand')
        before = len(gs.players['self'].hand)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(len(gs.players['self'].hand), before + 1)

    # ── 回归：单张形态不变 ───────────────────────────────────────────
    def test_single_item_form_unchanged(self):
        gs, actions = self.fixture()
        before = len(gs.players['self'].hand)
        compiled = compile_effect('将 1 张“铁锤”加入手中。')
        self.assertEqual(compiled['name'], 'add_named_to_hand')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(len(gs.players['self'].hand), before + 1)

    # ── 如实拒绝：延迟观察者 ─────────────────────────────────────────
    def test_delayed_observer_form_stays_refused(self):
        # 轮 335：`do_or_die` 已由 `effects_turn_modifier_compile` 补编译模板
        #（只登记回合标记，仍不是「打出即结算」）⇒ 断言改为编译到该模板。
        text = card_of(self.facts, 'do_or_die').get('effect') or ''
        plans = compile_all(text)
        self.assertEqual([p['name'] for p in plans], ['turnmod_friendly_death_add_named_pair'])
        self.assertNotEqual(plans[0]['name'], 'add_named_to_hand',
                            '不得按打出即结算编译：%s' % text)

    # ── 端到端：真入口（部署事件／指令打出）────────────────────────────
    def test_deploy_path_adds_both_cards(self):
        """20_panzergrenadier 走**真实部署入口**：部署后手里多出“35(t) 坦克”和“协同作战”。"""
        from facts import HAND
        gs, actions = self.fixture()
        gs.players['self'].command_points = 30
        inst = gs.new_instance('20_panzergrenadier', 'self', HAND)
        gs.players['self'].hand.append(inst)
        before = len(gs.players['self'].hand)
        result = actions.deploy('self', inst)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        names = [gs.facts.get(card.card_id)['name'] for card in gs.players['self'].hand]
        self.assertIn('35(t) 坦克', names)
        self.assertIn('协同作战', names)
        self.assertEqual(len(gs.players['self'].hand), before + 1, '部署本身 −1，加入两张 ⇒ 净 +1')

    def test_order_path_adds_both_cards(self):
        """protected_convoy 走**真实指令入口**：打出后手里多出“生产”和“计划”。"""
        from facts import HAND
        gs, actions = self.fixture()
        gs.players['self'].command_points = 30
        inst = gs.new_instance('protected_convoy', 'self', HAND)
        gs.players['self'].hand.append(inst)
        before = len(gs.players['self'].hand)
        result = actions.play_order('self', inst)
        self.assertTrue(result.get('ok', True), result)
        names = [gs.facts.get(card.card_id)['name'] for card in gs.players['self'].hand]
        self.assertIn('生产', names)
        self.assertIn('计划', names)
        self.assertEqual(len(gs.players['self'].hand), before + 1, '打出本身 −1，加入两张 ⇒ 净 +1')


if __name__ == '__main__':
    unittest.main()
