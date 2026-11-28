"""「与 1 个敌方单位战斗。」族（goal 轮 115）：EN「Deployment: Fight target enemy unit.」

两个层面：
  · **战斗原语** `effects_fight_batch.fight`：双方**同时**互伤（伤害＝各自当前攻击力），
    不走"攻击行动"（不消耗行动次数、不触发攻击触发链）；
  · **模板** `fight_enemy_unit`：**需要选靶**（与既有 `damage_enemy_unit` 同口径）；
    部署路径目前不提供 target / deploying_inst ⇒ 执行侧仍缺接线（承接），但编译绑定成立。
覆盖：`113_schtzen`、`heinkel_he_219`（整卡即此句）；`40_royal_marine` 另有亡计句 ⇒ 仍不匹配（反向确认）。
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
import effects_fight_batch

FIGHTER = '113_schtzen'
OTHER = 'heinkel_he_219'


class FightBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, opp_support=('101_infantry_regiment',)):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'support': [FIGHTER]},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': list(opp_support)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_both_cards_compile_to_the_fight_template(self):
        for card_id in (FIGHTER, OTHER):
            with self.subTest(card=card_id):
                text = (self.facts.get(card_id).get('effect') or '').strip()
                compiled = compile_effect(text, self.facts.get(card_id).get('type'))
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], 'fight_enemy_unit')
                self.assertTrue(compiled['requires_target'])

    def test_royal_marine_still_unmatched(self):
        """反向确认：另有亡计句的卡不应被这句"顺带"匹配成整卡。"""
        text = (self.facts.get('40_royal_marine').get('effect') or '').strip()
        # 轮 336：已由 effects_death_grant_compile 的亡计面模板承接（非战斗句）。
        compiled = compile_effect(text, 'infantry')
        self.assertEqual(compiled['name'], 'death_grant_royal_marine')
        self.assertNotIn('fight', compiled['name'])

    def test_fight_primitive_damages_both_sides(self):
        gs, actions = self._setup()
        attacker = next(i for i in gs.players['self'].units_on_board())
        defender = next(i for i in gs.players['opp'].units_on_board())
        atk = attacker.current_stats(gs.facts, gs)['attack']
        dfn = defender.current_stats(gs.facts, gs)['attack']
        result = effects_fight_batch.fight(actions, attacker, defender)
        self.assertTrue(result['ok'], result)
        self.assertEqual(attacker.damage, dfn, '攻击方吃到对方攻击力的伤害')
        self.assertEqual(defender.damage, atk, '防守方吃到攻击方攻击力的伤害')

    def test_template_refuses_without_target(self):
        gs, actions = self._setup()
        compiled = compile_effect((self.facts.get(FIGHTER).get('effect') or '').strip(), 'infantry')
        out = compiled['run'](actions, 'self')
        self.assertFalse(out['ok'])
        self.assertIn('target', out['reason'])
        attacker = next(i for i in gs.players['self'].units_on_board())
        self.assertEqual(attacker.damage, 0, '零状态改动')

    def test_template_refuses_friendly_target(self):
        gs, actions = self._setup()
        actions.playing_inst = next(i for i in gs.players['self'].units_on_board())
        compiled = compile_effect((self.facts.get(FIGHTER).get('effect') or '').strip(), 'infantry')
        out = compiled['run'](actions, 'self', target=actions.playing_inst)
        self.assertFalse(out['ok'])
        self.assertIn('敌方', out['reason'])

    def test_template_fights_when_target_and_fighter_given(self):
        gs, actions = self._setup()
        attacker = next(i for i in gs.players['self'].units_on_board())
        defender = next(i for i in gs.players['opp'].units_on_board())
        actions.playing_inst = attacker
        compiled = compile_effect((self.facts.get(FIGHTER).get('effect') or '').strip(), 'infantry')
        out = compiled['run'](actions, 'self', target=defender)
        self.assertTrue(out['ok'], out)
        atk = attacker.current_stats(gs.facts, gs)['attack']
        dfn = defender.current_stats(gs.facts, gs)['attack']
        self.assertEqual(defender.damage, atk)
        self.assertEqual(attacker.damage, dfn)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            attacker = next(i for i in gs.players['self'].units_on_board())
            defender = next(i for i in gs.players['opp'].units_on_board())
            result = effects_fight_batch.fight(actions, attacker, defender)
            snaps.append((result['attacker_damage'], result['defender_damage'],
                          attacker.damage, defender.damage))
        self.assertEqual(snaps[0], snaps[1])


class DeployFightTests(unittest.TestCase):
    """**部署携带选靶**（goal 轮 116）：`deploy_effects` 认 `player_target`／`requires_source` 两个透传标志，
    所以 `Actions.deploy(..., target=敌方单位)` 时 `fight_enemy_unit` **真的会执行**
    （round 115 的"运行时未跑通"缺口已关闭）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [FIGHTER], 'support': []},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': ['101_infantry_regiment']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_deploy_with_target_fights(self):
        gs, actions = self._setup()
        unit = next(i for i in gs.players['self'].hand if i.card_id == FIGHTER)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.deploy('self', unit, target=enemy)
        actions.drain_events(result.get('event'))
        self.assertTrue(result['ok'], result)
        records = getattr(gs, 'deploy_triggers', None) or []
        self.assertTrue(records, '部署效果应被派发')
        self.assertEqual(records[-1]['template'], 'fight_enemy_unit')
        self.assertTrue(records[-1]['result']['ok'], records[-1]['result'])
        self.assertGreater(enemy.damage, 0, '敌方应受伤')
        self.assertGreater(unit.damage, 0, '我方也应吃到对方攻击力')

    def test_deploy_without_target_refuses_and_changes_nothing(self):
        gs, actions = self._setup()
        unit = next(i for i in gs.players['self'].hand if i.card_id == FIGHTER)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.deploy('self', unit, target=None)
        actions.drain_events(result.get('event'))
        self.assertTrue(result['ok'], '部署本身仍成功')
        records = getattr(gs, 'deploy_triggers', None) or []
        self.assertTrue(records)
        self.assertFalse(records[-1]['result']['ok'], '效果应如实拒绝')
        self.assertEqual(unit.damage, 0, '零状态改动')
        self.assertEqual(enemy.damage, 0, '零状态改动')

    def test_same_seed_replay_is_identical_through_deploy(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            unit = next(i for i in gs.players['self'].hand if i.card_id == FIGHTER)
            enemy = next(i for i in gs.players['opp'].units_on_board())
            result = actions.deploy('self', unit, target=enemy)
            actions.drain_events(result.get('event'))
            snaps.append((unit.damage, enemy.damage))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
