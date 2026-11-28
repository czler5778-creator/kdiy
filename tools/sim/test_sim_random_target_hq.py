"""**R54**：随机目标池＝敌方单位 ∪ 敌方总部（`effects_random_target_hq`）的正反验证。

完成判据：
  ① 目标池合法：只有**敌方**单位＋敌方总部；`include_hq=False` 时不含总部；敌方空场时池＝总部；
     任何一次抽样都**不会**伤到友方单位或己方总部；
  ② 真实卡实测：`3rd_maizuru_snlf`（1 点伤害＋压制）／`halifax_b_mk_i`（等同于攻击力的伤害）／
     `no_10_commando`（1 点伤害）三张牌文的"随机 1 个敌方目标"体我们逐张跑出可观察结果；
  ③ R54 行为：抽到单位 ⇒ `damage.damage_unit` ＋（可选）`inst.pin`；抽到总部 ⇒ `damage.damage_hq`
     ＋**压制被跳过并记日志**；被这次伤害消灭的单位不再压制；
  ④ 确定性（裁定 R2）：同种子两次逐字段一致，不同种子可分辨；
  ⑤ 反例：缺上下文／非正伤害量 ⇒ 拒绝且零改动；无目标 ⇒ 零改动。

只跑本文件：`python -X utf8 tools/sim/test_sim_random_target_hq.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402,F401  （先触发 discover，避开 action_cost_* 的既有循环 import）
import effects_random_target_hq as r54  # noqa: E402
from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

# 本轮 R54 点名的三张真实卡（"随机对 1 个敌方目标"类）
R54_CARDS = ('3rd_maizuru_snlf', 'halifax_b_mk_i', 'no_10_commando')
ENEMY_UNITS = ('102_grenadier_vet', '102_grenadier_vet')


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def arena(self, seed=0, opp_support=ENEMY_UNITS, opp_frontline=(), hq=20,
              self_support=()):
        """只搭"敌方有目标"的空局；`actions.deck` 用**种子化** Deck（RNG 同源）。"""
        spec = {'self': {'cp': 30, 'support': list(self_support)},
                'opp': {'cp': 30, 'support': list(opp_support),
                        'frontline': list(opp_frontline)}}
        gs = build_state(self.facts, spec, hq_defense=hq)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=seed)
        return gs, actions

    def hq_seed(self, limit=64):
        """找出一个会让"单位+总部"池抽到总部的种子（确定性）。"""
        for seed in range(limit):
            gs, actions = self.arena(seed=seed)
            chosen = r54.choose_random_target(actions, 'self')
            if chosen['picked'] is not None and chosen['picked']['kind'] == r54.HQ:
                return seed
        self.fail('找不到抽到总部的种子（池/随机源可疑）')

    def unit_seed(self, limit=64):
        for seed in range(limit):
            gs, actions = self.arena(seed=seed)
            chosen = r54.choose_random_target(actions, 'self')
            if chosen['picked'] is not None and chosen['picked']['kind'] == r54.UNIT:
                return seed
        self.fail('找不到抽到单位的种子')


class PoolTests(_Base):
    def test_pool_is_enemy_units_plus_hq(self):
        gs, actions = self.arena()
        plan = r54.plan_random_target(actions, 'self')
        self.assertEqual(plan['unit_count'], 2)
        self.assertEqual(plan['size'], 3)
        self.assertTrue(plan['hq_included'])
        self.assertEqual([row['kind'] for row in plan['pool']],
                         [r54.UNIT, r54.UNIT, r54.HQ], '总部固定排在最后')
        for row in plan['pool']:
            self.assertEqual(row['side'], 'opp', '池里只有敌方目标')
        self.assertEqual(plan['rng'], 'actions.deck.rng')

    def test_include_hq_false(self):
        gs, actions = self.arena()
        plan = r54.plan_random_target(actions, 'self', include_hq=False)
        self.assertEqual(plan['size'], 2)
        self.assertFalse(plan['hq_included'])
        for seed in range(8):
            gs, actions = self.arena(seed=seed)
            result = r54.apply_damage_to_random_target(actions, 'self', 1,
                                                       include_hq=False)
            self.assertEqual(result['kind'], r54.UNIT, '不含总部时只能抽到单位')
            self.assertEqual(gs.players['opp'].hq, 20, '总部不掉防')

    def test_empty_board_pool_is_hq_only(self):
        gs, actions = self.arena(opp_support=())
        plan = r54.plan_random_target(actions, 'self')
        self.assertEqual(plan['size'], 1)
        self.assertEqual(plan['unit_count'], 0)
        result = r54.apply_damage_to_random_target(actions, 'self', 2)
        self.assertEqual(result['kind'], r54.HQ)
        self.assertEqual(gs.players['opp'].hq, 18)

    def test_pool_never_contains_friendly_targets(self):
        gs, actions = self.arena(self_support=('102_grenadier', '102_grenadier_vet'))
        friendly = [inst.inst for inst in gs.players['self'].units_on_board()]
        for seed in range(16):
            gs, actions = self.arena(seed=seed,
                                     self_support=('102_grenadier', '102_grenadier_vet'))
            plan = r54.plan_random_target(actions, 'self')
            ids = {row['inst'] for row in plan['pool']}
            self.assertFalse(ids & set(friendly), '友方单位绝不能进池')
            result = r54.apply_damage_to_random_target(actions, 'self', 1)
            self.assertEqual(result['actor'], 'self')
            self.assertEqual(result['target_side'], 'opp', '池里只有敌方目标')


class RealCardTests(_Base):
    """三张真实卡的牌文体逐张跑出可观察结果（触发面由 Lead 接线，这里验"随机目标体"）。"""

    def test_3rd_maizuru_unit_branch_damages_and_pins(self):
        gs, actions = self.arena(seed=self.unit_seed())
        result = r54.apply_damage_to_random_target(actions, 'self', 1, suppress=True)
        self.assertEqual(result['kind'], r54.UNIT)
        inst = gs.find(result['inst'])
        self.assertEqual(inst.damage, 1, '「造成 1 点伤害」')
        self.assertTrue(inst.suppressed, '「并压制」——抽到单位时压制真的生效')
        self.assertEqual(result['dealt'], 1)

    def test_3rd_maizuru_hq_branch_damages_but_skips_suppress(self):
        gs, actions = self.arena(seed=self.hq_seed())
        before = gs.players['opp'].hq
        result = r54.apply_damage_to_random_target(actions, 'self', 1, suppress=True)
        self.assertEqual(result['kind'], r54.HQ)
        self.assertEqual(result['dealt'], 1)
        self.assertEqual(gs.players['opp'].hq, before - 1, '总部真的掉 1 点防御力')
        self.assertFalse(result['suppressed'], 'R54：抽到总部不压制')
        self.assertTrue(result['suppress_skipped'])
        self.assertIn(('random_target_hq_suppress_skipped', 'self', 'opp', 1), gs.log,
                      '压制被跳过必须留痕')
        for inst in gs.players['opp'].units_on_board():
            self.assertFalse(inst.suppressed, '其他单位不得被压制')

    def test_halifax_damage_equals_attacker_attack(self):
        """`halifax_b_mk_i`「造成等同于其攻击力的伤害」——伤害量＝被部署轰炸机的攻击力。"""
        bomber = 'halifax_b_mk_i'
        attack = self.facts.get(bomber)['attack']
        self.assertGreater(attack, 1)
        gs, actions = self.arena(seed=self.unit_seed(), hq=30)
        result = r54.apply_damage_to_random_target(actions, 'self', attack)
        self.assertEqual(result['dealt'], attack)
        gs, actions = self.arena(seed=self.hq_seed(), hq=30)
        result = r54.apply_damage_to_random_target(actions, 'self', attack)
        self.assertEqual(result['kind'], r54.HQ)
        self.assertEqual(gs.players['opp'].hq, 30 - attack, '总部掉等同于攻击力的防御力')
        self.assertFalse(result['suppressed'], '该牌不压制，总部分支自然不压制')

    def test_no_10_commando_unit_branch(self):
        gs, actions = self.arena(seed=self.unit_seed())
        result = r54.apply_damage_to_random_target(actions, 'self', 1)
        self.assertEqual(result['kind'], r54.UNIT)
        self.assertEqual(gs.find(result['inst']).damage, 1)
        self.assertFalse(result['suppressed'], '该牌没有压制')

    def test_r54_cards_are_real_and_use_the_random_target_body(self):
        for card_id in R54_CARDS:
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect']
                self.assertIn('随机对 1 个敌方目标', text)
                self.assertTrue(self.facts.get(card_id)['type'])


class SuppressSemanticsTests(_Base):
    def test_dead_unit_is_not_pinned(self):
        gs, actions = self.arena(seed=self.unit_seed())
        first = r54.apply_damage_to_random_target(actions, 'self', 1, suppress=True)
        victim = gs.find(first['inst'])
        # 用一个必杀的伤害量再抽一次（同种子 → 同一目标）
        gs, actions = self.arena(seed=self.unit_seed())
        result = r54.apply_damage_to_random_target(
            actions, 'self', self.facts.get(victim.card_id)['defense'] + 5, suppress=True)
        self.assertTrue(result['destroyed'], result)
        self.assertFalse(result['suppressed'], '已被消灭的单位不再压制')
        self.assertTrue(result['suppress_skipped'])
        self.assertIn(('random_target_suppress_skipped_dead', 'self', result['inst']),
                      gs.log)

    def test_units_receive_damage_not_hq(self):
        gs, actions = self.arena(seed=self.unit_seed())
        before_hq = gs.players['opp'].hq
        before = {inst.inst: inst.damage for inst in gs.players['opp'].units_on_board()}
        result = r54.apply_damage_to_random_target(actions, 'self', 1)
        self.assertEqual(gs.players['opp'].hq, before_hq, '抽到单位时总部不掉防')
        after = {inst.inst: inst.damage for inst in gs.players['opp'].units_on_board()}
        self.assertEqual(sum(after.values()) - sum(before.values()), 1)


class DeterminismTests(_Base):
    def test_same_seed_replays_identically(self):
        seed = self.unit_seed()
        outcomes = []
        for _ in range(2):
            gs, actions = self.arena(seed=seed)
            outcomes.append(r54.apply_damage_to_random_target(actions, 'self', 1,
                                                              suppress=True))
        self.assertEqual(outcomes[0], outcomes[1], '同种子必须逐字段一致（裁定 R2）')

    def test_different_seeds_can_differ(self):
        picks = set()
        for seed in range(12):
            gs, actions = self.arena(seed=seed)
            chosen = r54.choose_random_target(actions, 'self')
            picked = chosen['picked']
            picks.add((picked['kind'], picked['inst']))
        self.assertGreater(len(picks), 1, '不同种子应抽到不同目标')

    def test_hq_included_changes_the_pool(self):
        """含总部时池更大 ⇒ 至少有一个种子会抽到总部（R54 的实际影响）。"""
        kinds = set()
        for seed in range(24):
            gs, actions = self.arena(seed=seed)
            result = r54.apply_damage_to_random_target(actions, 'self', 1)
            kinds.add(result['kind'])
        self.assertEqual(kinds, {r54.UNIT, r54.HQ}, '含总部的池必须两种都能抽到')


class NegativeTests(_Base):
    def test_missing_context_is_refused(self):
        result = r54.apply_damage_to_random_target(None, 'self', 1)
        self.assertFalse(result['ok'])
        self.assertIn('上下文', result['reason'])
        self.assertEqual(r54.plan_random_target(None, 'self')['size'], 0)

    def test_non_positive_amount_is_refused_with_zero_change(self):
        gs, actions = self.arena(seed=self.unit_seed())
        before = {inst.inst: inst.damage for inst in gs.players['opp'].units_on_board()}
        before_hq = gs.players['opp'].hq
        for amount in (0, -3):
            with self.subTest(amount=amount):
                result = r54.apply_damage_to_random_target(actions, 'self', amount,
                                                           suppress=True)
                self.assertFalse(result['ok'])
                self.assertEqual(gs.players['opp'].hq, before_hq)
                after = {inst.inst: inst.damage
                         for inst in gs.players['opp'].units_on_board()}
                self.assertEqual(after, before, '拒绝路径零改动')
                for inst in gs.players['opp'].units_on_board():
                    self.assertFalse(inst.suppressed)

    def test_empty_enemy_board_still_targets_hq(self):
        gs = build_state(self.facts, {'self': {'cp': 30}, 'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=0)
        plan = r54.plan_random_target(actions, 'self')
        self.assertEqual(plan['size'], 1, 'R54：敌方空场时总部仍是目标')
        result = r54.apply_damage_to_random_target(actions, 'self', 1)
        self.assertEqual(result['kind'], r54.HQ)
        self.assertEqual(gs.players['opp'].hq, 19, '总部掉 1 点防御力')


if __name__ == '__main__':
    unittest.main(verbosity=2)
