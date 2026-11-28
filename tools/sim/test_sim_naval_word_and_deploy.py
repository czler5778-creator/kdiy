"""海军族收尾（goal 轮 89）：

① **词判定统一**：所有者新裁定＝"牌名前缀含各国海军缩写"⇒ `card_word_filters` 的「海军」改为委托
   `naval_rules`：新增 `HMAS`／德国潜艇 `U-` 等，且**不再**按旧 R22 排除 `hms_talbot`；
   给了 `gs` 时用**动态**口径（含"算作海军"的授予/卡组顶）。
② `1st_san_marco` 部署条件：「部署：若卡组顶是海军牌，获得 +2+2 和闪击。」条件真 ⇒ +2+2 与闪击；假 ⇒ 零效果。
③ 回归：`atlantic_command`（2 张海军牌移顶）与 `sunderland_mk_v`（回合结束抽 1 张海军牌）在新口径下仍正确。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow
import card_word_filters
import naval_rules

COND_SOURCE = 'lovat_scouts'     # 在场 ⇒ 友方卡组顶算作海军（条件真）


class NavalWordAndDeployTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, support, deck=None, opp_support=None):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': list(deck or ['102nd_rifles'] * 8),
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(opp_support or [])}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ① 词判定统一
    def test_naval_word_covers_new_prefixes(self):
        for cid in ('km_bismarck', 'uss_missouri', 'hms_belfast', 'ijn_yamato', 'rm_roma',
                    'orp_orze', 'hmas_warramunga', 'u16'):
            with self.subTest(card=cid):
                self.assertTrue(card_word_filters.matches_word(self.facts, cid, '海军'),
                                '%s 应按新裁定算海军牌' % cid)

    def test_hms_talbot_is_now_naval_per_new_ruling(self):
        """新裁定是**纯前缀**规则 ⇒ 旧 R22 对 `hms_talbot` 的排除作废。"""
        self.assertTrue(card_word_filters.matches_word(self.facts, 'hms_talbot', '海军'))

    def test_non_naval_words_stay_false(self):
        for cid in ('bt7', '102nd_rifles', 'pzl_p_7'):
            with self.subTest(card=cid):
                self.assertFalse(card_word_filters.matches_word(self.facts, cid, '海军'))

    def test_dynamic_naval_word_uses_granted_deck_top(self):
        gs, _actions = self._setup([], [])
        top = gs.players['self'].deck[0]
        self.assertFalse(card_word_filters.matches_word(gs.facts, top, '海军',
                                                        context={'gs': gs}))
        naval_rules.grant_deck_top(gs, 'self', until_turn=gs.turn + 1)
        self.assertTrue(card_word_filters.matches_word(gs.facts, top, '海军',
                                                       context={'gs': gs}),
                        '卡组顶被"算作海军"后，动态判定应为真')

    # ② 1st_san_marco 部署条件
    def test_san_marco_condition_true_gets_buff_and_blitz(self):
        gs, actions = self._setup(['1st_san_marco'], [COND_SOURCE])
        unit = next(i for i in gs.players['self'].hand if i.card_id == '1st_san_marco')
        res = actions.deploy('self', unit)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        deployed = [i for i in gs.players['self'].units_on_board()
                    if i.card_id == '1st_san_marco'][-1]
        self.assertEqual((deployed.attack_delta, deployed.defense_delta), (2, 2))
        self.assertIn('blitz', set(deployed.granted_keywords or ()))

    def test_san_marco_condition_false_gets_nothing(self):
        gs, actions = self._setup(['1st_san_marco'], [])
        unit = next(i for i in gs.players['self'].hand if i.card_id == '1st_san_marco')
        res = actions.deploy('self', unit)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        deployed = [i for i in gs.players['self'].units_on_board()
                    if i.card_id == '1st_san_marco'][-1]
        self.assertEqual((deployed.attack_delta, deployed.defense_delta), (0, 0),
                         '条件假 ⇒ 零效果（但不是 fail-closed）')
        self.assertNotIn('blitz', set(deployed.granted_keywords or ()))

    # ③ 两张词模板卡回归（新口径下仍正确）
    def test_atlantic_command_moves_naval_cards_to_top(self):
        deck = ['102nd_rifles'] * 5 + ['km_bismarck', 'uss_missouri', 'bt7']
        gs, actions = self._setup(['atlantic_command'], [], deck=deck)
        order = next(i for i in gs.players['self'].hand if i.card_id == 'atlantic_command')
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        top_two = [i.card_id for i in gs.players['self'].deck[:2]]
        self.assertTrue(all(naval_rules.is_naval_card(self.facts, cid) for cid in top_two),
                        '卡组顶两张应为海军牌，实际 %s' % top_two)

    def test_sunderland_draws_a_naval_card_at_turn_end(self):
        deck = ['102nd_rifles'] * 3 + ['km_bismarck', '102nd_rifles']
        gs, actions = self._setup([], ['sunderland_mk_v'], deck=deck)
        hand_before = len(gs.players['self'].hand)
        TurnFlow(gs, actions).end('self')
        actions.drain_events()
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '应抽到 1 张')
        drawn = gs.players['self'].hand[-1]
        self.assertTrue(naval_rules.is_naval_card(self.facts, drawn.card_id),
                        '抽到的必须是海军牌（实际 %s）' % drawn.card_id)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(['1st_san_marco'], [COND_SOURCE])
            unit = next(i for i in gs.players['self'].hand if i.card_id == '1st_san_marco')
            actions.deploy('self', unit)
            actions.drain_events()
            deployed = [i for i in gs.players['self'].units_on_board()
                        if i.card_id == '1st_san_marco'][-1]
            snaps.append((deployed.attack_delta, sorted(deployed.granted_keywords or ())))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
