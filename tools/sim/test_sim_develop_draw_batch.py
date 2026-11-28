"""`effects_develop_draw_batch` 的正反用例（ITEM-0091「开发／限定抽取」族批）。

证明：
  ①6 张真实牌编译到本层模板（3 张在 `analysis.json` 的「开发/限定抽取」族；
    另 3 张牌文形状属本批、但被分析器分到别的族，见 `CONNECTED` 里逐卡的族标注）；
  ②正例——**真的改了状态**：开发（选了才加、且加的是该筛选池的卡）／精英加入支援阵线
    （落在 `player.support` 且是 USA＋Elite）／分别加入两处（支援阵线 1 张＋手牌 1 张，
    都是 USA 且花费 ≤3）／多限定抽取（牌库按类型各减 1、手牌按类型各加 1）；
  ③同种子可复现（裁定 R2）；
  ④反例——说不清的写法一律不命中：海军（R22 是卡名前缀、无卡池字段）／特种（R26 是 id 名单）／
    流亡（触发器未建模）／研发／主国／明牌复制／中型或重型／多子句／条件从句前缀／N≠1；
  ⑤整句预检：牌库张数或手牌空位不足时**一张都不移动**。

运行：`python -X utf8 tools/sim/test_sim_develop_draw_batch.py`（unittest，零 skip）
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions                                  # noqa: E402
from triggers import RuleRegistry                            # noqa: E402
from effect_lang import compile_all, compile_effect, mask_trigger_clauses  # noqa: E402
from facts import CardFacts, HAND, SUPPORT                   # noqa: E402
from randomness import Rng                                   # noqa: E402
from scenario import build_state                             # noqa: E402

import effects_develop_draw_batch                            # noqa: E402,F401  本层模块（幂等）

MINE = ('develop_pool', 'random_add_elite_to_hand', 'random_add_elite_to_support',
        'random_add_split_destinations', 'draw_filtered_multi')

# 接通清单：卡号 → (模板名, analysis.json 里的族)
CONNECTED = {
    '15_aufklrung': ('develop_pool', '开发/限定抽取'),
    'ingenuity': ('develop_pool', '开发/限定抽取'),
    'atlantic_convoy': ('random_add_split_destinations', '开发/限定抽取'),
    'partnership': ('random_add_elite_to_support', '数值缩放/计数/区间'),
    'gathering_storm': ('draw_filtered_multi', '战斗/交战'),
    'usaaf': ('draw_filtered_multi', '战斗/交战'),
}
# 判不出而**拒绝**的真实牌（族内缺口；理由见模块 docstring 与报告）
REFUSED_CARDS = ('betasom', 'spy_ring', 'baker_street_irregulars', 'pilot_escape',
                 'the_rock_of_gibraltar', 'atlantic_command', 'air_land_sea', 'pzl_37_o',
                 'agency_africa', 'resourcefulness', 'mobilization', 'parade', 'seac',
                 'experimental_flight', 'mass_deployment', 'mountain_offensive')
REFUSED_TEXTS = (
    '开发 1 张海军牌。',
    '开发 1 张英国特种单位。',
    '开发 1 张波兰流亡牌。',
    '开发 1 张研发。',
    '开发 1 张主国空军。',
    '开发 1 张德国中型或重型坦克。',
    '开发 2 张德国反制。',
    '开发 1 张德国反制。抽 1 张牌。',
    '若是海军，开发 1 张德国反制。',
    '若剩余指挥点数不小于 5，开发 1 张德国反制。',
    '随机将 1 张海军牌加入手牌。',
    '随机将 1 张美国单位加入手牌。',
    '分别随机将 1 个美国单位加入手牌和手牌。',
    '抽 1 张海军牌。',
    '抽 1 张构筑之外的牌。将 1 张复制加入手中。',
    '抽 1 张单位。回合结束时弃掉。',
)


def _first_card(facts, predicate):
    for card_id in sorted(facts.catalog.cards):
        card = facts.get(card_id)
        row = facts.catalog.cards[card_id]
        if row.get('collectible') and card and predicate(card, row):
            return card_id
    raise AssertionError('卡池里找不到满足条件的卡')


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_connected_cards_compile_to_the_batch_templates(self):
        for card_id, (template, family) in CONNECTED.items():
            with self.subTest(card_id=card_id, family=family):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])
                self.assertTrue(compiled.get('assumption'), '每条模板都要带未核实口径')
                self.assertFalse(compiled.get('partial'), '这些句子触发已知，不该是 partial')

    def test_masked_form_still_hits(self):
        """掩码形态（句首触发从句换成〇）必须同样命中，否则命中会被编译层丢弃。"""
        for card_id in CONNECTED:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                masked = mask_trigger_clauses(entry['effect'].strip())
                names = [item['name'] for item in compile_all(masked)]
                self.assertIn(CONNECTED[card_id][0], names, masked)

    def test_refused_real_cards_do_not_hit_my_templates(self):
        for card_id in REFUSED_CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                names = [item['name'] for item in compile_all(entry['effect'].strip())]
                self.assertFalse([name for name in names if name in MINE],
                                 '%s：%s -> %s' % (card_id, entry['effect'], names))

    def test_refused_synthetic_wording_does_not_hit_my_templates(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertFalse([name for name in names if name in MINE],
                                 '%s -> %s' % (text, names))

    def test_condition_lead_is_rejected_even_though_masked_form_matches(self):
        """条件从句前缀必须整条拒绝：掩码只替换从句正文、保留逗号，放行就会当无条件执行。"""
        # ① 条件从句不以「时/后」收尾：模板正则本身就不认这个子句头
        plain = '若剩余指挥点数不小于 5，开发 1 张德国反制。'
        self.assertNotIn('develop_pool', [item['name'] for item in compile_all(plain)])
        self.assertIsNone(effects_develop_draw_batch._DEVELOP_RE.search(plain))
        # ② 条件从句以「时」收尾：正则认，必须由 `_lead_ok` 在**原文**那次调用拦下
        text = '若本单位在支援阵线时，开发 1 张德国反制。'
        self.assertNotIn('develop_pool', [item['name'] for item in compile_all(text)])
        original = effects_develop_draw_batch._DEVELOP_RE.search(text)
        self.assertIsNotNone(original, '夹具前提：原文能匹配模板正则')
        self.assertFalse(effects_develop_draw_batch._lead_ok(original), '原文的条件从句前缀必须被拦下')
        masked = mask_trigger_clauses(text)
        self.assertNotEqual(masked, text, '夹具前提：该句确实带条件从句')
        masked_match = effects_develop_draw_batch._DEVELOP_RE.search(masked)
        self.assertIsNotNone(masked_match, '夹具前提：掩码形态本身能匹配模板正则')
        self.assertTrue(effects_develop_draw_batch._lead_ok(masked_match),
                        '掩码形态已看不出「若」——这正是必须由**原文**那次调用拦下的原因')
        # ③ 同样的子句头换成**触发**从句（以「时」收尾、不是条件）则放行
        self.assertIn('develop_pool', [item['name'] for item in
                                       compile_all('敌方单位部署时，开发 1 张德国反制。')])

    def test_elite_pair_only_handles_the_elite_dimension(self):
        """「精英」是本层唯一与 effects_generate 不相交的维度：非精英写法必须让给它。"""
        names = [item['name'] for item in compile_all('随机将 1 张美国单位加入手牌。')]
        self.assertIn('random_add_to_hand', names)
        self.assertNotIn('random_add_elite_to_hand', names)
        names = [item['name'] for item in compile_all('随机将 1 张美国精英单位加入手牌。')]
        self.assertIn('random_add_elite_to_hand', names)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec=None, seed=7):
        gs = build_state(self.facts, spec or {'self': {'cp': 20, 'deck': ['mito_regiment']},
                                              'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(seed)
        return gs, actions

    def _plan(self, card_id):
        entry = self.facts.get(card_id)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def _row(self, card_id):
        return self.facts.catalog.cards[card_id]

    # ── 层约定（注册表契约）──────────────────────────────────
    def test_template_contract_keys_and_run_signature(self):
        """层约定：返回 dict 必须带 name／run／requires_target／assumption；
        `run` 必须吃**位置参数** target 与多余关键字（多个执行器按位置传 target）。"""
        import effect_registry
        samples = {
            'develop_pool': '开发 1 张德国反制。',
            'random_add_elite_to_hand': '随机将 1 张美国精英单位加入手牌。',
            'random_add_elite_to_support': '随机将 1 张美国精英单位加入支援阵线。',
            'random_add_split_destinations': '分别随机将 1 个美国单位加入手牌和支援阵线。',
            'draw_filtered_multi': '抽 1 张美国轰炸机和 1 张美国战斗机。',
        }
        self.assertEqual(set(samples), set(MINE), '契约测试必须覆盖本层每条模板')
        for name, text in samples.items():
            with self.subTest(template=name):
                compiled = effect_registry.BY_NAME[name](None, None, text, None)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], name)
                for key in ('name', 'run', 'requires_target', 'assumption'):
                    self.assertIn(key, compiled, name)
                gs, actions = self._setup()
                # 位置参数 target＝None ＋ 多个多余关键字都必须能吃下（不抛异常）
                result = compiled['run'](actions, 'self', None, unexpected_kwarg=1)
                self.assertIn('ok', result, name)
                self.assertTrue(compiled['assumption'], name)

    # ── 开发（筛选词池）───────────────────────────────────────
    def test_develop_pool_refuses_without_choice_and_changes_nothing(self):
        gs, actions = self._setup()
        hand_before = len(gs.players['self'].hand)
        result = self._plan('15_aufklrung')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertEqual(len(result['options']), 3)
        self.assertEqual(len(gs.players['self'].hand), hand_before)
        for option in result['options']:
            self.assertEqual(self.facts.get(option)['type'], 'countermeasure')
            self.assertEqual(self.facts.get(option)['faction'], 'Germany')

    def test_develop_pool_with_choice_adds_a_german_countermeasure(self):
        gs, actions = self._setup()
        plan = self._plan('15_aufklrung')
        options = plan['run'](actions, 'self')['options']
        result = plan['run'](actions, 'self', choice=2, options=options)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['developed'], options[2])
        self.assertEqual(gs.players['self'].hand[-1].card_id, options[2])
        self.assertEqual(gs.players['self'].hand[-1].zone, HAND)
        self.assertEqual(self.facts.get(options[2])['faction'], 'Germany')
        self.assertEqual(self.facts.get(options[2])['type'], 'countermeasure')
        self.assertEqual(result['pool_size'], len([cid for cid, row in
                                                   self.facts.catalog.cards.items()
                                                   if row.get('faction') == 'Germany'
                                                   and row.get('type') == 'countermeasure'
                                                   and row.get('collectible')]))

    def test_develop_pool_options_are_reproducible_with_the_same_seed(self):
        seen = []
        for _ in range(2):
            _, actions = self._setup(seed=11)
            seen.append(list(self._plan('ingenuity')['run'](actions, 'self')['options']))
        self.assertEqual(seen[0], seen[1], '同种子必须给出同一候选顺序（裁定 R2）')

    def test_ingenuity_pool_is_a_british_or_us_bomber(self):
        gs, actions = self._setup()
        plan = self._plan('ingenuity')
        result = plan['run'](actions, 'self')
        self.assertEqual(len(result['options']), 3)
        for option in result['options']:
            self.assertEqual(self.facts.get(option)['type'], 'bomber')
            self.assertIn(self.facts.get(option)['faction'], ('Britain', 'USA'))
        picked = plan['run'](actions, 'self', choice=0, options=result['options'])
        self.assertTrue(picked['ok'], picked)
        self.assertEqual(gs.players['self'].hand[-1].card_id, result['options'][0])
        self.assertEqual(self.facts.get(result['options'][0])['type'], 'bomber')

    def test_develop_pool_refuses_when_hand_is_full(self):
        hand = [_first_card(self.facts, lambda card, row: True)] * 9
        gs, actions = self._setup({'self': {'cp': 20, 'hand': hand, 'deck': []}, 'opp': {}})
        result = self._plan('15_aufklrung')['run'](actions, 'self', choice=0,
                                                  options=['lightning_strike'])
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], '手牌已满')
        self.assertEqual(len(gs.players['self'].hand), 9)

    def test_out_of_range_choice_is_refused(self):
        gs, actions = self._setup()
        plan = self._plan('ingenuity')
        options = plan['run'](actions, 'self')['options']
        result = plan['run'](actions, 'self', choice=len(options), options=options)
        self.assertFalse(result['ok'])
        self.assertIn('必须显式选择', result['reason'])

    # ── 精英随机加入支援阵线 ─────────────────────────────────
    def test_elite_support_places_a_usa_elite_unit(self):
        gs, actions = self._setup()
        result = self._plan('partnership')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['placed']), 1)
        inst = gs.players['self'].support[0]
        self.assertIsNotNone(inst)
        self.assertEqual(inst.zone, SUPPORT)
        self.assertEqual(self._row(inst.card_id).get('faction'), 'USA')
        self.assertEqual(self._row(inst.card_id).get('rarity'), 'Elite')
        self.assertIs(gs.players['self'].support[0], inst)
        self.assertEqual(gs.players['self'].free_slots(SUPPORT), 3)

    def test_elite_hand_pair_adds_a_usa_elite_unit(self):
        gs, actions = self._setup()
        plan = compile_effect('随机将 1 张美国精英单位加入手牌。')
        self.assertEqual(plan['name'], 'random_add_elite_to_hand')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['added']), 1)
        card_id = gs.players['self'].hand[-1].card_id
        self.assertEqual(self._row(card_id).get('faction'), 'USA')
        self.assertEqual(self._row(card_id).get('rarity'), 'Elite')

    def test_elite_support_is_reproducible_with_the_same_seed(self):
        seen = []
        for _ in range(2):
            gs, actions = self._setup(seed=5)
            self._plan('partnership')['run'](actions, 'self')
            seen.append(gs.players['self'].support[0].card_id)
        self.assertEqual(seen[0], seen[1])

    # ── 分别加入两处 ────────────────────────────────────────
    def test_split_destinations_puts_one_on_support_and_one_in_hand(self):
        gs, actions = self._setup()
        result = self._plan('atlantic_convoy')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['support']), 1)
        self.assertEqual(len(result['hand']), 1)
        self.assertEqual(len(gs.players['self'].hand), 1)
        placed = gs.players['self'].support[0]
        self.assertIsNotNone(placed)
        for card_id in (placed.card_id, gs.players['self'].hand[0].card_id):
            card = self.facts.get(card_id)
            self.assertEqual(card['faction'], 'USA')
            self.assertIn(card['type'], ('infantry', 'tank', 'artillery', 'fighter', 'bomber'))
            self.assertTrue(type(card['cost']) is int and card['cost'] <= 3, card)

    def test_split_destinations_is_reproducible_with_the_same_seed(self):
        seen = []
        for _ in range(2):
            gs, actions = self._setup(seed=3)
            self._plan('atlantic_convoy')['run'](actions, 'self')
            seen.append((gs.players['self'].support[0].card_id,
                         gs.players['self'].hand[0].card_id))
        self.assertEqual(seen[0], seen[1])

    # ── 多限定抽取 ──────────────────────────────────────────
    def _deck_of_types(self, types, extra=None):
        out = [_first_card(self.facts, lambda card, row, want=want: card['type'] == want)
               for want in types]
        payload = list(out)
        if extra:
            payload.append(extra)
        return out, payload

    def test_draw_filtered_multi_draws_one_of_each_listed_type(self):
        types = ('infantry', 'tank', 'artillery', 'fighter')
        wanted, deck = self._deck_of_types(types, extra='mito_regiment')
        gs, actions = self._setup({'self': {'cp': 20, 'deck': deck}, 'opp': {}})
        deck_before = len(gs.players['self'].deck)
        result = self._plan('gathering_storm')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['drawn']), 4)
        self.assertEqual(len(gs.players['self'].hand), 4)
        self.assertEqual(len(gs.players['self'].deck), deck_before - 4)
        self.assertEqual(sorted(self.facts.get(i.card_id)['type']
                                for i in gs.players['self'].hand), sorted(types))
        self.assertEqual(sorted(i.card_id for i in gs.players['self'].hand), sorted(wanted))

    def test_draw_filtered_multi_refuses_when_a_type_is_missing(self):
        _, deck = self._deck_of_types(('infantry', 'tank', 'fighter'))
        gs, actions = self._setup({'self': {'cp': 20, 'deck': deck}, 'opp': {}})
        deck_before = [inst.card_id for inst in gs.players['self'].deck]
        result = self._plan('gathering_storm')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('炮兵', result['reason'])
        self.assertEqual([inst.card_id for inst in gs.players['self'].deck], deck_before)
        self.assertEqual(len(gs.players['self'].hand), 0)

    def test_draw_filtered_multi_draws_both_filters_of_usaaf(self):
        bomber = _first_card(self.facts, lambda card, row: card['type'] == 'bomber'
                             and card['faction'] == 'USA')
        fighter = _first_card(self.facts, lambda card, row: card['type'] == 'fighter'
                              and card['faction'] == 'USA')
        gs, actions = self._setup({'self': {'cp': 20, 'deck': [bomber, fighter, 'mito_regiment']},
                                   'opp': {}})
        result = self._plan('usaaf')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(sorted(i.card_id for i in gs.players['self'].hand),
                         sorted([bomber, fighter]))
        self.assertEqual(len(gs.players['self'].deck), 1)

    def test_draw_filtered_multi_requires_the_faction_not_only_the_type(self):
        german_bomber = _first_card(self.facts, lambda card, row: card['type'] == 'bomber'
                                    and card['faction'] == 'Germany')
        fighter = _first_card(self.facts, lambda card, row: card['type'] == 'fighter'
                              and card['faction'] == 'USA')
        gs, actions = self._setup({'self': {'cp': 20, 'deck': [german_bomber, fighter]}, 'opp': {}})
        result = self._plan('usaaf')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), 0)

    def test_draw_filtered_multi_refuses_when_hand_cannot_take_all(self):
        types = ('infantry', 'tank', 'artillery', 'fighter')
        _, deck = self._deck_of_types(types)
        filler = _first_card(self.facts, lambda card, row: True)
        gs, actions = self._setup({'self': {'cp': 20, 'hand': [filler] * 6, 'deck': deck},
                                   'opp': {}})
        result = self._plan('gathering_storm')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertEqual(result['reason'], '手牌已满')
        self.assertEqual(len(gs.players['self'].hand), 6)
        self.assertEqual(len(gs.players['self'].deck), 4)

    def test_single_filter_draw_still_belongs_to_effects_generate(self):
        """单限定抽取不与 effects_generate.draw_filtered 抢同一张牌。"""
        names = [item['name'] for item in compile_all('抽 2 张单位。')]
        self.assertIn('draw_filtered', names)
        self.assertNotIn('draw_filtered_multi', names)


if __name__ == '__main__':
    unittest.main(verbosity=2)
