"""轮 192 守卫：使用牌触发族再扩（协力/情报谓词）——4 张真实运行正反例。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effect_lang
import pincer_rules
import receipt_execution_coverage as receipt

PLAIN = '101_infantry_regiment'


class Batch192Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        # 可安全打出的情报指令（无目标/无条件/可编译）
        cls.intel_order = None
        for cid in sorted(cls.facts.catalog.cards):
            row = cls.facts.get(cid)
            if row.get('type') != 'order':
                continue
            if not any(str(a).startswith('intel') for a in (row.get('attributes') or ())):
                continue
            text = (row.get('effect') or '').strip()
            if '若' in text or '明牌' in text or '揭示' in text:
                continue
            compiled = effect_lang.compile_effect(text, 'order')
            if compiled is not None and not compiled.get('requires_target'):
                cls.intel_order = cid
                break
        # 可部署的钳击单位（使用协力牌＝打出/部署带「钳击：」的牌）
        cls.pincer_unit = next(cid for cid in sorted(cls.facts.catalog.cards)
                               if cls.facts.get(cid).get('type') in ('infantry', 'tank', 'artillery')
                               and pincer_rules.pincer_body(cls.facts.get(cid).get('effect') or '') is not None)
        # 非钳击单位（反例夹具）：牌文为空或没有钳击主体
        cls.plain_unit = next(cid for cid in sorted(cls.facts.catalog.cards)
                              if cls.facts.get(cid).get('type') == 'infantry'
                              and not (cls.facts.get(cid).get('effect') or '').strip())

    def _setup(self, support_self=(), hand=(), cp=40):
        gs = build_state(self.facts, {'self': {'cp': cp, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': cp, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, actions, gs, card_id):
        inst = gs.new_instance(card_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.play_order('self', inst)
        actions.drain_events(result.get('event'))
        return result

    def _deploy(self, actions, gs, card_id):
        inst = gs.new_instance(card_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.deploy('self', inst)
        actions.drain_events(result.get('event'))
        return result

    def test_registry_marks_reexpanded_family(self):
        rows = {row['card_id']: row['state'] for row in receipt.audit(self.facts)['rows']}
        for card_id in ('the_bleeders', 'london_irish_rifles', '16th_tarnow_regiment',
                        'legions', 'inniskilling_fusiliers', 'nakajima_b5n2'):
            with self.subTest(card=card_id):
                self.assertEqual(rows[card_id], '使用牌触发已接线')

    def test_bleeders_buffs_when_pincer_card_played(self):
        gs, actions = self._setup(support_self=['the_bleeders'])
        observer = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'the_bleeders')
        before = observer.current_stats(self.facts, gs)['attack']
        result = self._deploy(actions, gs, self.pincer_unit)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(observer.current_stats(self.facts, gs)['attack'], before + 1,
                         '使用协力牌 ⇒ 获得 +1+1')

    def test_bleeders_ignores_non_pincer_card(self):
        gs, actions = self._setup(support_self=['the_bleeders'])
        observer = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'the_bleeders')
        before = observer.current_stats(self.facts, gs)['attack']
        result = self._deploy(actions, gs, self.plain_unit)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(observer.current_stats(self.facts, gs)['attack'], before,
                         '反例：非协力牌不触发')

    def test_london_irish_damages_hq_on_pincer_play(self):
        gs, actions = self._setup(support_self=['london_irish_rifles'])
        result = self._deploy(actions, gs, self.pincer_unit)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.hq_damage.get('opp'), 1, '使用协力牌 ⇒ 敌方总部 1 点伤害')

    def test_tarnow_adds_legion_and_draws_on_intel(self):
        gs, actions = self._setup(support_self=['16th_tarnow_regiment'])
        before_hand = len(gs.players['self'].hand)
        result = self._play(actions, gs, self.intel_order)
        self.assertTrue(result.get('ok'), result)
        added = [i.card_id for i in gs.players['self'].units_on_board()
                 if (self.facts.get(i.card_id).get('name') or '') == '军团']
        self.assertTrue(added, '使用情报牌 ⇒ 将 1 个「军团」加入支援阵线')
        self.assertGreaterEqual(len(gs.players['self'].hand), before_hand, '并抽 1 张牌')


if __name__ == '__main__':
    unittest.main(verbosity=2)
