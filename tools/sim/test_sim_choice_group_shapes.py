"""抉择分支补缺的正反用例（ITEM-0091，goal 第 15 批）。

证明：①三张真实牌编译到 `choice` 且**不再是 partial**（两条分支都落表）；
②`strategic_focus` 的**筛选词抉择**按分支打不同兵种（R3：双方都打）；
③`men_of_steel` 分支 0 给所有友方单位挂重甲（`Combat.heavy_armor` 读到 1）、分支 1 把具名牌加入手牌；
④`supply_priorities` 分支 0 打所有单位 1 点、分支 1 完全修复所有单位；
⑤没有 choice ⇒ 如实拒绝且零改动；越界 choice ⇒ 拒绝。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state

CARDS = ('strategic_focus', 'men_of_steel', 'supply_priorities')


def _infantry_defense(facts, card_id):
    return facts.get(card_id).get('defense')


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_cards_compile_to_choice_with_two_branches(self):
        for cid in CARDS:
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], 'choice')
                self.assertFalse(compiled.get('partial'), compiled.get('partial_reason'))
                self.assertEqual(len(compiled['branches']), 2)


class BehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_filter_choice_damages_the_chosen_type_only(self):
        # 用高防御单位（`4th_guards_rifles` 防御 9）保证各自存活可读
        spec = {'self': {'cp': 30, 'frontline': ['4th_guards_rifles']},
                'opp': {'cp': 30, 'frontline': ['4th_guards_rifles']}}
        gs, actions = self._setup(spec)
        plan = self._plan('strategic_focus')
        result = plan['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['type_word'], '陆军')
        # 双方陆军都掉 5 点（R3：无阵营词＝含友方与敌方）
        for side in ('self', 'opp'):
            inst = gs.players[side].units_on_board()[0]
            self.assertEqual(inst.damage, 5, '双方陆军都应受到 5 点伤害')

    def test_men_of_steel_branch_zero_grants_heavy_armor(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['102nd_rifles']},
                                   'opp': {'cp': 30}})
        plan = self._plan('men_of_steel')
        result = plan['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        unit = gs.players['self'].units_on_board()[0]
        self.assertIn('heavyArmor1', unit.granted_keywords)
        self.assertEqual(Combat(actions).heavy_armor(unit), 1, '重甲应被战斗层读到')
        self.assertEqual(gs.players['self'].hand, [], '分支 0 不加手牌')

    def test_men_of_steel_branch_one_adds_the_named_card(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['102nd_rifles']},
                                   'opp': {'cp': 30}})
        plan = self._plan('men_of_steel')
        result = plan['run'](actions, 'self', choice=1)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), 1, '分支 1 应把具名牌加入手牌')
        unit = gs.players['self'].units_on_board()[0]
        self.assertNotIn('heavyArmor1', getattr(unit, 'granted_keywords', set()))

    def test_supply_priorities_damages_or_repairs_all(self):
        spec = {'self': {'cp': 30, 'frontline': ['4th_guards_rifles']},
                'opp': {'cp': 30, 'frontline': ['4th_guards_rifles']}}
        gs, actions = self._setup(spec)
        plan = self._plan('supply_priorities')
        result = plan['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        for side in ('self', 'opp'):
            self.assertEqual(gs.players[side].units_on_board()[0].damage, 1)
        # 分支 1：完全修复所有单位
        gs.players['self'].units_on_board()[0].damage = 1
        gs.players['opp'].units_on_board()[0].damage = 1
        healed = plan['run'](actions, 'self', choice=1)
        self.assertTrue(healed['ok'], healed)
        for side in ('self', 'opp'):
            self.assertEqual(gs.players[side].units_on_board()[0].damage, 0, '应被完全修复')

    def test_missing_or_invalid_choice_is_refused_with_zero_change(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['102nd_rifles']},
                                   'opp': {'cp': 30, 'support': ['102nd_rifles']}})
        plan = self._plan('men_of_steel')
        refused = plan['run'](actions, 'self')
        self.assertFalse(refused['ok'])
        self.assertEqual(gs.players['self'].hand, [])
        for side in ('self', 'opp'):
            self.assertNotIn('heavyArmor1',
                             getattr(gs.players[side].units_on_board()[0], 'granted_keywords', set()))
        invalid = plan['run'](actions, 'self', choice=2)
        self.assertFalse(invalid['ok'])
        self.assertEqual(gs.players['self'].hand, [])

class GroupTemporaryAttackTests(unittest.TestCase):
    """goal 第 16 批：群体**临时**攻击力修正（`group_temporary_attack`）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_barrage_and_plan_d_compile(self):
        for cid in ('barrage', 'plan_d'):
            with self.subTest(cid=cid):
                compiled = self._plan(cid)
                self.assertEqual(compiled['name'], 'choice')
                self.assertFalse(compiled.get('partial'))
                self.assertEqual(len(compiled['branches']), 2)

    def test_barrage_debuffs_only_enemy_units_and_expires(self):
        spec = {'self': {'cp': 30, 'frontline': ['4th_guards_rifles']},
                'opp': {'cp': 30, 'frontline': ['4th_guards_rifles']}}
        gs, actions = self._setup(spec)
        result = self._plan('barrage')['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        enemy = gs.players['opp'].units_on_board()[0]
        friend = gs.players['self'].units_on_board()[0]
        self.assertEqual(enemy.attack_delta, -4, '敌方单位应 -4 攻击力')
        self.assertEqual(friend.attack_delta, 0, '友方单位不受影响')
        self.assertTrue(enemy.temporary_buffs, '必须记进临时账（本回合）')
        # 到期回收（回合结束调用）
        gs.turn += 1
        enemy.expire_temporary_buffs(gs.turn)
        self.assertEqual(enemy.attack_delta, 0, '临时修正在回合结束后应回收')

    def test_plan_d_buffs_only_friendly_units(self):
        spec = {'self': {'cp': 30, 'frontline': ['4th_guards_rifles']},
                'opp': {'cp': 30, 'frontline': ['4th_guards_rifles']}}
        gs, actions = self._setup(spec)
        result = self._plan('plan_d')['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        friend = gs.players['self'].units_on_board()[0]
        enemy = gs.players['opp'].units_on_board()[0]
        self.assertEqual(friend.attack_delta, 2, '友方单位应 +2 攻击力')
        self.assertEqual(enemy.attack_delta, 0, '敌方单位不受影响')

class SharedTailExpansionTests(unittest.TestCase):
    """goal 第 17 批：共享尾部展开（`120mm_m1_gun`／`escort_group`）＋部署抉择授予常驻被动。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_both_cards_compile_to_two_real_branches(self):
        expected = {'escort_group': 'shuffle_named_into_deck',
                    '120mm_m1_gun': 'double_damage_vs_type'}
        for cid, template in expected.items():
            with self.subTest(cid=cid):
                compiled = self._plan(cid)
                self.assertEqual(compiled['name'], 'choice')
                self.assertFalse(compiled.get('partial'), compiled.get('partial_reason'))
                self.assertEqual([b['name'] for b in compiled['branches']],
                                 [template, template])

    def test_escort_group_shuffles_the_chosen_named_card(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['escort_group']}, 'opp': {'cp': 30}})
        plan = self._plan('escort_group')
        before = len(gs.players['self'].deck)
        result = plan['run'](actions, 'self', choice=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].deck), before + 1)
        self.assertEqual(gs.players['self'].deck[-1].card_id, 'materials', '分支 0 ＝洗入“原料”')
        second = plan['run'](actions, 'self', choice=1)
        self.assertTrue(second['ok'], second)
        self.assertEqual(gs.players['self'].deck[-1].card_id, 'armaments', '分支 1 ＝洗入“军备”')

    def test_deploy_choice_grants_the_standing_passive(self):
        spec = {'self': {'cp': 40, 'hand': ['120mm_m1_gun']}, 'opp': {'cp': 30}}
        gs, actions = self._setup(spec)
        inst = gs.players['self'].hand[0]
        deployed = actions.deploy('self', inst, choice=0)
        self.assertTrue(deployed.get('ok'), deployed)
        actions.drain_events(deployed['event'])
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == '120mm_m1_gun')
        granted = getattr(unit, 'granted_passives', {}) or {}
        self.assertIn('double_damage_vs_type', granted)
        self.assertEqual(granted['double_damage_vs_type'].get('type_key'), '空军')
        import passives
        specs = passives.unit_specs(gs, unit)
        self.assertTrue(specs, '被动层应读到抉择授予的被动')
        self.assertEqual(specs[0].get('type_key'), '空军')

    def test_without_choice_nothing_happens(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['escort_group']}, 'opp': {'cp': 30}})
        plan = self._plan('escort_group')
        refused = plan['run'](actions, 'self')
        self.assertFalse(refused['ok'])
        self.assertEqual(gs.players['self'].deck, [], '没有分支号时不得洗入任何牌')

class MobilizeAndStripTests(unittest.TestCase):
    """goal 第 18 批：`grant_keyword` 词表补「动员」＋新模板「失去词条」（`strip_keywords`）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_sortie_and_magic_compile_with_expected_branches(self):
        expected = {'sortie': ['grant_keyword', 'add_named_to_hand'],
                    'magic': ['heal_or_repair', 'strip_keywords']}
        for cid, names in expected.items():
            with self.subTest(cid=cid):
                compiled = self._plan(cid)
                self.assertEqual(compiled['name'], 'choice')
                self.assertFalse(compiled.get('partial'), compiled.get('partial_reason'))
                self.assertEqual([b['name'] for b in compiled['branches']], names)

    def test_deploy_grant_mobilize_reaches_the_unit(self):
        # `h75c1`「部署：使 1 个友方单位获得动员。」——词表补「动员」后才命中
        gs, actions = self._setup({'self': {'cp': 40, 'hand': ['h75c1'],
                                            'support': ['102nd_rifles']}, 'opp': {'cp': 30}})
        plan = self._plan('h75c1')
        target = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == '102nd_rifles')
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['keyword'], 'mobilize')
        self.assertIn('mobilize', target.granted_keywords)

    def test_strip_keywords_branch_removes_guard_ambush_and_smoke(self):
        gs, actions = self._setup({'self': {'cp': 30}, 'opp': {'cp': 30, 'frontline': ['102nd_rifles']}})
        plan = self._plan('magic')
        target = gs.players['opp'].units_on_board()[0]
        result = plan['run'](actions, 'self', choice=1, target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(set(result['stripped']), {'guard', 'ambush', 'smokescreen'})
        self.assertTrue({'guard', 'ambush', 'smokescreen'} <= target.removed_keywords)
        self.assertTrue(target.lost_smokescreen, '烟幕被剥夺时引擎位要置上')

    def test_magic_repair_branch_heals_the_target(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['4th_guards_rifles']}, 'opp': {'cp': 30}})
        plan = self._plan('magic')
        target = gs.players['self'].units_on_board()[0]
        target.damage = 3
        result = plan['run'](actions, 'self', choice=0, target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.damage, 0, '分支 0 ＝完全修复')

    def test_unregistered_keyword_is_refused(self):
        compiled = compile_effect('使 1 个单位失去飞行。')
        self.assertTrue(compiled is None or compiled['name'] != 'strip_keywords',
                        '未登记词条不得编译成 strip_keywords')


if __name__ == '__main__':
    unittest.main(verbosity=2)
