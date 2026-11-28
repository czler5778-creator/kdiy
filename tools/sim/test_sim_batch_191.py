"""轮 191 守卫：「使用某类牌时/后」触发族（6 张接通）的真实运行正反例。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import naval_rules
import effect_lang
import used_card_face
import receipt_execution_coverage as receipt

PLAIN = '101_infantry_regiment'


def _card_matching(facts, predicate):
    for card_id in sorted(facts.catalog.cards):
        if predicate(facts.get(card_id)):
            return card_id
    return None


class Batch191Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        def playable(predicate):
            for card_id in sorted(cls.facts.catalog.cards):
                row = cls.facts.get(card_id)
                if row.get('type') != 'order':
                    continue
                text = (row.get('effect') or '').strip()
                if '若' in text or '如果' in text or '否则' in text:
                    continue
                compiled = effect_lang.compile_effect(text, 'order')
                if compiled is None or compiled.get('requires_target'):
                    continue
                if predicate(card_id, row):
                    return card_id
            return None

        cls.naval_card = playable(lambda cid, row: naval_rules.is_naval_card(cls.facts, cid))
        cls.neutral_card = playable(lambda cid, row: (row.get('faction') or '') == 'Neutral')
        cls.non_neutral_order = playable(lambda cid, row: (row.get('faction') or '') not in ('Neutral', None))
        cls.intel_card = playable(lambda cid, row: any(
            str(a).startswith('intel') for a in (row.get('attributes') or ()))
            and not any(word in (row.get('effect') or '') for word in ('明牌', '揭示', '情报')))

    def _setup(self, support_self=(), hand=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _require(self, card_id, label):
        self.assertIsNotNone(card_id, '夹具缺失：%s' % label)
        return card_id

    def _play(self, actions, gs, card_id):
        inst = gs.new_instance(card_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.play_order('self', inst)
        actions.drain_events(result.get('event'))
        return result

    def test_registry_marks_six_cards_wired(self):
        report = receipt.audit(self.facts)
        rows = {row['card_id']: row['state'] for row in report['rows']}
        expected = ('22nd_marines', '2_marine_division', 'fw_189', 'gifu_regiment',
                    'the_holy_boys', 'thunder_division')
        for card_id in expected:
            with self.subTest(card=card_id):
                self.assertEqual(rows[card_id], '使用牌触发已接线')
        # 轮 350（W-01）：5th_sasebo 的海军观察者＋亡计（洗切抽）已接 ⇒ 触发派发已接线。
        self.assertEqual(rows['5th_sasebo_snlf'], '触发派发已接线',
                         '亡计未被整卡覆盖 ⇒ 不得认账（反例）')

    def test_marine_division_damages_hq_once_per_turn(self):
        gs, actions = self._setup(support_self=['2_marine_division'])
        first = self._play(actions, gs, self.naval_card)
        self.assertTrue(first.get('ok'), first)
        self.assertEqual(gs.hq_damage.get('opp'), 3, '使用海军牌 ⇒ 敌方总部受 3 点')
        second = self._play(actions, gs, self.naval_card)
        self.assertTrue(second.get('ok'), second)
        self.assertEqual(gs.hq_damage.get('opp'), 3, '反例：每回合一次（第二次不再造成）')

    def test_fw_189_adds_production_on_naval_play(self):
        gs, actions = self._setup(support_self=['fw_189'])
        before = [inst.card_id for inst in gs.players['self'].hand]
        result = self._play(actions, gs, self.naval_card)
        self.assertTrue(result.get('ok'), result)
        added = [inst.card_id for inst in gs.players['self'].hand if inst.card_id not in before]
        self.assertIn('production', added, '使用海军牌 ⇒ 将 1 张「生产」加入手中（%s）' % added)

    def test_holy_boys_buffs_on_neutral_card_only(self):
        gs, actions = self._setup(support_self=['the_holy_boys', PLAIN])
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        before = unit.current_stats(self.facts, gs)['attack']
        result = self._play(actions, gs, self.non_neutral_order)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], before,
                         '反例：非中立牌不触发')
        result2 = self._play(actions, gs, self.neutral_card)
        self.assertTrue(result2.get('ok'), result2)
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], before + 1,
                         '使用中立牌 ⇒ 全体友方 +1+1')

    def test_thunder_division_excludes_observer_itself(self):
        gs, actions = self._setup(support_self=['thunder_division', PLAIN])
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        observer = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'thunder_division')
        base_unit = unit.current_stats(self.facts, gs)['attack']
        base_observer = observer.current_stats(self.facts, gs)['attack']
        self.assertTrue(self.intel_card, '应存在可安全打出的情报指令')
        result = self._play(actions, gs, self.intel_card)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], base_unit + 2,
                         '情报牌 ⇒ 其他友方 +2+2')
        self.assertEqual(observer.current_stats(self.facts, gs)['attack'], base_observer,
                         '反例：观察者自身不获得')


if __name__ == '__main__':
    unittest.main(verbosity=2)
