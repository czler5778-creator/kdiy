"""轮 185 守卫：伤害结算修正（110_panzergrenadier／the_rangers／kv2）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE, SUPPORT
from scenario import build_state
from effect_lang import compile_effect
from damage import damage_unit
import card_rule_channels

PANZER = '110_panzergrenadier'
RANGERS = 'the_rangers'
KV2 = 'kv2'


def _first(facts, predicate):
    for card_id in sorted(facts.catalog.cards):
        if predicate(facts.get(card_id)):
            return card_id
    return None


class Batch185Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.strong_ground = _first(cls.facts, lambda row: row.get('type') in ('infantry', 'tank', 'artillery')
                                   and int(row.get('attack') or 0) >= 4)
        cls.weak_ground = _first(cls.facts, lambda row: row.get('type') in ('infantry', 'tank', 'artillery')
                                 and int(row.get('attack') or 0) <= 2)
        cls.armored = _first(cls.facts, lambda row: any(
            str(attr).startswith('heavyArmor') for attr in (row.get('attributes') or ())))

    def _setup(self, support_self=(), support_opp=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 8,
                                               'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_all_three_recognized_by_damage_modifier_channel(self):
        for card_id, text in ((PANZER, None), (RANGERS, None), (KV2, None)):
            with self.subTest(card=card_id):
                row = self.facts.get(card_id)
                body = (row.get('effect') or '').strip()
                self.assertIsNone(compile_effect(body, row.get('type')),
                                  '静态伤害修正无模板（通道差异）')
                hit = card_rule_channels.recognized(body, row.get('type'))
                self.assertIsNotNone(hit, card_id)
                self.assertEqual(hit['channel'], 'damage_modifier')

    def _fresh_opp(self, gs, card_id='101_infantry_regiment'):
        inst = gs.new_instance(card_id, 'opp', SUPPORT)
        gs.players['opp'].place(inst, SUPPORT)
        return inst

    def test_panzergrenadier_adds_three_from_strong_ground_unit(self):
        self.assertTrue(self.strong_ground and self.weak_ground)
        gs, actions = self._setup(support_self=[PANZER, self.strong_ground, self.weak_ground])
        units = {inst.card_id: inst for inst in gs.players['self'].units_on_board()}
        strong, weak = units[self.strong_ground], units[self.weak_ground]
        base = damage_unit(actions, self._fresh_opp(gs), 1, source='测试', source_inst=weak)
        boosted = damage_unit(actions, self._fresh_opp(gs), 1, source='测试', source_inst=strong)
        self.assertEqual(base, 1, '弱单位不获加成（反例）')
        self.assertEqual(boosted, 4, '攻击力≥4 的友方陆军 +3（1→4）')

    def test_rangers_adds_one_to_non_combat_damage_only(self):
        gs, actions = self._setup(support_self=[RANGERS, self.weak_ground])
        source = next(i for i in gs.players['self'].units_on_board() if i.card_id == self.weak_ground)
        non_combat = damage_unit(actions, self._fresh_opp(gs), 1, source='部署效果',
                              source_inst=source)
        combat = damage_unit(actions, self._fresh_opp(gs), 1, source='对战', source_inst=source)
        self.assertEqual(non_combat, 2, '非对战/非攻击伤害 +1（1→2）')
        self.assertEqual(combat, 1, '反例：对战伤害不加成')

    def test_kv2_reduces_order_damage_by_heavy_armor(self):
        self.assertTrue(self.armored)
        gs, actions = self._setup(support_self=[KV2, self.armored])
        armored = next(i for i in gs.players['self'].units_on_board() if i.card_id == self.armored)
        from combat import Combat
        armor = Combat(actions).heavy_armor(armored)
        if armor <= 0:
            self.skipTest('该单位重甲值为 0，无法验证')
        fresh = gs.new_instance(self.armored, 'self', SUPPORT)
        gs.players['self'].place(fresh, SUPPORT)
        gs.resolving_order_side = 'self'
        try:
            reduced = damage_unit(actions, fresh, 10, source='指令')
        finally:
            gs.resolving_order_side = None
        self.assertEqual(reduced, 10 - armor, '指令伤害按重甲扣减')
        plain_target = gs.new_instance(self.armored, 'self', SUPPORT)
        gs.players['self'].place(plain_target, SUPPORT)
        plain = damage_unit(actions, plain_target, 10, source='指令')
        self.assertEqual(plain, 10, '反例：非指令伤害不扣减')


if __name__ == '__main__':
    unittest.main(verbosity=2)
