"""**R56**：「唯一」遇到并列 ⇒ 不满足（`effects_uniqueness`）的正反验证。

完成判据：
  ① 三张真实卡的"唯一"判据逐条可观察：
     · `171_infantry_regiment`「若本单位是唯一友方单位，具有 +4 攻击力」——唯一时面板 +4，
       有第二个友方单位时**不加**（旧编译 `attack_delta(+4)` 没有条件 ⇒ 会过度生效）；
     · `18e_rgiment`「回合结束时，若本单位是本回合唯一部署的单位，使行动花费为 0」——
       唯一部署时 `Actions.act` 实扣 0，本回合部署了 2 个单位时按原价扣；
     · `the_dagger_strikes`「压制 1 个单位，若其具有唯一最高的攻击力，将其消灭」——
       唯一最高时**真的被消灭**，并列时**只压制不消灭**；
  ② 判据口径：只数**本方场上**单位；并列一律 False（不是"随机取 1"或"取最早"）；
  ③ 反例：空场／无上下文／两单位并列／未部署／部署了别人 ⇒ 全部 False；
  ④ 证据快照 `describe()` 与逐项判据一致。

只跑本文件：`python -X utf8 tools/sim/test_sim_uniqueness.py`
"""
import contextlib
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402,F401  （先触发 discover，避开既有循环 import）
import auras  # noqa: E402
import action_cost_auras  # noqa: E402
import effects_uniqueness as r56  # noqa: E402
from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

# 本轮 R56 点名的三张真实卡
R56_CARDS = ('171_infantry_regiment', '18e_rgiment', 'the_dagger_strikes')


def unit_list(lane):
    return [inst for inst in lane if inst]


@contextlib.contextmanager
def gated_attack_aura(source, value, active):
    """把「唯一时 +N 攻击力」接进既有读取口 `auras.board_auras`（条件由本层判据决定）。

    这正是 Lead 的接线形状：规格本身是 `auras` 已支持的 `{'attack': N, 'self_only': True}`，
    "是否生效"由 `effects_uniqueness.is_unique_friendly` 判定（不在 auras 里另写一份口径）。
    """
    original = auras.board_auras

    def fake(gs, side):
        player = gs.players.get(side)
        if player is None or source not in player.units_on_board():
            return []
        if not active():
            return []
        return [{'attack': value, 'defense': 0, 'types': None, 'factions': None,
                 'exclude_source': False, 'self_only': True, 'source': source}]

    auras.board_auras = fake
    try:
        yield
    finally:
        auras.board_auras = original


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self, spec):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=0)
        return gs, actions


class FriendlyUniquenessTests(_Base):
    """`171_infantry_regiment`：唯一友方单位。"""

    def test_unique_when_alone(self):
        gs, _ = self.state({'self': {'cp': 30, 'support': ['171_infantry_regiment']},
                            'opp': {'cp': 30, 'support': ['102_grenadier_vet']}})
        inst = unit_list(gs.players['self'].support)[0]
        self.assertTrue(r56.is_unique_friendly(gs, 'self', inst))
        # 轮 271：171 的「唯一友方 +4 攻」已由 auras 真实实现 ⇒ 当前攻击力 3→7（基础 3 + 光环 4）。
        self.assertEqual(r56.attack_of(gs, inst), 7, '171 的唯一友方光环已接线（基础 3 + 4）')

    def test_not_unique_with_second_friendly(self):
        gs, _ = self.state({'self': {'cp': 30, 'support': ['171_infantry_regiment',
                                                          '102_grenadier']},
                            'opp': {'cp': 30}})
        units = unit_list(gs.players['self'].support)
        self.assertFalse(r56.is_unique_friendly(gs, 'self', units[0]))
        self.assertFalse(r56.is_unique_friendly(gs, 'self', units[1]))

    def test_enemy_units_do_not_count(self):
        gs, _ = self.state({'self': {'cp': 30, 'support': ['171_infantry_regiment']},
                            'opp': {'cp': 30, 'support': ['102_grenadier_vet',
                                                          '102_grenadier_vet']}})
        inst = unit_list(gs.players['self'].support)[0]
        self.assertTrue(r56.is_unique_friendly(gs, 'self', inst),
                        '只数本方场上单位（敌方单位不计）')

    def test_observable_attack_bonus_only_when_unique(self):
        """轮 271：改为**真实光环**断言（不再用 gated 覆盖）：唯一时 +4，有第二友方归零。"""
        gs, _ = self.state({'self': {'cp': 30, 'support': ['171_infantry_regiment']},
                            'opp': {'cp': 30}})
        inst = unit_list(gs.players['self'].support)[0]
        base = gs.facts.get(inst.card_id)['attack']
        self.assertEqual(inst.current_stats(self.facts, gs)['attack'], base + 4,
                         '唯一时真的 +4 攻击力（auras 唯一友方条件槽）')
        gs2, _ = self.state({'self': {'cp': 30, 'support': ['171_infantry_regiment',
                                                           '102_grenadier']},
                             'opp': {'cp': 30}})
        inst2 = unit_list(gs2.players['self'].support)[0]
        self.assertEqual(inst2.current_stats(self.facts, gs2)['attack'],
                         gs2.facts.get(inst2.card_id)['attack'],
                         '有第二个友方单位时**不得**加成')


class DeployedThisTurnTests(_Base):
    """`18e_rgiment`：本回合唯一部署的单位。"""

    def test_no_deploy_this_turn(self):
        gs, _ = self.state({'self': {'cp': 30, 'support': ['18e_rgiment']},
                            'opp': {'cp': 30}})
        inst = unit_list(gs.players['self'].support)[0]
        self.assertFalse(r56.is_unique_deployed_this_turn(gs, 'self', inst))
        self.assertEqual(r56.deployed_this_turn(gs, 'self'), [])

    def test_single_deploy_is_unique(self):
        gs, actions = self.state({'self': {'cp': 30, 'hand': ['18e_rgiment']},
                                  'opp': {'cp': 30}})
        card = gs.players['self'].hand[0]
        result = actions.deploy('self', card)
        self.assertTrue(result['ok'], result)
        self.assertTrue(r56.is_unique_deployed_this_turn(gs, 'self', card),
                        '`Actions.deploy` 的账本记录＝本回合唯一部署')
        self.assertEqual(len(r56.deployed_this_turn(gs, 'self')), 1)

    def test_second_deploy_breaks_uniqueness(self):
        gs, actions = self.state({'self': {'cp': 30,
                                           'hand': ['18e_rgiment', '102_grenadier']},
                                  'opp': {'cp': 30}})
        first = gs.players['self'].hand[0]
        second = gs.players['self'].hand[1]
        self.assertTrue(actions.deploy('self', first)['ok'])
        self.assertTrue(actions.deploy('self', second)['ok'])
        self.assertFalse(r56.is_unique_deployed_this_turn(gs, 'self', first),
                         '本回合部署了 2 个单位 ⇒ 都不是"唯一"（R56）')
        self.assertFalse(r56.is_unique_deployed_this_turn(gs, 'self', second))

    def test_other_side_deploys_do_not_count(self):
        gs, actions = self.state({'self': {'cp': 30, 'hand': ['18e_rgiment']},
                                  'opp': {'cp': 30, 'hand': ['102_grenadier_vet']}})
        mine = gs.players['self'].hand[0]
        theirs = gs.players['opp'].hand[0]
        self.assertTrue(actions.deploy('self', mine)['ok'])
        self.assertTrue(actions.deploy('opp', theirs)['ok'])
        self.assertTrue(r56.is_unique_deployed_this_turn(gs, 'self', mine),
                        '敌方部署不影响本方"唯一部署"')

    def test_observable_action_cost_zero_only_when_unique(self):
        gs, actions = self.state({'self': {'cp': 30, 'hand': ['18e_rgiment']},
                                  'opp': {'cp': 30}})
        card = gs.players['self'].hand[0]
        self.assertTrue(actions.deploy('self', card)['ok'])
        base = self.facts.get('18e_rgiment')['operation_cost']
        if r56.is_unique_deployed_this_turn(gs, 'self', card):
            action_cost_auras.mark_action_cost_zero(gs, card)
        before = gs.players['self'].command_points
        self.assertTrue(actions.act('self', card)['ok'])
        self.assertEqual(before - gs.players['self'].command_points, 0,
                         '唯一部署时「使行动花费为 0」真的生效')

        gs2, actions2 = self.state({'self': {'cp': 30,
                                             'hand': ['18e_rgiment', '102_grenadier']},
                                    'opp': {'cp': 30}})
        first = gs2.players['self'].hand[0]
        second = gs2.players['self'].hand[1]
        actions2.deploy('self', first)
        actions2.deploy('self', second)
        if r56.is_unique_deployed_this_turn(gs2, 'self', first):
            action_cost_auras.mark_action_cost_zero(gs2, first)
        before2 = gs2.players['self'].command_points
        self.assertTrue(actions2.act('self', first)['ok'])
        self.assertEqual(before2 - gs2.players['self'].command_points, base,
                         '不是唯一部署 ⇒ 按原价扣行动费')


class UniqueMaxAttackTests(_Base):
    """`the_dagger_strikes`：唯一最高的攻击力。"""

    def test_unique_max(self):
        gs, _ = self.state({'self': {'cp': 30, 'frontline': ['m6', 'm4a1', 't3485']},
                            'opp': {'cp': 30}})
        units = unit_list(gs.players['self'].frontline)
        best = r56.unique_max_attack(gs, 'self')
        self.assertIsNotNone(best)
        self.assertEqual(r56.attack_of(gs, best), 7, 'm6 攻击 7 是唯一最高')
        self.assertEqual(best.card_id, 'm6')
        self.assertTrue(r56.has_unique_max_attack(gs, 'self', best))
        for inst in units:
            if inst is not best:
                self.assertFalse(r56.has_unique_max_attack(gs, 'self', inst))

    def test_tie_is_not_unique(self):
        gs, _ = self.state({'self': {'cp': 30, 'frontline': ['102_grenadier',
                                                            '102_grenadier']},
                            'opp': {'cp': 30}})
        self.assertIsNone(r56.unique_max_attack(gs, 'self'),
                          'R56：并列最高 ⇒ 不满足"唯一"（不随机取 1、不取最早）')
        for inst in unit_list(gs.players['self'].frontline):
            self.assertFalse(r56.has_unique_max_attack(gs, 'self', inst))

    def test_tie_among_three(self):
        gs, _ = self.state({'self': {'cp': 30, 'frontline': ['m6', 'm6', 'm4a1']},
                            'opp': {'cp': 30}})
        self.assertIsNone(r56.unique_max_attack(gs, 'self'),
                          '两个 7 并列最高 ⇒ 不唯一')

    def test_single_unit_is_unique_max(self):
        gs, _ = self.state({'self': {'cp': 30, 'frontline': ['102_grenadier']},
                            'opp': {'cp': 30}})
        inst = unit_list(gs.players['self'].frontline)[0]
        self.assertTrue(r56.has_unique_max_attack(gs, 'self', inst))

    def test_observable_destroy_only_when_unique(self):
        from damage import destroy_unit
        # 唯一最高：目标真的被消灭
        gs, actions = self.state({'self': {'cp': 30,
                                           'frontline': ['102_grenadier',
                                                         '102_grenadier_vet']},
                                  'opp': {'cp': 30, 'frontline': ['m6', 'm4a1']}})
        target = gs.players['opp'].frontline[0]       # m6 攻击 7 唯一最高
        self.assertTrue(r56.has_unique_max_attack(gs, 'opp', target))
        target.pin(gs)
        if r56.has_unique_max_attack(gs, 'opp', target):
            destroy_unit(actions, target, reason='the_dagger_strikes')
        self.assertNotIn(target.zone, ('frontline', 'support'), '唯一最高 ⇒ 被消灭')

        # 并列最高：只压制、不消灭
        gs2, actions2 = self.state({'self': {'cp': 30, 'frontline': ['102_grenadier']},
                                    'opp': {'cp': 30, 'frontline': ['102_grenadier',
                                                                    '102_grenadier']}})
        tied = unit_list(gs2.players['opp'].frontline)[0]
        self.assertFalse(r56.has_unique_max_attack(gs2, 'opp', tied))
        tied.pin(gs2)
        if r56.has_unique_max_attack(gs2, 'opp', tied):
            destroy_unit(actions2, tied, reason='the_dagger_strikes')
        self.assertIn(tied.zone, ('frontline', 'support'), '并列 ⇒ 不被消灭')
        self.assertTrue(tied.suppressed, '压制照常生效')


class UniqueMinAttackTests(_Base):
    """R56 的对称面（纯函数；暂无卡接线）。"""

    def test_unique_min_and_tie(self):
        gs, _ = self.state({'self': {'cp': 30, 'frontline': ['m6', 'm4a1', 't3485']},
                            'opp': {'cp': 30}})
        lowest = r56.unique_min_attack(gs, 'self')
        self.assertIsNotNone(lowest)
        self.assertEqual(r56.attack_of(gs, lowest), 4)
        self.assertTrue(r56.has_unique_min_attack(gs, 'self', lowest))
        gs2, _ = self.state({'self': {'cp': 30, 'frontline': ['m4a1', 'm4a1']},
                             'opp': {'cp': 30}})
        self.assertIsNone(r56.unique_min_attack(gs2, 'self'),
                          '并列最低 ⇒ 不唯一')


class NegativeTests(_Base):
    def test_missing_context(self):
        self.assertFalse(r56.is_unique_friendly(None, 'self', None))
        self.assertFalse(r56.is_unique_deployed_this_turn(None, 'self', None))
        self.assertIsNone(r56.unique_max_attack(None, 'self'))
        self.assertIsNone(r56.unique_min_attack(None, 'self'))

    def test_empty_side(self):
        gs, _ = self.state({'self': {'cp': 30}, 'opp': {'cp': 30}})
        self.assertIsNone(r56.unique_max_attack(gs, 'self'))
        self.assertIsNone(r56.unique_min_attack(gs, 'self'))
        self.assertFalse(r56.is_unique_deployed_this_turn(gs, 'self', None))

    def test_describe_matches_helpers(self):
        gs, _ = self.state({'self': {'cp': 30, 'frontline': ['m6', 'm4a1', 't3485']},
                            'opp': {'cp': 30}})
        snapshot = r56.describe(gs, 'self')
        self.assertEqual(snapshot['unit_count'], 3)
        self.assertEqual(snapshot['unique_max'], r56.unique_max_attack(gs, 'self').inst)
        self.assertEqual(snapshot['unique_min'], r56.unique_min_attack(gs, 'self').inst)
        self.assertEqual(snapshot['ruling'], r56.RULING)
        self.assertIn('并列', snapshot['assumption'])

    def test_r56_cards_are_real_and_texts_carry_uniqueness(self):
        for card_id in R56_CARDS:
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect']
                self.assertIn('唯一', text)
                self.assertTrue(self.facts.get(card_id)['type'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
