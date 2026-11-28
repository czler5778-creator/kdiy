"""`effects_hq_defense` 的正反用例（ITEM-0091 第二十八批，Lead 写域）。

本层只做一条模板：`hq_defense_from_event`，效果值＝**本次事件的伤害量**。
重点证明三件事：①6 张真实牌确实编译；②整句锚定，多一个子句就拒绝；
③`run` 缺 `amount=` 时**拒绝且不改状态**，给了才按量加总部防御力。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import coverage_multi, compile_all, compile_effect
from facts import CardFacts
from scenario import build_state

REAL_CARDS = ('461st_rifles', '845th_rifles', '7th_alpini_regiment',
              '80th_pasubio', '9_2_coastal_gun', 'fiat_g_50')
REFUSED_TEXTS = (
    '本单位受到伤害时，使友方总部获得等量的防御力，并抽 1 张牌。',   # 多一个子句
    '本单位造成伤害时，使友方总部获得同等防御力和 +2 攻击力。',       # 混入未建模对象
    '使友方总部获得 +2 防御力。',                                    # 历史 hq_defense 的形状
    '本单位造成伤害时，使敌方总部获得同等防御力。',                    # 不是友方总部
)


class HqDefenseLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile_and_are_complete(self):
        coverage = coverage_multi(self.facts)
        for card_id in REAL_CARDS:
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect'].strip()
                compiled = compile_effect(text, self.facts.get(card_id)['type'])
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], 'hq_defense_from_event', text)
                self.assertFalse(compiled.get('partial'),
                                 '%s 的触发（本单位造成/受到伤害时）已归类，不应是 partial' % card_id)
        self.assertGreaterEqual(coverage['complete'], 1058)

    def test_anchor_refuses_anything_with_extra_clauses(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn('hq_defense_from_event', names, text)

    def test_run_refuses_without_the_event_amount_and_changes_nothing(self):
        gs = build_state(self.facts, {'self': {'cp': 20}, 'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = compile_effect('本单位造成伤害时，使友方总部获得同等防御力。', 'infantry')
        before = gs.players['self'].hq
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'], '缺 amount 必须拒绝')
        self.assertIn('伤害量', result['reason'])
        self.assertEqual(gs.players['self'].hq, before, '拒绝时不得改动总部')
        self.assertEqual(actions.mutations, [], '拒绝时不得产生变更记录')

    def test_run_adds_the_event_amount(self):
        gs = build_state(self.facts, {'self': {'cp': 20}, 'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = compile_effect('本单位受到伤害时，使友方总部获得等量的防御力。', 'infantry')
        before = gs.players['self'].hq
        result = compiled['run'](actions, 'self', amount=3)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['defense'], 3)
        self.assertEqual(gs.players['self'].hq, before + 3)


class HqDefenseWiringTests(unittest.TestCase):
    """第三十批：受伤触发**真的接进了 damage.py**（此前完全没有入口）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_taking_damage_grants_hq_defense(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['461st_rifles']},   # 本单位受到伤害时，友方总部 +等量
            'opp': {'cp': 20, 'frontline': ['infantry_regiment_13']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        victim = gs.players['self'].frontline[0]
        before = gs.players['self'].hq
        from damage import damage_unit
        dealt = damage_unit(actions, victim, 3, source='测试')
        self.assertEqual(dealt, 3)
        self.assertEqual(gs.players['self'].hq, before + 3,
                         '受伤 3 点 → 友方总部获得等量防御力（+3）')
        triggers = gs.damage_triggers
        self.assertEqual(len(triggers), 1, triggers)
        self.assertEqual(triggers[0]['template'], 'hq_defense_from_event')

    def test_dealt_damage_trigger_is_wired_in_combat(self):
        """第三十一批：「本单位造成伤害时」已由 `combat.attack` 派发。"""
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['7th_alpini_regiment']},   # 造成伤害时，友方总部 +同等
            'opp': {'cp': 20, 'frontline': ['infantry_regiment_13']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].frontline[0]
        victim = gs.players['opp'].frontline[0]
        before = gs.players['self'].hq
        from combat import Combat
        result = Combat(actions).attack('self', attacker, target=victim)
        self.assertTrue(result['ok'], result)
        dealt = result['damage_dealt']
        self.assertGreater(dealt, 0, '这一击必须真的造成伤害，否则触发没有意义')
        self.assertEqual(gs.players['self'].hq, before + dealt,
                         '造成 %d 点伤害 → 友方总部 +%d' % (dealt, dealt))
        self.assertEqual(gs.dealt_damage_triggers[0]['template'], 'hq_defense_from_event')

    def test_inhibited_source_does_not_trigger(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['461st_rifles']},
            'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        victim = gs.players['self'].frontline[0]
        victim.inhibit()
        before = gs.players['self'].hq
        from damage import damage_unit
        damage_unit(actions, victim, 3, source='测试')
        self.assertEqual(gs.players['self'].hq, before, '被抑制的牌文不再有该能力')


class DispatchMigrationTests(unittest.TestCase):
    """第三十五批：伤害触发纳入 `triggers.RuleRegistry` 统一派发。

    迁移期保留"无注册表时直调"的回退，本用例断言**两条路径结果一致**——
    这正是迁移期间必须守住的等价性。
    """

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _run(self, with_registry):
        from damage import damage_unit
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['461st_rifles']},
            'opp': {'cp': 20}})
        rules = (RuleRegistry().as_actions_rules() if with_registry
                 else {'damaged': [], 'drawn': [], 'dealt_damage': []})
        actions = Actions(gs, rules)
        victim = gs.players['self'].frontline[0]
        before = gs.players['self'].hq
        damage_unit(actions, victim, 3, source='测试')
        return {'hq_delta': gs.players['self'].hq - before,
                'triggers': [t['template'] for t in getattr(gs, 'damage_triggers', [])],
                'mutations': len(actions.mutations)}

    def test_registry_path_is_available(self):
        from triggers import RuleRegistry
        rules = RuleRegistry().as_actions_rules()
        self.assertIn('damaged', rules, '伤害触发必须登记在规则注册表里')
        self.assertIn('drawn', rules, '抽牌触发必须登记在规则注册表里')

    def test_registry_dispatch_fires_the_trigger(self):
        """第三十七批：回退已删除——触发**只**经 RuleRegistry 派发。"""
        registry = self._run(True)
        self.assertEqual(registry['hq_delta'], 3)
        self.assertEqual(registry['triggers'], ['hq_defense_from_event'])

    def test_empty_registry_dispatches_nothing(self):
        """负例：空注册表（没有 damaged 规则）下不得有任何触发、不得改动状态。"""
        empty = self._run(False)
        self.assertEqual(empty['triggers'], [], '空注册表下不得派发任何触发')
        self.assertEqual(empty['hq_delta'], 0, '空注册表下总部不该变化')


    def test_machine_session_uses_the_registry(self):
        """第三十六批：机器对局（match_session）必须带规则注册表。

        盘点发现生产路径里只有它还在传空注册表——也就是说**真实对局里触发根本不派发**。
        这里用源码级守卫钉住（比行为测试更便宜，且能防回退）：
        一旦有人把它改回 `{}`，本用例立刻红。
        """
        import pathlib
        src = (pathlib.Path(__file__).resolve().parent / 'match_session.py').read_text(
            encoding='utf-8')
        self.assertNotIn('Actions(candidate, {})', src,
                         '机器对局不得再传空注册表（触发会静默不派发）')
        self.assertIn('RuleRegistry().as_actions_rules()', src)
        self.assertIn('from triggers import RuleRegistry', src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
