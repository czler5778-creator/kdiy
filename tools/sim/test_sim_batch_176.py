"""轮 176 守卫：4 张自包含指令卡（dilemma／depths_of_winter／airdrop／counterattack）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE, SUPPORT
from scenario import build_state
from effect_lang import compile_effect
import card_word_filters

VETERAN = '102_grenadier_vet'
PLAIN = '101_infantry_regiment'
COMMANDO = 'no_10_commando'


class Batch176Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), support_self=(), support_opp=(), deck=6):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * deck,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': list(support_opp), 'hq': 20}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _order(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    # ① 绑定
    def test_bindings(self):
        expected = {'dilemma': 'swap_attack_and_action_cost',
                    'depths_of_winter': 'destroy_all_then_add_same_lane',
                    'airdrop': 'retreat_enemy_frontline_then_add_named',
                    'counterattack': 'veteran_buff_then_random_fights'}
        for card_id, template in expected.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                compiled = compile_effect((card.get('effect') or '').strip(), card.get('type'))
                self.assertEqual(compiled['name'], template)

    # ② dilemma：攻击力与行动花费互换（再换一次恢复）
    def _action_cost(self, gs, inst):
        """行动花费＝印刷 operation_cost＋实例修正（与模板 ASSUMPTION 同口径）。"""
        return int(self.facts.get(inst.card_id).get('operation_cost') or 0) + int(inst.action_cost_delta)

    def test_dilemma_swaps_attack_and_action_cost(self):
        gs, actions = self._setup(hand=['dilemma'], support_self=[VETERAN])
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == VETERAN)
        before = (unit.current_stats(self.facts, gs)['attack'], self._action_cost(gs, unit))
        result = actions.play_order('self', self._order(gs, 'dilemma'), target=unit)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        after = (unit.current_stats(self.facts, gs)['attack'], self._action_cost(gs, unit))
        self.assertEqual(after, (before[1], before[0]), '攻击力↔行动花费 应互换')
        self.assertEqual(after, (before[1], before[0]), '交换后 = (原行动花费, 原攻击力)')
        # 再交换一次应回到原值（可逆性）
        gs2, actions2 = self._setup(hand=['dilemma', 'dilemma'], support_self=[VETERAN])
        unit2 = next(i for i in gs2.players['self'].units_on_board() if i.card_id == VETERAN)
        for _ in range(2):
            actions2.play_order('self', self._order(gs2, 'dilemma'), target=unit2)
            actions2.drain_events()
        self.assertEqual((unit2.current_stats(self.facts, gs2)['attack'],
                          self._action_cost(gs2, unit2)), before, '交换两次应回到原值（可逆）')

    # ③ depths_of_winter：清场并按阵线补等量轻步兵
    def test_depths_of_winter_removes_all_and_adds_same_lane(self):
        gs, actions = self._setup(hand=['depths_of_winter'],
                                  support_self=[PLAIN, PLAIN], support_opp=[PLAIN])
        result = actions.play_order('self', self._order(gs, 'depths_of_winter'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['counts'][SUPPORT], 3, '双方支援阵线共 3 个单位被移除')
        support_cards = [i.card_id for i in gs.players['self'].lane(SUPPORT) if i is not None]
        self.assertEqual(support_cards.count('light_infantry'), 3, '等量轻步兵加入同一阵线')

    # ④ airdrop：撤退敌方前线单位；前线清空时才加入 2 个第 2 伞兵旅
    def test_airdrop_retreats_and_adds_when_frontline_empty(self):
        gs, actions = self._setup(hand=['airdrop'], support_opp=['101_infantry_regiment'])
        # 把测试目标放到敌方前线
        enemy_unit = next(i for i in gs.players['opp'].units_on_board())
        gs.players['opp'].support.remove(enemy_unit)
        gs.players['opp'].place(enemy_unit, FRONTLINE)
        result = actions.play_order('self', self._order(gs, 'airdrop'), target=enemy_unit)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['frontline_empty'])
        self.assertEqual(len(result['placed']), 2)
        self.assertEqual([i.card_id for i in gs.players['self'].lane(FRONTLINE) if i is not None],
                         ['2nd_parachute'] * 2)

    def test_airdrop_no_add_when_enemy_frontline_still_occupied(self):
        gs, actions = self._setup(hand=['airdrop'], support_opp=['101_infantry_regiment', PLAIN])
        units = [i for i in gs.players['opp'].units_on_board()]
        for unit in units:
            gs.players['opp'].support.remove(unit)
            gs.players['opp'].place(unit, FRONTLINE)
        target = units[0]
        result = actions.play_order('self', self._order(gs, 'airdrop'), target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['frontline_empty'], '敌方前线仍有单位')
        self.assertEqual(result['placed'], [], '不加入（反例）')

    # ⑤ counterattack：老兵 +2+2，然后逐个随机战斗
    def test_counterattack_buffs_veterans_then_fights(self):
        gs, actions = self._setup(hand=['counterattack'], support_self=[VETERAN, PLAIN],
                                  support_opp=[PLAIN])
        veteran = next(i for i in gs.players['self'].units_on_board() if i.card_id == VETERAN)
        plain = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        self.assertTrue(card_word_filters.matches_word(self.facts, veteran, '老兵'))
        atk = veteran.current_stats(self.facts, gs)['attack']
        result = actions.play_order('self', self._order(gs, 'counterattack'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertIn(veteran.inst, result['buffed'])
        self.assertNotIn(plain.inst, result['buffed'], '非老兵不得被 +2+2（反例）')
        self.assertGreaterEqual(len(result['fights']), 1, '应有随机战斗')
        self.assertGreaterEqual(veteran.current_stats(self.facts, gs)['attack'], atk + 2)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(hand=['counterattack'], support_self=[VETERAN, PLAIN],
                                      support_opp=[PLAIN, PLAIN])
            result = actions.play_order('self', self._order(gs, 'counterattack'))
            actions.drain_events()
            snaps.append((result['ok'], tuple(result['buffed']),
                          tuple(sorted(row['defender'] for row in result['fights']))))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
