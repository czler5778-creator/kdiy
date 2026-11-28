"""轮 240 守卫：R45 研发＝凭空造牌（卡池随机）+ R52 种子化随机可回放。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang
import effects_random_family_add as layer
from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from randomness import Rng

SPY_RING = 'spy_ring'   # 随机将 1 张研发加入手牌。


class Batch240Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _play(self, seed):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': [SPY_RING]},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck.rng = Rng(seed)
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card)
        return gs, result

    def test_spy_ring_creates_research_from_pool(self):
        gs, result = self._play(7)
        self.assertTrue(result.get('ok'), result)
        hand = gs.players['self'].hand
        self.assertEqual(len(hand), 1, '打出后手牌 +1（凭空造牌）')
        name = self.facts.get(hand[0].card_id).get('name') or ''
        self.assertIn('研发', name, '取得的牌属「研发」族：%s' % name)
        # 不依赖卡组：卡组里只有 102nd_rifles
        self.assertNotEqual(hand[0].card_id, '102nd_rifles')

    def test_same_seed_same_card(self):
        _, first = self._play(11)
        _, again = self._play(11)
        self.assertTrue(first.get('ok'), first)
        self.assertTrue(again.get('ok'), again)
        self.assertEqual(first.get('card_id'), again.get('card_id'), '同种子 ⇒ 同一张（R52）')

    def test_non_research_family_not_claimed(self):
        # 反例：族名受限为「研发」⇒ 其他「随机将 1 张…加入手牌」文本不得被本模板承接
        self.assertIsNone(layer._random_family_add(None, None, '随机将 1 张敌方明牌的复制加入手牌。', None))
        compiled = layer._random_family_add(None, None, '随机将 1 张研发加入手牌。', None)
        self.assertIsNotNone(compiled)

    def test_compiles_and_no_global_random(self):
        text = (self.facts.get(SPY_RING).get('effect') or '').strip()
        compiled = effect_lang.compile_effect(text, self.facts.get(SPY_RING).get('type'))
        self.assertEqual(compiled['name'], 'random_family_add_to_hand')
        source = (pathlib.Path(__file__).resolve().parent / 'effects_random_family_add.py').read_text(encoding='utf-8')
        self.assertNotIn('import random', source, 'R52：新层不得直接引全局 random')


if __name__ == '__main__':
    unittest.main(verbosity=2)
