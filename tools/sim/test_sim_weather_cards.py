"""R53 天气牌数据守卫：27 变体结构 + 所有者映射 + 入口牌。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import weather_cards as wx


class WeatherCardDataTests(unittest.TestCase):
    def test_27_variants_and_structure(self):
        cards = wx.all_weather_cards()
        self.assertEqual(len(cards), 27)
        per_dir_tier = {}
        for card in cards:
            key = (card['direction'], card['tier'])
            per_dir_tier[key] = per_dir_tier.get(key, 0) + 1
            self.assertEqual(card['cost'], card['tier'])
            self.assertEqual(card['type'], 'order')
        self.assertEqual(set(per_dir_tier.values()), {3})
        self.assertEqual(len(per_dir_tier), 9)

    def test_owner_mapping(self):
        expected = {
            'blue_sky': {2: '热浪', 4: '丛林热', 6: '骄阳'},
            'mist': {2: '暴雨', 4: '骤雨', 6: '季风雨'},
            'gale': {2: '雷暴', 4: '热带风暴', 6: '旋风'},
        }
        for direction, tiers in expected.items():
            for tier, name in tiers.items():
                self.assertEqual(wx.VARIANTS[direction][tier][0], name,
                                 (direction, tier))

    def test_ids_unique_and_lookup(self):
        cards = wx.all_weather_cards()
        ids = [c['id'] for c in cards]
        self.assertEqual(len(ids), len(set(ids)))
        for card in cards:
            self.assertEqual(wx.by_id(card['id']), card)
            self.assertTrue(wx.is_weather_card(card['id']))
        self.assertFalse(wx.is_weather_card('heatwave'))

    def test_entry_cards(self):
        self.assertEqual(set(wx.ENTRY_CARDS), {'blue_sky', 'mist', 'gale'})
        for entry in wx.ENTRY_CARDS.values():
            self.assertEqual(entry['cost'], 0)

    def test_variants_for(self):
        rows = wx.variants_for('gale', 4)
        self.assertEqual(len(rows), 3)
        self.assertEqual({r['variant'] for r in rows}, {'a', 'b', 'c'})
        self.assertTrue(all(r['cost'] == 4 and r['direction'] == 'gale' for r in rows))
        with self.assertRaises(KeyError):
            wx.variants_for('snow', 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
