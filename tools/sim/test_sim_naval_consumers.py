"""消费端「若卡组顶是海军牌，…」（goal 轮 88）：**已建模条件**的 5 张。

每张都要"条件真/假"两支：真＝吃条件加成，假＝按基础结算（**都不是 fail-closed 了**，因为此条件已建模）。
条件来源＝`naval_rules.deck_top_is_naval`（本套件用 `lovat_scouts` 在场作"条件真"，不在场作"条件假"）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

COND = 'lovat_scouts'          # 在场 ⇒ 友方卡组顶算作海军（条件真）


class NavalConsumerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, support, opp_support=None):
        gs = build_state(self.facts, {'self': {'cp': 80, 'slots': 12, 'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(opp_support or ['1005th_rifles'])}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, cid, cond, opp_support=None, target=None, support_extra=None):
        support = ([COND] if cond else []) + list(support_extra or [])
        gs, actions = self._setup([cid], support, opp_support)
        order = next(i for i in gs.players['self'].hand if i.card_id == cid)
        enemy = None
        if target == 'enemy':
            enemy = next(i for i in gs.players['opp'].units_on_board())
        res = actions.play_order('self', order, target=enemy)
        actions.drain_events()
        return gs, res

    def test_blockade_condition_true_deals_three(self):
        # 先建局面、**捕获**敌方单位引用（真支可能把它打死，对象仍在）
        gs, actions = self._setup(['blockade'], [COND], ['1005th_rifles'])
        enemy = next(i for i in gs.players['opp'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == 'blockade')
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        cond = res.get('naval_condition') or {}
        self.assertTrue(cond.get('active'), '条件应判真')
        self.assertEqual(enemy.damage, 3, '条件真 ⇒ 3 点（2 基础 + 1 追加）')

    def test_blockade_condition_false_deals_two(self):
        gs, actions = self._setup(['blockade'], [], ['1005th_rifles'])
        enemy = next(i for i in gs.players['opp'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == 'blockade')
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertFalse((res.get('naval_condition') or {}).get('active'))
        self.assertEqual(enemy.damage, 2, '条件假 ⇒ 2 点（基础）')

    def test_fitch_condition_true_buffs_two_two(self):
        gs, res = self._play('uss_fitch', cond=True, support_extra=['101_infantry_regiment'])
        self.assertTrue(res['ok'], res)
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == '101_infantry_regiment')
        self.assertEqual((unit.attack_delta, unit.defense_delta), (2, 2), '条件真 ⇒ +2+2')

    def test_fitch_condition_false_buffs_one_one(self):
        gs, res = self._play('uss_fitch', cond=False, support_extra=['101_infantry_regiment'])
        self.assertTrue(res['ok'], res)
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == '101_infantry_regiment')
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1), '条件假 ⇒ +1+1')

    def test_u16_condition_true_draws_one(self):
        gs, res = self._play('u16', cond=True, target='enemy')
        self.assertTrue(res['ok'], res)
        cond = res.get('naval_condition') or {}
        self.assertTrue(cond.get('active'))
        self.assertTrue(cond.get('drawn'), '条件真 ⇒ 抽 1 张')

    def test_u16_condition_false_draws_none(self):
        gs, res = self._play('u16', cond=False, target='enemy')
        self.assertTrue(res['ok'], res)
        self.assertFalse((res.get('naval_condition') or {}).get('drawn'), '条件假 ⇒ 不抽')

    def test_archerfish_condition_true_repeats_once(self):
        gs, res = self._play('uss_archerfish', cond=True,
                             opp_support=['1005th_rifles', '101_infantry_regiment'])
        self.assertTrue(res['ok'], res)
        cond = res.get('naval_condition') or {}
        self.assertTrue(cond.get('active'))
        self.assertEqual(len(cond.get('runs') or []), 1, '条件真 ⇒ 主句再跑一次')

    def test_archerfish_condition_false_does_not_repeat(self):
        gs, res = self._play('uss_archerfish', cond=False,
                             opp_support=['1005th_rifles', '101_infantry_regiment'])
        self.assertTrue(res['ok'], res)
        self.assertFalse((res.get('naval_condition') or {}).get('runs'), '条件假 ⇒ 不重复')

    def test_belfast_condition_true_shuffles_owner_deck(self):
        gs, res = self._play('hms_belfast', cond=True, target='enemy')
        self.assertTrue(res['ok'], res)
        cond = res.get('naval_condition') or {}
        self.assertTrue(cond.get('active'))
        self.assertTrue(cond.get('applied'), '条件真 ⇒ 洗切其所有者卡组')
        self.assertEqual(cond.get('shuffled'), 'opp')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(['blockade'], [COND], ['1005th_rifles'])
            enemy = next(i for i in gs.players['opp'].units_on_board())
            order = next(i for i in gs.players['self'].hand if i.card_id == 'blockade')
            res = actions.play_order('self', order)
            actions.drain_events()
            snaps.append(((res.get('naval_condition') or {}).get('delta'), enemy.damage))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
