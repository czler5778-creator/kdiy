"""额外句第二批（goal 轮 56）：6 张指令的丢句接线。

每张都断言：①`extra_sentences` 回执里有对应模板；②**额外句的可观测后果真的发生**；
③主句后果仍在（额外句不得顶掉主句）。清单外仍一行不动。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import order_extra_sentences

DECK = ['102nd_rifles'] * 8
ENEMY = ['irish_guards', '101_infantry_regiment']


class ExtraSentenceBatch2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 6, 'deck': list(DECK),
                                               'hand': list(hand),
                                               'support': ['139_gebirgsjger']},
                                      'opp': {'cp': 30, 'slots': 6, 'support': list(ENEMY)}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, card_id, target=None):
        gs, actions = self._setup([card_id])
        order = next(i for i in gs.players['self'].hand if i.card_id == card_id)
        return gs, actions, actions.play_order('self', order, target=target)

    def test_whitelist_entries_are_declared(self):
        for cid, template in (('sincerely_yours', 'draw'), ('radar', 'draw'),
                              ('retribution_e', 'draw'),
                              ('attack_in_the_colonies', 'hq_defense'),
                              # goal 轮 100：`respite` 已改由整卡锚定模板
                              # `aoe_buff_then_enemy_hq_defense` 独家结算（含敌方总部防御句），
                              # 从本白名单移除以免**双结算**（此前实测 +10 而非 +5）⇒ 不再断言其在白名单里
                              ('dug_in', 'shuffle_named_into_deck')):
            with self.subTest(card=cid):
                self.assertEqual([e['expected_template']
                                  for e in order_extra_sentences.extras_for(cid)], [template])

    def test_sincerely_yours_draws_and_gains_hq_defense(self):
        gs, _actions, result = self._play('sincerely_yours')
        self.assertTrue(result['ok'], result)
        self.assertEqual([e['template'] for e in result['extra_sentences']], ['draw'])
        # 打出 −1 张、额外句抽 2 张 ⇒ 手牌净 +1；主句 +6 防御力
        self.assertEqual(len(gs.players['self'].hand), 1 - 1 + 2)
        self.assertEqual(gs.players['self'].hq, 20 + 6)

    def test_radar_draws_and_gains_hq_defense(self):
        gs, _actions, result = self._play('radar')
        self.assertTrue(result['ok'], result)
        # 轮 62：`radar` 的主句仍是 `hq_defense`（+4），额外句仍是 `draw`（抽 1）
        self.assertEqual([e['template'] for e in result['extra_sentences']], ['draw'])
        self.assertEqual(len(gs.players['self'].hand), 1)      # 打出 −1、抽 +1
        self.assertEqual(gs.players['self'].hq, 20 + 4)

    def test_retribution_e_still_damages_the_target(self):
        gs, _actions = self._setup(['retribution_e'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'retribution_e')
        victim = next(i for i in gs.players['opp'].units_on_board()
                      if i.card_id == '101_infantry_regiment')
        before_damage = victim.damage
        result = _actions.play_order('self', order, target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual([e['template'] for e in result['extra_sentences']], ['draw'])
        self.assertEqual(victim.damage, before_damage + 2, '主句仍须造成 2 点伤害')
        self.assertEqual(len(gs.players['self'].hand), 1)      # 打出 −1、抽 +1

    def test_attack_in_the_colonies_damages_target_and_heals_hq(self):
        gs, _actions = self._setup(['attack_in_the_colonies'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'attack_in_the_colonies')
        victim = next(i for i in gs.players['opp'].units_on_board()
                      if i.card_id == '101_infantry_regiment')
        before_damage = victim.damage
        result = _actions.play_order('self', order, target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual([e['template'] for e in result['extra_sentences']], ['hq_defense'])
        self.assertEqual(victim.damage, before_damage + 3)
        self.assertEqual(gs.players['self'].hq, 20 + 5)

    def test_respite_grants_defense_to_the_enemy_hq(self):
        """goal 轮 100：`respite` 改由整卡模板 `aoe_buff_then_enemy_hq_defense` 独家结算 ⇒ 不再走
        `extra_sentences` 通道（旧断言读 `result['extra_sentences']` 会 KeyError），改为断言**行为本身**。"""
        gs, _actions, result = self._play('respite')
        self.assertTrue(result['ok'], result)
        self.assertEqual([s['step'] for s in result['steps']], ['aoe_buff', 'enemy_hq_defense'])
        self.assertEqual(gs.players['opp'].hq, 20 + 5,
                         '「使敌方总部获得 +5 防御力」应作用于**敌方**（由牌文措辞决定）')
        self.assertEqual(gs.players['self'].hq, 20, '本方总部不受影响（反例）')

    def test_dug_in_shuffles_the_named_card_into_the_deck(self):
        gs, _actions = self._setup(['dug_in'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'dug_in')
        victim = next(i for i in gs.players['opp'].units_on_board()
                      if i.card_id == '101_infantry_regiment')
        before_deck = len(gs.players['self'].deck)
        result = _actions.play_order('self', order, target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual([e['template'] for e in result['extra_sentences']],
                         ['shuffle_named_into_deck'])
        self.assertEqual(len(gs.players['self'].deck), before_deck + 1,
                         '应把 1 张“转变战法”洗入卡组')

    def test_unlisted_card_still_gets_nothing(self):
        gs, actions = self._setup(['alpenfestung'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'alpenfestung')
        result = actions.play_order('self', order)
        self.assertNotIn('extra_sentences', result,
                         '审计里的假阳性（整段模板已覆盖两句）不得被额外句执行器动到（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, _actions, result = self._play('sincerely_yours')
            snaps.append((gs.players['self'].hq, len(gs.players['self'].hand),
                          [e['template'] for e in result['extra_sentences']]))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
