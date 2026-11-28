"""战斗层回归：对战伤害、重甲、冲击、伏击、消灭与面板修正的参与。

跑：python -X utf8 tools/sim/test_sim_combat.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import FRONTLINE, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from sources import Undecidable  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from state import GameState  # noqa: E402
import targeting  # noqa: E402
from movement import Movement  # noqa: E402


def id_of(facts, name):
    hits = [i for i, c in facts.catalog.cards.items() if c.get('name') == name]
    assert hits, '卡池里没有「%s」' % name
    return hits[0]


def unit(facts, name):
    """找一张该名字的单位卡 id。"""
    hits = [i for i, c in facts.catalog.cards.items()
            if c.get('name') == name and c.get('type') in ('infantry', 'tank', 'artillery',
                                                           'fighter', 'bomber')]
    assert hits, '卡池里没有单位「%s」' % name
    return hits[0]


class CombatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    @staticmethod
    def _advance(gs, attacker):
        gs.players[attacker.owner].remove_from_board(attacker)
        gs.players[attacker.owner].place(attacker, FRONTLINE, 0)

    def _duel(self, attacker_name, defender_name, **kw):
        atk = unit(self.facts, attacker_name)
        dfd = unit(self.facts, defender_name)
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'frontline': [atk]},
            'opp': {'support': [dfd, None, None, None]},
        })
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        combat = Combat(actions)
        attacker = [i for i in gs.players['self'].units_on_board() if i.card_id == atk][0]
        defender = [i for i in gs.players['opp'].units_on_board() if i.card_id == dfd][0]
        result = combat.attack('self', attacker, target=defender, **kw)
        return gs, actions, combat, attacker, defender, result

    def test_u007_five_type_basic_target_and_counter_matrix(self):
        examples = {'infantry': '1_infantry_regiment', 'tank': 'bt7',
                    'artillery': '25_pounder', 'fighter': 'f4f3_wildcat',
                    'bomber': 'a26_invader'}
        ground = {'infantry', 'tank', 'artillery'}
        for attack_type, attack_id in examples.items():
            for target_type, target_id in examples.items():
                with self.subTest(attacker=attack_type, target=target_type):
                    gs = GameState(self.facts)
                    attacker = gs.new_instance(attack_id, 'self')
                    target = gs.new_instance(target_id, 'opp')
                    gs.players['self'].place(attacker, SUPPORT)
                    if attack_type in ground:
                        gs.players['self'].remove_from_board(attacker)
                        gs.players['self'].place(attacker, FRONTLINE)
                    gs.players['opp'].place(target, SUPPORT)
                    allowed, _ = targeting.can_target(
                        self.facts, attacker, target, target_index=0,
                        target_lane=gs.players['opp'].support)
                    # R67（2026-10-22 所有者）：陆军一直可以攻击空军 ⇒ 所有类型组合都允许
                    expected_allowed = True
                    self.assertEqual(allowed, expected_allowed)
                    if not allowed:
                        continue
                    counter, _ = targeting.counter_damage(
                        self.facts, attacker, target)
                    expected_counter = (0 if attack_type == 'artillery' or
                                        target_type == 'bomber' or
                                        (attack_type == 'bomber' and
                                         target_type != 'fighter') else
                                        target.current_stats(self.facts)['attack'])
                    self.assertEqual(counter, expected_counter)

    def test_u007_five_type_frontline_move_matrix_is_read_only(self):
        examples = {'infantry': '1_infantry_regiment', 'tank': 'bt7',
                    'artillery': '25_pounder', 'fighter': 'f4f3_wildcat',
                    'bomber': 'a26_invader'}
        for unit_type, card_id in examples.items():
            with self.subTest(unit_type=unit_type):
                gs = GameState(self.facts)
                unit = gs.new_instance(card_id, 'self')
                gs.players['self'].place(unit, SUPPORT, 2)
                before = list(gs.players['self'].support)
                allowed, _ = Movement(Actions(gs)).can_move_to(
                    'self', unit, 'frontline', 0)
                self.assertEqual(allowed, unit_type in {'infantry', 'tank'})
                self.assertEqual(gs.players['self'].support, before)

    def test_u007_hq_attack_requires_frontline_for_infantry_and_tank(self):
        examples = {'infantry': '1_infantry_regiment', 'tank': 'bt7',
                    'artillery': '25_pounder', 'fighter': 'f4f3_wildcat',
                    'bomber': 'a26_invader'}
        for unit_type, card_id in examples.items():
            with self.subTest(unit_type=unit_type):
                gs = GameState(self.facts)
                gs.players['self'].command_points = 30
                attacker = gs.new_instance(card_id, 'self')
                attacker.deployed_turn = 0
                gs.players['self'].place(attacker, SUPPORT)
                before = (gs.players['self'].command_points,
                          gs.players['opp'].hq, attacker.action_used, list(gs.log))
                result = Combat(Actions(gs)).attack('self', attacker, face=True)
                if unit_type in ('infantry', 'tank'):
                    self.assertFalse(result['ok'], result)
                    self.assertEqual((gs.players['self'].command_points,
                                      gs.players['opp'].hq, attacker.action_used,
                                      gs.log), before)
                    self._advance(gs, attacker)
                    self.assertTrue(Combat(Actions(gs)).attack(
                        'self', attacker, face=True)['ok'])
                else:
                    self.assertTrue(result['ok'], result)

    def test_u007_fighter_counter_to_bomber_uses_current_attack(self):
        # A fighter may counter a bomber; the amount is its current attack,
        # including buffs and debuffs, just as for every other counterattack.
        gs = GameState(self.facts)
        bomber = gs.new_instance('a26_invader', 'self')
        fighter = gs.new_instance('f4f3_wildcat', 'opp')
        gs.players['self'].place(bomber, SUPPORT)
        gs.players['opp'].place(fighter, SUPPORT)
        base = fighter.current_stats(self.facts)['attack']
        for delta in (3, -1):
            fighter.attack_delta = delta
            counter, reason = targeting.counter_damage(self.facts, bomber, fighter)
            self.assertIn('战斗机', reason)
            self.assertEqual(counter, max(0, base + delta))

        # The actual combat route must carry the same current-stat amount.
        gs.players['self'].command_points = 30
        fighter.attack_delta = 3
        fighter.defense_delta = 20
        result = Combat(Actions(gs, RuleRegistry().as_actions_rules())).attack(
            'self', bomber, target=fighter)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['counter'], base + 3)

        aura_gs = GameState(self.facts)
        aura_gs.players['self'].command_points = 30
        aura_bomber = aura_gs.new_instance('a26_invader', 'self')
        aura_fighter = aura_gs.new_instance('f4f3_wildcat', 'opp')
        aura_fighter.defense_delta = 20
        source = aura_gs.new_instance('wolves_of_tuscany', 'opp')
        aura_gs.players['self'].place(aura_bomber, SUPPORT)
        aura_gs.players['opp'].place(aura_fighter, SUPPORT)
        aura_gs.players['opp'].place(source, FRONTLINE)
        self.assertEqual(aura_fighter.current_stats(self.facts, aura_gs)['attack'], base + 2)
        with_aura = Combat(Actions(aura_gs, RuleRegistry().as_actions_rules())).attack(
            'self', aura_bomber, target=aura_fighter)
        self.assertTrue(with_aura['ok'], with_aura)
        self.assertEqual(with_aura['counter'], base + 2)

    def test_u007_invalid_frontline_slot_rejects_without_mutation(self):
        gs = GameState(self.facts)
        mover = gs.new_instance('1_infantry_regiment', 'self')
        gs.players['self'].place(mover, SUPPORT, 2)
        movement = Movement(Actions(gs))
        before = (list(gs.players['self'].support),
                  list(gs.players['self'].frontline), list(gs.log))
        for index in (-1, 5, True, '0'):
            with self.subTest(index=index):
                allowed, reason = movement.can_move_to(
                    'self', mover, FRONTLINE, index)
                self.assertFalse(allowed)
                self.assertIn('格位无效', reason)
                self.assertEqual((gs.players['self'].support,
                                  gs.players['self'].frontline, gs.log), before)

    def test_u007_owner_action_budget_by_unit_type_and_fury(self):
        # PLAYER-036: infantry uses one move OR attack; a tank has one move
        # AND one attack; fury grants a second attack, not another move.
        for card_id, may_attack_after_move in (
                ('1_infantry_regiment', False), ('bt7', True)):
            with self.subTest(card=card_id):
                gs = GameState(self.facts)
                gs.players['self'].command_points = 30
                actor = gs.new_instance(card_id, 'self')
                actor.deployed_turn = 0
                gs.players['self'].place(actor, SUPPORT)
                actions = Actions(gs, RuleRegistry().as_actions_rules())
                move = Movement(actions).move('self', actor, FRONTLINE, 0)
                self.assertTrue(move['ok'], move)
                before = (gs.players['self'].command_points,
                          gs.players['opp'].hq, actor.action_used)
                attack = Combat(actions).attack('self', actor, face=True)
                self.assertEqual(attack['ok'], may_attack_after_move, attack)
                if not may_attack_after_move:
                    self.assertEqual((gs.players['self'].command_points,
                                      gs.players['opp'].hq, actor.action_used), before)
                second_move = Movement(actions).move('self', actor, SUPPORT, 0)
                self.assertFalse(second_move['ok'], second_move)

        gs = GameState(self.facts)
        gs.players['self'].command_points = 30
        tank = gs.new_instance('bt7', 'self')
        tank.deployed_turn = 0
        tank.granted_keywords.add('fury')
        gs.players['self'].place(tank, SUPPORT)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        self.assertTrue(Movement(actions).move('self', tank, FRONTLINE, 0)['ok'])
        self.assertTrue(Combat(actions).attack('self', tank, face=True)['ok'])
        self.assertTrue(Combat(actions).attack('self', tank, face=True)['ok'])
        third = Combat(actions).attack('self', tank, face=True)
        self.assertFalse(third['ok'], third)
        self.assertEqual((tank.move_used, tank.attack_used, tank.action_used), (1, 2, 3))

    def test_u007_fighter_interception_restricts_bomber_targets(self):
        # PLAYER-074: a fighter makes other units in *its lane* illegal bomber
        # targets. It does not step in after an attack has been declared.
        gs = GameState(self.facts)
        gs.players['self'].command_points = 30
        bomber = gs.new_instance('a26_invader', 'self')
        infantry = gs.new_instance('1_infantry_regiment', 'opp')
        first = gs.new_instance('f4f3_wildcat', 'opp')
        second = gs.new_instance('f4f3_wildcat', 'opp')
        gs.players['self'].place(bomber, SUPPORT)
        gs.players['opp'].place(infantry, SUPPORT, 0)
        gs.players['opp'].place(first, SUPPORT, 1)
        gs.players['opp'].place(second, SUPPORT, 2)
        first.action_used = 1
        second.suppressed = True
        before = (gs.players['self'].command_points, infantry.damage,
                  bomber.action_used, list(gs.log))
        allowed, reason = targeting.can_target(
            self.facts, bomber, infantry, 0, gs.players['opp'].support)
        self.assertFalse(allowed)
        self.assertIn('战斗机', reason)
        with self.assertRaises(Undecidable):
            Combat(Actions(gs)).attack('self', bomber, target=infantry)
        self.assertEqual((gs.players['self'].command_points, infantry.damage,
                          bomber.action_used, gs.log), before)
        self.assertTrue(targeting.can_target(
            self.facts, bomber, first, 1, gs.players['opp'].support)[0])
        self.assertTrue(targeting.can_target(
            self.facts, bomber, second, 2, gs.players['opp'].support)[0])
        gs.players['opp'].remove_from_board(first)
        gs.players['opp'].remove_from_board(second)
        self.assertTrue(targeting.can_target(
            self.facts, bomber, infantry, 0, gs.players['opp'].support)[0])
        gs.players['opp'].place(first, FRONTLINE, 0)
        self.assertTrue(targeting.can_target(
            self.facts, bomber, infantry, 0, gs.players['opp'].support)[0])

    # ── 基本结算 ────────────────────────────────────────────
    def test_combat_damage_equals_attack(self):
        for name in ('第 101 步兵团', '第 102 掷弹兵团'):
            gs, actions, combat, attacker, defender, result = self._duel(name, '第 101 步兵团')
            stats = attacker.current_stats(self.facts)
            self.assertEqual(result['damage'], stats['attack'],
                             '%s 的对战伤害应等于其攻击力' % name)

    def test_attacker_takes_counter_damage(self):
        gs, actions, combat, attacker, defender, result = self._duel('第 101 步兵团', '第 102 掷弹兵团')
        defender_attack = defender.current_stats(self.facts)['attack']
        self.assertEqual(result['counter'], defender_attack, '目标反击＝其攻击力')
        self.assertGreater(attacker.damage, 0, '攻击者应吃到反击伤害')

    def test_panel_bonus_is_included_in_damage(self):
        """写回面板的加成必须参与伤害（否则"写回"没有意义）。"""
        card = unit(self.facts, '第 101 步兵团')
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 30,
                                               'support': [card]},
                                      'opp': {'support': [card]}})
        attacker = gs.players['self'].support[0]
        defender = gs.players['opp'].support[0]
        self._advance(gs, attacker)
        attacker.attack_delta += 3
        base = attacker.current_stats(self.facts)['base_attack']
        result2 = Combat(Actions(gs, RuleRegistry().as_actions_rules())).attack(
            'self', attacker, target=defender)
        self.assertTrue(result2['ok'], result2)
        self.assertEqual(result2['damage'], base + 3, '当前攻击力＝基础＋修正，且参与结算')

    def test_attack_face_hits_headquarters(self):
        atk = unit(self.facts, '第 101 步兵团')
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 30,
                                               'support': [atk, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        combat = Combat(actions)
        attacker = gs.players['self'].units_on_board()[0]
        self._advance(gs, attacker)
        before = gs.players['opp'].hq
        result = combat.attack('self', attacker, face=True)
        self.assertEqual(result['target'], 'HQ')
        self.assertEqual(gs.players['opp'].hq, before - result['damage'])

    def test_unknown_attack_counter_rejects_before_action_cost_or_damage(self):
        changed_facts = CardFacts()
        changed_facts._cache['friendly_fire'] = dict(
            changed_facts.get('friendly_fire'), effect='敌方单位攻击时，未接入的效果。')
        gs = build_state(changed_facts, {
            'self': {'slots': 12, 'cp': 30, 'support': ['101_infantry_regiment']},
            'opp': {'cp': 20, 'hand': ['friendly_fire']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        gs.active = 'opp'
        counter = gs.players['opp'].hand[0]
        self.assertTrue(actions.activate_counter('opp', counter)['ok'])
        gs.active = 'self'
        attacker = gs.players['self'].support[0]
        before = (gs.players['self'].command_points, gs.players['opp'].hq,
                  attacker.action_used, list(gs.log))
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertFalse(result['ok'])
        self.assertEqual((gs.players['self'].command_points, gs.players['opp'].hq,
                          attacker.action_used, gs.log), before)

    def test_known_deploy_only_counter_does_not_block_attack(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': ['101_infantry_regiment']},
            'opp': {'cp': 20, 'hand': ['evasive_action']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        gs.active = 'opp'
        counter = gs.players['opp'].hand[0]
        self.assertTrue(actions.activate_counter('opp', counter)['ok'])
        gs.active = 'self'
        attacker = gs.players['self'].support[0]
        self._advance(gs, attacker)
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertTrue(result['ok'], result)
        self.assertTrue(counter.counter_activated)

    def test_counter_strike_destroys_before_hq_damage(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': ['101_infantry_regiment']},
            'opp': {'cp': 20, 'hand': ['counter_strike']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        gs.active = 'opp'
        counter = gs.players['opp'].hand[0]
        self.assertTrue(actions.activate_counter('opp', counter)['ok'])
        gs.active = 'self'
        attacker = gs.players['self'].support[0]
        self._advance(gs, attacker)
        before = gs.players['opp'].hq
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertTrue(result['attack_damage_cancelled_by_counter'])
        self.assertEqual(gs.players['opp'].hq, before)
        self.assertIn(attacker, gs.players['self'].discard)
        self.assertIn(counter, gs.players['opp'].discard)

    def test_air_defense_damage_and_air_destroy(self):
        for attacker_id, dies in [('101_infantry_regiment', False), ('rnzaf_kittyhawk', True)]:
            with self.subTest(attacker_id=attacker_id):
                gs = build_state(self.facts, {
                    'self': {'slots': 12, 'cp': 30, 'support': [attacker_id]},
                    'opp': {'cp': 20, 'hand': ['air_defense']}})
                actions = Actions(gs, RuleRegistry().as_actions_rules())
                gs.active = 'opp'
                counter = gs.players['opp'].hand[0]
                self.assertTrue(actions.activate_counter('opp', counter)['ok'])
                gs.active = 'self'
                attacker = gs.players['self'].support[0]
                if attacker_id == '101_infantry_regiment':
                    self._advance(gs, attacker)
                before = gs.players['opp'].hq
                result = Combat(actions).attack('self', attacker, face=True)
                self.assertTrue(result['ok'], result)
                self.assertEqual(result.get('attack_damage_cancelled_by_counter', False), dies)
                self.assertEqual(gs.players['opp'].hq == before, dies)
                self.assertIn(counter, gs.players['opp'].discard)

    def test_air_defense_destroyed_attacker_does_not_damage_unit(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': ['rnzaf_kittyhawk']},
            'opp': {'cp': 20, 'hand': ['air_defense'],
                    'support': ['102nd_rifles']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        gs.active = 'opp'
        counter = gs.players['opp'].hand[0]
        self.assertTrue(actions.activate_counter('opp', counter)['ok'])
        gs.active = 'self'
        attacker = gs.players['self'].support[0]
        target = gs.players['opp'].support[0]
        self._advance(gs, attacker)
        result = Combat(actions).attack('self', attacker, target=target)
        self.assertTrue(result['attack_damage_cancelled_by_counter'])
        self.assertEqual(target.damage, 0)
        self.assertIn(attacker, gs.players['self'].discard)

    def test_counter_strike_does_not_trigger_on_unit_target(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': ['101_infantry_regiment']},
            'opp': {'cp': 20, 'hand': ['counter_strike'],
                    'support': ['102nd_rifles']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        gs.active = 'opp'
        counter = gs.players['opp'].hand[0]
        self.assertTrue(actions.activate_counter('opp', counter)['ok'])
        gs.active = 'self'
        attacker = gs.players['self'].support[0]
        target = gs.players['opp'].support[0]
        self._advance(gs, attacker)
        result = Combat(actions).attack('self', attacker, target=target)
        self.assertTrue(result['ok'])
        self.assertTrue(counter.counter_activated)
        self.assertGreater(result['damage_dealt'], 0)

    def test_attack_counters_recheck_after_each_resolution(self):
        for order, expected_used in [
            (['counter_strike', 'air_defense'], ['counter_strike']),
            (['air_defense', 'counter_strike'], ['air_defense', 'counter_strike']),
        ]:
            with self.subTest(order=order):
                gs = build_state(self.facts, {
                    'self': {'slots': 12, 'cp': 30, 'support': ['4th_marines']},
                    'opp': {'cp': 20, 'hand': order}})
                actions = Actions(gs, RuleRegistry().as_actions_rules())
                gs.active = 'opp'
                for counter in list(gs.players['opp'].hand):
                    self.assertTrue(actions.activate_counter('opp', counter)['ok'])
                gs.active = 'self'
                attacker = gs.players['self'].support[0]
                self._advance(gs, attacker)
                before = gs.players['opp'].hq
                result = Combat(actions).attack('self', attacker, face=True)
                self.assertTrue(result['attack_damage_cancelled_by_counter'])
                self.assertEqual(gs.players['opp'].hq, before)
                used = [row[3] for row in gs.log if row[0] == 'counter_triggered']
                self.assertEqual(used, expected_used)
                self.assertEqual([c.card_id for c in gs.players['opp'].discard], expected_used)
                self.assertEqual([c.card_id for c in gs.players['opp'].hand],
                                 [c for c in order if c not in expected_used])

    def test_stubborn_defense_does_not_draw_if_target_dies(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': ['4th_marines']},
            'opp': {'cp': 20, 'hand': ['stubborn_defense'],
                    'support': ['1_infantry_regiment'],
                    'deck': ['production_order']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        gs.active = 'opp'
        counter = gs.players['opp'].hand[0]
        self.assertTrue(actions.activate_counter('opp', counter)['ok'])
        gs.active = 'self'
        attacker = gs.players['self'].support[0]
        target = gs.players['opp'].support[0]
        self._advance(gs, attacker)
        result = Combat(actions).attack('self', attacker, target=target)
        self.assertTrue(result['ok'])
        self.assertIn(target, gs.players['opp'].discard)
        self.assertEqual(len(gs.players['opp'].deck), 1)
        self.assertFalse(any(row[0] == 'counter_survival_draw' for row in gs.log))

    def test_attack_costs_action_points(self):
        gs, actions, combat, attacker, defender, result = self._duel('第 101 步兵团', '第 101 步兵团')
        self.assertTrue(result['ok'])
        self.assertEqual(result['action_cost'],
                         self.facts.get(attacker.card_id)['operation_cost'])

    # ── 关键词 ──────────────────────────────────────────────
    def test_heavy_armor_reduces_only_combat_damage(self):
        """重甲只减对战伤害，且上限 3。"""
        armored = next((i for i, c in self.facts.catalog.cards.items()
                        if c.get('type') in ('infantry', 'tank', 'artillery')
                        and any(isinstance(a, str) and a.startswith('heavyArmor')
                               for a in (c.get('attributes') or []))), None)
        if not armored:
            self.fail('官方卡池应存在重甲单位')
        atk = unit(self.facts, '第 101 步兵团')
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': [atk, None, None, None]},
            'opp': {'support': [armored, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        combat = Combat(actions)
        attacker = gs.players['self'].units_on_board()[0]
        defender = gs.players['opp'].units_on_board()[0]
        self._advance(gs, attacker)
        armor = combat.heavy_armor(defender)
        self.assertGreater(armor, 0, '真实重甲属性必须生效')
        result = combat.attack('self', attacker, target=defender)
        self.assertLessEqual(armor, 3, '重甲上限 3')
        self.assertEqual(result['damage_dealt'], max(0, result['damage'] - armor))

    def test_heavy_armor_reduces_counter_and_ambush_damage(self):
        armored = next(i for i, c in self.facts.catalog.cards.items()
                       if c.get('type') in ('infantry', 'tank')
                       and any(isinstance(a, str) and a.startswith('heavyArmor')
                               for a in (c.get('attributes') or [])))
        defender_id = unit(self.facts, '第 101 步兵团')
        for ambush in (False, True):
            with self.subTest(ambush=ambush):
                gs = GameState(self.facts)
                gs.players['self'].command_points = 30
                attacker = gs.new_instance(armored, 'self')
                attacker.deployed_turn = 0
                defender = gs.new_instance(defender_id, 'opp')
                defender.defense_delta = 20
                gs.players['self'].place(attacker, SUPPORT)
                self._advance(gs, attacker)
                gs.players['opp'].place(defender, SUPPORT)
                if ambush:
                    defender.granted_keywords.add('ambush')
                actions = Actions(gs, RuleRegistry().as_actions_rules())
                combat = Combat(actions)
                expected = max(0, defender.current_stats(self.facts, gs)['attack']
                               - combat.heavy_armor(attacker))
                result = combat.attack('self', attacker, target=defender)
                self.assertTrue(result['ok'])
                self.assertEqual(result['counter'], expected)
                self.assertEqual(attacker.damage, expected)

    def test_destroyed_unit_leaves_the_board(self):
        atk = unit(self.facts, '第 101 步兵团')
        weak = unit(self.facts, '第 101 步兵团')
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': [atk, None, None, None]},
            'opp': {'support': [weak, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        combat = Combat(actions)
        attacker = gs.players['self'].units_on_board()[0]
        defender = gs.players['opp'].units_on_board()[0]
        self._advance(gs, attacker)
        defender.damage = 999          # 直接置于濒死
        combat.attack('self', attacker, target=defender)
        self.assertNotIn(defender, gs.players['opp'].units_on_board(), '被消灭后应离开战场')
        self.assertIn(defender, gs.players['opp'].discard)

    def test_attack_without_target_raises(self):
        atk = unit(self.facts, '第 101 步兵团')
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 30,
                                               'support': [atk, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        combat = Combat(actions)
        attacker = gs.players['self'].units_on_board()[0]
        with self.assertRaises(Undecidable):
            combat.attack('self', attacker)

    def test_source_is_recorded(self):
        from combat import SOURCE_COMBAT
        self.assertEqual(SOURCE_COMBAT.source, '官方文档')
        self.assertIn('重甲', SOURCE_COMBAT.value)


if __name__ == '__main__':
    unittest.main(verbosity=2)
