"""**部署/行动惩罚 ＋ 揭示后触发**（`deploy_punish_family`）的正反验证（task-17）。

四张卡各一组：正例（真的产生可观察结果）＋ 反例（条件不满足 ⇒ `None` 且**零改动**）；
另有 ≥2 条"未命中零改动"用 `snapshot()` 逐字段比对（日志条数／伤害／压制／CP／延迟账本）。

只跑本文件：`python -X utf8 tools/sim/test_sim_deploy_punish_family.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402,F401  （先触发 discover，避开既有循环 import）
import deploy_punish_family as family  # noqa: E402
import effects_random_target_hq as random_target  # noqa: E402
from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

ENEMY = ('102_grenadier_vet', '102_grenadier_vet')


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self, self_support=(), self_hand=(), enemy_support=ENEMY,
              cp=30, seed=0):
        gs = build_state(self.facts, {
            'self': {'cp': cp, 'support': list(self_support),
                     'hand': list(self_hand)},
            'opp': {'cp': 30, 'support': list(enemy_support)}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=seed)
        return gs, actions

    def deploy_quiet(self, actions, deployed):
        """轮 324（Lead 集成）：生产路径 `actions.deploy` 已自动派发本层观察者，
        本文件是**单元级**用例，需先静音生产钩子再直接调函数，避免同一事件算两次。"""
        saved = (family.on_friendly_mountain_deployed, family.on_t34_deployed,
                 family.on_enemy_unit_deployed, family.on_enemy_unit_acted,
                 family.on_revealed)
        family.on_friendly_mountain_deployed = lambda *a, **k: None
        family.on_t34_deployed = lambda *a, **k: None
        family.on_enemy_unit_deployed = lambda *a, **k: None
        family.on_enemy_unit_acted = lambda *a, **k: None
        family.on_revealed = lambda *a, **k: None
        try:
            return actions.deploy('self', deployed)
        finally:
            (family.on_friendly_mountain_deployed, family.on_t34_deployed,
             family.on_enemy_unit_deployed, family.on_enemy_unit_acted,
             family.on_revealed) = saved

    def self_unit(self, gs, card_id):
        return next(inst for inst in gs.players['self'].units_on_board()
                    if inst.card_id == card_id)

    def seed_for(self, kind, attempts=64):
        """找一个会让 R54 目标池抽到 `kind`（unit/hq）的种子。"""
        for seed in range(attempts):
            gs, actions = self.state(self_support=(family.CARD_MAIZURU,),
                                     seed=seed)
            chosen = random_target.choose_random_target(actions, 'self')
            if chosen['picked'] is not None and chosen['picked']['kind'] == kind:
                return seed
        self.fail('找不到种子：%s' % kind)

    def assert_zero_change(self, before, actions):
        after = family.snapshot(actions)
        self.assertEqual(after, before, '未命中必须零改动')


class EnemyPunishTests(_Base):
    """① `fw_ta_152_vet`：敌方单位行动/部署后压制（直到回合结束）。"""

    def test_acted_pins_enemy_unit(self):
        gs, actions = self.state(self_support=(family.CARD_ENEMY_PUNISH,))
        enemy = gs.players['opp'].units_on_board()[0]
        result = family.on_enemy_unit_acted(actions, 'self', enemy)
        self.assertIsNotNone(result)
        self.assertTrue(enemy.suppressed, '敌方单位行动后必须被压制')
        self.assertEqual(result['target'], enemy.inst)
        self.assertEqual(result['phase'], 'acted')
        self.assertEqual(len(family.layer_logs(gs)), 1, '命中恰写一行 gs.log')

    def test_deployed_pins_enemy_unit(self):
        gs, actions = self.state(self_support=(family.CARD_ENEMY_PUNISH,))
        enemy = gs.players['opp'].units_on_board()[1]
        result = family.on_enemy_unit_deployed(actions, 'self', enemy)
        self.assertIsNotNone(result)
        self.assertEqual(result['phase'], 'deployed')
        self.assertTrue(enemy.suppressed)

    def test_no_observer_is_a_miss_with_zero_change(self):
        gs, actions = self.state()                       # 观察者不在场
        enemy = gs.players['opp'].units_on_board()[0]
        before = family.snapshot(actions)
        self.assertIsNone(family.on_enemy_unit_acted(actions, 'self', enemy))
        self.assertIsNone(family.on_enemy_unit_deployed(actions, 'self', enemy))
        self.assertFalse(enemy.suppressed)
        self.assert_zero_change(before, actions)

    def test_friendly_unit_is_not_punished(self):
        gs, actions = self.state(self_support=(family.CARD_ENEMY_PUNISH, 'm6'))
        friendly = self.self_unit(gs, 'm6')
        before = family.snapshot(actions)
        self.assertIsNone(family.on_enemy_unit_acted(actions, 'self', friendly))
        self.assertFalse(friendly.suppressed, '只惩罚敌方单位')
        self.assert_zero_change(before, actions)

    def test_already_suppressed_and_immune_are_misses(self):
        gs, actions = self.state(self_support=(family.CARD_ENEMY_PUNISH,))
        enemy = gs.players['opp'].units_on_board()[0]
        self.assertIsNotNone(family.on_enemy_unit_acted(actions, 'self', enemy))
        before = family.snapshot(actions)
        self.assertIsNone(family.on_enemy_unit_acted(actions, 'self', enemy),
                          '已压制 ⇒ 未命中')
        self.assert_zero_change(before, actions)
        # 「无法被压制」的敌人：压制前只读预检 ⇒ 未命中（不写本层日志）
        gs2, actions2 = self.state(self_support=(family.CARD_ENEMY_PUNISH,),
                                   enemy_support=('tiger_ih',))
        tiger = gs2.players['opp'].units_on_board()[0]
        tiger.protect_flags.add('无法被压制')
        before2 = family.snapshot(actions2)
        self.assertIsNone(family.on_enemy_unit_acted(actions2, 'self', tiger))
        self.assertFalse(tiger.suppressed)
        self.assert_zero_change(before2, actions2)


class MaizuruTests(_Base):
    """② `3rd_maizuru_snlf`：友方山地部署/加入 ⇒ 随机 1 个敌方目标 1 伤＋压制（R54）。"""

    def _run(self, seed, deployed_card='13_gebirgsjger'):
        gs, actions = self.state(self_support=(family.CARD_MAIZURU,),
                                 self_hand=(deployed_card,), seed=seed)
        deployed = gs.players['self'].hand[0]
        out = self.deploy_quiet(actions, deployed)
        self.assertTrue(out['ok'], out)
        result = family.on_friendly_mountain_deployed(actions, 'self', deployed)
        return gs, actions, deployed, result

    def test_unit_branch_damages_and_pins(self):
        gs, actions, deployed, result = self._run(self.seed_for('unit'))
        self.assertIsNotNone(result)
        self.assertEqual(result['kind'], 'unit')
        self.assertEqual(result['dealt'], 1, '「造成 1 点伤害」')
        victim = gs.find(result['target'])
        self.assertEqual(victim.damage, 1)
        self.assertTrue(victim.suppressed, '抽到单位 ⇒ 伤害＋压制')
        self.assertEqual(len(family.layer_logs(gs)), 1, '命中恰写一行 gs.log')

    def test_hq_branch_damages_but_never_suppresses(self):
        gs, actions, deployed, result = self._run(self.seed_for('hq'))
        self.assertIsNotNone(result)
        self.assertEqual(result['kind'], 'hq')
        self.assertEqual(result['dealt'], 1)
        self.assertEqual(gs.players['opp'].hq, 19, 'R54：抽到总部只造成 1 点伤害')
        self.assertFalse(result['suppressed'], 'R54：抽到总部不压制')
        self.assertTrue(result['suppress_skipped'])
        for inst in gs.players['opp'].units_on_board():
            self.assertFalse(inst.suppressed, '其他单位不得被压制')

    def test_non_mountain_deploy_is_a_miss_with_zero_change(self):
        gs, actions = self.state(self_support=(family.CARD_MAIZURU,),
                                 self_hand=('102_grenadier',))
        deployed = gs.players['self'].hand[0]
        self.assertTrue(self.deploy_quiet(actions, deployed)['ok'])
        self.assertNotIn('alpine',
                         self.facts.effective_attributes(deployed))
        before = family.snapshot(actions)
        self.assertIsNone(family.on_friendly_mountain_deployed(actions, 'self', deployed))
        self.assert_zero_change(before, actions)

    def test_no_observer_is_a_miss(self):
        gs, actions = self.state(self_hand=('13_gebirgsjger',))
        deployed = gs.players['self'].hand[0]
        self.assertTrue(self.deploy_quiet(actions, deployed)['ok'])
        before = family.snapshot(actions)
        self.assertIsNone(family.on_friendly_mountain_deployed(actions, 'self', deployed))
        self.assert_zero_change(before, actions)


class T34FightTests(_Base):
    """③ `57th_rifles`：友方 T-34 部署/加入 ⇒ 随机与 1 个敌方单位战斗。"""

    def test_t34_fights_random_enemy_unit(self):
        gs, actions = self.state(self_support=(family.CARD_T34,),
                                 self_hand=('t34_1942',))
        deployed = gs.players['self'].hand[0]
        self.assertTrue(deployed.card_id.startswith(family.T34_PREFIX))
        self.assertTrue(self.deploy_quiet(actions, deployed)['ok'])
        enemy_pool = random_target.random_ops.enemy_targets(actions, 'self')
        self.assertTrue(enemy_pool, '夹具前提：敌方有单位')
        deployed_attack = deployed.current_stats(self.facts, gs)['attack']
        enemy_attacks = {inst.inst: inst.current_stats(self.facts, gs)['attack']
                         for inst in enemy_pool}
        result = family.on_t34_deployed(actions, 'self', deployed)
        self.assertIsNotNone(result)
        self.assertEqual(result['attacker'], deployed.inst)
        self.assertIn(result['target'], list(enemy_attacks),
                      '只能与敌方单位战斗（牌面写「单位」，不含总部）')
        self.assertEqual(result['attacker_damage'], deployed_attack,
                         '被部署的 T-34 按自己的攻击力打对方')
        self.assertEqual(result['defender_damage'], enemy_attacks[result['target']],
                         '敌方单位按自己的攻击力反击（复用 effects_fight_batch.fight）')
        self.assertEqual(len(family.layer_logs(gs)), 1)

    def test_non_t34_deploy_is_a_miss_with_zero_change(self):
        gs, actions = self.state(self_support=(family.CARD_T34,),
                                 self_hand=('m6',))
        deployed = gs.players['self'].hand[0]
        self.assertTrue(self.deploy_quiet(actions, deployed)['ok'])
        self.assertFalse(deployed.card_id.startswith(family.T34_PREFIX))
        before = family.snapshot(actions)
        self.assertIsNone(family.on_t34_deployed(actions, 'self', deployed))
        self.assert_zero_change(before, actions)

    def test_no_enemy_unit_is_a_miss(self):
        gs, actions = self.state(self_support=(family.CARD_T34,),
                                 self_hand=('t34_1942',), enemy_support=())
        deployed = gs.players['self'].hand[0]
        self.assertTrue(self.deploy_quiet(actions, deployed)['ok'])
        before = family.snapshot(actions)
        self.assertIsNone(family.on_t34_deployed(actions, 'self', deployed),
                          '没有敌方单位 ⇒ 未命中（零改动）')
        self.assert_zero_change(before, actions)

    def test_ot34_is_not_t34_family(self):
        """`ot34`（OT-34）卡号不以 `t34` 开头 ⇒ 按前缀口径不属于 T-34 家族。"""
        self.assertFalse('ot34'.startswith(family.T34_PREFIX))
        self.assertTrue('t3485'.startswith(family.T34_PREFIX))
        gs, actions = self.state(self_support=(family.CARD_T34,),
                                 self_hand=('ot34',))
        deployed = gs.players['self'].hand[0]
        self.assertTrue(self.deploy_quiet(actions, deployed)['ok'])
        before = family.snapshot(actions)
        self.assertIsNone(family.on_t34_deployed(actions, 'self', deployed))
        self.assert_zero_change(before, actions)


class RevealCpLossTests(_Base):
    """④ `92nd_naval_brigade`：揭示 ⇒ 下个友方回合开始时失去 3 个指挥点。"""

    def test_reveal_schedules_without_taking_cp_now(self):
        gs, actions = self.state(self_support=(family.CARD_REVEAL,), cp=5)
        inst = self.self_unit(gs, family.CARD_REVEAL)
        result = family.on_revealed(actions, 'self', inst)
        self.assertIsNotNone(result)
        self.assertEqual(result['amount'], 3)
        self.assertEqual(result['scheduled_turn'], gs.turn)
        self.assertEqual(gs.players['self'].command_points, 5, '揭示当场不扣指挥点')
        self.assertEqual(len(family.layer_logs(gs)), 1, '命中恰写一行 gs.log')
        self.assertEqual(len(gs.delayed_effects), 1, '登记进既有延迟账本')

    def test_turn_begin_same_turn_is_not_due(self):
        gs, actions = self.state(self_support=(family.CARD_REVEAL,), cp=5)
        inst = self.self_unit(gs, family.CARD_REVEAL)
        self.assertIsNotNone(family.on_revealed(actions, 'self', inst))
        before = family.snapshot(actions)
        self.assertIsNone(family.on_friendly_turn_begin(actions, 'self'),
                          '登记回合本身不算"下个回合"⇒ 未到期，零改动')
        self.assertEqual(gs.players['self'].command_points, 5)
        self.assert_zero_change(before, actions)

    def test_next_friendly_turn_begin_loses_three_cp(self):
        gs, actions = self.state(self_support=(family.CARD_REVEAL,), cp=5)
        inst = self.self_unit(gs, family.CARD_REVEAL)
        self.assertIsNotNone(family.on_revealed(actions, 'self', inst))
        gs.turn += 1
        result = family.on_friendly_turn_begin(actions, 'self')
        self.assertIsNotNone(result)
        self.assertEqual(result['amount'], 3)
        self.assertEqual(gs.players['self'].command_points, 2, '失去 3 个指挥点')
        self.assertEqual(len(gs.delayed_effects), 0, '到期项已从账本移除')
        self.assertIsNone(family.on_friendly_turn_begin(actions, 'self'),
                          '幂等：第二次调用未命中（零改动）')

    def test_cp_loss_clamps_at_zero(self):
        gs, actions = self.state(self_support=(family.CARD_REVEAL,), cp=2)
        inst = self.self_unit(gs, family.CARD_REVEAL)
        self.assertIsNotNone(family.on_revealed(actions, 'self', inst))
        gs.turn += 1
        self.assertIsNotNone(family.on_friendly_turn_begin(actions, 'self'))
        self.assertEqual(gs.players['self'].command_points, 0, '下限 0')

    def test_reveal_without_observer_and_duplicate_reveal_are_misses(self):
        gs, actions = self.state(cp=5)                  # 观察者不在场
        fake = gs.new_instance(family.CARD_REVEAL, 'self', 'hand')
        gs.players['self'].hand.append(fake)
        before = family.snapshot(actions)
        self.assertIsNone(family.on_revealed(actions, 'self', fake),
                          '观察者不在场 ⇒ 揭示未命中')
        self.assert_zero_change(before, actions)
        self.assertIsNone(family.on_friendly_turn_begin(actions, 'self'))
        # 在场 + 重复揭示 ⇒ 第二次未命中
        gs2, actions2 = self.state(self_support=(family.CARD_REVEAL,), cp=5)
        inst = self.self_unit(gs2, family.CARD_REVEAL)
        self.assertIsNotNone(family.on_revealed(actions2, 'self', inst))
        before2 = family.snapshot(actions2)
        self.assertIsNone(family.on_revealed(actions2, 'self', inst),
                          '重复揭示 ⇒ 未命中')
        self.assert_zero_change(before2, actions2)

    def test_other_card_reveal_is_not_this_card(self):
        gs, actions = self.state(self_support=(family.CARD_REVEAL, 'm6'))
        other = self.self_unit(gs, 'm6')
        before = family.snapshot(actions)
        self.assertIsNone(family.on_revealed(actions, 'self', other))
        self.assert_zero_change(before, actions)


class ContractTests(_Base):
    """接口契约（Lead 按名挂钩）：函数存在、返回 None 或 dict、观测者判断用真实格位。"""

    def test_function_names_are_exposed(self):
        for name in ('on_enemy_unit_acted', 'on_enemy_unit_deployed',
                     'on_friendly_mountain_deployed', 'on_t34_deployed',
                     'on_revealed', 'on_friendly_turn_begin'):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(family, name, None)), name)

    def test_removed_instance_is_not_treated_as_on_board(self):
        """`inst.zone` 在 remove 后不变 ⇒ 本层必须按真实格位判定在场。"""
        gs, actions = self.state(self_support=(family.CARD_ENEMY_PUNISH,))
        enemy = gs.players['opp'].units_on_board()[0]
        gs.players['opp'].remove_from_board(enemy)
        before = family.snapshot(actions)
        self.assertIsNone(family.on_enemy_unit_acted(actions, 'self', enemy),
                          '已离场的实例不算在场目标')
        self.assert_zero_change(before, actions)

    def test_no_log_on_miss(self):
        gs, actions = self.state()
        enemy = gs.players['opp'].units_on_board()[0]
        family.on_enemy_unit_acted(actions, 'self', enemy)
        family.on_revealed(actions, 'self', None)
        family.on_friendly_turn_begin(actions, 'self')
        self.assertEqual(family.layer_logs(gs), [], '未命中不得写本层日志')


if __name__ == '__main__':
    unittest.main(verbosity=2)
