"""A 组批（goal 轮 158）：
  · `392nd_rifles_vet`「Your damaged units have +2 attack.」⇒ aura {attack:2, qualifier:{wounded:True}}
  · `220th_rifles`「Has +2 attack for each damaged unit on the battlefield.」⇒
    aura {attack:2, self_only:True, count:{kind:'wounded_battlefield'}}（scaling=True 过计数头守卫）
配套 `auras.py` 扩展两点：`_matches` 的 wounded 条件、`_count` 的 wounded_battlefield 计数（双方）。
`kv1s`「…for each of their combat keywords」不做："对战词条"闭集无依据 ⇒ 承接。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect

FRIENDLY_AURA = '392nd_rifles_vet'
COUNT_AURA = '220th_rifles'
KEYWORD_AURA = 'kv1s'


class WoundedAttackAuraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _board(self, cards):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 6,
                                               'support': list(cards)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': ['a34_comet']}})
        return gs

    def _unit(self, gs, card_id, side='self'):
        return next(i for i in gs.players[side].units_on_board() if i.card_id == card_id)

    def test_cards_compile_to_aura_specs(self):
        text = (self.facts.get(FRIENDLY_AURA).get('effect') or '').strip()
        compiled = compile_effect(text, 'infantry')
        self.assertEqual(compiled['name'], 'aura_damaged_friendly_attack')
        self.assertEqual(compiled['aura']['qualifier'], {'wounded': True})

        text = (self.facts.get(COUNT_AURA).get('effect') or '').strip()
        compiled = compile_effect(text, 'infantry')
        self.assertEqual(compiled['name'], 'aura_per_damaged_battlefield_unit')
        self.assertTrue(compiled.get('scaling'), '计数头牌文要求 scaling 声明')
        self.assertEqual(compiled['aura']['count'], {'kind': 'wounded_battlefield'})

    def test_keyword_count_aura_remains_unmatched(self):
        """`kv1s` 的"对战词条"闭集无依据 ⇒ 保持不编译（承接）。"""
        text = (self.facts.get(KEYWORD_AURA).get('effect') or '').strip()
        self.assertIsNone(compile_effect(text, 'tank'))

    def test_friendly_damaged_units_get_plus_two(self):
        gs = self._board([FRIENDLY_AURA, '101_infantry_regiment', '102nd_rifles'])
        wounded = self._unit(gs, '101_infantry_regiment')
        healthy = self._unit(gs, '102nd_rifles')
        wounded.damage = 1
        self.assertEqual(wounded.current_stats(self.facts, gs)['attack'],
                         self.facts.get('101_infantry_regiment')['attack'] + 2)
        self.assertEqual(healthy.current_stats(self.facts, gs)['attack'],
                         self.facts.get('102nd_rifles')['attack'], '未受伤友方不受影响（反例）')

    def test_enemy_units_are_not_buffed(self):
        gs = self._board([FRIENDLY_AURA])
        enemy = self._unit(gs, 'a34_comet', side='opp')
        enemy.damage = 1
        self.assertEqual(enemy.current_stats(self.facts, gs)['attack'],
                         self.facts.get('a34_comet')['attack'], '敌方受伤不受影响（反例）')

    def test_count_aura_scales_with_battlefield_wounded_units(self):
        gs = self._board([COUNT_AURA, '101_infantry_regiment'])
        source = self._unit(gs, COUNT_AURA)
        base = self.facts.get(COUNT_AURA)['attack']
        self.assertEqual(source.current_stats(self.facts, gs)['attack'], base, '无受伤单位 ⇒ 基础值')
        self._unit(gs, '101_infantry_regiment').damage = 1
        self.assertEqual(source.current_stats(self.facts, gs)['attack'], base + 2, '己方 1 个受伤 ⇒ +2')
        self._unit(gs, 'a34_comet', side='opp').damage = 1
        self.assertEqual(source.current_stats(self.facts, gs)['attack'], base + 4,
                         '双方各 1 个受伤 ⇒ +4（"战场上"含敌方）')
        self._unit(gs, '101_infantry_regiment').damage = 0
        self.assertEqual(source.current_stats(self.facts, gs)['attack'], base + 2,
                         '治疗/伤害回退后每帧重算')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs = self._board([COUNT_AURA, '101_infantry_regiment'])
            source = self._unit(gs, COUNT_AURA)
            self._unit(gs, '101_infantry_regiment').damage = 1
            self._unit(gs, 'a34_comet', side='opp').damage = 1
            snaps.append(source.current_stats(self.facts, gs)['attack'])
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
