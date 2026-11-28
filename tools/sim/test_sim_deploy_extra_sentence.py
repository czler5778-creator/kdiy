"""部署路径的**额外句**（goal 轮 57）：`332nd_engineer_regiment`
「部署：额外获得 1 个指挥点槽。使友方总部获得 +2 防御力。」——此前只跑第一句，第二句被丢弃
（审计 `multi_sentence_audit` 命中）。本批把 `order_extra_sentences` 接到 `deploy_effects`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import order_extra_sentences

CARD = '332nd_engineer_regiment'


class DeployExtraSentenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 4, 'hand': list(hand)},
                                      'opp': {'cp': 30, 'slots': 4}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_whitelist_entry(self):
        entries = order_extra_sentences.extras_for(CARD)
        self.assertEqual([e['expected_template'] for e in entries], ['hq_defense'])
        self.assertEqual(entries[0]['side_mode'], 'wording')

    def test_deploy_runs_main_and_extra_sentence(self):
        gs, actions = self._setup([CARD])
        unit = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        slots_before, hq_before = gs.players['self'].slots, gs.players['self'].hq
        result = actions.deploy('self', unit)
        self.assertTrue(result.get('ok', True), result)
        # **必须把部署事件交给 `drain_events`**，否则 `deploy_effects` 规则不会被驱动（实测）
        if result.get('event'):
            actions.drain_events(result['event'])
        actions.drain_events()
        record = (getattr(gs, 'deploy_triggers', None) or [{}])[-1]
        self.assertEqual(record.get('card_id'), CARD)
        extras = record.get('extra_sentences') or []
        self.assertEqual([e['template'] for e in extras], ['hq_defense'],
                         '部署侧额外句必须真的执行（此前静默丢失）')
        self.assertEqual(gs.players['self'].slots, slots_before + 1,
                         '主句「部署：额外获得 1 个指挥点槽」仍须生效')
        self.assertEqual(gs.players['self'].hq, hq_before + 2,
                         '额外句「使友方总部获得 +2 防御力」应真的生效')

    def test_enemy_hq_is_untouched(self):
        gs, actions = self._setup([CARD])
        unit = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        enemy_hq_before = gs.players['opp'].hq
        result = actions.deploy('self', unit)
        if result.get('event'):
            actions.drain_events(result['event'])
        actions.drain_events()
        self.assertEqual(gs.players['opp'].hq, enemy_hq_before,
                         '「使**友方**总部获得 +2 防御力」不得加到敌方（反例）')

    def test_unlisted_deploy_unit_gains_nothing(self):
        gs, actions = self._setup(['17_pounder'])       # 审计里有丢句但**不在清单**
        unit = next(i for i in gs.players['self'].hand if i.card_id == '17_pounder')
        result = actions.deploy('self', unit)
        if result.get('event'):
            actions.drain_events(result['event'])
        actions.drain_events()
        record = (getattr(gs, 'deploy_triggers', None) or [{}])[-1]
        self.assertNotIn('extra_sentences', record, '清单外的部署卡一行不动（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([CARD])
            unit = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            result = actions.deploy('self', unit)
            if result.get('event'):
                actions.drain_events(result['event'])
            actions.drain_events()
            snaps.append((gs.players['self'].slots, gs.players['self'].hq))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
