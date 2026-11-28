"""触发型授予的第三条执行体（goal 轮 53）：`reckless_assault`
「使所有友方单位获得 +2+2，且：“本单位造成伤害时，对友方总部造成等量伤害。”」。

触发面与 `vanguard` 同一条（`event_hooks.on_unit_dealt_damage`），本批补的是**执行体**
`hq_self_damage_from_event`（整句锚定；`amount=` 缺失时拒绝、不填 0；沿用非负整数契约）。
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
import grant_ability
import event_hooks

CARD = 'reckless_assault'
FRIENDLY = ('101_infantry_regiment', '102nd_rifles')
ENEMY = 'irish_guards'


class HqSelfDamageGrantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, play_card=True):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': [CARD],
                                               'support': list(FRIENDLY)},
                                      'opp': {'cp': 30, 'support': [ENEMY]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        if play_card:
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            result = actions.play_order('self', order)
            assert result['ok'], result
        return gs, actions

    def test_template_compiles_and_is_registered(self):
        compiled = compile_effect('本单位造成伤害时，对友方总部造成等量伤害。')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'hq_self_damage_from_event')
        self.assertIn('hq_self_damage_from_event', event_hooks.TRIGGERS_ON_DAMAGE,
                      '执行体必须登记在伤害触发面，否则按触发面挑选时会被跳过')
        _main, plan = grant_ability.plan_grant_tail(self.facts.get(CARD)['effect'].strip())
        self.assertEqual(plan['kind'], 'unit_ability')
        self.assertEqual(plan['trigger_head'], '本单位造成伤害时')

    def test_template_refuses_missing_or_bad_amount(self):
        compiled = compile_effect('本单位造成伤害时，对友方总部造成等量伤害。')
        gs, actions = self._setup(play_card=False)
        self.assertFalse(compiled['run'](actions, 'self')['ok'], '缺 amount 必须拒绝（不填 0）')
        for bad in (True, 1.5, '2', -1):
            with self.subTest(amount=bad):
                self.assertFalse(compiled['run'](actions, 'self', amount=bad)['ok'],
                                 '非负整数以外的量必须拒绝：%r' % (bad,))

    def test_board_scope_grants_to_all_friendlies(self):
        gs, _actions = self._setup()
        for unit in gs.players['self'].units_on_board():
            self.assertTrue(any('造成伤害时' in f for f in unit.granted_ability_text),
                            '%s 应获得授予片段' % unit.card_id)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        self.assertFalse(any('造成伤害时' in f for f in enemy.granted_ability_text),
                         '不得外溢到敌方（反例）')

    def test_dealt_damage_hurts_own_hq(self):
        gs, actions = self._setup()
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == FRIENDLY[0])
        before = gs.players['self'].hq
        entries = event_hooks.on_unit_dealt_damage(actions, unit, 3)
        self.assertTrue(entries, '授予来的触发句必须进入伤害触发面')
        self.assertEqual(gs.players['self'].hq, before - 3, '友方总部应受到等量伤害')

    def test_enemy_unit_does_not_hurt_our_hq(self):
        gs, actions = self._setup()
        enemy = next(i for i in gs.players['opp'].units_on_board())
        before = gs.players['self'].hq
        entries = event_hooks.on_unit_dealt_damage(actions, enemy, 3)
        self.assertFalse(entries, '未获授予的敌方单位不得触发（反例）')
        self.assertEqual(gs.players['self'].hq, before)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            unit = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == FRIENDLY[0])
            event_hooks.on_unit_dealt_damage(actions, unit, 2)
            snaps.append((gs.players['self'].hq, gs.players['opp'].hq))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
