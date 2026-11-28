"""`panzer_iiie`（goal 轮 157）：EN「Other friendly Blitz tanks have +2 attack.」
中「其他友方闪击坦克具有 +2 攻击力。」

此前整卡 unmatched（缺"带词条过滤的静态攻击光环"模板）。本层发射自描述 aura 规格
（`AURA_MARKER='aura'`），由 `auras.py` 消费、读取方＝`Instance.current_stats`：
`attack=2`、`types=('tank',)`、`word='闪击'`、`exclude_source=True`（「其他」）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect

SOURCE = 'panzer_iiie'


class BlitzTankAuraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.blitz_tanks = [cid for cid in sorted(cls.facts.catalog.cards)
                           if cls.facts.get(cid).get('type') == 'tank'
                           and 'blitz' in [str(a) for a in (cls.facts.get(cid).get('attributes') or [])]
                           and cid != SOURCE]
        cls.plain_tank = next(cid for cid in sorted(cls.facts.catalog.cards)
                              if cls.facts.get(cid).get('type') == 'tank'
                              and 'blitz' not in [str(a) for a in (cls.facts.get(cid).get('attributes') or [])]
                              and cid != SOURCE)
        cls.blitz_non_tank = next(cid for cid in sorted(cls.facts.catalog.cards)
                                  if cls.facts.get(cid).get('type') != 'tank'
                                  and 'blitz' in [str(a) for a in (cls.facts.get(cid).get('attributes') or [])])

    def _board(self, include_source=True):
        support = ([SOURCE] if include_source else []) + [self.blitz_tanks[0],
                                                          self.plain_tank,
                                                          self.blitz_non_tank]
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 6,
                                               'support': support},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6}})
        return gs

    def _unit(self, gs, card_id):
        return next(i for i in gs.players['self'].units_on_board() if i.card_id == card_id)

    def test_card_compiles_to_an_aura_spec(self):
        text = (self.facts.get(SOURCE).get('effect') or '').strip()
        compiled = compile_effect(text, 'tank')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'aura_other_friendly_blitz_tank_attack')
        aura = compiled['aura']
        self.assertEqual(aura['attack'], 2)
        self.assertEqual(aura['types'], ('tank',))
        self.assertEqual(aura['word'], '闪击')
        self.assertTrue(aura['exclude_source'])

    def test_other_friendly_blitz_tank_gets_plus_two(self):
        gs = self._board()
        unit = self._unit(gs, self.blitz_tanks[0])
        base = self.facts.get(unit.card_id).get('attack')
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], base + 2,
                         '其他友方闪击坦克应 +2 攻击力')

    def test_source_itself_is_not_buffed(self):
        """「其他」⇒ 来源自身不享受该光环。"""
        gs = self._board()
        source = self._unit(gs, SOURCE)
        base = self.facts.get(SOURCE).get('attack')
        self.assertEqual(source.current_stats(self.facts, gs)['attack'], base)

    def test_plain_tank_and_blitz_non_tank_are_not_buffed(self):
        gs = self._board()
        for card_id in (self.plain_tank, self.blitz_non_tank):
            with self.subTest(card=card_id):
                unit = self._unit(gs, card_id)
                base = self.facts.get(card_id).get('attack')
                self.assertEqual(unit.current_stats(self.facts, gs)['attack'], base,
                                 '非"闪击坦克"不受影响（反例）')

    def test_aura_requires_the_source_on_board(self):
        gs = self._board(include_source=False)
        unit = self._unit(gs, self.blitz_tanks[0])
        base = self.facts.get(unit.card_id).get('attack')
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], base,
                         '来源不在场时光环不生效')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs = self._board()
            unit = self._unit(gs, self.blitz_tanks[0])
            snaps.append(unit.current_stats(self.facts, gs)['attack'])
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
