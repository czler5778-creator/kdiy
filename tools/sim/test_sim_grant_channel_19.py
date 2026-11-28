"""W-02 授予通道 19 张「运行时接线核对」（goal 轮 121）。

19 张来自 `artifacts/sim/full-pool-20261016/clause-gap-shapes.json` 排名前 5 的授予形状
（5+4+4+3+3=19）：

  · 使敌方总部获得（5）：ats／island_hopping／ride_of_the_valkyries／road_to_berlin／rule_the_skies
  · 使友方总部获得（4）：contest_doctrine／feigned_retreat／front_formation／yank
  · 使所有友方单位获得（4）：defeat_in_detail／duty_is_a_mountain／greater_purpose／seek_and_destroy
  · 使 N 个单位获得（3）：firewall／no_retreat／support_column
  · 使 N 个友方单位获得（3）：frontal_defense／retribution_j／stealth_mission

判据（W-02 验收口径）：
  · **编译尺结构性差异**：这 19 张 `compile_effect` 全部返回 None（`strip_granted_abilities` 先剥授句），
    不得把它们算作编译尺工作量；
  · **运行时接线**：逐张给出最小用例，证明授予真的生效（存储 + 消费者可观测），或如实证明**未接线**
    且 `play_order` fail-closed 零状态改动；
  · 本套件不改变任何引擎行为，只把"哪些真接线"钉成可重跑证据。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import card_rule_channels as channels  # noqa: E402
import damage  # noqa: E402
import death_rules  # noqa: E402
import effects_restriction_conjunction as restrictions  # noqa: E402
import effect_lang  # noqa: E402
import grant_ability  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

# 19 张（形状分组见模块 docstring）
GRANT_19 = (
    'ats', 'island_hopping', 'ride_of_the_valkyries', 'road_to_berlin', 'rule_the_skies',
    'contest_doctrine', 'feigned_retreat', 'front_formation', 'yank',
    'defeat_in_detail', 'duty_is_a_mountain', 'greater_purpose', 'seek_and_destroy',
    'firewall', 'no_retreat', 'support_column',
    'frontal_defense', 'retribution_j', 'stealth_mission',
)
# 运行时**已核实接线**的 19 张（第 10 张 island_hopping 在核对中被判定为"空头"，见对应用例）
# 轮 134（W-02 余量）：defeat_in_detail／seek_and_destroy 的触发型授予接通
# （消费者 `_dispatch_hq_damage_clause`／`on_unit_attacked` 已逐片化；运行时见 test_sim_grant_trigger_batch.py）
# 轮 135（W-02 余量）：frontal_defense／stealth_mission 的回合时序授予接通
# （TurnFlow.end ④-b 新段／begin ⑤ 既有逐片；运行时见 test_sim_grant_turn_batch.py）
WIRED = ('ats', 'ride_of_the_valkyries', 'road_to_berlin', 'rule_the_skies',
         'duty_is_a_mountain', 'greater_purpose', 'firewall', 'no_retreat', 'retribution_j',
         'defeat_in_detail', 'seek_and_destroy', 'frontal_defense', 'stealth_mission',
         # 轮 140（W-02 余量）：feigned_retreat 的主句＋总部部署能力接通
         'feigned_retreat',
         # 轮 141（W-02 余量）：island_hopping 的阈值内层随机增益接通
         'island_hopping',
         # 轮 142（W-02 余量）：support_column 的被授予相邻光环接通
         'support_column',
         # 轮 143（W-02 余量）：yank 的总部开发触发能力接通
         'yank',
         # 轮 144（W-02 余量）：front_formation 总部回合开始能力接通
         'front_formation',
         # 轮 145（W-02 收官，所有者裁定 R31）：contest_doctrine 主句＋总部部署能力接通
         'contest_doctrine')
# 未接线的 0 张（含 island_hopping：内层需要目标 ⇒ 阈值触发无目标槽，永不执行）
UNWIRED = tuple(cid for cid in GRANT_19 if cid not in WIRED)


def make_state(facts, hand, support=(), opp_support=(), deck=8):
    spec = {'self': {'cp': 30, 'support': list(support), 'hand': [hand],
                     'deck': ['production_order'] * deck},
            'opp': {'cp': 30, 'support': list(opp_support), 'hq': 20,
                    'deck': ['production_order'] * deck}}
    gs = build_state(facts, spec)
    return gs, Actions(gs, RuleRegistry().as_actions_rules())


class GrantChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        return self.facts.get(card_id)['effect']

    # ── ① 编译尺结构性差异 & 通道认账 ───────────────────────────
    def test_all_19_are_structurally_unmatched_by_templates(self):
        for card_id in GRANT_19:
            with self.subTest(card=card_id):
                self.assertIsNone(effect_lang.compile_effect(self.text(card_id),
                                                             self.facts.get(card_id)['type']),
                                  '授句被 strip ⇒ 模板永远匹配不到（通道差异）')

    def test_channel_recognises_exactly_the_wired_nine(self):
        recognised = [cid for cid in GRANT_19 if channels.recognized(self.text(cid))]
        self.assertEqual(sorted(recognised), sorted(WIRED),
                         '认账集合必须＝运行时核实接线的集合；island_hopping 不得认账（空头）')

    def test_hq_grant_refuses_target_requiring_inner(self):
        """阈值触发没有目标槽 ⇒ **无法自选靶**的内层必须如实拒绝。

        轮 141（W-02 余量）：`island_hopping` 的内层是"随机使 1 个友方单位获得 +2+2"，
        现在由 `effects_random_friendly_buff` 执行器**自己选靶** ⇒ 该卡恢复接线（见
        `test_sim_hq_random_buff.py`）；本用例改用"需要玩家选靶"的合成内层继续守住 fail-closed。
        """
        synthetic = '使敌方总部获得：“每回合，累计受到的伤害不小于 3 时，使 1 个友方单位获得 +2+2。”'
        self.assertIsNone(grant_ability.plan_hq_grant(synthetic),
                          '需要玩家选靶的内层不得被阈值通道认账')
        restored = grant_ability.plan_hq_grant(self.text('island_hopping'))
        self.assertIsNotNone(restored)
        self.assertIsNotNone(restored.get('body_plan'))

    # ── ② 已接线 9 张的最小运行时用例 ──────────────────────────
    def test_ats_enemy_hq_threshold_draws(self):
        gs, actions = make_state(self.facts, 'ats')
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['template'], 'grant_hq_damage_threshold')
        self.assertEqual(gs.players['opp'].hq, 20)
        hand_before = len(gs.players['opp'].hand)
        damage.damage_hq(actions, 'opp', 3)
        self.assertEqual(len(gs.players['opp'].hand), hand_before + 1,
                         '累计伤害达 3 ⇒ 敌方总部（能力持有方）抽 1 张牌')
        self.assertTrue(any(row[0] == 'hq_threshold_fired' for row in gs.log))

    def test_ride_of_the_valkyries_grants_two_cp(self):
        gs, actions = make_state(self.facts, 'ride_of_the_valkyries')
        actions.play_order('self', gs.players['self'].hand[0])
        cp_before = gs.players['opp'].command_points
        damage.damage_hq(actions, 'opp', 3)
        self.assertEqual(gs.players['opp'].command_points, cp_before + 2)

    def test_road_to_berlin_restores_three_hq_defense(self):
        gs, actions = make_state(self.facts, 'road_to_berlin')
        actions.play_order('self', gs.players['self'].hand[0])
        hq_before = gs.players['opp'].hq
        damage.damage_hq(actions, 'opp', 3)
        # 先受 3 点伤害，阈值触发「友方总部获得 +3 防御力」回到原值
        self.assertEqual(gs.players['opp'].hq, hq_before)
        self.assertTrue(any(row[0] == 'hq_threshold_fired' for row in gs.log))

    def test_rule_the_skies_buffs_friendly_air(self):
        gs, actions = make_state(self.facts, 'rule_the_skies', opp_support=['hurricane_mk_i'])
        actions.play_order('self', gs.players['self'].hand[0])
        fighter = gs.players['opp'].support[0]
        self.assertEqual((fighter.attack_delta, fighter.defense_delta), (0, 0))
        damage.damage_hq(actions, 'opp', 3)
        self.assertEqual((fighter.attack_delta, fighter.defense_delta), (1, 1),
                         '能力持有方（敌方）的空军获得 +1+1')

    def test_duty_is_a_mountain_grants_deathrattle_multiplier(self):
        gs, actions = make_state(self.facts, 'duty_is_a_mountain', support=('102nd_rifles',))
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result['ok'], result)
        unit = gs.players['self'].support[0]
        self.assertIn('本单位的亡计额外触发一次',
                      (getattr(gs, 'granted_flags', {}) or {}).get(unit.inst, set()))
        self.assertEqual(death_rules.death_multiplier_sources(actions, 'self'), [unit.inst])

    def test_greater_purpose_grants_deathrattle_draw(self):
        gs, actions = make_state(self.facts, 'greater_purpose', support=('102nd_rifles',))
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result['ok'], result)
        unit = gs.players['self'].support[0]
        store = getattr(gs, 'granted_deathrattles', {})
        self.assertEqual(store[unit.inst][0]['template'], 'draw')
        hand_before = len(gs.players['self'].hand)
        damage.destroy_unit(actions, unit, reason='grant-probe')
        self.assertGreaterEqual(len(gs.players['self'].hand), hand_before + 1,
                                '被授予的亡计「抽 1 张牌」必须在死亡时执行')

    def test_firewall_blocks_attacking_hq(self):
        from combat import Combat
        gs, actions = make_state(self.facts, 'firewall', opp_support=['102nd_rifles'])
        enemy = gs.players['opp'].support[0]
        result = actions.play_order('self', gs.players['self'].hand[0], target=enemy)
        self.assertTrue(result['ok'], result)
        self.assertTrue(restrictions.has_restriction(gs, enemy, '无法攻击敌方总部'))
        outcome = Combat(actions).attack('opp', enemy, face=True)
        self.assertFalse(outcome['ok'], '被授予限制的单位不能攻击总部')
        self.assertIn('无法攻击敌方总部', outcome['reason'])

    def test_no_retreat_blocks_retreat(self):
        gs, actions = make_state(self.facts, 'no_retreat', opp_support=['102nd_rifles'])
        enemy = gs.players['opp'].support[0]
        result = actions.play_order('self', gs.players['self'].hand[0], target=enemy)
        self.assertTrue(result['ok'], result)
        self.assertTrue(restrictions.has_restriction(gs, enemy, '无法撤退'))
        outcome = actions.retreat(enemy.owner, enemy)
        self.assertFalse(outcome['ok'])
        self.assertEqual(outcome['reason'], '无法撤退')

    def test_retribution_j_grants_copy_deathrattle(self):
        gs, actions = make_state(self.facts, 'retribution_j', support=('102nd_rifles',))
        unit = gs.players['self'].support[0]
        result = actions.play_order('self', gs.players['self'].hand[0], target=unit)
        self.assertTrue(result['ok'], result)
        store = getattr(gs, 'granted_deathrattles', {})
        self.assertEqual(store[unit.inst][0]['template'], 'copy_self_to_owner_hand')
        hand_before = len(gs.players['self'].hand)
        damage.destroy_unit(actions, unit, reason='grant-probe')
        self.assertGreaterEqual(len(gs.players['self'].hand), hand_before + 1,
                                '亡计「将 1 张复制加入所有者手牌」必须执行')

    # ── ③ 未接线 10 张：fail-closed 且零状态改动 ────────────────
    def test_unwired_ten_fail_closed_without_state_change(self):
        for card_id in UNWIRED:
            with self.subTest(card=card_id):
                gs, actions = make_state(self.facts, card_id, support=('102nd_rifles',),
                                         opp_support=['102nd_rifles'])
                target = gs.players['opp'].support[0]
                hand_before = len(gs.players['self'].hand)
                deals_before = (gs.players['opp'].hq, len(gs.players['opp'].support),
                                len(gs.players['opp'].hand))
                result = actions.play_order('self', gs.players['self'].hand[0], target=target)
                self.assertFalse(result['ok'], '%s 未接线必须 fail-closed' % card_id)
                self.assertIn('尚未接入', result['reason'])
                self.assertEqual(len(gs.players['self'].hand), hand_before, '不得扣牌/弃牌')
                self.assertEqual((gs.players['opp'].hq, len(gs.players['opp'].support),
                                  len(gs.players['opp'].hand)), deals_before,
                                 '未接线失败不得产生任何状态改动')


if __name__ == '__main__':
    unittest.main(verbosity=2)
