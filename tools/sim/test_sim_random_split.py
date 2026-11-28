"""随机分配伤害族：编译覆盖 + 行为（确定性/分配面/无目标）回归。

依据＝**所有者裁定 R2**（2026-10-08）：「用引擎种子化 RNG，同种子可复现即可」。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

FIXED = ('m8_howitzer', 'b29_superfortress', 'stalins_organ', 'thunderstorm')


class SplitRandomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def play(self, card, enemies=('102_grenadier', '102_grenadier'), seed=0):
        spec = {'self': {'slots': 12, 'cp': 30, 'hq': 20, 'hand': [card]},
                'opp': {'slots': 12, 'cp': 30, 'support': list(enemies)}}
        gs = build_state(self.facts, spec)
        deck = Deck(gs, None, seed=seed)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = deck
        row = self.facts.get(card)
        if row['type'] == 'order':
            result = actions.play_order('self', gs.players['self'].hand[0], 0)
        else:
            result = actions.deploy('self', gs.players['self'].hand[0])
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, result

    # ── 编译覆盖 ─────────────────────────────────────────────────
    def test_fixed_damage_split_cards_compile(self):
        for card in FIXED:
            with self.subTest(card=card):
                compiled = effect_lang.compile_effect(
                    self.facts.get(card)['effect'], self.facts.get(card)['type'])
                self.assertIsNotNone(compiled, card)
                self.assertEqual(compiled['name'], 'random_damage_split')

    def test_assumption_and_basis_are_reported(self):
        compiled = effect_lang.compile_effect(
            self.facts.get('thunderstorm')['effect'], 'order')
        self.assertIn('owner_ruling_official', compiled['basis'])
        # R17（逐点随机落点）与 R18（重甲只减对战伤害）都必须写在依据串里，便于复盘
        self.assertIn('R17', compiled['basis'])
        self.assertIn('R18', compiled['basis'])
        self.assertIn('逐点随机落点', compiled['assumption'])

    # ── 行为：分配总量 ───────────────────────────────────────────
    def test_all_points_are_assigned_when_targets_exist(self):
        gs, result = self.play('thunderstorm')       # 3 点、2 个敌方单位
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result['assigned'], 3)
        self.assertEqual(result['unassigned'], 0)
        total = sum(inst.damage for inst in gs.players['opp'].units_on_board()) \
            + sum(1 for row in gs.log if row[0] == 'destroyed' and row[1] == 'opp')
        self.assertGreaterEqual(total, 1, gs.log[-5:])

    def test_no_enemy_units_means_damage_goes_to_hq(self):
        """R65（2026-10-22 所有者）：目标始终＝单位＋总部 ⇒ 没有敌方单位时逐点打总部。"""
        gs, result = self.play('thunderstorm', enemies=())
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['opp'].hq, 20 - 3, '3 点全部落到敌方总部')

    def test_same_seed_is_reproducible(self):
        first = self.play('thunderstorm', seed=7)[1]['sequence']
        second = self.play('thunderstorm', seed=7)[1]['sequence']
        self.assertEqual(first, second, '同种子必须逐字可复现')

    def test_different_seeds_can_differ(self):
        seen = {tuple(self.play('thunderstorm', seed=seed,
                                enemies=tuple(['102_grenadier'] * 3))[1]['sequence'])
                for seed in range(12)}
        self.assertGreater(len(seen), 1, '不同种子应能产生不同落点（否则不是随机）')

    def test_damage_is_not_all_on_one_target_across_seeds(self):
        spreads = set()
        for seed in range(16):
            result = self.play('stalins_organ', seed=seed,
                               enemies=tuple(['kv2'] * 2))[1]
            spreads.add(tuple(sorted(result['landed'].values())))
        self.assertGreater(len(spreads), 1,
                           '8 点伤害应能在多目标间出现不同分配：%s' % spreads)


if __name__ == '__main__':
    unittest.main(verbosity=2)
