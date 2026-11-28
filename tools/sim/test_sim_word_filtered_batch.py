"""`effects_word_filtered_batch` 的正反用例（筛选词消费方·第二批）。

证明（逐条对应完成判据）：
  ① 真实卡**端到端**：`atlantic_command` 经 `actions.play_order`＋`drain_events` 后**两张海军牌真的
     到了牌库顶**（且非海军牌原位不动）；`maelstrom` **真的只打非老兵单位**（R15／R3，双方都算）；
     `resourcefulness` **真的从牌库抽到 1 张突击队**（R26 名单）；`sunderland_mk_v` 由
     `turn_flow.end` ④ 段（`needs_turn_end_hook`）**真的抽到 1 张海军牌**；
  ② 反例：牌库里没有符合条件的牌 ⇒ `ok=False` 且**零改动**（不扣费、指令不离手、牌库顺序不变）；
     场上全是老兵时 `maelstrom` **零伤害**；`hms_talbot` 被 R22 排除 ⇒ 不当作海军；
  ③ `UNRESOLVED` 词（`明牌／构筑之外的／研发`）与需上下文的 `主国` ⇒ **编译期就拒绝**（不猜）；
  ④ 同种子回放逐字段一致／不同种子可分辨（`atlantic_command`）；零 skip。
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
from facts import CardFacts, HAND, SUPPORT                   # noqa: E402
from scenario import build_state                             # noqa: E402
from turn_flow import TurnFlow                               # noqa: E402

import card_word_filters as words                            # noqa: E402
import effects_word_filtered_batch as layer                          # noqa: E402

MINE = ('move_random_word_cards_to_deck_top', 'damage_all_word_filtered',
        'draw_filtered_by_word')

# 接通清单：卡号 → 模板名
CONNECTED = {
    'atlantic_command': 'move_random_word_cards_to_deck_top',
    'maelstrom': 'damage_all_word_filtered',
    'resourcefulness': 'draw_filtered_by_word',
    'sunderland_mk_v': 'draw_filtered_by_word',
}
REFUSED_CARDS = ('bpf', 'betasom', 'pzl_37_o', 'lovat_scouts', '22nd_marines_vet',
                 'blockade', 'agency_africa', 'act_on_the_intel', 'infiltrate',
                 '2nd_west_africa', 'baker_street_irregulars', 'pzl_p_11')
REFUSED_TEXTS = (
    '随机将卡组中的 2 张明牌卡牌移到卡组顶。',
    '抽 1 张研发。',
    '抽 1 张构筑之外的牌。',
    '对所有非主国单位造成 2 点伤害。',
    '对所有非相近单位造成 2 点伤害。',
    '随机将卡组中的 2 张花费不大于 3 的牌移到卡组顶。',
    '抽 2 张单位。',
    '对所有敌方单位造成 2 点伤害。',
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

    def test_hit_sets_are_pinned(self):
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

    def test_refused_cards_and_wording_do_not_hit(self):
        for card_id in REFUSED_CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                names = [item['name'] for item in compile_all(entry['effect'].strip())]
                self.assertFalse([n for n in names if n in MINE],
                                 '%s：%s -> %s' % (card_id, entry['effect'], names))
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertFalse([n for n in names if n in MINE], '%s -> %s' % (text, names))

    def test_unresolved_words_are_not_consumed(self):
        """UNRESOLVED 词与需上下文的「主国」：编译器不得把它们当筛选词消费。"""
        for word in ('明牌', '构筑之外的', '研发', '相近'):
            with self.subTest(word=word):
                self.assertIn(word, words.UNRESOLVED)
                self.assertIsNone(words.matches_word(self.facts, 'mito_regiment', word))
        self.assertIn('主国', words.CONTEXT_DEPENDENT)
        self.assertIsNone(words.matches_word(self.facts, 'mito_regiment', '主国'))
        self.assertIsNone(layer._resolved_word('明牌'))
        self.assertIsNone(layer._resolved_word('主国'))
        self.assertEqual(layer._resolved_word('海军卡牌'), '海军')
        self.assertEqual(layer._resolved_word('老兵'), '老兵')

    def test_does_not_steal_other_layers_shapes(self):
        names = [item['name'] for item in compile_all('抽 2 张单位。')]
        self.assertIn('draw_filtered', names)
        self.assertNotIn('draw_filtered_by_word', names)
        names = [item['name'] for item in compile_all('对所有敌方单位造成 2 点伤害。')]
        self.assertIn('aoe_damage_all', names)
        self.assertNotIn('damage_all_word_filtered', names)
        names = [item['name'] for item in compile_all('对所有单位造成 2 点伤害。')]
        self.assertIn('aoe_damage_all', names)
        self.assertNotIn('damage_all_word_filtered', names)

    def test_turn_end_hook_contract(self):
        sunderland = compile_effect(self.facts.get('sunderland_mk_v')['effect'].strip(),
                                    self.facts.get('sunderland_mk_v')['type'])
        self.assertTrue(sunderland.get('needs_turn_end_hook'))
        self.assertEqual(sunderland.get('trigger_side'), 'self')
        resourcefulness = compile_effect(
            self.facts.get('resourcefulness')['effect'].strip(),
            self.facts.get('resourcefulness')['type'])
        self.assertFalse(resourcefulness.get('needs_turn_end_hook'),
                         '指令没有回合结束头 ⇒ 不得声明 hook')

    def test_layer_uses_engine_rng_only(self):
        source = pathlib.Path(layer.__file__).read_text(encoding='utf-8')
        self.assertIn('random_ops.effect_rng', source)
        self.assertIsNone(re.search(r'(?m)^\s*(?:from\s+random\s+import|import\s+random\s*$)', source),
                          '不得直接 import random 模块')
        self.assertNotIn('actions.rng', source)

    def test_refused_list_is_documented(self):
        self.assertGreaterEqual(len(layer.REFUSED), 8)
        for card_id, reason in layer.REFUSED:
            with self.subTest(card_id=card_id):
                self.assertTrue(reason)
                self.assertIn(card_id, self.facts.catalog.cards)


class EndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def play(self, card_id, seed=0, hand_extra=(), deck=(), support=(), opp_support=(),
             opp_frontline=(), slots=12, cp=30):
        spec = {'self': {'slots': slots, 'cp': cp, 'hand': [card_id] + list(hand_extra),
                         'deck': list(deck), 'support': list(support)},
                'opp': {'slots': slots, 'cp': cp, 'support': list(opp_support),
                        'frontline': list(opp_frontline), 'deck': ['production_order'] * 2}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=seed)
        order = gs.players['self'].hand[0]
        result = actions.play_order('self', order, 0)
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, result, order

    def navy(self, card_id):
        return words.matches_word(self.facts, card_id, '海军') is True

    # ── ① atlantic_command：随机把 2 张海军牌移到卡组顶 ──────────
    def test_atlantic_command_moves_navy_cards_to_the_top(self):
        deck = ['mito_regiment', 'hms_belfast', '1_infantry_regiment', 'ijn_shinano']
        gs, result, order = self.play('atlantic_command', seed=3, deck=deck)
        self.assertTrue(result['ok'], result.get('reason'))
        moved = [row['card_id'] for row in result['moved']]
        self.assertEqual(len(moved), 2, result)
        for card_id in moved:
            self.assertTrue(self.navy(card_id), '%s 不是海军牌' % card_id)
        self.assertEqual([inst.card_id for inst in gs.players['self'].deck[:2]], moved,
                         '移动后的两张真的在牌库顶（顺序与回报一致）')
        self.assertEqual(len(gs.players['self'].deck), len(deck), '移动不增删牌')
        remaining = [inst.card_id for inst in gs.players['self'].deck[2:]]
        self.assertEqual(sorted(remaining), sorted(['mito_regiment', '1_infantry_regiment']),
                         '非海军牌原位不动')

    def test_atlantic_command_filter_holds_across_seeds(self):
        deck = ['hms_belfast', 'ijn_shinano', 'orp_orze', 'mito_regiment', '1_infantry_regiment']
        seen = set()
        for seed in range(10):
            gs, result, _order = self.play('atlantic_command', seed=seed, deck=deck)
            self.assertTrue(result['ok'], result.get('reason'))
            for row in result['moved']:
                seen.add(row['card_id'])
                with self.subTest(seed=seed, card_id=row['card_id']):
                    self.assertTrue(self.navy(row['card_id']))
                    self.assertIn(row['card_id'], ('hms_belfast', 'ijn_shinano', 'orp_orze'))
            self.assertEqual(len(gs.players['self'].deck), len(deck))
        self.assertGreater(len(seen), 2, '多种子应见到多于 2 张不同海军候选')

    def test_atlantic_command_same_seed_replays_identically(self):
        deck = ['hms_belfast', 'ijn_shinano', 'orp_orze', 'mito_regiment']
        rows = []
        for _ in range(2):
            _gs, result, _order = self.play('atlantic_command', seed=7, deck=deck)
            rows.append([(row['card_id'], row['index']) for row in result['moved']])
        self.assertEqual(rows[0], rows[1], '同种子逐字段一致')

    def test_atlantic_command_different_seeds_can_differ(self):
        deck = ['hms_belfast', 'ijn_shinano', 'orp_orze', 'km_bismarck', 'mito_regiment']
        outcomes = set()
        for seed in range(12):
            _gs, result, _order = self.play('atlantic_command', seed=seed, deck=deck)
            outcomes.add(tuple(row['card_id'] for row in result['moved']))
        self.assertGreater(len(outcomes), 1, '不同种子必须能给出不同结果（真随机）')

    def test_atlantic_command_refuses_without_navy_and_changes_nothing(self):
        deck = ['mito_regiment', '1_infantry_regiment']
        gs, result, order = self.play('atlantic_command', seed=1, deck=deck)
        self.assertFalse(result['ok'], result)
        self.assertIn('整条拒绝零改动', result['reason'])
        self.assertEqual([inst.card_id for inst in gs.players['self'].deck], deck, '牌库顺序不变')
        self.assertEqual(gs.players['self'].command_points, 30, '拒绝不扣费')
        self.assertIn(order.inst, [inst.inst for inst in gs.players['self'].hand], '指令仍在手牌')

    def test_hms_talbot_counts_as_naval_under_the_new_ruling(self):
        """goal 轮 89（所有者 2026-10-17）：海军改为**纯牌名前缀**规则 ⇒ R22 对 `hms_talbot` 的排除**作废**，
        它现在算海军牌（因此 `atlantic_command` 可以把它移顶）。

        旧期望写的是"R22 排除 ⇒ 不算海军、整条拒绝"——那是新裁定**之前**的读数，按事实同步；
        反例仍保留：非海军牌（`mito_regiment`）不会被移顶。
        """
        self.assertTrue(self.navy('hms_talbot'))
        deck = ['hms_talbot', 'mito_regiment']
        gs, result, order = self.play('atlantic_command', seed=1, deck=deck)
        # 牌库里只有 1 张海军牌 ⇒ 需要 2 张 ⇒ 仍整条拒绝、零改动（数量不足，而非"不算海军"）
        self.assertFalse(result['ok'], result)
        self.assertEqual([inst.card_id for inst in gs.players['self'].deck], deck)
        self.assertEqual(gs.players['self'].command_points, 30)

    # ── ② maelstrom：对所有非老兵单位造成 4 点伤害 ──────────────
    def test_maelstrom_damages_only_non_veterans_on_both_sides(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'hand': ['maelstrom'],
                     'support': ['101st_bezhitsa'], 'deck': ['production_order']},
            'opp': {'slots': 12, 'cp': 30, 'support': ['102_grenadier_vet', 'mito_regiment'],
                    'deck': ['production_order']}})
        mine = gs.players['self'].support[0]
        vet = gs.players['opp'].support[0]
        enemy = gs.players['opp'].support[1]
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=3)
        result = actions.play_order('self', gs.players['self'].hand[0], 0)
        if result.get('event'):
            actions.drain_events(result['event'])
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertTrue(result['negated'], '「非老兵」＝否定式，negated 必须为 True')
        self.assertEqual(result['word'], '老兵')
        hits = set(result['hits'])
        self.assertIn(mine.inst, hits, '友方非老兵被命中（所有＝双方，R3）')
        self.assertIn(enemy.inst, hits, '敌方非老兵被命中')
        self.assertNotIn(vet.inst, hits, '老兵不得被命中')
        self.assertEqual(vet.damage, 0, '老兵零伤害')
        self.assertIn(vet.inst, [i.inst for i in gs.players['opp'].units_on_board()],
                      '老兵仍在场上')
        for inst_id in hits:
            self.assertEqual(result['actual_damage'][inst_id], 4)
            inst = gs.find(inst_id)
            self.assertIs(words.matches_word(self.facts, inst, '老兵'), False,
                          '被命中的每一个都必须判为「非老兵」')

    def test_maelstrom_is_deterministic_across_replays(self):
        rows = []
        for _ in range(2):
            gs, result, _order = self.play('maelstrom', deck=['production_order'],
                                           support=['101st_bezhitsa'],
                                           opp_support=['102_grenadier_vet'])
            rows.append((sorted(result['hits']), result['actual_damage']))
        self.assertEqual(rows[0], rows[1], '同输入两次结算逐字段一致')

    def test_maelstrom_does_nothing_when_every_unit_is_a_veteran(self):
        gs, result, order = self.play('maelstrom', deck=['production_order'],
                                      opp_support=['102_grenadier_vet'],
                                      opp_frontline=['119_grenadier_vet'])
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(result['hits'], [], result)
        for card_id in ('102_grenadier_vet', '119_grenadier_vet'):
            with self.subTest(card_id=card_id):
                self.assertIs(words.matches_word(self.facts, card_id, '老兵'), True)
        self.assertEqual(gs.players['opp'].support[0].damage, 0)
        self.assertEqual(gs.players['opp'].frontline[0].damage, 0)

    def test_maelstrom_skips_undecidable_instances(self):
        """判不出（`matches_word` 返回 None）的实例：既不算命中也不被伤害（受控打桩验证）。"""
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'hand': ['maelstrom'],
                     'support': ['101st_bezhitsa', 'mito_regiment'],
                     'deck': ['production_order']},
            'opp': {'slots': 12, 'cp': 30, 'deck': ['production_order']}})
        undecidable = gs.players['self'].support[0]
        decidable = gs.players['self'].support[1]
        original = layer.card_word_filters.matches_word

        def fake_matches_word(facts, inst, word, context=None):
            if inst is undecidable:
                return None                      # 模拟"依据不足"
            return original(facts, inst, word, context)

        layer.card_word_filters.matches_word = fake_matches_word
        try:
            actions = Actions(gs, RuleRegistry().as_actions_rules())
            actions.deck = Deck(gs, None, seed=1)
            result = actions.play_order('self', gs.players['self'].hand[0], 0)
        finally:
            layer.card_word_filters.matches_word = original
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertIn(undecidable.inst, result['skipped'], '判不出的实例必须进 skipped')
        self.assertNotIn(undecidable.inst, result['hits'])
        self.assertEqual(undecidable.damage, 0, '判不出不得被伤害')
        self.assertIn(decidable.inst, result['hits'], '同批里可判定的照常命中')
        self.assertEqual(decidable.damage, 4)

    # ── ③ resourcefulness：抽 1 张突击队 ────────────────────────
    def test_resourcefulness_draws_a_commando(self):
        deck = ['mito_regiment', 'no_1_commando', '1_infantry_regiment', 'no_46_commando']
        gs, result, order = self.play('resourcefulness', seed=2, deck=deck)
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(result['word'], '突击队')
        self.assertEqual(len(result['drawn']), 1, result)
        drawn = gs.players['self'].hand[-1]
        self.assertIs(words.matches_word(self.facts, drawn, '突击队'), True)
        self.assertEqual(drawn.card_id, 'no_1_commando', '按牌库顺序取第一张命中牌')
        self.assertEqual(len(gs.players['self'].hand), 1,
                         '指令结算后离手，只留下抽到的那张')
        self.assertEqual([inst.card_id for inst in gs.players['self'].deck],
                         ['mito_regiment', '1_infantry_regiment', 'no_46_commando'],
                         '只取走命中牌、其余顺序不变')

    def test_resourcefulness_refuses_without_commando_and_changes_nothing(self):
        deck = ['mito_regiment', '1_infantry_regiment']
        gs, result, order = self.play('resourcefulness', seed=2, deck=deck)
        self.assertFalse(result['ok'], result)
        self.assertIn('整条拒绝零改动', result['reason'])
        self.assertEqual([inst.card_id for inst in gs.players['self'].deck], deck)
        self.assertEqual(gs.players['self'].command_points, 30)
        self.assertIn(order.inst, [inst.inst for inst in gs.players['self'].hand])

    def test_resourcefulness_same_seed_replays_identically(self):
        deck = ['no_1_commando', 'no_46_commando', 'mito_regiment']
        rows = []
        for _ in range(2):
            _gs, result, _order = self.play('resourcefulness', seed=5, deck=deck)
            rows.append(list(result['drawn']))
        self.assertEqual(rows[0], rows[1])

    # ── ④ sunderland_mk_v：回合结束抽 1 张海军牌（真实 ④ 段派发）──
    def test_sunderland_draws_a_navy_card_through_turn_flow(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 20, 'support': ['sunderland_mk_v'],
                     'deck': ['mito_regiment', 'hms_belfast', '1_infantry_regiment']},
            'opp': {'slots': 12, 'cp': 20, 'deck': ['production_order'] * 2}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=4)
        outcome = TurnFlow(gs, actions).end('self')
        rows = [row for row in outcome['turn_end_board_triggers']
                if row['template'] == 'draw_filtered_by_word']
        self.assertEqual(len(rows), 1, outcome['turn_end_board_triggers'])
        self.assertTrue(rows[0]['result']['ok'], rows[0]['result'])
        drawn = [inst for inst in gs.players['self'].hand if inst.card_id == 'hms_belfast']
        self.assertEqual(len(drawn), 1, '海军牌真的从牌库进了手牌')
        self.assertIs(words.matches_word(self.facts, drawn[0], '海军'), True)
        self.assertNotIn('hms_belfast', [inst.card_id for inst in gs.players['self'].deck])


if __name__ == '__main__':
    unittest.main(verbosity=2)
