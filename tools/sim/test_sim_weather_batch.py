"""天气批（goal 轮 161；所有者裁定 R42「天气按状态建模」）。

三张卡（官方 EN 原文入模块）：`blue_sky`「将是晴天。」→sunny、`gale`「风暴将至。」→storm、
`mist`「即将降雨。」→rain。状态层 `weather_state.py`：全局 `gs.weather`（被覆盖、无自动过期）＋
按回合**种类集合**账本（供"若本回合使用过晴天牌/降雨牌"类条件消费）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
import weather_state

CASES = (('blue_sky', 'set_weather_sunny', 'sunny'),
         ('gale', 'set_weather_storm', 'storm'),
         ('mist', 'set_weather_rain', 'rain'))


class WeatherBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': list(hand)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_three_cards_bind_to_weather_templates(self):
        for card_id, template, kind in CASES:
            with self.subTest(card=card_id):
                text = (self.facts.get(card_id).get('effect') or '').strip()
                compiled = compile_effect(text, 'order')
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], template)
                self.assertEqual(compiled['weather'], kind)
                self.assertFalse(compiled['requires_target'])

    def test_each_card_sets_its_weather(self):
        for card_id, _template, kind in CASES:
            with self.subTest(card=card_id):
                gs, actions = self._setup([card_id])
                self.assertIsNone(weather_state.current(gs), '初始无天气')
                order = next(i for i in gs.players['self'].hand if i.card_id == card_id)
                result = actions.play_order('self', order)
                actions.drain_events()
                self.assertTrue(result['ok'], result)
                self.assertEqual(weather_state.current(gs), kind)
                self.assertTrue(weather_state.played_this_turn(gs, 'self', kind),
                                '本回合使用账本应记录该种类')

    def test_later_weather_card_overwrites(self):
        """R53：一方一回合只能使用一个天气 ⇒ 同回合第二张被拒；跨回合再打才覆盖。"""
        gs, actions = self._setup(["blue_sky", "mist"])
        first = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(first.get("ok"), first)
        self.assertEqual(gs.weather, "sunny")
        second = actions.play_order("self", gs.players["self"].hand[0])
        self.assertFalse(second.get("ok"), "同回合第二张天气应被拒（R53）")
        self.assertEqual(gs.weather, "sunny")
        gs.turn += 1
        third = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(third.get("ok"), third)
        self.assertEqual(gs.weather, "rain")

    def test_other_cards_do_not_change_weather(self):
        gs, actions = self._setup(['radar'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'radar')
        actions.play_order('self', order)
        actions.drain_events()
        self.assertIsNone(weather_state.current(gs), '普通指令不改变天气（反例）')
        self.assertFalse(weather_state.played_this_turn(gs, 'self'))

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(['blue_sky', 'mist'])
            for card_id in ('blue_sky', 'mist'):
                order = next(i for i in gs.players['self'].hand if i.card_id == card_id)
                actions.play_order('self', order)
                actions.drain_events()
            snaps.append((weather_state.current(gs),
                          weather_state.played_this_turn(gs, 'self', 'sunny'),
                          weather_state.played_this_turn(gs, 'self', 'rain')))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
