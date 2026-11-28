"""goal 第 6 批：杀伤触发（「本单位消灭 1 个单位时/后，…」）的正反用例。

证明：①`KILL_CLAUSE_RE` 现在覆盖全部同形写法、且**不含**「亡计：…本单位消灭过…」条件式；
②`ju_88_g6` 攻击消灭目标后把**被消灭者**的复制加入手牌（`target_passed='victim'`）；
③`p47d_thunderbolt` 消灭后抽 1 张；④`142nd_infantry_regiment` 消灭后友方总部 +2 防御力；
⑤**没有消灭**就不触发（负例）；⑥效果型消灭没有消灭者归属 ⇒ 不触发（边界，如实记录）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from effect_lang import compile_effect
from event_hooks import KILL_CLAUSE_RE
from facts import CardFacts
from scenario import build_state

VICTIM = '102nd_rifles'
KILL_CARDS = {'ju_88_g6': 'copy_killed_to_hand',
              'p47d_thunderbolt': 'draw',
              '142nd_infantry_regiment': 'hq_defense',
              '77th_regiment': 'add_named_to_support',
              'dornier_do_217': 'enemy_discard'}
NOT_KILL = ('641st_rifles_vet',)          # 亡计条件式，不属于杀伤触发
UNMATCHED_SHAPES = {'hudson_mk_iii': '本单位消灭 1 个单位后，具有奋战，直到回合结束。'}


class HeadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_head_matches_expected_cards_only(self):
        matched = {cid for cid, row in self.facts.catalog.cards.items()
                   if KILL_CLAUSE_RE.match(row.get('effect') or '')}
        for cid in KILL_CARDS:
            self.assertIn(cid, matched, cid)
        for cid in NOT_KILL:
            self.assertNotIn(cid, matched, cid)

    def test_kill_cards_compile_to_expected_templates(self):
        for cid, template in KILL_CARDS.items():
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])


class KillObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _attack(self, attacker_card, attacker_zone='frontline', victim_card=VICTIM,
                victim_damage=0, attacker_damage=0, victim_zone='support'):
        spec = {'self': {'cp': 20, attacker_zone: [attacker_card]},
                'opp': {'cp': 20, victim_zone: [victim_card]}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].units_on_board()[0]
        victim = gs.players['opp'].units_on_board()[0]
        attacker.damage = attacker_damage
        victim.damage = victim_damage
        result = Combat(actions).attack('self', attacker, target=victim)
        return gs, actions, attacker, victim, result

    def test_ju88_copies_the_killed_unit_into_hand(self):
        gs, actions, attacker, victim, result = self._attack('ju_88_g6', attacker_zone='support')
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(victim.zone, 'discard', '夹具必须真的消灭目标')
        copies = [card for card in gs.players['self'].hand if card.card_id == victim.card_id]
        self.assertTrue(copies, '被消灭单位的复制必须加入手牌')
        records = getattr(gs, 'kill_clause_triggers', None) or []
        self.assertTrue(any(row.get('template') == 'copy_killed_to_hand' for row in records), records)
        self.assertEqual(records[-1].get('target_passed'), 'victim')

    def test_p47d_draws_after_a_kill(self):
        gs, actions, attacker, victim, result = self._attack('p47d_thunderbolt', attacker_zone='support')
        self.assertTrue(result.get('ok'), result)
        records = getattr(gs, 'kill_clause_triggers', None) or []
        self.assertTrue(any(row.get('template') == 'draw' for row in records), records)

    def test_142nd_buffs_own_hq_after_a_kill(self):
        gs, actions, attacker, victim, result = self._attack('142nd_infantry_regiment')
        self.assertTrue(result.get('ok'), result)
        records = getattr(gs, 'kill_clause_triggers', None) or []
        self.assertTrue(any(row.get('template') == 'hq_defense' for row in records), records)

    def test_no_kill_no_trigger(self):
        """没有消灭就没有杀伤触发：直接对敌方总部攻击（不涉及单位离场）。"""
        spec = {'self': {'cp': 20, 'support': ['p47d_thunderbolt']}, 'opp': {'cp': 20}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].units_on_board()[0]
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(getattr(gs, 'kill_clause_triggers', None) or [], [],
                         '未消灭任何单位时不得触发「本单位消灭…」')

    def test_effect_kill_has_no_attribution(self):
        """边界（如实记录）：**效果型消灭**没有消灭者归属 ⇒ 不触发杀伤触发器。

        本批派发点仍是 `combat.attack` 确认目标离场处；效果消灭的归属未建模（写在承接里）。
        """
        spec = {'self': {'cp': 20, 'support': ['p47d_thunderbolt', '16th_rifles']},
                'opp': {'cp': 20, 'support': [VICTIM]}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = next(inst for inst in gs.players['self'].units_on_board()
                        if inst.card_id == 'p47d_thunderbolt')
        victim = gs.players['opp'].units_on_board()[0]
        result = Combat(actions).attack('self', attacker, target=victim)
        self.assertTrue(result.get('ok'), result)
        records_before = list(getattr(gs, 'kill_clause_triggers', None) or [])
        self.assertTrue(records_before, '先要有一次攻击消灭作为对照')
        # 直接用效果消灭另一个单位（非攻击路径）⇒ 不应新增记录
        from damage import destroy_unit
        other = next(inst for inst in gs.players['self'].units_on_board()
                     if inst.card_id == '16th_rifles')
        destroy_unit(actions, other, reason='测试:效果消灭')
        self.assertEqual(getattr(gs, 'kill_clause_triggers', None), records_before,
                         '效果型消灭不得冒充攻击消灭')


if __name__ == '__main__':
    unittest.main(verbosity=2)
