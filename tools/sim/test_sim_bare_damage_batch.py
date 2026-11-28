"""裸伤害子句模板（goal 轮 117）：`（部署：）造成 N 点伤害。`

覆盖 `a6m2_zero`「部署：造成 1 点伤害。」——EN「Deployment: Deal 1 damage.」**需要选靶**。
模板声明 `requires_target` + `player_target`（后者让 `deploy_effects` 把 deploy 事件的 target 传进来）。
多句卡（`carrier_battle`／`swift_victory` 的「造成 3 点伤害。」只是首句）**不匹配**，避免把半句当整卡。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect

CARD = 'a6m2_zero'


class BareDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [CARD], 'support': []},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': ['101_infantry_regiment']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_card_compiles_with_target_flags(self):
        text = (self.facts.get(CARD).get('effect') or '').strip()
        compiled = compile_effect(text, 'fighter')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'deal_damage_target')
        self.assertTrue(compiled['requires_target'])
        self.assertTrue(compiled.get('player_target'), '部署路径靠这个标志透传 target')

    def test_multi_clause_cards_stay_unmatched(self):
        # 轮 184：swift_victory 已有整卡模板（damage_then_enemy_deck_attack：3 伤＋敌方卡组 +3 攻击）。
        # 轮 335：carrier_battle 已补整卡编译桥（effects_wired_orders_compile）⇒ 改为正向断言。
        for card_id in ('carrier_battle',):
            with self.subTest(card=card_id):
                row = self.facts.get(card_id)
                text = (row.get('effect') or '').strip()
                compiled = compile_effect(text, row.get('type'))
                self.assertIsNotNone(compiled, card_id)
                self.assertEqual(compiled['name'], 'carrier_battle_compile')

    def test_deploy_with_target_deals_one_damage(self):
        gs, actions = self._setup()
        unit = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.deploy('self', unit, target=enemy)
        actions.drain_events(result.get('event'))
        self.assertTrue(result['ok'], result)
        records = getattr(gs, 'deploy_triggers', None) or []
        self.assertTrue(records)
        self.assertEqual(records[-1]['template'], 'deal_damage_target')
        self.assertTrue(records[-1]['result']['ok'], records[-1]['result'])
        self.assertEqual(enemy.damage, 1, '目标应受 1 点伤害')

    def test_deploy_without_target_refuses_and_changes_nothing(self):
        gs, actions = self._setup()
        unit = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.deploy('self', unit, target=None)
        actions.drain_events(result.get('event'))
        self.assertTrue(result['ok'], '部署本身仍成功')
        records = getattr(gs, 'deploy_triggers', None) or []
        self.assertTrue(records)
        self.assertFalse(records[-1]['result']['ok'], '效果应如实拒绝')
        self.assertEqual(enemy.damage, 0, '零状态改动')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            unit = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            enemy = next(i for i in gs.players['opp'].units_on_board())
            result = actions.deploy('self', unit, target=enemy)
            actions.drain_events(result.get('event'))
            snaps.append((enemy.damage, getattr(gs, 'deploy_triggers', [])[-1]['template']))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
