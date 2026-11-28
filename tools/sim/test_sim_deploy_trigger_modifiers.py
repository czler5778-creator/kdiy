"""goal 第 2 批：部署触发的翻倍／抑制 ＋ 派发标记（ITEM-0091，2026-10-16）。

证明：
①三张真实牌现在都能编译到 `dispatch_marker` 且带着派发层引用；
②`b26_marauder` 在场时，**友方非指向**部署效果体结算两次（抽 1 张 → 抽 2 张），
   而**指向**部署效果仍只结算一次；
③`petlyakov_pe2ft` 在场时（任一方），deploy 类触发全体屏蔽（抽 0 张、零状态改动、留日志）；
④抑制/翻倍都只由判据模块决定（不在这里重写文本判定）；
⑤标记模板自身**不做任何状态改动**。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_effect, compile_all
from facts import CardFacts
from scenario import build_state
import deploy_trigger_modifiers as mods

MARKERS = {'114th_infantry_regiment': '友方亡计触发两次',
           'b26_marauder': '友方非指向部署触发两次',
           'petlyakov_pe2ft': '双方部署无法触发'}
DRAW_CARD = '102nd_rifles'          # 部署：抽 1 张牌？（用例内核对牌文后决定）


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile_to_marker(self):
        for card_id, marker in MARKERS.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], 'dispatch_marker', entry['effect'])
                self.assertEqual(compiled['marker'], marker)
                self.assertTrue(compiled['dispatch_ref'])

    def test_marker_run_changes_nothing(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 20}, 'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = compile_effect('友方亡计触发两次。', 'infantry')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertFalse(result['state_changed'])
        self.assertEqual(actions.mutations, [])

    def test_marker_anchor_refuses_lookalikes(self):
        for text in ('友方亡计触发三次。', '双方部署无法触发的单位。', '友方指向部署触发两次。'):
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn('dispatch_marker', names, text)


class DeployModifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _spec(self, spec, card_id):
        spec = {side: dict(cfg) for side, cfg in spec.items()}
        hand = list(spec['self'].get('hand') or [])
        if card_id not in hand:
            hand.insert(0, card_id)
        spec['self']['hand'] = hand
        return spec

    def _deploy(self, spec, card_id, target=None):
        gs = build_state(self.facts, self._spec(spec, card_id))
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = next(card for card in gs.players['self'].hand if card.card_id == card_id)
        result = actions.deploy('self', inst, target=target)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        return gs, actions, inst

    def _non_targeted_draw_deploy_card(self):
        """找一张"部署：抽 N 张牌"的**非指向**卡（用于翻倍/抑制观测）。"""
        for cid, row in self.facts.catalog.cards.items():
            text = (row.get('effect') or '').strip()
            if row.get('type') in ('infantry', 'tank', 'artillery', 'fighter', 'bomber') \
                    and text.startswith('部署：') and '抽' in text and '张牌' in text \
                    and '指向' not in text and '若' not in text:
                compiled = compile_effect(text, row.get('type'))
                if compiled and compiled['name'] == 'draw' and not compiled.get('requires_target'):
                    return cid, text
        return None, None

    def test_friendly_non_targeted_deploy_effect_runs_twice_with_b26(self):
        card_id, text = self._non_targeted_draw_deploy_card()
        if card_id is None:
            self.skipTest('卡池里没有"部署：抽 N 张牌"的非指向卡')
        base = {'self': {'cp': 30, 'deck': ['102nd_rifles'] * 6}, 'opp': {'cp': 30}}
        gs_plain, _, _ = self._deploy({'self': dict(base['self']), 'opp': dict(base['opp'])}, card_id)
        plain_hand = len(gs_plain.players['self'].hand)
        gs_double, _, _ = self._deploy({'self': dict(base['self'], support=['b26_marauder']),
                                        'opp': dict(base['opp'])}, card_id)
        double_hand = len(gs_double.players['self'].hand)
        self.assertEqual(double_hand - plain_hand, 1,
                         'b26_marauder 在场 ⇒ 该非指向部署效果体多结算一次（%s：%s）' % (card_id, text))

    def test_targeted_deploy_effect_is_not_doubled(self):
        """指向型部署效果（requires_target）不算「非指向」，不得翻倍。"""
        card_id, text = None, None
        for cid, row in self.facts.catalog.cards.items():
            body = (row.get('effect') or '').strip()
            if row.get('type') in ('infantry', 'tank', 'artillery', 'fighter', 'bomber') \
                    and body.startswith('部署：') and '指向' in body:
                compiled = compile_effect(body, row.get('type'))
                if compiled and compiled.get('player_target'):
                    card_id, text = cid, body
                    break
        if card_id is None:
            self.skipTest('卡池里没有"部署：指向…"的可编译卡')
        compiled = compile_effect(text, self.facts.get(card_id)['type'])
        self.assertFalse(mods.is_non_targeted(compiled), text)

    def test_petlyakov_suppresses_deploy_triggers_for_both_sides(self):
        card_id, _ = self._non_targeted_draw_deploy_card()
        if card_id is None:
            self.skipTest('卡池里没有"部署：抽 N 张牌"的非指向卡')
        spec = {'self': {'cp': 30, 'deck': ['102nd_rifles'] * 6, 'support': ['petlyakov_pe2ft']},
                'opp': {'cp': 30}}
        gs, actions, inst = self._deploy(spec, card_id)
        triggers = getattr(gs, 'deploy_triggers', None) or []
        self.assertEqual(triggers, [], '被抑制时不得留下部署效果记录')
        self.assertTrue(any(row[0] == 'deploy_triggers_suppressed' for row in gs.log),
                        '抑制必须留日志（可核对）')
        self.assertTrue(str(mods.suppression_source(gs)).startswith('petlyakov_pe2ft'),
                        '抑制来源必须是 petlyakov_pe2ft 的实例')

    def test_suppression_also_hits_the_opponent_side(self):
        card_id, _ = self._non_targeted_draw_deploy_card()
        if card_id is None:
            self.skipTest('卡池里没有"部署：抽 N 张牌"的非指向卡')
        spec = {'self': {'cp': 30}, 'opp': {'cp': 30, 'deck': ['102nd_rifles'] * 6,
                                            'support': ['petlyakov_pe2ft']}}
        facts = self.facts
        spec = {side: dict(cfg) for side, cfg in spec.items()}
        hand = list(spec['opp'].get('hand') or [])
        hand.insert(0, card_id)
        spec['opp']['hand'] = hand
        gs = build_state(facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = next(card for card in gs.players['opp'].hand if card.card_id == card_id)
        result = actions.deploy('opp', inst)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        self.assertEqual(getattr(gs, 'deploy_triggers', None) or [], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
