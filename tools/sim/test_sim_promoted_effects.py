"""真实老兵晋升事件的逐卡行为试点。

运行：python -X utf8 tools/sim/test_sim_promoted_effects.py
轨迹：artifacts/sim/throughput-pilot-20261007/promotion-traces.json
本文件验证模拟器行为，不代表官方客户端校准。
"""
import json
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from promoted_effects import PromotedEffectRule, plan_promoted  # noqa: E402
from promotion import Promotion  # noqa: E402
from scenario import build_state  # noqa: E402


CASES = {
    '102nd_rifles_vet': ('add_named_to_hand', '铁锤'),
    '12th_guards_mechanised_vet': ('draw', 2),
    '22nd_guards_brigade_vet': ('aoe_damage_all', 3),
    '64_panzergrenadier_vet': ('grant_cp', 2),
    '7_schtzen_vet': ('damage_hq', 3),
    '7th_brigade_vet': ('draw', 2),
    'the_regulars_vet': ('add_named_to_hand', '团结就是力量'),
}
BASES = {
    '102nd_rifles_vet': '102nd_rifles',
    '12th_guards_mechanised_vet': '12th_guards_mechanised',
    '22nd_guards_brigade_vet': '22nd_guards_brigade',
    '64_panzergrenadier_vet': '64_panzergrenadier',
    '7_schtzen_vet': '7_schtzen',
    '7th_brigade_vet': '7th_brigade',
    'panzer_ib_vet': 'panzer_ib',
    'the_regulars_vet': 'the_regulars',
}
OTHER_UNIT = '104th_infantry_regiment'  # 无额外触发；避免102nd步枪亡计干扰。
DECK_CARD = 'production_order'        # 稳定牌库，无额外触发。


def _scalar_state(gs):
    def unit(inst):
        return None if inst is None else {
            'inst': inst.inst, 'card_id': inst.card_id, 'damage': inst.damage,
            'stats': inst.current_stats(gs.facts, gs),
        }
    return {
        'self': {'hq': gs.players['self'].hq, 'cp': gs.players['self'].command_points,
                 'hand': [i.card_id for i in gs.players['self'].hand],
                 'deck': [i.card_id for i in gs.players['self'].deck],
                 'discard': [i.card_id for i in gs.players['self'].discard],
                 'support': [unit(i) for i in gs.players['self'].support]},
        'opp': {'hq': gs.players['opp'].hq, 'cp': gs.players['opp'].command_points,
                'hand': [i.card_id for i in gs.players['opp'].hand],
                'deck': [i.card_id for i in gs.players['opp'].deck],
                'discard': [i.card_id for i in gs.players['opp'].discard],
                'support': [unit(i) for i in gs.players['opp'].support]},
        'promotion_triggers': list(getattr(gs, 'promotion_triggers', [])),
    }


class PromotedEffectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.traces = {
            'scope': 'simulator behavior only; officially_verified=false',
            'source': 'bound official snapshot facts.raw_attributes BecomesVeteran mappings',
            'cases': [],
        }

    @classmethod
    def tearDownClass(cls):
        evidence = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR', str(ROOT / 'artifacts/sim/throughput-pilot-20261007')))
        out = evidence / 'promotion-traces.json'
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(cls.traces, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    def _scenario(self, base, owner, hand_count=0):
        other = 'opp' if owner == 'self' else 'self'
        spec = {
            'self': {'support': [base if owner == 'self' else OTHER_UNIT],
                     'deck': [DECK_CARD] * 6, 'hand': [DECK_CARD] * hand_count,
                     'cp': 3, 'slots': 3},
            'opp': {'support': [base if owner == 'opp' else OTHER_UNIT],
                    'deck': [DECK_CARD] * 6, 'hand': [DECK_CARD] * hand_count,
                    'cp': 3, 'slots': 3},
        }
        gs = build_state(self.facts, spec)
        Actions(gs, {'promoted': [PromotedEffectRule()]})
        inst = gs.players[owner].support[0]
        return gs, inst, other

    def _record(self, gs, inst, owner, before, promotion_result, extra=None):
        entry = {
            'owner': owner, 'base_card_id': BASES.get(inst.card_id, inst.card_id),
            'initial': before, 'promotion_result': promotion_result,
            'observed_after': _scalar_state(gs),
        }
        if extra:
            entry.update(extra)
        self.traces['cases'].append(entry)

    def test_promoted_plans_are_exact_and_mapping_is_from_facts(self):
        for vet, (template, value) in CASES.items():
            with self.subTest(veteran=vet):
                mapped = [cid for cid, attrs in self.facts.raw_attributes.items()
                          if 'BecomesVeteran:' + vet in attrs]
                self.assertEqual(mapped, [BASES[vet]])
                text = self.facts.get(vet)['effect']
                plan = plan_promoted(text)
                if template == 'ambiguous':
                    self.assertIsNone(plan_promoted(text, self.facts))
                    self.assertIsNotNone(plan, '无facts时仅检查结构计划，消费者须执行歧义拒绝')
                else:
                    self.assertEqual(plan, {'body': text.split('，', 1)[1], 'template': template})

        # 唯一卡名可以落到确切ID；一号坦克B型存在普通版与老兵版，必须拒绝。
        by_name = {}
        for cid, card in self.facts.catalog.cards.items():
            by_name.setdefault(card.get('name'), []).append(cid)
        self.assertEqual(by_name['铁锤'], ['the_hammer'])
        self.assertEqual(by_name['团结就是力量'], ['unity_is_strength'])
        self.assertEqual(set(by_name['一号坦克 B 型']), {'panzer_ib', 'panzer_ib_vet'})

    def test_each_supported_veteran_executes_for_both_sides(self):
        for vet, (template, value) in CASES.items():
            for owner in ('self', 'opp'):
                with self.subTest(veteran=vet, owner=owner):
                    base = BASES[vet]
                    gs, inst, other = self._scenario(base, owner)
                    before = _scalar_state(gs)
                    result = Promotion(gs).promote(inst)
                    self.assertTrue(result['ok'], result)
                    self.assertEqual(result['trigger_context'], 'attached')
                    self.assertEqual(inst.card_id, vet)
                    self.assertEqual(len(gs.promotion_triggers), 1)
                    record = gs.promotion_triggers[0]
                    self.assertEqual(record['card_id'], vet)
                    post = _scalar_state(gs)

                    if template == 'ambiguous':
                        self.assertFalse(record['result']['ok'])
                        self.assertIn('不近似', record['result']['reason'])
                        self.assertEqual(len(gs.players[owner].hand), 0)
                    else:
                        self.assertTrue(record['result']['ok'], record)
                        self.assertEqual(record['template'], template)
                        if template == 'draw':
                            self.assertEqual(len(gs.players[owner].hand), 2)
                            self.assertEqual(len(gs.players[owner].deck), 4)
                        elif template == 'add_named_to_hand':
                            expected_id = ('the_hammer' if value == '铁锤'
                                           else 'unity_is_strength')
                            self.assertEqual(record['result']['added'][0],
                                             gs.players[owner].hand[-1].inst)
                            self.assertEqual(gs.players[owner].hand[-1].card_id, expected_id)
                        elif template == 'grant_cp':
                            self.assertEqual(gs.players[owner].command_points, 5)
                        elif template == 'damage_hq':
                            self.assertEqual(gs.players[other].hq, 17)
                            self.assertEqual(gs.players[owner].hq, 20)
                        elif template == 'aoe_damage_all':
                            self.assertEqual(gs.players[other].hq, 17)
                            victim = gs.players[other].support[0]
                            self.assertEqual(victim.damage, 3)
                            self.assertEqual(gs.players[owner].hq, 20)
                    self._record(gs, inst, owner, before, result,
                                 {'expected_template': template, 'expected_value': value,
                                  'effect_result': record['result']})

    def test_216th_composite_group_defense_executes_full_scope(self):
        for owner in ('self', 'opp'):
            with self.subTest(owner=owner):
                gs, inst, other = self._scenario('216th_guards', owner)
                # Give a second friendly unit so an erroneous group interpretation is observable.
                extra = gs.new_instance(OTHER_UNIT, owner, 'support')
                gs.players[owner].place(extra, 'support', 1)
                before = _scalar_state(gs)
                result = Promotion(gs).promote(inst)
                self.assertTrue(result['ok'], result)
                self.assertEqual(inst.card_id, '216th_guards_vet')
                self.assertEqual(len(gs.promotion_triggers), 1)
                self.assertTrue(gs.promotion_triggers[0]['result']['ok'])
                self.assertEqual(inst.defense_delta, 0)
                self.assertEqual(extra.defense_delta, 3)
                after = _scalar_state(gs)
                self.assertEqual(gs.players[owner].hq, 23)
                self.assertEqual(gs.players[other].hq, 20)
                for side in ('self', 'opp'):
                    for index, unit in enumerate(gs.players[side].support):
                        if unit is not None and unit is not inst:
                            self.assertEqual(unit.damage, 0)
                            self.assertEqual(unit.current_stats(self.facts, gs)['defense'],
                                             self.facts.get(unit.card_id)['defense'] + (3 if side == owner else 0))
                self._record(gs, inst, owner, before, result,
                             {'expected_template': 'other_friendly_and_hq_defense',
                              'effect_result': gs.promotion_triggers[0]['result'],
                              'decision': 'other friendly units and own HQ +3, source and enemy unchanged'})

    def test_second_failed_promotion_and_inhibition_do_not_retrigger(self):
        gs, inst, _ = self._scenario('64_panzergrenadier', 'self')
        first = Promotion(gs).promote(inst)
        self.assertTrue(first['ok'])
        self.assertEqual(len(gs.promotion_triggers), 1)
        before_repeat = _scalar_state(gs)
        repeated = Promotion(gs).promote(inst)
        self.assertFalse(repeated['ok'])
        self.assertEqual(len(gs.promotion_triggers), 1)
        self._record(gs, inst, 'self', before_repeat, repeated,
                     {'decision': 'second promotion failed; no retrigger'})

        gs2, suppressed, _ = self._scenario('64_panzergrenadier', 'opp')
        suppressed.inhibited = True
        before = _scalar_state(gs2)
        result = Promotion(gs2).promote(suppressed)
        self.assertTrue(result['ok'])
        self.assertEqual(suppressed.card_id, '64_panzergrenadier_vet')
        self.assertEqual(getattr(gs2, 'promotion_triggers', []), [])
        self._record(gs2, suppressed, 'opp', before, result,
                     {'decision': 'inhibited text suppresses promoted effect event matching'})

    def test_offboard_card_conversion_does_not_emit_promoted_effect(self):
        gs = build_state(self.facts, {'self': {'hand': ['64_panzergrenadier']}})
        Actions(gs, {'promoted': [PromotedEffectRule()]})
        inst = gs.players['self'].hand[0]
        before = _scalar_state(gs)
        result = Promotion(gs).promote(inst)
        self.assertTrue(result['ok'], result)
        self.assertEqual(inst.card_id, '64_panzergrenadier_vet')
        self.assertEqual(result['trigger_context'], 'offboard')
        self.assertEqual(getattr(gs, 'promotion_triggers', []), [])
        self._record(gs, inst, 'self', before, result,
                     {'decision': 'off-board conversion changes card but emits no promoted event'})

    def test_missing_actions_context_is_reported_without_claiming_effect_success(self):
        gs = build_state(self.facts, {'self': {'support': ['64_panzergrenadier']}})
        inst = gs.players['self'].support[0]
        before = _scalar_state(gs)
        result = Promotion(gs).promote(inst)
        self.assertTrue(result['ok'], result)  # 卡牌转换成功
        self.assertEqual(result['trigger_context'], 'missing_actions')
        self.assertEqual(getattr(gs, 'promotion_triggers', []), [])
        self.assertTrue(any(row[0] == 'promoted_effect_missing_actions' for row in gs.log))
        self._record(gs, inst, 'self', before, result,
                     {'decision': 'conversion succeeded; effect not claimed without Actions context'})

    def test_panzer_ib_vet_adds_the_base_version(self):
        """owner 2026-10-22 裁定：同名两版「取 panzer_ib」——晋升为老兵时加**基础版**「一号坦克 B 型」。"""
        gs, inst, _ = self._scenario('panzer_ib', 'self')
        result = Promotion(gs).promote(inst)
        self.assertTrue(result['ok'], result)
        self.assertEqual(inst.card_id, 'panzer_ib_vet')
        self.assertEqual([c.card_id for c in gs.players['self'].hand], ['panzer_ib'])

    def test_hand_limit_results_are_recorded_without_counting_as_success(self):
        # 抽2时留1空位：既有run执行1张，另一张按Deck逻辑溢出到弃牌。
        gs, inst, _ = self._scenario('12th_guards_mechanised', 'self', hand_count=8)
        before = _scalar_state(gs)
        result = Promotion(gs).promote(inst)
        effect_result = gs.promotion_triggers[0]['result']
        self.assertTrue(effect_result['ok'])
        self.assertEqual(len(effect_result['drawn']), 1)
        self.assertEqual(len(gs.players['self'].discard), 1)
        self.assertEqual(len(gs.players['self'].hand), 9)
        self._record(gs, inst, 'self', before, result,
                     {'effect_result': effect_result,
                      'decision': 'one draw succeeded; one overflow discarded; not counted as two draws'})

        # 加牌时手牌已满：run 的 ok=True 仅说明已结算，not_added=1 表示效果未达成。
        gs2, inst2, _ = self._scenario('102nd_rifles', 'opp', hand_count=9)
        before2 = _scalar_state(gs2)
        result2 = Promotion(gs2).promote(inst2)
        effect_result2 = gs2.promotion_triggers[0]['result']
        self.assertTrue(effect_result2['ok'])
        self.assertEqual(effect_result2['added'], [])
        self.assertEqual(effect_result2['not_added'], 1)
        self.assertEqual(len(gs2.players['opp'].hand), 9)
        self._record(gs2, inst2, 'opp', before2, result2,
                     {'effect_result': effect_result2,
                      'decision': 'full hand prevented add; not counted as successful card generation'})


if __name__ == '__main__':
    unittest.main(verbosity=2)
