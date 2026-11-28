"""`effects_develop_batch3` 的正反用例（ITEM-0091「开发／限定抽取」族第三批）。

证明（逐条对应本轮完成判据）：
  ① **端到端**：三张真实指令都经 `actions.play_order` ＋ `drain_events` 结算——
     `uncle_sam` 的复制**真的进了手牌**且是**新实例**、`mass_deployment` 的 3 张**真的进了支援阵线**
     且 `faction=='USA'`／`sum(cost)==slots`、`seaborne_invasion` **真的清空了敌方前线**并把
     2 张 USA 步兵放进**我方前线**且 `sum(attack)==6`；每次都在多种子下断言"**非法卡从不出现**"
     （筛选词真的生效）；
  ② **反例**：候选为空／支援阵线放不下／前线有无法撤退（山地）的敌方单位／说不清的筛选词
     ⇒ `None` 或 `ok=False` 且**零改动**（指令不扣费、不离手）；
  ③ **同种子两次回放逐字段一致**＋**不同种子能分辨**；随机源＝`random_ops.effect_rng`（源码断言）；
  ④ 零 skip。
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions                                  # noqa: E402
from deck import Deck                                        # noqa: E402
from triggers import RuleRegistry                            # noqa: E402
from effect_lang import compile_all, compile_effect          # noqa: E402
from facts import CardFacts, FRONTLINE, SUPPORT              # noqa: E402
from scenario import build_state                             # noqa: E402

import effects_develop_batch3 as layer                       # noqa: E402,F401  本层模块（幂等）

MINE = ('duplicate_random_hand_unit', 'random_add_units_by_total_cost',
        'retreat_frontline_then_add_units_by_total_attack')

CONNECTED = {
    'uncle_sam': 'duplicate_random_hand_unit',
    'mass_deployment': 'random_add_units_by_total_cost',
    'seaborne_invasion': 'retreat_frontline_then_add_units_by_total_attack',
}
REFUSED_CARDS = ('spy_ring', 'pzl_37_o', 'atlantic_command', 'baker_street_irregulars',
                 'radar_alert', 'resourcefulness', 'sunderland_mk_v', 'agency_africa',
                 'irregular_recruits', 'friendly_fire', 'royal_scots')
REFUSED_TEXTS = (
    '随机复制手牌中的 1 张海军牌。',
    '随机复制手牌中的 1 张特种单位。',
    '随机复制手牌中的 1 张流亡牌。',
    '随机复制手牌中的 1 张研发。',
    '随机复制手牌中的 1 张德国中型或重型坦克。',
    '随机复制手牌中的数张单位。',
    '随机将总花费等同于指挥点槽数的 1 个美国单位加入支援阵线。',
    '随机将总花费等同于指挥点槽数的 3 个主国单位加入支援阵线。',
    '使前线所有敌方单位撤退，随机将 2 个攻击力之和为 6 的美国步兵加入前线。抽 1 张牌。',
    '随机将 2 个攻击力之和为 6 的美国步兵加入前线。',
    '使所有敌方单位撤退，随机将 2 个攻击力之和为 6 的美国步兵加入前线。',
    '使前线所有敌方单位撤退，随机将 2 个攻击力之和为 6 的海军单位加入前线。',
)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_connected_cards_compile_to_this_layer(self):
        for card_id, template in CONNECTED.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])
                self.assertTrue(compiled.get('assumption'))

    def test_hit_sets_are_pinned_to_the_three_cards(self):
        """逐模板冻结全池命中：改前未命中、改后只命中这一张（防悄悄扩面）。"""
        expected = {name: set() for name in MINE}
        for card_id, template in CONNECTED.items():
            expected[template].add(card_id)
        for template, cards in expected.items():
            with self.subTest(template=template):
                found = set()
                for card_id in self.facts.catalog.cards:
                    text = self.facts.get(card_id).get('effect') or ''
                    if not text.strip():
                        continue
                    if any(item['name'] == template for item in compile_all(text)):
                        found.add(card_id)
                self.assertEqual(found, cards)

    def test_refused_real_cards_do_not_hit_this_layer(self):
        for card_id in REFUSED_CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                names = [item['name'] for item in compile_all(entry['effect'].strip())]
                self.assertFalse([n for n in names if n in MINE],
                                 '%s：%s -> %s' % (card_id, entry['effect'], names))

    def test_unclear_filters_and_multi_clause_are_refused(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertFalse([n for n in names if n in MINE], '%s -> %s' % (text, names))

    def test_combined_clause_claims_the_whole_sentence(self):
        """`seaborne_invasion` 是整句组合：编译层必须只给出本层那一条（其余子句命中被丢弃）。"""
        import effect_registry
        self.assertIn('retreat_frontline_then_add_units_by_total_attack',
                      effect_registry.combined_claimed())
        entry = self.facts.get('seaborne_invasion')
        names = [item['name'] for item in compile_all(entry['effect'].strip())]
        self.assertEqual(names, ['retreat_frontline_then_add_units_by_total_attack'], names)

    def test_layer_uses_engine_rng_only(self):
        source = pathlib.Path(layer.__file__).read_text(encoding='utf-8')
        self.assertIn('random_ops.effect_rng', source)
        self.assertIsNone(re.search(r'(?m)^\s*(?:from\s+random\s+import|import\s+random\s*$)', source),
                          '不得直接 import random 模块')
        self.assertNotIn('actions.rng', source)


class EndToEndTests(unittest.TestCase):
    """① 真实 `play_order`；② 多种子筛选生效；③ 同种子一致／不同种子可分辨。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def play(self, card_id, seed=0, hand_extra=(), support=(), opp_support=(), opp_frontline=(),
             slots=12, cp=30):
        hand = [card_id] + list(hand_extra)
        spec = {'self': {'slots': slots, 'cp': cp, 'hand': hand,
                         'support': list(support), 'deck': ['production_order'] * 4},
                'opp': {'slots': slots, 'cp': cp, 'support': list(opp_support),
                        'frontline': list(opp_frontline), 'deck': ['production_order'] * 4}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=seed)
        order = gs.players['self'].hand[0]
        result = actions.play_order('self', order, 0)
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, result, order

    # ── ① uncle_sam：随机复制手牌单位 ──────────────────────────
    def test_uncle_sam_duplicates_a_unit_into_hand(self):
        gs, result, order = self.play('uncle_sam', seed=3,
                                      hand_extra=('mito_regiment', '1_infantry_regiment',
                                                  'a20_havoc', 'production_order'))
        self.assertTrue(result['ok'], result.get('reason'))
        duplicated = result['duplicated']
        self.assertEqual(len(duplicated), 1, result)
        card_id = duplicated[0]['card_id']
        self.assertIn(card_id, ('mito_regiment', '1_infantry_regiment', 'a20_havoc'))
        self.assertNotEqual(card_id, 'production_order', '指令不是单位，不能被复制')
        self.assertIn(card_id, [inst.card_id for inst in gs.players['self'].hand],
                      '复制品真的进了手牌')
        self.assertNotEqual(duplicated[0]['copy'], duplicated[0]['source'], '复制＝新实例')
        self.assertIn(duplicated[0]['source'],
                      [inst.inst for inst in gs.players['self'].hand], '原实例仍在手牌')
        self.assertNotIn(order.inst, [inst.inst for inst in gs.players['self'].hand],
                         '指令结算后离手')

    def test_uncle_sam_never_copies_cards_outside_the_filter(self):
        seen = set()
        for seed in range(12):
            gs, result, _order = self.play('uncle_sam', seed=seed,
                                           hand_extra=('mito_regiment', '1_infantry_regiment',
                                                       'a20_havoc', 'production_order'))
            self.assertTrue(result['ok'], result.get('reason'))
            row = result['duplicated'][0]
            seen.add(row['card_id'])
            card = self.facts.get(row['card_id'])
            with self.subTest(seed=seed, card_id=row['card_id']):
                self.assertIn(card['type'], layer.UNIT_TYPES, '只复制单位卡')
                self.assertNotEqual(row['card_id'], 'production_order')
        self.assertGreater(len(seen), 1, '多种子应见到多于 1 张不同卡（证明真随机）')

    def test_uncle_sam_same_seed_replays_identically(self):
        first = [self.play('uncle_sam', seed=7, hand_extra=('mito_regiment', 'a20_havoc'))[1]
                 for _ in range(2)]
        self.assertEqual(first[0]['duplicated'], first[1]['duplicated'], '同种子逐字段一致')

    def test_uncle_sam_refuses_with_zero_change_when_no_unit_in_hand(self):
        gs, result, order = self.play('uncle_sam', seed=1, hand_extra=('production_order',))
        before_hand = [inst.inst for inst in gs.players['self'].hand]
        self.assertFalse(result['ok'], result)
        self.assertIn('没有满足', result['reason'])
        self.assertEqual([inst.inst for inst in gs.players['self'].hand], before_hand,
                         '拒绝时零改动')
        self.assertEqual(gs.players['self'].command_points, 30, '拒绝不扣费')

    # ── ② mass_deployment：总花费 == 槽数的 3 个美国单位 ────────
    def test_mass_deployment_places_three_usa_units_summing_to_slots(self):
        gs, result, order = self.play('mass_deployment', seed=4, slots=12)
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(len(result['placed']), 3, result)
        self.assertEqual([inst.card_id for inst in gs.players['self'].support if inst],
                         [row['card_id'] for row in result['placed']],
                         '真的落在支援阵线上（区与顺序一致）')
        self.assertEqual(sum(row['cost'] for row in result['placed']), 12)
        self.assertEqual(result['total_cost'], 12)
        for row in result['placed']:
            card = self.facts.get(row['card_id'])
            with self.subTest(card_id=row['card_id']):
                self.assertEqual(card['faction'], 'USA', '国家筛选生效')
                self.assertIn(card['type'], layer.UNIT_TYPES, '兵种筛选生效（不是指令/反制）')
                self.assertTrue(self.facts.catalog.cards[row['card_id']].get('collectible'))
                self.assertEqual(card['cost'], row['cost'])
        for inst in gs.players['self'].support:
            if inst is not None:
                self.assertEqual(inst.deployed_turn, gs.turn, '召唤失调口径')

    def test_mass_deployment_filter_holds_across_many_seeds(self):
        seen = set()
        for seed in range(10):
            gs, result, _order = self.play('mass_deployment', seed=seed, slots=9)
            self.assertTrue(result['ok'], result.get('reason'))
            self.assertEqual(sum(row['cost'] for row in result['placed']), 9)
            for row in result['placed']:
                seen.add(row['card_id'])
                card = self.facts.get(row['card_id'])
                with self.subTest(seed=seed, card_id=row['card_id']):
                    self.assertEqual(card['faction'], 'USA')
                    self.assertIn(card['type'], layer.UNIT_TYPES)
        self.assertGreater(len(seen), 3, '多种子应见到多于 3 张不同卡（池确实有多个候选）')

    def test_mass_deployment_same_seed_replays_identically(self):
        rows = []
        for _ in range(2):
            _gs, result, _order = self.play('mass_deployment', seed=6, slots=12)
            rows.append([(row['card_id'], row['slot']) for row in result['placed']])
        self.assertEqual(rows[0], rows[1], '同种子逐字段一致')

    def test_mass_deployment_different_seeds_can_differ(self):
        outcomes = set()
        for seed in range(12):
            _gs, result, _order = self.play('mass_deployment', seed=seed, slots=12)
            outcomes.add(tuple(sorted(row['card_id'] for row in result['placed'])))
        self.assertGreater(len(outcomes), 1, '不同种子必须能给出不同结果（真随机）')

    def test_mass_deployment_refuses_when_no_combination_exists(self):
        gs, result, order = self.play('mass_deployment', seed=2, slots=1)
        before = [inst.card_id for inst in gs.players['self'].support if inst]
        self.assertFalse(result['ok'], result)
        self.assertIn('没有总花费等于', result['reason'])
        self.assertEqual([inst.card_id for inst in gs.players['self'].support if inst], before,
                         '零改动')
        self.assertEqual(gs.players['self'].command_points, 30, '拒绝不扣费')

    def test_mass_deployment_refuses_when_support_is_full(self):
        full = ['1er_bcp', '13e_dragons', '152e_rgiment', '18e_rgiment']
        gs, result, order = self.play('mass_deployment', seed=2, support=full)
        before = [inst.card_id for inst in gs.players['self'].support if inst]
        self.assertFalse(result['ok'], result)
        self.assertIn('支援阵线放不下', result['reason'])
        self.assertEqual([inst.card_id for inst in gs.players['self'].support if inst], before)
        self.assertEqual(gs.players['self'].command_points, 30)

    # ── ③ seaborne_invasion：撤退 + 攻击力和为 6 的 2 个美国步兵 ─
    def test_seaborne_invasion_retreats_frontline_and_adds_infantry(self):
        gs, result, order = self.play('seaborne_invasion', seed=5,
                                      opp_frontline=('1_infantry_regiment', 'mito_regiment'))
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(len(result['retreated']), 2, result['retreated'])
        self.assertTrue(all(row['ok'] for row in result['retreated']), result['retreated'])
        self.assertEqual(sorted(row['card_id'] for row in result['retreated']),
                         ['1_infantry_regiment', 'mito_regiment'], '前线两个敌方单位都撤退了')
        self.assertEqual([inst for inst in gs.players['opp'].frontline if inst], [],
                         '敌方前线已被清空')
        self.assertEqual(len(result['placed']), 2, result)
        self.assertEqual(sum(row['attack'] for row in result['placed']), 6)
        self.assertEqual([inst.card_id for inst in gs.players['self'].frontline if inst],
                         [row['card_id'] for row in result['placed']],
                         '真的落在我方前线')
        for row in result['placed']:
            card = self.facts.get(row['card_id'])
            with self.subTest(card_id=row['card_id']):
                self.assertEqual(card['faction'], 'USA')
                self.assertEqual(card['type'], 'infantry')
                self.assertTrue(self.facts.catalog.cards[row['card_id']].get('collectible'))
        for inst in gs.players['self'].frontline:
            if inst is not None:
                self.assertEqual(inst.deployed_turn, gs.turn)
        self.assertTrue(gs.players['self'].occupied_frontline, '占线被登记')

    def test_seaborne_invasion_filter_holds_across_many_seeds(self):
        seen = set()
        for seed in range(10):
            gs, result, _order = self.play('seaborne_invasion', seed=seed,
                                           opp_frontline=('1_infantry_regiment',))
            self.assertTrue(result['ok'], result.get('reason'))
            self.assertEqual(sum(row['attack'] for row in result['placed']), 6)
            for row in result['placed']:
                seen.add(row['card_id'])
                card = self.facts.get(row['card_id'])
                with self.subTest(seed=seed, card_id=row['card_id']):
                    self.assertEqual(card['faction'], 'USA')
                    self.assertEqual(card['type'], 'infantry')
            self.assertEqual([inst for inst in gs.players['opp'].frontline if inst], [])
        self.assertGreater(len(seen), 2, '多种子应见到多于 2 张不同候选')

    def test_seaborne_invasion_same_seed_replays_identically(self):
        rows = []
        for _ in range(2):
            _gs, result, _order = self.play('seaborne_invasion', seed=9,
                                            opp_frontline=('1_infantry_regiment',))
            rows.append([(row['card_id'], row['slot']) for row in result['placed']])
        self.assertEqual(rows[0], rows[1], '同种子逐字段一致')

    def test_seaborne_invasion_different_seeds_can_differ(self):
        outcomes = set()
        for seed in range(12):
            _gs, result, _order = self.play('seaborne_invasion', seed=seed,
                                            opp_frontline=('1_infantry_regiment',))
            outcomes.add(tuple(sorted(row['card_id'] for row in result['placed'])))
        self.assertGreater(len(outcomes), 1, '不同种子必须能给出不同结果（真随机）')

    def test_seaborne_invasion_refuses_when_frontline_cannot_be_cleared(self):
        """山地（alpine）不受撤退影响 ⇒ 整句预检失败 ⇒ 零改动（不撤退、不放人、不扣费）。"""
        alpine = next(card_id for card_id in self.facts.catalog.cards
                      if 'alpine' in (self.facts.catalog.cards[card_id].get('attributes') or []))
        gs, result, order = self.play('seaborne_invasion', seed=1,
                                      opp_frontline=(alpine,))
        before_front = [inst.card_id for inst in gs.players['opp'].frontline if inst]
        self.assertFalse(result['ok'], result)
        self.assertIn('无法撤退', result['reason'])
        self.assertEqual([inst.card_id for inst in gs.players['opp'].frontline if inst],
                         before_front, '拒绝时敌方前线不变')
        self.assertEqual([inst for inst in gs.players['self'].frontline if inst], [])
        self.assertEqual(gs.players['self'].command_points, 30, '拒绝不扣费')
        self.assertIn(order.inst, [inst.inst for inst in gs.players['self'].hand], '指令仍在手牌')


if __name__ == '__main__':
    unittest.main(verbosity=2)
