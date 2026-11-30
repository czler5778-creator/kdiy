"""组合子句（同句双子句）的正反用例（ITEM-0091，goal 第 27 批）。

背景：执行侧只跑**一个**选中模板，而历史头模板永远排在层模板之前 ⇒
「对 1 个敌方目标造成 3 点伤害，对其相邻目标造成 2 点伤害。」此前只结算前半句（静默漏结算）。
全池 `compile_all` 命中 >1 的卡 232 张，但多数是**同一子句的多个等价模板** ⇒ 不能"全执行"。
本层用**锚定整句**的组合模板＋`declare_combined`（整句形态）解决：整句被完整解释时丢弃子句命中。

证明：①四张真卡编译到组合模板；②**两个子句都真的结算**（前半句伤害/压制 + 相邻目标效果）；
③没有相邻时只结算前半句（不追打、不报错）；④普通单子句指令仍归历史模板（不越权抢形状）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from deck import Deck
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state

COMBINED = {
    'bombing_raid': 'damage_target_and_adjacent_by_value',
    'surazh_gate': 'suppress_target_damage_adjacent',
    'monty': 'suppress_target_and_adjacent_draw',
    'vicious_salvo': 'damage_target_inhibit_adjacent',
    'deadly_duty': 'destroy_filtered_then_draw',
    'enemy_sighted': 'destroy_filtered_then_draw',
    'sky_barons': 'destroy_filtered_then_draw',
}


class CombinedClauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        return gs, actions

    def _plan(self, cid):
        row = self.facts.get(cid)
        return compile_effect(row['effect'].strip(), row['type'])

    def test_compile_to_the_combined_template(self):
        for cid, name in COMBINED.items():
            with self.subTest(cid=cid):
                compiled = self._plan(cid)
                self.assertIsNotNone(compiled, cid)
                self.assertEqual(compiled['name'], name, cid)

    def test_single_clause_orders_keep_their_historical_template(self):
        # 不越权：普通单子句仍归历史模板
        self.assertEqual(compile_effect('对 1 个敌方单位造成 2 点伤害。')['name'],
                         'damage_enemy_unit')
        self.assertEqual(compile_effect('压制 1 个单位。')['name'], 'suppress')
        self.assertEqual(self._plan('honorable_death')['name'], 'destroy_by_filter')
        self.assertEqual(self._plan('long_lance')['name'], 'destroy_target')

    def test_destroy_then_draw_resolves_both_clauses(self):
        fixtures = (
            ('deadly_duty', 'self', 'frontline', '10th_recon', 2),
            ('enemy_sighted', 'opp', 'frontline', '102nd_rifles', 1),
            ('sky_barons', 'opp', 'support', 'a20_havoc', 1),
        )
        for card_id, side, zone, target_id, drawn in fixtures:
            with self.subTest(card_id=card_id):
                spec = {'self': {'cp': 30, 'hand': [card_id],
                                 'deck': ['production_order'] * 6},
                        'opp': {'cp': 30}}
                spec[side][zone] = [target_id]
                gs, actions = self._setup(spec)
                gs.active = 'self'
                target = next(x for x in gs.players[side].units_on_board()
                              if x.card_id == target_id)
                before = len(gs.players['self'].deck)
                result = actions.play_order('self', gs.players['self'].hand[0],
                                            target=target, choice=0)
                self.assertTrue(result['ok'], result)
                self.assertEqual(result['template'], 'destroy_filtered_then_draw')
                self.assertEqual(before - len(gs.players['self'].deck), drawn)
                self.assertFalse(any(x.card_id == target_id
                                     for x in gs.players[side].units_on_board()))

    def test_destroy_then_draw_invalid_target_has_no_card_draw(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['deadly_duty'],
                                            'deck': ['production_order'] * 6},
                                   'opp': {'cp': 30, 'frontline': ['10th_recon']}})
        gs.active = 'self'
        target = next(iter(gs.players['opp'].units_on_board()))
        before = len(gs.players['self'].deck)
        result = actions.play_order('self', gs.players['self'].hand[0],
                                    target=target, choice=0)
        self.assertFalse(result['ok'])
        self.assertEqual(len(gs.players['self'].deck), before)
        self.assertTrue(any(x.card_id == '10th_recon'
                            for x in gs.players['opp'].units_on_board()))

    def test_bombing_raid_hits_target_and_neighbors(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['bombing_raid']},
                                   'opp': {'cp': 30,
                                           'frontline': ['102nd_rifles', 'irish_guards',
                                                         '554th_rifle_regiment']}})
        lane = [inst for inst in gs.players['opp'].frontline if inst]
        target, left, right = lane[1], lane[0], lane[2]
        plan = self._plan('bombing_raid')
        result = plan['run'](actions, 'self', target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.damage, 3, '前半句：目标受 3 点')
        self.assertEqual(left.damage, 2, '后半句：左邻受 2 点')
        self.assertEqual(right.damage, 2, '后半句：右邻受 2 点')

    def test_no_neighbor_only_the_first_clause_happens(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['bombing_raid']},
                                   'opp': {'cp': 30, 'frontline': ['102nd_rifles']}})
        target = next(inst for inst in gs.players['opp'].frontline if inst)
        result = self._plan('bombing_raid')['run'](actions, 'self', target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.damage, 3)
        self.assertEqual(len(result['hits']), 1, '没有相邻 ⇒ 只有前半句一条')

    def test_surazh_gate_suppresses_and_damages_neighbor(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['surazh_gate']},
                                   'opp': {'cp': 30,
                                           'frontline': ['102nd_rifles', 'irish_guards']}})
        lane = [inst for inst in gs.players['opp'].frontline if inst]
        target, neighbor = lane[0], lane[1]
        result = self._plan('surazh_gate')['run'](actions, 'self', target)
        self.assertTrue(result['ok'], result)
        self.assertTrue(target.suppressed, '前半句：目标被压制')
        self.assertEqual(neighbor.damage, 2, '后半句：相邻受 2 点')

    def test_monty_suppresses_group_and_draws(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['monty'],
                                            'deck': ['production_order'] * 4},
                                   'opp': {'cp': 30,
                                           'support': ['102nd_rifles', 'irish_guards',
                                                       '554th_rifle_regiment']}})
        lane = [inst for inst in gs.players['opp'].support if inst]
        target = lane[1]
        before = len(gs.players['self'].hand)
        result = self._plan('monty')['run'](actions, 'self', target)
        self.assertTrue(result['ok'], result)
        self.assertTrue(all(inst.suppressed for inst in lane),
                        '目标与两侧相邻全部被压制')
        self.assertEqual(len(gs.players['self'].hand), before + 1, '后半句：抽 1 张牌')

    def test_vicious_salvo_damages_and_inhibits_neighbor(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['vicious_salvo']},
                                   'opp': {'cp': 30,
                                           'frontline': ['102nd_rifles', 'irish_guards']}})
        lane = [inst for inst in gs.players['opp'].frontline if inst]
        target, neighbor = lane[0], lane[1]
        result = self._plan('vicious_salvo')['run'](actions, 'self', target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.damage, 3, '前半句：目标受 3 点')
        self.assertTrue(neighbor.inhibited, '后半句：相邻被抑制')

    def test_same_seed_replay_is_stable(self):
        first = None
        for _ in range(2):
            gs, actions = self._setup({'self': {'cp': 30, 'hand': ['bombing_raid']},
                                       'opp': {'cp': 30,
                                               'frontline': ['102nd_rifles', 'irish_guards']}})
            lane = [inst for inst in gs.players['opp'].frontline if inst]
            plan = self._plan('bombing_raid')
            result = plan['run'](actions, 'self', lane[0])
            snapshot = (tuple(row['target'] for row in result['hits']),
                        tuple(row['amount'] for row in result['hits']))
            if first is None:
                first = snapshot
            else:
                self.assertEqual(snapshot, first, '同种子/同夹具两次结算必须一致')

class AdjacentSelfCombinedTests(unittest.TestCase):
    """`8th_marines`「部署：对相邻单位造成 1 点伤害，使其获得 +2 攻击力。」＝**相邻**＋**同句回指**。

    这条此前被历史 `attack_delta` 吃掉（只给 +2 攻击力、不造成伤害）⇒ 静默半执行；
    现由组合子句原子化：先对**本单位**的紧邻格单位各 1 点伤害，再给**同一批** +2 攻击力。
    """

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_compiles_to_the_combined_template_with_source(self):
        row = self.facts.get('8th_marines')
        compiled = compile_effect(row['effect'].strip(), row['type'])
        self.assertEqual(compiled['name'], 'damage_adjacent_of_source_and_buff')
        self.assertTrue(compiled.get('requires_source'),
                        '相邻对象是**本单位**的邻居 ⇒ 必须声明 requires_source')

    def test_damages_and_buffs_only_the_neighbours(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['102nd_rifles',
                                                                 '8th_marines',
                                                                 'irish_guards']},
                                   'opp': {'cp': 30}})
        lane = [inst for inst in gs.players['self'].frontline if inst]
        left, source, right = lane[0], lane[1], lane[2]
        plan = compile_effect(self.facts.get('8th_marines')['effect'].strip(),
                              self.facts.get('8th_marines')['type'])
        result = plan['run'](actions, 'self', source=source)
        self.assertTrue(result['ok'], result)
        self.assertEqual((left.damage, right.damage), (1, 1), '两侧相邻各受 1 点')
        self.assertEqual(source.damage, 0, '本单位不受自己这一句伤害')
        self.assertEqual((left.attack_delta, right.attack_delta), (2, 2),
                         '「其」＝刚被伤害的那批 ⇒ 同一批各 +2 攻击力')
        self.assertEqual(source.attack_delta, 0, '本单位不吃这一句的 +2')

    def test_without_source_it_refuses(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['8th_marines']},
                                   'opp': {'cp': 30}})
        plan = compile_effect(self.facts.get('8th_marines')['effect'].strip(),
                              self.facts.get('8th_marines')['type'])
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('本单位', result['reason'])

    def test_no_neighbour_is_a_noop(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['8th_marines']},
                                   'opp': {'cp': 30}})
        source = next(inst for inst in gs.players['self'].frontline if inst)
        plan = compile_effect(self.facts.get('8th_marines')['effect'].strip(),
                              self.facts.get('8th_marines')['type'])
        result = plan['run'](actions, 'self', source=source)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['hits'], [], '没有邻居 ⇒ 零命中（也不给任何人加成）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
