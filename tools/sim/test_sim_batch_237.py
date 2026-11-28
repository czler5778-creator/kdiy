"""轮 237 守卫：R51 对抗条件攻击加成（双向/不打总部/取当前值）＋ R52 随机策略守卫。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
from combat import Combat

POUNDER = '2_pounder'          # 对抗坦克时，+1 攻击力
FIAT = 'fiat_g_50_fi'          # 对抗攻击力更高的单位时，+3 攻击力
TANK = 't34_1942'
INFANTRY = '101_infantry_regiment'
BIG = None                    # 高攻单位（current value 比较）——setUpClass 动态挑选


class R51Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        global BIG
        for _cid in sorted(cls.facts.catalog.cards):
            _row = cls.facts.get(_cid)
            if _row.get('type') in ('infantry', 'tank', 'artillery') and int(_row.get('attack') or 0) >= 4:
                BIG = _cid
                break

    def _setup(self, self_cards, opp_cards):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'frontline': list(self_cards)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'frontline': list(opp_cards)}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        for side in ('self', 'opp'):
            for unit in gs.players[side].units_on_board():
                unit.deployed_turn = -1
        return gs, actions

    def test_bonus_vs_tank_only(self):
        gs, actions = self._setup([POUNDER], [TANK])
        pounder = gs.players['self'].units_on_board()[0]
        tank = gs.players['opp'].units_on_board()[0]
        base = pounder.current_stats(gs.facts, gs)['attack']
        result = Combat(actions).attack('self', pounder, target=tank)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result['damage'], base + 1, '对抗坦克 +1（R51）')

        gs2, actions2 = self._setup([POUNDER], [INFANTRY])
        pounder2 = gs2.players['self'].units_on_board()[0]
        infantry = gs2.players['opp'].units_on_board()[0]
        base2 = pounder2.current_stats(gs2.facts, gs2)['attack']
        result2 = Combat(actions2).attack('self', pounder2, target=infantry)
        self.assertEqual(result2['damage'], base2, '反例：对非坦克无加成')

    def test_bonus_defending_too(self):
        gs, actions = self._setup([POUNDER], [TANK])
        pounder = gs.players['self'].units_on_board()[0]
        tank = gs.players['opp'].units_on_board()[0]
        counter_base = pounder.current_stats(gs.facts, gs)['attack']
        # 场景设定：给防守方足够防御，保证它能活到反击结算（否则反击被跳过，无法观测 R51 双向）
        pounder.defense_delta += 4
        before = tank.damage
        chained = Combat(actions).attack('opp', tank, target=pounder)
        self.assertTrue(chained.get('ok'), chained)
        self.assertEqual(tank.damage - before, counter_base + 1, '守方反击也 +1（双向，R51）')

    def test_no_bonus_when_hitting_hq(self):
        gs, actions = self._setup([POUNDER], [TANK])
        pounder = gs.players['self'].units_on_board()[0]
        base = pounder.current_stats(gs.facts, gs)['attack']
        result = Combat(actions).attack('self', pounder, face=True)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result['damage'], base, '反例：打总部不吃对抗加成')

    def test_bonus_uses_current_attack(self):
        gs, actions = self._setup([FIAT], [BIG])
        fiat = gs.players['self'].units_on_board()[0]
        big = gs.players['opp'].units_on_board()[0]
        base = fiat.current_stats(gs.facts, gs)['attack']
        result = Combat(actions).attack('self', fiat, target=big)
        self.assertEqual(result['damage'], base + 3, '对抗攻击力更高的单位 +3（当前值比较）')


class R52GuardTests(unittest.TestCase):
    """R52（随机策略＝都可以，落地为种子化 RNG）：两条可判定守卫。"""

    def test_new_module_has_no_global_random(self):
        source = (pathlib.Path(__file__).resolve().parent / 'conditional_attack_bonus.py').read_text(encoding='utf-8')
        self.assertNotIn('import random', source, 'R52：R51 新模块不得引入全局 random')

    def test_seeded_rng_entry_present(self):
        randomness = pathlib.Path(__file__).resolve().parent / 'randomness.py'
        source = randomness.read_text(encoding='utf-8')
        self.assertTrue('def ' in source and ('seed' in source or 'Seed' in source),
                        'R52：种子化 RNG 入口必须存在（同种子回放）')
        deck_rng = (pathlib.Path(__file__).resolve().parent / 'deck.py').read_text(encoding='utf-8') \
            if (pathlib.Path(__file__).resolve().parent / 'deck.py').exists() else ''
        self.assertIn('rng', deck_rng.lower(), 'R52：牌堆随机必须经由 rng 实例（可播种）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
