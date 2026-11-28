"""轮 244 守卫：R46 构筑之外判据 + 「抽取花费最低/最高（若构筑之外则重复）」原语。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang
import outside_deck as od
from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

REGIA = 'regia_marina'     # 抽取花费最高的卡牌。若是构筑之外的牌，重复此效果。
CHEAP = '102nd_rifles'     # 初始构筑内的低费卡
OUTSIDE = None  # 运行期在卡池里选一张真实高费卡（模拟"随机生成/洗入"的牌）


class R46Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        global OUTSIDE
        candidates = [(cls.facts.get(cid).get('cost') or 0, cid)
                      for cid in sorted(cls.facts.catalog.cards) if cls.facts.is_unit(cid)]
        OUTSIDE = max(candidates)[1]

    def _setup(self, hand=()):
        return build_state(self.facts, {'self': {'cp': 30, 'slots': 4, 'deck': [CHEAP] * 3,
                                                 'hand': list(hand)},
                                        'opp': {'cp': 30, 'slots': 4, 'deck': [CHEAP] * 3}})

    def test_initial_cards_are_construction(self):
        gs = self._setup(hand=[REGIA])
        self.assertFalse(od.is_outside_deck(gs, 'self', CHEAP), '初始卡组里的牌＝构筑内')
        self.assertFalse(od.is_outside_deck(gs, 'self', REGIA), '初始手牌也来自构筑 ⇒ 构筑内')
        self.assertTrue(od.is_outside_deck(gs, 'self', OUTSIDE), '未出现在开局快照里的卡＝构筑之外')
        self.assertIsNone(od.is_outside_deck(gs, 'nobody', CHEAP), '快照缺失 ⇒ None（fail-closed）')

    def test_generated_card_is_outside(self):
        gs = self._setup()
        made = gs.new_instance(OUTSIDE, 'self', 'deck')
        gs.players['self'].deck.append(made)
        self.assertTrue(od.is_outside_deck(gs, 'self', OUTSIDE), '后加入的牌＝构筑之外')
        self.assertFalse(od.is_outside_deck(gs, 'self', CHEAP))

    def test_draw_highest_and_repeat_when_outside(self):
        gs = self._setup(hand=[REGIA])
        # 把一张"构筑之外"的高费牌洗进卡组（模拟生成/洗入）
        outside_inst = gs.new_instance(OUTSIDE, 'self', 'deck')
        gs.players['self'].deck.insert(0, outside_inst)
        card = gs.players['self'].hand[0]
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.play_order('self', card)
        self.assertTrue(result.get('ok'), result)
        drawn = result.get('drawn') or []
        self.assertEqual(drawn[0], OUTSIDE, '先抽花费最高的（构筑之外）')
        self.assertEqual(drawn[1], CHEAP, '因构筑之外而重复 ⇒ 再抽一张构筑内即停')
        self.assertEqual(len(drawn), 2, '抽到构筑内后停止')

    def test_compiles_both_cards(self):
        for cid in (REGIA, '2nd_west_africa'):
            compiled = effect_lang.compile_effect((self.facts.get(cid).get('effect') or '').strip(),
                                                  self.facts.get(cid).get('type'))
            self.assertIsNotNone(compiled, cid)
            self.assertEqual(compiled['name'], 'draw_extreme_cost_from_deck', cid)


if __name__ == '__main__':
    unittest.main(verbosity=2)
