# -*- coding: utf-8 -*-
"""R57「复制落点」原语的正反用例（ITEM-0091，2026-10-20；task-4 workerD）。

覆盖：
  ① `parse_copy_landing`：真实卡逐个 pin 六个落点里的可实测项（hand／support／deck_top／
     deck_shuffle），**没写落点／表外写法一律 None**（R57：宁缺勿错）；
  ② `copy_instance`：凭空造全新白板实例、按落点落位、**原件不动**、owner 可覆写、
     count／shortfall 如实回报；支援阵线满／手牌满／前线被敌方独占／无牌库上下文 ⇒ 拒绝且零改动；
  ③ 落点＝「卡组外」：进支援阵线/手牌不改变构筑牌库；同一 seed 洗入可复现。
跑：python -X utf8 tools/sim/test_sim_copy_landing.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import (DECK, FRONTLINE, HAND, HAND_LIMIT, ON_BOARD, REMOVED,  # noqa: E402
                   SUPPORT)
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

from effects_copy_landing import (COPY_ASSUMPTION, LANDINGS, copy_instance,  # noqa: E402
                                  parse_copy_landing)

BLANK_INF = '1_infantry_regiment'      # 无牌文步兵（防御 2）
BLANK_SMALL = '2nd_parachute'          # 无牌文步兵（防御 1）
BIG_BLANK = '104th_infantry_regiment'  # 无牌文步兵（防御 6）
HAND_LIMIT_VALUE = HAND_LIMIT.value if hasattr(HAND_LIMIT, 'value') else 9

# 真实卡 → 落点（从卡池按卡号取文本，不手抄）
REAL_LANDINGS = {
    '442nd_infantry_regiment': 'hand',        # 亡计：…将 1 张本单位的复制加入手牌。
    'motti_tactic': 'hand',                   # …将 1 张此单位的复制加入手中。
    'seac': 'hand',                           # …将 1 张复制加入手中。
    'sb2c_helldiver': 'hand',                 # …将 1 张本单位的复制加入手牌。
    'mother_russia': 'hand',                  # …的复制加入手牌。
    '60th_infantry_regiment': 'support',      # 被完全修复时，将 1 个复制加入支援阵线。
    'iosef_stalin_ii': 'support',             # 被返回手**中**时…复制加入支援阵线（前面不能误解成 hand）
    '336th_guards_naval': 'support',
    'exiled_forces': 'support',               # …加入友方支援阵线。
    'covert_operation': 'support',            # 卡组顶…和 1 个复制加入支援阵线。
    'sherwood_foresters': 'deck_top',         # …返回其所有者卡组顶。
    'fog_of_war': 'deck_top',                 # …置于所有者卡组顶。
    'double_strength': 'deck_shuffle',        # …洗入卡组。
    'colossus': 'deck_shuffle',              # …洗入友方卡组。
}
# 真实卡 → None（R57：没写具体落点／表外写法）
REFUSED_LANDINGS = {
    '75th_rifle_regiment': '落点是"友方总部相邻处"（不在六个落点里）',
    'encirclement': '"加入同一阵线"依赖参照单位，不在落点表里',
    'hammer_home': '同上（同一阵线）',
    'uncle_sam': '只写"复制"，连落点都没写',
    'meteor': '"加入卡组"没写顶/洗入 ⇒ 说不清',
    'qf_40mm_mk_iii': '"复制本单位"没写落点',
    '38th_independent': '"复制数/复制本单位"不是落点',
}


def _effects_mutations(actions):
    return [m for m in actions.mutations if m.kind not in ('play_order', 'deploy')]


class ParseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from facts import CardFacts
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def test_real_cards_resolve_to_the_six_landings(self):
        for card_id, landing in REAL_LANDINGS.items():
            with self.subTest(card_id=card_id):
                self.assertIn(landing, LANDINGS)
                self.assertEqual(parse_copy_landing(self.text(card_id)), landing,
                                 self.text(card_id))

    def test_real_cards_without_a_concrete_landing_are_refused(self):
        for card_id, why in REFUSED_LANDINGS.items():
            with self.subTest(card_id=card_id, why=why):
                self.assertIsNone(parse_copy_landing(self.text(card_id)),
                                  '%s：%s' % (why, self.text(card_id)))

    def test_synthetic_frontline_and_battlefield(self):
        self.assertEqual(parse_copy_landing('将 1 个复制加入前线。'), 'frontline')
        self.assertEqual(parse_copy_landing('将 1 个复制加入友方前线。'), 'frontline')
        self.assertEqual(parse_copy_landing('将 1 个复制加入战场。'), 'battlefield')
        self.assertEqual(parse_copy_landing('将 1 个复制置于战场。'), 'battlefield')

    def test_text_without_the_copy_word_is_refused(self):
        for text in ('将 1 张牌加入手牌。', '将 2 个“卫戍”加入支援阵线。', '', None):
            with self.subTest(text=text):
                self.assertIsNone(parse_copy_landing(text))

    def test_landing_must_be_written_after_the_copy_noun(self):
        """只看最后一个「复制」之后：前面子句里的"返回手中"不能被当成 hand 落点。"""
        text = '本单位被返回手中时，将 1 个复制加入支援阵线。'
        self.assertEqual(parse_copy_landing(text), 'support')
        text = '将卡组顶的 1 张隐蔽单位和 1 个复制加入支援阵线。'
        self.assertEqual(parse_copy_landing(text), 'support')

    def test_earliest_landing_wins(self):
        text = '将 1 个单位的复制加入手牌，将 1 个“游击队员”加入支援阵线。'
        self.assertEqual(parse_copy_landing(text), 'hand')


class CopyInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from facts import CardFacts
        cls.facts = CardFacts()

    def _state(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_support_copy_is_a_fresh_out_of_thin_air_instance(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF]}, 'opp': {}})
        source = gs.players['self'].support[0]
        source.damage = 1                     # 原件状态必须【不继承】给复制体
        source.attack_delta = 2
        source.action_used = 1
        deck_before = [card.card_id for card in gs.players['self'].deck]
        result = copy_instance(actions, source, 'support')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1)
        self.assertEqual(result['landing'], 'support')
        units = gs.players['self'].units_on_board()
        self.assertEqual(len(units), 2, '凭空造出 1 个复制体')
        copy = next(inst for inst in units if inst.inst != source.inst)
        self.assertEqual(copy.inst, result['made'][0])
        self.assertEqual(copy.card_id, source.card_id)
        self.assertEqual(copy.owner, 'self')
        self.assertEqual(copy.zone, SUPPORT)
        self.assertEqual(copy.damage, 0, 'PLAYER-018：复制体是白板，不继承伤害')
        self.assertEqual(copy.attack_delta, 0)
        self.assertEqual(copy.action_used, 0)
        self.assertEqual(copy.deployed_turn, gs.turn, '召唤失调口径')
        # 原件不动
        self.assertIs(gs.players['self'].support[0], source)
        self.assertEqual(source.damage, 1)
        self.assertEqual(source.zone, SUPPORT)
        self.assertEqual([card.card_id for card in gs.players['self'].deck], deck_before,
                         'R57：复制体算卡组外，进场上不改构筑牌库')
        self.assertIn(COPY_ASSUMPTION, result['assumption'])

    def test_hand_copy_lands_in_hand_and_respects_the_limit(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF]}, 'opp': {}})
        source = gs.players['self'].support[0]
        result = copy_instance(actions, source, 'hand')
        self.assertTrue(result['ok'], result)
        self.assertEqual([card.card_id for card in gs.players['self'].hand], [BLANK_INF])
        self.assertEqual(gs.players['self'].hand[0].zone, HAND)
        # 反例：手牌已满 ⇒ 如实报 shortfall、零改动
        gs2, actions2 = self._state({'self': {'support': [BLANK_INF],
                                             'hand': [BLANK_SMALL] * HAND_LIMIT_VALUE},
                                    'opp': {}})
        source2 = gs2.players['self'].support[0]
        hand_before = list(gs2.players['self'].hand)
        outcome = copy_instance(actions2, source2, 'hand')
        self.assertFalse(outcome['ok'], outcome)
        self.assertEqual(outcome['shortfall'], 1)
        self.assertEqual(gs2.players['self'].hand, hand_before, '手牌满时零改动')
        self.assertEqual(gs2.players['self'].deck, [])

    def test_deck_top_copy_sits_on_top(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF],
                                            'deck': [BLANK_SMALL, BIG_BLANK]}, 'opp': {}})
        source = gs.players['self'].support[0]
        deck_size = len(gs.players['self'].deck)
        result = copy_instance(actions, source, 'deck_top')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].deck), deck_size + 1)
        self.assertEqual(gs.players['self'].deck[0].card_id, source.card_id,
                         '卡组顶＝表头（Deck.draw 从表头取牌）')
        self.assertEqual(gs.players['self'].deck[0].zone, DECK)
        self.assertEqual(source.zone, SUPPORT, '原件留在场上')

    def test_deck_shuffle_copy_is_reproducible_with_the_same_seed(self):
        spec = {'self': {'support': [BLANK_INF],
                         'deck': [BLANK_SMALL, BIG_BLANK, BLANK_SMALL]}, 'opp': {}}
        orders = []
        for _ in range(2):
            gs, actions = self._state(spec)
            source = gs.players['self'].support[0]
            result = copy_instance(actions, source, 'deck_shuffle')
            self.assertTrue(result['ok'], result)
            self.assertEqual(len(gs.players['self'].deck), 4)
            orders.append([card.inst for card in gs.players['self'].deck])
        self.assertEqual(orders[0], orders[1], '同种子洗入必须可复现（引擎 RNG）')

    def test_no_landing_is_refused_with_zero_change(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF]}, 'opp': {}})
        source = gs.players['self'].support[0]
        board_before = list(gs.players['self'].support)
        result = copy_instance(actions, source, None)
        self.assertFalse(result['ok'], result)
        self.assertIn('落点', result['reason'])
        self.assertEqual(gs.players['self'].support, board_before, 'R57：零改动')
        self.assertEqual(gs.log, [], '拒绝路径不写任何写记录')

    def test_unknown_landing_value_is_refused(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF]}, 'opp': {}})
        source = gs.players['self'].support[0]
        result = copy_instance(actions, source, 'adjacent')
        self.assertFalse(result['ok'], result)
        self.assertEqual(gs.players['self'].units_on_board(), [source])

    def test_support_full_reports_shortfall_without_mutation(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF] * 4}, 'opp': {}})
        source = gs.players['self'].support[0]
        writes_before = len(_effects_mutations(actions))
        result = copy_instance(actions, source, 'support')
        self.assertFalse(result['ok'], result)
        self.assertEqual(result['shortfall'], 1)
        self.assertEqual(len(gs.players['self'].units_on_board()), 4)
        self.assertEqual(len(_effects_mutations(actions)), writes_before)

    def test_frontline_copy_is_refused_when_the_enemy_holds_the_frontline(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF]},
                                   'opp': {'frontline': [BLANK_SMALL]}})
        source = gs.players['self'].support[0]
        result = copy_instance(actions, source, 'frontline')
        self.assertFalse(result['ok'], result)
        self.assertIn('前线', result['reason'])
        self.assertEqual(gs.players['self'].units_on_board(), [source])

    def test_battlefield_falls_back_to_frontline_when_support_is_full(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF] * 4}, 'opp': {}})
        source = gs.players['self'].support[0]
        result = copy_instance(actions, source, 'battlefield')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['zones'], [FRONTLINE], '「加入战场」未写阵线：先支援、满则前线')
        self.assertIsNotNone(gs.players['self'].frontline[0])

    def test_owner_can_be_overridden_for_caster_relative_landings(self):
        """「洗入**友方**卡组」这类：来源可以是敌方单位，但复制体归施放方。"""
        gs, actions = self._state({'self': {}, 'opp': {'support': [BLANK_INF],
                                                       'deck': [BLANK_SMALL]}})
        source = gs.players['opp'].support[0]
        result = copy_instance(actions, source, 'hand', owner='self')
        self.assertTrue(result['ok'], result)
        self.assertEqual([card.card_id for card in gs.players['self'].hand], [BLANK_INF],
                         '复制体进施放方手牌')
        self.assertEqual(gs.players['opp'].hand, [])
        self.assertEqual(source.owner, 'opp', '原件归属不变')

    def test_multiple_copies_report_shortfall_honestly(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF, BLANK_SMALL,
                                                       BIG_BLANK, None]},
                                   'opp': {}})
        source = gs.players['self'].support[0]
        result = copy_instance(actions, source, 'support', count=2)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1, '只余 1 个空格 ⇒ 只造出 1 份')
        self.assertEqual(result['shortfall'], 1)
        self.assertEqual(len(gs.players['self'].units_on_board()), 4)

    def test_deck_shuffle_without_deck_context_is_refused_with_zero_change(self):
        import types
        gs, _ = self._state({'self': {'support': [BLANK_INF]}, 'opp': {}})
        source = gs.players['self'].support[0]
        stub = types.SimpleNamespace(gs=gs, mutations=[])
        result = copy_instance(stub, source, 'deck_shuffle')
        self.assertFalse(result['ok'], result)
        self.assertIn('牌库上下文', result['reason'])
        self.assertEqual(gs.players['self'].deck, [], '拒绝时零改动')

    def test_copy_does_not_dispatch_a_deploy_event(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF]}, 'opp': {}})
        source = gs.players['self'].support[0]
        copy_instance(actions, source, 'support')
        kinds = [row[0] for row in gs.log]
        self.assertNotIn('deploy', kinds, '复制体"加入"不发 deploy 事件')
        self.assertFalse([row for row in gs.log if row[0] == 'deploy_effect'])
        self.assertTrue([row for row in gs.log if row[0] == 'copy_instance'])

    def test_copy_of_a_damaged_unit_is_marked_outside_the_deck(self):
        """R57「算卡组外」：进场上/手牌的复制体不改构筑牌库；实例号是全新递增。"""
        gs, actions = self._state({'self': {'support': [BLANK_INF],
                                            'deck': [BLANK_SMALL]}, 'opp': {}})
        source = gs.players['self'].support[0]
        deck_before = list(gs.players['self'].deck)
        result = copy_instance(actions, source, 'support')
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].deck, deck_before)
        self.assertTrue(result['made'][0].startswith(source.card_id + '#'))
        self.assertNotEqual(result['made'][0], source.inst)


if __name__ == '__main__':
    unittest.main(verbosity=2)
