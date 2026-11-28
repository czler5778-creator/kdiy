"""W-13 天气流程回归（轮 357）：R53 全链路。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import weather_cards  # noqa: E402
import weather_forecast as wf  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402


class WeatherFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _gs(self, hand=(), support=(), deck=None):
        gs = build_state(self.facts, {
            'self': {'cp': 10, 'slots': 8, 'hand': list(hand), 'support': list(support),
                     'deck': list(deck or ['102nd_rifles'] * 4)},
            'opp': {'cp': 10, 'slots': 8, 'deck': ['102nd_rifles'] * 4}})
        gs.active = 'self'
        return gs, Actions(gs)

    def test_forecast_shows_three_tiers_and_chooses_one(self):
        gs, actions = self._gs()
        result = wf.forecast(actions, 'self', direction='blue_sky', pick=1)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['shown']), 3, '每个费档随机展示 1 张（共 3）')
        self.assertEqual(result['chosen'], result['shown'][1])
        tiers = [weather_cards._BY_ID[cid]['tier'] for cid in result['shown']]
        self.assertEqual(tiers, [2, 4, 6], '展示覆盖 2k/4k/6k 三档')
        pending = gs.weather_pending
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]['card_id'], result['chosen'])

    def test_delivery_next_friendly_turn_after_draw(self):
        gs, actions = self._gs()
        result = wf.forecast(actions, 'self', direction='mist', pick=0)
        gs.turn += 1
        delivered = wf.on_turn_begin(actions, 'self')
        self.assertTrue(delivered and not delivered[0].get('skipped'), delivered)
        self.assertIn(result['chosen'], [c.card_id for c in gs.players['self'].hand])
        self.assertEqual(gs.weather_pending, [])

    def test_hand_full_makes_forecast_void(self):
        hand = ['102nd_rifles'] * 9
        gs, actions = self._gs(hand=hand)
        gs.players['self'].hand.extend([])
        result = wf.forecast(actions, 'self', direction='gale', pick=0)
        gs.turn += 1
        delivered = wf.on_turn_begin(actions, 'self')
        self.assertEqual(delivered[0]['skipped'], 'hand_full')
        self.assertEqual(len(gs.players['self'].hand), 9)
        self.assertTrue(any(row[0] == 'forecast_hand_full' for row in gs.log))

    def test_one_weather_per_turn_and_discount(self):
        gs, actions = self._gs(support=['coastwatchers'])
        self.assertTrue(wf.may_use_weather(gs, 'self'))
        wf.mark_weather_used(gs, 'self')
        self.assertFalse(wf.may_use_weather(gs, 'self'), '一回合只能使用一个天气')
        gs.turn += 1
        self.assertTrue(wf.may_use_weather(gs, 'self'))
        card = weather_cards.all_weather_cards()[0]
        inst = gs.new_instance(card['id'], 'self', 'hand')
        self.assertEqual(wf.weather_cost_delta(gs, inst), -1,
                         'coastwatchers：友方天气牌 -1 花费')


if __name__ == "__main__":
    unittest.main(verbosity=2)
