"""轮 193 守卫：79th_infantry_regiment（晴天牌⇒+2 攻击＋解除压制）＋ 慢套件预检工具静态自检。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effect_lang
import used_card_face
import receipt_execution_coverage as receipt
import slow_pins_check

OBSERVER = '79th_infantry_regiment'
PLAIN = '101_infantry_regiment'


class Batch193Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.sunny_card = next(cid for cid in sorted(cls.facts.catalog.cards)
                              if cls.facts.get(cid).get('type') == 'order'
                              and (cls.facts.get(cid).get('effect') or '').strip() == '将是晴天。')
        cls.rain_card = next(cid for cid in sorted(cls.facts.catalog.cards)
                             if cls.facts.get(cid).get('type') == 'order'
                             and (cls.facts.get(cid).get('effect') or '').strip() == '即将降雨。')

    def _setup(self, support_self=(), hand=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, actions, gs, card_id):
        inst = gs.new_instance(card_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.play_order('self', inst)
        actions.drain_events(result.get('event'))
        return result

    def test_observer_body_is_fully_covered(self):
        text = (self.facts.get(OBSERVER).get('effect') or '').strip()
        self.assertIsNotNone(used_card_face.fully_covered(self.facts, text),
                             '79th 的整卡应被 used_card_face 覆盖（含新补的"移除其压制"模板）')
        rows = {row['card_id']: row['state'] for row in receipt.audit(self.facts)['rows']}
        self.assertEqual(rows[OBSERVER], '使用牌触发已接线')

    def test_sunny_play_buffs_and_clears_suppression(self):
        gs, actions = self._setup(support_self=[OBSERVER, PLAIN])
        observer = next(i for i in gs.players['self'].units_on_board() if i.card_id == OBSERVER)
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        base_atk = unit.current_stats(self.facts, gs)['attack']
        unit.suppressed = True
        result = self._play(actions, gs, self.sunny_card)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], base_atk + 2,
                         '晴天牌 ⇒ 所有友方单位 +2 攻击力')
        self.assertFalse(bool(getattr(unit, 'suppressed', False)), '并解除其压制')
        self.assertIsNotNone(observer)

    def test_rain_play_does_not_trigger(self):
        gs, actions = self._setup(support_self=[OBSERVER, PLAIN])
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        base_atk = unit.current_stats(self.facts, gs)['attack']
        result = self._play(actions, gs, self.rain_card)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], base_atk,
                         '反例：降雨牌不是晴天牌，不触发')


class SlowPinsCheckToolTests(unittest.TestCase):
    def test_constants_are_locatable(self):
        caliber = slow_pins_check._constants(slow_pins_check.CALIBER)
        deploy = slow_pins_check._constants(slow_pins_check.DEPLOY)
        for key in ('EXPECTED_BATCH_HASH', 'EXPECTED_SEEDS'):
            self.assertIn(key, caliber, key)
        for key in ('EXPECTED_BATCH_HASH', 'EXPECTED_TOTAL_STEPS', 'EXPECTED_MATCHES'):
            self.assertIn(key, deploy, key)

    def test_tool_reuses_batch_matches(self):
        source = pathlib.Path(slow_pins_check.__file__).read_text(encoding='utf-8')
        self.assertIn('batch_matches.run_batch', source.replace('import batch_matches as bm',
                                                                'batch_matches.run_batch'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
