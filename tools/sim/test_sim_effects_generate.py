"""生成/检索层测试：每条模板都要有**真实牌文正例**与**相似但语义不同的反例**。

为什么正反都要测：本层四条模板都会**造牌或从牌库取牌**，误命中的代价是凭空改动手牌与
阵线。反例全部取自真实卡池里"看起来像但本层应当拒绝"的牌文（精英单位、敌方明牌复制、
带未建模尾句、按类别开发…），不用手写近似句替代；只有"抽牌主体是别人"这一条用合成句，
因为真实卡池里没有"敌方抽 N 张<限定牌>"的写法。

测试还把**逐牌命中清单**冻结下来：卡池一变就先红，逼迫显式确认口径，而不是让命中数悄悄漂移。
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_generate  # noqa: E402
from actions import Actions  # noqa: E402
from facts import HAND_LIMIT, CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_generate.py'

NEW_TEMPLATES = ('random_add_to_hand', 'random_add_to_support', 'draw_filtered',
                 'develop_named')

# 逐牌冻结清单：本层在真实卡池里的全部命中（卡池变化必须先在这里显式确认）
PINNED_HITS = {
    'random_add_to_hand': ('13th_rifle_regiment', 'ki27_nate'),
    'random_add_to_support': ('c47_skytrain',),
    'draw_filtered': ('arado_ar_196', 'arctic_convoy', 'ki46_dinah_iii', 'lurking_danger',
                      'marder_iii_h', 'second_chance', 'tupolev_tu2', 'usaaf_spitfire_ix',
                      'yak_9'),
    'develop_named': ('151st_infantry_regiment', '41st_infantry_regiment',
                      '740th_rifle_regiment', '92_infantry_regiment', 'hampshire_regiment',
                      'tropic_lightning_vet'),
}

# 相似但语义不同的**真实牌文**：对应模板必须不命中（拒绝也要有据可查）
REFUSED = (
    ('random_add_to_hand', 'agency_africa', '敌方明牌＋复制：需要隐藏信息与复制语义'),
    ('random_add_to_hand', 'experimental_flight', '精英单位：卡池没有该字段'),
    ('random_add_to_hand', 'cyclone_division_vet', '尾句"使其获得闪击"未建模'),
    ('random_add_to_hand', 'spy_ring', '"研发"不是本层可判定的类别'),
    ('random_add_to_hand', 'pzl_37_o', '"流亡牌"需要 exile 语义（本层未核实）'),
    ('random_add_to_hand', 'allied_research_effort', '抉择：整段由 choice 接管'),
    ('random_add_to_support', 'kokuras_sword', '尾句"使其获得此效果"未建模'),
    ('random_add_to_support', 'atlantic_convoy', '同一效果同时加入阵线与手牌'),
    ('random_add_to_support', 'partnership', '精英单位：卡池没有该字段'),
    ('random_add_to_support', 'mass_deployment', '"总花费等同于指挥点槽数"未建模'),
    ('random_add_to_support', 'mountain_offensive', '花费为 1，2 和 3 并列'),
    ('draw_filtered', 'mobilization', '尾句"回合结束时弃掉"未建模'),
    ('draw_filtered', 'parade', '尾句"将 1 张复制加入手牌"未建模'),
    ('draw_filtered', 'gathering_storm', '兵种并列（步兵，坦克，炮兵和战斗机）'),
    ('draw_filtered', 'usaaf', '两个并列子句（1 张美国轰炸机和 1 张美国战斗机）'),
    ('draw_filtered', 'sunderland_mk_v', '"海军牌"不是本层可判定的类别'),
    ('draw_filtered', 'resourcefulness', '"突击队"不是本层可判定的类别'),
    ('draw_filtered', 'defend_the_nation', '"抽取"是另一个关键词且带洗切'),
    ('draw_filtered', 'colonial_dreams', '主体是别人（手牌中单位数最多的玩家）'),
    ('develop_named', 'bpf', '尾句"开发 1 张英国海军牌"未建模'),
    ('develop_named', '15_aufklrung', '按类别开发：池需要 tools/mvp/derive.py 的规则'),
    ('develop_named', 'retribution_g', '开发 2 张，且池只有 1 张'),
    ('develop_named', 'outrage', '单个具名，没有"从…中"的池'),
)

# 历史模板必须继续赢（本层不得抢走已有语义）
HISTORICAL_OWNS = (
    ('抽 1 张牌。', 'draw'),
    ('抽 1 张“水户联队”。', 'draw_named'),
    ('亡计：将 1 张“铁锤”加入手中。', 'add_named_to_hand'),
    ('亡计：将 2 个“步兵第 16 团”加入支援阵线。', 'add_named_to_support'),
)


class CompileTests(unittest.TestCase):
    """编译层：真实牌文正例、逐牌冻结命中、相似反例、与历史模板的边界。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _hits(self, template):
        found = []
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id).get('effect') or ''
            if not text.strip():
                continue
            if any(item['name'] == template for item in effect_lang.compile_all(text)):
                found.append(card_id)
        return set(found)

    def test_every_template_has_real_card_positives(self):
        """每条模板的正例都必须是**真实牌文**（从卡池按卡号取原文）。"""
        for template, card_ids in PINNED_HITS.items():
            self.assertTrue(card_ids, '%s 没有正例' % template)
            for card_id in card_ids:
                text = self.facts.get(card_id)['effect']
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertIn(template, names,
                              '%s 未命中 %s：%s' % (template, card_id, text))

    def test_hit_sets_are_pinned(self):
        """逐牌命中清单＝冻结值；变化必须显式改这里（本层不得悄悄扩面）。"""
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                self.assertEqual(self._hits(template), set(card_ids))

    def test_similar_real_texts_are_refused(self):
        for template, card_id, why in REFUSED:
            with self.subTest(card_id=card_id, template=template):
                text = self.facts.get(card_id)['effect']
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertNotIn(template, names, '%s（%s）被误命中：%s' % (card_id, why, text))

    def test_tail_clause_rule_rejects_real_unmodeled_tails(self):
        """带未建模尾句的真实牌文一律不命中本层（不半编译）；牌文从卡池读，不手抄。"""
        for card_id, tail in (('mobilization', '回合结束时弃掉'),
                              ('kokuras_sword', '使其获得此效果'),
                              ('bpf', '开发 1 张英国海军牌')):
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect']
                self.assertIn(tail, text, '%s 的未建模尾句不见了：%s' % (card_id, text))
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertFalse(set(names) & set(NEW_TEMPLATES), names)

    def test_historical_templates_keep_winning(self):
        for text, expected in HISTORICAL_OWNS:
            with self.subTest(text=text):
                compiled = effect_lang.compile_effect(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], expected, text)

    def test_foreign_subject_draw_is_refused(self):
        """抽牌主体是别人的写法不得按本方检索（合成句：卡池无同形真实牌文）。"""
        self.assertIsNone(effect_lang.compile_effect('敌方抽 1 张单位。'))
        self.assertIsNone(effect_lang.compile_effect('双方抽 2 张单位。'))

    def test_new_templates_rank_after_every_historical_template(self):
        """层声明只把自己排在后面：历史 PRIORITY 前缀逐项不变（逐卡选中模板才不变）。"""
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        last_historical = len(historical) - 1
        for name in NEW_TEMPLATES:
            self.assertIn(name, order)
            self.assertGreater(order.index(name), last_historical, name)
        extra = effect_registry.state()['priority_extra']
        self.assertEqual(len(extra), len(set(extra)), 'priority_extra 不得重复')
        for name in NEW_TEMPLATES:
            self.assertIn(name, extra)

    def test_pool_card_ids_are_not_hardcoded_in_the_layer(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                self.assertNotIn(card_id, source, '池筛选不得硬编码卡号：%s' % card_id)

    def test_develop_pool_equals_the_names_written_on_the_card(self):
        """具名开发池＝牌文点名的卡；有官方 can_create 记录的必须与它一致。"""
        for card_id in PINNED_HITS['develop_named']:
            text = self.facts.get(card_id)['effect']
            names = re.findall(r'[“"]([^”"]+)[”"]', text)
            quoted = []
            for name in names:
                ids = [cid for cid, raw in self.facts.catalog.cards.items()
                       if raw.get('name') == name]
                self.assertEqual(len(ids), 1, '%s 的“%s”在卡池里不唯一' % (card_id, name))
                quoted.append(ids[0])
            self.assertEqual(len(quoted), 3, text)
            recorded = self.facts.catalog.cards[card_id].get('can_create') or []
            if recorded:
                self.assertEqual(set(recorded), set(quoted),
                                 '%s：牌文点名与官方 can_create 不一致' % card_id)


class GenerateExecutionTests(unittest.TestCase):
    """执行层：随机走注入 rng、池来自真实卡池、手牌上限、阵线满员。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec=None, seed=None):
        gs = build_state(self.facts, spec or {'self': {'cp': 20}})
        actions = Actions(gs, {})
        if seed is not None:
            actions.rng = Rng(seed)
        return gs, actions

    def _compile(self, card_id):
        text = self.facts.get(card_id)['effect']
        compiled = effect_lang.compile_effect(text)
        self.assertIsNotNone(compiled, text)
        self.assertIn(compiled['name'], NEW_TEMPLATES, text)
        return compiled

    def _pool(self, faction=None, types=None, cost_le=None, cost_eq=None):
        out = []
        for card_id, raw in self.facts.catalog.cards.items():
            if not raw.get('collectible'):
                continue
            card = self.facts.get(card_id)
            if faction and card['faction'] != faction:
                continue
            if types and card['type'] not in types:
                continue
            cost = card['cost']
            if cost_le is not None and not (type(cost) is int and cost <= cost_le):
                continue
            if cost_eq is not None and cost != cost_eq:
                continue
            out.append(card_id)
        return sorted(out)

    def test_random_add_to_hand_pool_is_the_real_catalog(self):
        compiled = self._compile('13th_rifle_regiment')
        expected = self._pool(faction='Soviet', types=effects_generate.TYPE_WORDS['步兵'])
        self.assertTrue(expected)
        gs, actions = self._actions(seed=7)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['pool_size'], len(expected))
        self.assertEqual(result['rng'], 'injected')
        self.assertEqual(actions.rng.calls, 1)
        self.assertEqual(len(result['added']), 1)
        added = gs.players['self'].hand[0]
        self.assertIn(added.card_id, expected)
        self.assertEqual(added.zone, 'hand')
        self.assertIn('collectible', result['assumption'])

    def test_random_add_to_hand_is_replayable_with_the_same_seed(self):
        compiled = self._compile('13th_rifle_regiment')
        picks = []
        for _ in range(2):
            gs, actions = self._actions(seed=11)
            compiled['run'](actions, 'self')
            picks.append(gs.players['self'].hand[0].card_id)
        self.assertEqual(picks[0], picks[1], '同一 seed 必须可复现')

    def test_cost_limit_filter_is_enforced(self):
        compiled = self._compile('ki27_nate')
        expected = self._pool(faction='Japan', types=effects_generate.UNIT_TYPES, cost_le=1)
        self.assertTrue(expected)
        gs, actions = self._actions(seed=3)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['pool_size'], len(expected))
        for inst in gs.players['self'].hand:
            card = self.facts.get(inst.card_id)
            self.assertEqual(card['faction'], 'Japan')
            self.assertLessEqual(card['cost'], 1)

    def test_without_injected_rng_takes_the_first_and_says_so(self):
        compiled = self._compile('13th_rifle_regiment')
        expected = self._pool(faction='Soviet', types=effects_generate.TYPE_WORDS['步兵'])
        gs, actions = self._actions()
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertIn('not_injected', result['rng'])
        self.assertEqual(gs.players['self'].hand[0].card_id, expected[0])

    def test_empty_pool_is_reported_not_invented(self):
        """池为空的组合必须如实拒绝（组合从卡池实测选出，不写死卡号）。"""
        target = None
        for zh_faction, faction in effects_generate.FACTION_WORDS.items():
            for zh_type, types in effects_generate.TYPE_WORDS.items():
                if not self._pool(faction=faction, types=types):
                    target = (zh_faction, zh_type)
                    break
            if target:
                break
        self.assertIsNotNone(target, '卡池里居然每个阵营×兵种都有卡')
        text = '亡计：随机将 1 张%s%s加入手牌。' % target
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], 'random_add_to_hand', text)
        gs, actions = self._actions(seed=1)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertEqual(result['pool_size'], 0)
        self.assertIn('卡池里没有', result['reason'])
        self.assertEqual(gs.players['self'].hand, [])

    def test_hand_limit_of_nine_is_honoured(self):
        compiled = self._compile('13th_rifle_regiment')
        gs, actions = self._actions({'self': {'hand': [('mito_regiment', 9)]}}, seed=5)
        before = list(gs.players['self'].hand)
        result = compiled['run'](actions, 'self')
        self.assertEqual(len(gs.players['self'].hand), HAND_LIMIT.value)
        self.assertEqual(gs.players['self'].hand, before, '满了不得改动手牌')
        self.assertEqual(result['added'], [])
        self.assertEqual(result['not_added'], 1)

    def test_random_add_to_support_places_real_instance(self):
        compiled = self._compile('c47_skytrain')
        expected = self._pool(faction='USA', types=effects_generate.TYPE_WORDS['步兵'],
                              cost_eq=1)
        self.assertTrue(expected)
        gs, actions = self._actions(seed=2)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['pool_size'], len(expected))
        placed = [inst for inst in gs.players['self'].support if inst is not None]
        self.assertEqual(len(placed), 1)
        self.assertIn(placed[0].card_id, expected)
        self.assertEqual(placed[0].zone, 'support')
        self.assertEqual(gs.players['self'].hand, [], '加入阵线不该顺手进手牌')

    def test_random_add_to_support_reports_full_lane(self):
        compiled = self._compile('c47_skytrain')
        gs, actions = self._actions({'self': {'support': ['mito_regiment'] * 4}}, seed=2)
        before = list(gs.players['self'].support)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['not_added'], 1)
        self.assertEqual(result['placed'], [])
        self.assertEqual(gs.players['self'].support, before, '满员时不得改动阵线')


class DrawFilteredTests(unittest.TestCase):
    """定向抽牌：只检索本方牌库、按限定取牌、缺牌与满手如实拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, {})

    def _run(self, card_id, spec, side='self'):
        text = self.facts.get(card_id)['effect']
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], 'draw_filtered', text)
        gs, actions = self._actions(spec)
        return gs, actions, compiled['run'](actions, side)

    def test_searches_own_deck_only(self):
        spec = {'self': {'cp': 10, 'deck': ['mito_regiment', 'usaaf_spitfire_ix',
                                            'arctic_convoy']},
                'opp': {'deck': ['usaaf_spitfire_ix']}}
        gs, actions, result = self._run('usaaf_spitfire_ix', spec)
        self.assertTrue(result['ok'], result)
        self.assertEqual([inst.card_id for inst in gs.players['self'].hand],
                         ['usaaf_spitfire_ix'])
        self.assertEqual([inst.card_id for inst in gs.players['self'].deck],
                         ['mito_regiment', 'arctic_convoy'])
        self.assertEqual([inst.card_id for inst in gs.players['opp'].deck],
                         ['usaaf_spitfire_ix'], '不得碰对手牌库')

    def test_cost_and_count_filter_are_enforced(self):
        """'抽 2 张花费为 1 的单位'：只取满足限定的牌，且按牌库顺序。"""
        cost_one = [cid for cid in self.facts.catalog.cards
                    if self.facts.get(cid)['type'] in effects_generate.UNIT_TYPES
                    and self.facts.get(cid)['cost'] == 1][:2]
        cost_two = [cid for cid in self.facts.catalog.cards
                    if self.facts.get(cid)['type'] in effects_generate.UNIT_TYPES
                    and self.facts.get(cid)['cost'] == 2][:1]
        self.assertEqual(len(cost_one), 2)
        self.assertEqual(len(cost_two), 1)
        deck = [cost_two[0], cost_one[0], cost_one[1]]
        spec = {'self': {'cp': 10, 'deck': deck}}
        gs, actions, result = self._run('ki46_dinah_iii', spec)
        self.assertTrue(result['ok'], result)
        self.assertEqual([inst.card_id for inst in gs.players['self'].hand], cost_one)
        self.assertEqual([inst.card_id for inst in gs.players['self'].deck], cost_two)

    def test_missing_card_is_reported_and_deck_untouched(self):
        compiled = effect_lang.compile_effect(self.facts.get('usaaf_spitfire_ix')['effect'])
        spec = {'self': {'cp': 10, 'deck': ['mito_regiment']}}
        gs, actions = self._actions(spec)
        before = list(gs.players['self'].deck)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('牌库里没有', result['reason'])
        self.assertEqual(gs.players['self'].deck, before)
        self.assertEqual(gs.players['self'].hand, [])

    def test_full_hand_is_reported_without_moving_cards(self):
        compiled = effect_lang.compile_effect(self.facts.get('usaaf_spitfire_ix')['effect'])
        spec = {'self': {'cp': 10, 'hand': [('mito_regiment', 9)],
                         'deck': ['usaaf_spitfire_ix']}}
        gs, actions = self._actions(spec)
        deck_before = list(gs.players['self'].deck)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], '手牌已满')
        self.assertEqual(gs.players['self'].deck, deck_before)
        self.assertEqual(len(gs.players['self'].hand), HAND_LIMIT.value)

    def test_plain_draw_stays_with_the_historical_template(self):
        self.assertEqual(effect_lang.compile_effect('抽 1 张牌。')['name'], 'draw')
        names = [item['name'] for item in effect_lang.compile_all('抽 1 张牌。')]
        self.assertNotIn('draw_filtered', names)


class DevelopNamedTests(unittest.TestCase):
    """具名开发：池＝牌文点名的卡，必须显式选择，候选可原样传回不漂移。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec=None, seed=None):
        gs = build_state(self.facts, spec or {'self': {'cp': 20}})
        actions = Actions(gs, {})
        if seed is not None:
            actions.rng = Rng(seed)
        return gs, actions

    def _compiled(self, card_id='151st_infantry_regiment'):
        text = self.facts.get(card_id)['effect']
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], 'develop_named', text)
        self.assertTrue(compiled['requires_choice'])
        return compiled

    def _named_pool(self, card_id='151st_infantry_regiment'):
        text = self.facts.get(card_id)['effect']
        pool = []
        for name in re.findall(r'[“"]([^”"]+)[”"]', text):
            pool.extend(cid for cid, raw in self.facts.catalog.cards.items()
                        if raw.get('name') == name)
        return pool

    def test_requires_explicit_choice_and_offers_the_named_pool(self):
        compiled = self._compiled()
        gs, actions = self._actions(seed=5)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('必须显式选择', result['reason'])
        self.assertEqual(sorted(result['options']), sorted(self._named_pool()))
        self.assertEqual(result['pool_size'], 3)
        self.assertEqual(gs.players['self'].hand, [], '没有选择就不得加入手牌')

    def test_choice_adds_the_selected_card(self):
        compiled = self._compiled('740th_rifle_regiment')
        gs, actions = self._actions(seed=5)
        preview = compiled['run'](actions, 'self')
        calls_after_preview = actions.rng.calls
        chosen = preview['options'][1]
        result = compiled['run'](actions, 'self', choice=1, options=preview['options'])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['developed'], chosen)
        self.assertEqual(actions.rng.calls, calls_after_preview,
                         '传回 options 后不得再消耗一次 rng')
        self.assertEqual([inst.card_id for inst in gs.players['self'].hand], [chosen])

    def test_same_seed_gives_the_same_options(self):
        compiled = self._compiled()
        options = []
        for _ in range(2):
            gs, actions = self._actions(seed=9)
            options.append(compiled['run'](actions, 'self')['options'])
        self.assertEqual(options[0], options[1])

    def test_invalid_choice_is_refused(self):
        compiled = self._compiled()
        for bad in (None, 3, -1, '1', 1.0):
            with self.subTest(choice=bad):
                gs, actions = self._actions(seed=5)
                result = compiled['run'](actions, 'self', choice=bad)
                self.assertFalse(result['ok'], bad)
                self.assertEqual(gs.players['self'].hand, [])

    def test_hand_limit_blocks_development(self):
        compiled = self._compiled()
        gs, actions = self._actions({'self': {'hand': [('mito_regiment', 9)]}}, seed=5)
        before = list(gs.players['self'].hand)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], '手牌已满')
        self.assertEqual(gs.players['self'].hand, before)

    def test_missing_named_cards_are_reported_not_invented(self):
        text = '部署：从“不存在甲”、“不存在乙”和“不存在丙”中开发 1 张。'
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], 'develop_named', text)
        gs, actions = self._actions(seed=5)
        result = compiled['run'](actions, 'self', choice=0)
        self.assertFalse(result['ok'])
        self.assertIn('卡池里没有', result['reason'])
        self.assertEqual(gs.players['self'].hand, [])

    def test_develop_count_other_than_one_is_refused(self):
        """多次开发、单个具名、按类别开发都不走本模板（形状与依据不足）。"""
        cases = ('部署：从“铁锤”、“爆破”和“计划”中开发 2 张。',
                 '部署：从“铁锤”中开发 1 张。',
                 '部署：开发 1 张德国反制。')
        for text in cases:
            with self.subTest(text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertNotIn('develop_named', names, text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
