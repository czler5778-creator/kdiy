"""`effects_develop_draw_batch2` 的正反用例（ITEM-0091「开发／限定抽取」族余量批）。

证明：
  ①5 张真实牌编译到本层模板（`fw_190_jagdbomber`／`cobelligerents` 属「开发/限定抽取」族，
    另 3 张同批形状、族标注为别的族，逐卡在 CONNECTED 里注明）；
  ②正例——**真的改了状态**：限定目标返回其所有者手牌（离场＋入手）／接管后洗入本人牌库
    （owner 改写＋牌库 +1＋洗切）／数个具名填满支援阵线（卡号=剑鱼 Mk I、张数=剩余格数）／
    量词加宽的具名加入（卡号=游击队员）／回合结束激活手牌反制（counter_activated=True＋扣费）；
  ③同种子可复现（裁定 R2）－随机洗入的牌序、随机选中的反制；
  ④反例——历史形状仍归历史模板（「将 1 个敌方单位返回手牌」→ bounce_to_hand）、
    无筛选依据／多子句／条件前缀／N≠1／缺归属词一律不命中或如实拒绝、零改动；
  ⑤派发契约：`activate_random_hand_counter` 声明 `needs_turn_end_hook=True`／`trigger_side='self'`，
    并由 `turn_flow.TurnFlow.end` ④ 段真的执行（集成断言）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions                                  # noqa: E402
from triggers import RuleRegistry                            # noqa: E402
from effect_lang import compile_all, compile_effect, mask_trigger_clauses  # noqa: E402
from facts import CardFacts, SUPPORT                         # noqa: E402
from randomness import Rng                                   # noqa: E402
from scenario import build_state                             # noqa: E402
from turn_flow import TurnFlow                               # noqa: E402

import effects_develop_draw_batch2                           # noqa: E402,F401  本层模块（幂等）

MINE = ('bounce_typed_to_hand', 'steal_target_into_deck', 'named_fill_support_until_full',
        'named_add_to_support_measure', 'activate_random_hand_counter')

# 接通清单：卡号 → (模板名, analysis.json 里的族)
CONNECTED = {
    'fw_190_jagdbomber': ('bounce_typed_to_hand', '开发/限定抽取'),
    'cobelligerents': ('steal_target_into_deck', '开发/限定抽取'),
    'hms_hermes': ('named_fill_support_until_full', '身份改写'),
    'jger_battalion_2': ('named_add_to_support_measure', '身份改写'),
    'fieseler_fi_156': ('activate_random_hand_counter', '开发/限定抽取'),
}
REFUSED_CARDS = ('43_infantry_regiment', 'harass', 'agency_africa', 'atlantic_command',
                 'mass_deployment', 'sunderland_mk_v', 'spy_ring', 'no_surrender',
                 'parachute_assault', 'the_peoples_army', 'kurmark_aufklrung',
                 'imperial_strength', 'baker_street_irregulars', 't3476d', 'seac')
REFUSED_TEXTS = (
    '将 1 个敌方单位返回手牌。',
    '将 1 个单位返回手牌。',
    '将 2 个敌方陆军返回手牌。',
    '将 1 个敌方陆军返回手牌，抽 1 张牌。',
    '将 1 个敌方陆军返回手牌。抽 1 张牌。',
    '若卡组顶是偶数花费的牌，将其抽取。',
    '将 1 个单位洗入友方卡组。',
    '将 1 个敌方单位洗入卡组。',
    '将 1 个敌方单位洗入友方卡组，抽 1 张牌。',
    '将数个“剑鱼 Mk I”加入支援阵线，直到已满，使其获得闪击。',
    '将数张“轻步兵”加入手牌和支援阵线，直到已满。',
    '将 1 个“游击队员”加入支援阵线。',
    '将 1 张“游击队员”加入手牌。',
    '随机激活手牌中的 2 张反制。',
    '若在手中，随机激活手牌中的 1 张反制。',
)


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
                self.assertTrue(compiled.get('assumption'))

    def test_masked_form_still_hits(self):
        for card_id in CONNECTED:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                masked = mask_trigger_clauses(entry['effect'].strip())
                names = [item['name'] for item in compile_all(masked)]
                self.assertIn(CONNECTED[card_id][0], names, masked)

    def test_multi_clause_and_condition_are_refused(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertFalse([name for name in names if name in MINE],
                                 '%s -> %s' % (text, names))

    def test_refused_real_cards_do_not_hit_my_templates(self):
        for card_id in REFUSED_CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                names = [item['name'] for item in compile_all(entry['effect'].strip())]
                self.assertFalse([name for name in names if name in MINE],
                                 '%s：%s -> %s' % (card_id, entry['effect'], names))

    def test_historical_bounce_shape_still_belongs_to_effect_lang(self):
        """「将 1 个敌方单位返回手牌」必须仍由历史 bounce_to_hand 承接（本层不抢）。"""
        names = [item['name'] for item in compile_all('将 1 个敌方单位返回手牌。')]
        self.assertIn('bounce_to_hand', names)
        self.assertNotIn('bounce_typed_to_hand', names)
        names = [item['name'] for item in compile_all('将 1 个单位返回手牌。')]
        self.assertIn('bounce_to_hand', names)
        self.assertNotIn('bounce_typed_to_hand', names)

    def test_named_measure_variant_does_not_take_the_historical_shape(self):
        names = [item['name'] for item in compile_all('将 1 个“游击队员”加入支援阵线。')]
        self.assertIn('add_named_to_support', names)
        self.assertNotIn('named_add_to_support_measure', names)

    def test_counter_hook_contract(self):
        entry = self.facts.get('fieseler_fi_156')
        compiled = compile_effect(entry['effect'].strip(), entry['type'])
        self.assertTrue(compiled.get('needs_turn_end_hook'))
        self.assertEqual(compiled.get('trigger_side'), 'self')

    def test_template_contract_keys_and_run_signature(self):
        """层约定：name／run／requires_target／assumption 必备；run 吃位置参数 target 与多余关键字。"""
        import effect_registry
        samples = {
            'bounce_typed_to_hand': '将 1 个敌方陆军返回手牌。',
            'steal_target_into_deck': '将 1 个敌方单位洗入友方卡组。',
            'named_fill_support_until_full': '将数个“剑鱼 Mk I”加入支援阵线，直到已满。',
            'named_add_to_support_measure': '将 1 张“游击队员”加入支援阵线。',
            'activate_random_hand_counter': '随机激活手牌中的 1 张反制。',
        }
        self.assertEqual(set(samples), set(MINE))
        for name, text in samples.items():
            with self.subTest(template=name):
                compiled = effect_registry.BY_NAME[name](None, None, text, None)
                self.assertIsNotNone(compiled, text)
                for key in ('name', 'run', 'requires_target', 'assumption'):
                    self.assertIn(key, compiled, name)
                gs, actions = self._setup()
                result = compiled['run'](actions, 'self', None, unexpected_kwarg=1)
                self.assertIn('ok', result, name)
        self.assertTrue(effect_registry.BY_NAME['bounce_typed_to_hand'](
            None, None, '将 1 个敌方陆军返回手牌。', None)['requires_target'])

    def _setup(self, seed=7):
        gs = build_state(self.facts, {'self': {'cp': 20, 'deck': ['mito_regiment']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(seed)
        return gs, actions

    def _plan(self, card_id):
        entry = self.facts.get(card_id)
        return compile_effect(entry['effect'].strip(), entry['type'])


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec=None, seed=7):
        base = {'self': {'cp': 20, 'deck': ['mito_regiment']}, 'opp': {'cp': 20}}
        for side, block in (spec or {}).items():
            base.setdefault(side, {}).update(block)
        gs = build_state(self.facts, base)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(seed)
        return gs, actions

    def _plan(self, card_id):
        entry = self.facts.get(card_id)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def _enemy_unit(self, gs):
        return gs.players['opp'].support[0]

    # ── ①（部署：）将 1 个敌方陆军返回手牌 ─────────────────────
    def test_typed_bounce_sends_enemy_ground_unit_to_its_owner_hand(self):
        gs, actions = self._setup({'opp': {'support': ['1_infantry_regiment']}})
        target = self._enemy_unit(gs)
        result = self._plan('fw_190_jagdbomber')['run'](actions, 'self', target)
        self.assertTrue(result['ok'], result)
        self.assertIsNone(gs.players['opp'].support[0])
        self.assertEqual([i.inst for i in gs.players['opp'].hand], [target.inst])
        self.assertEqual(target.zone, 'hand')

    def test_typed_bounce_refuses_wrong_targets_and_changes_nothing(self):
        spec = {'self': {'support': ['mito_regiment']},
                'opp': {'support': ['1_infantry_regiment', 'f4f3_wildcat']}}
        gs, actions = self._setup(spec)
        plan = self._plan('fw_190_jagdbomber')
        no_target = plan['run'](actions, 'self')
        self.assertFalse(no_target['ok'], '没有目标必须拒绝')
        self.assertIn('需要指定目标', no_target['reason'])
        wrong_type = plan['run'](actions, 'self', gs.players['opp'].support[1])
        self.assertFalse(wrong_type['ok'], '兵种不符必须拒绝')
        self.assertIn('兵种', wrong_type['reason'])
        friendly = plan['run'](actions, 'self', gs.players['self'].support[0])
        self.assertFalse(friendly['ok'], '友方目标必须拒绝')
        self.assertIn('阵营', friendly['reason'])
        self.assertEqual(gs.players['opp'].support[0].card_id, '1_infantry_regiment')
        self.assertEqual(gs.players['opp'].support[1].card_id, 'f4f3_wildcat')
        self.assertEqual(gs.players['self'].support[0].card_id, 'mito_regiment')
        self.assertEqual(gs.players['opp'].hand, [])

    def test_typed_bounce_refuses_full_owner_hand(self):
        gs, actions = self._setup({'opp': {'support': ['1_infantry_regiment'],
                                           'hand': [('mito_regiment', 9)]}})
        result = self._plan('fw_190_jagdbomber')['run'](actions, 'self', self._enemy_unit(gs))
        self.assertFalse(result['ok'], result)
        self.assertIn('上限', result['reason'])
        self.assertEqual(gs.players['opp'].support[0].card_id, '1_infantry_regiment')

    # ── ②将 1 个敌方单位洗入友方卡组 ─────────────────────────
    def test_steal_shuffles_enemy_unit_into_own_deck(self):
        gs, actions = self._setup({'opp': {'support': ['1_infantry_regiment']}})
        target = self._enemy_unit(gs)
        deck_before = len(gs.players['self'].deck)
        result = self._plan('cobelligerents')['run'](actions, 'self', target)
        self.assertTrue(result['ok'], result)
        self.assertIsNone(gs.players['opp'].support[0])
        self.assertEqual(target.owner, 'self')
        self.assertEqual(target.zone, 'deck')
        self.assertIn(target.inst, [i.inst for i in gs.players['self'].deck])
        self.assertEqual(len(gs.players['self'].deck), deck_before + 1)
        self.assertEqual(result['to_side'], 'self')

    def test_steal_is_reproducible_with_the_same_seed(self):
        seen = []
        for _ in range(2):
            gs, actions = self._setup({'opp': {'support': ['1_infantry_regiment']}}, seed=3)
            self._plan('cobelligerents')['run'](actions, 'self', self._enemy_unit(gs))
            seen.append([i.card_id for i in gs.players['self'].deck])
        self.assertEqual(seen[0], seen[1], '同种子必须给出同一洗切结果（裁定 R2）')

    def test_steal_refuses_without_target_or_deck_context(self):
        spec = {'self': {'support': ['mito_regiment']},
                'opp': {'support': ['1_infantry_regiment']}}
        gs, actions = self._setup(spec)
        plan = self._plan('cobelligerents')
        no_target = plan['run'](actions, 'self')
        self.assertFalse(no_target['ok'])
        self.assertIn('需要指定目标', no_target['reason'])
        friendly = plan['run'](actions, 'self', gs.players['self'].support[0])
        self.assertFalse(friendly['ok'], '友方单位不是敌方目标')
        self.assertIn('阵营', friendly['reason'])

        class _NoDeck:                       # 未接入整局牌库上下文 → 必须零改动拒绝
            def __init__(self, gs_, rng):
                self.gs = gs_
                self.rng = rng
                self.mutations = []

        before = gs.players['opp'].support[0].card_id
        result = plan['run'](_NoDeck(gs, Rng(1)), 'self', self._enemy_unit(gs))
        self.assertFalse(result['ok'], result)
        self.assertIn('牌库上下文', result['reason'])
        self.assertEqual(gs.players['opp'].support[0].card_id, before)

    # ── ③将数个“X”加入支援阵线，直到已满 ────────────────────
    def test_fill_support_until_full_places_named_card_to_capacity(self):
        gs, actions = self._setup()
        result = self._plan('hms_hermes')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['filled'], 4)
        self.assertEqual(len(gs.players['self'].units_on_board()), 4)
        for inst in gs.players['self'].units_on_board():
            self.assertEqual(inst.card_id, 'swordfish_mk_i')
            self.assertEqual(inst.zone, SUPPORT)

    def test_fill_support_uses_only_the_remaining_room(self):
        gs, actions = self._setup({'self': {'support': [None, '1_infantry_regiment']}})
        result = self._plan('hms_hermes')['run'](actions, 'self')
        self.assertEqual(result['filled'], 3)
        self.assertEqual(len(gs.players['self'].units_on_board()), 4)
        self.assertEqual(gs.players['self'].support[1].card_id, '1_infantry_regiment')

    def test_fill_support_refuses_unknown_name(self):
        gs, actions = self._setup()
        plan = compile_effect('将数个“不存在的卡”加入支援阵线，直到已满。')
        self.assertEqual(plan['name'], 'named_fill_support_until_full')
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('卡池里没有', result['reason'])
        self.assertEqual(gs.players['self'].units_on_board(), [])

    # ── ④将 N 张“X”加入支援阵线（量词加宽）─────────────────
    def test_measure_variant_places_named_card(self):
        gs, actions = self._setup()
        result = self._plan('jger_battalion_2')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['placed']), 1)
        placed = gs.players['self'].support[0]
        self.assertEqual(placed.card_id, 'sissi')
        self.assertEqual(self.facts.get('sissi')['name'], '游击队员')
        self.assertEqual(placed.zone, SUPPORT)

    def test_measure_variant_reports_not_added_when_support_is_full(self):
        gs, actions = self._setup({'self': {'support': ['1_infantry_regiment'] * 4}})
        result = self._plan('jger_battalion_2')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['placed'], [])
        self.assertEqual(result['not_added'], 1)
        self.assertEqual(len(gs.players['self'].units_on_board()), 4)

    # ── ⑤随机激活手牌中的 1 张反制 ───────────────────────────
    def test_counter_activation_activates_a_random_hand_counter(self):
        gs, actions = self._setup({'self': {'hand': ['careless_talk']}})
        result = self._plan('fieseler_fi_156')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        card = gs.players['self'].hand[0]
        self.assertTrue(card.counter_activated)
        self.assertEqual(result['picked'], card.inst)
        self.assertEqual(result['cost'], self.facts.get('careless_talk')['cost'])
        self.assertEqual(gs.players['self'].command_points, 20 - result['cost'])

    def test_counter_activation_is_reproducible_with_the_same_seed(self):
        seen = []
        for _ in range(2):
            gs, actions = self._setup({'self': {'hand': ['careless_talk', 'a_bridge_too_far']}},
                                      seed=11)
            result = self._plan('fieseler_fi_156')['run'](actions, 'self')
            seen.append(result['card_id'])
        self.assertEqual(seen[0], seen[1], '同种子必须选中同一张（裁定 R2）')

    def test_counter_activation_refuses_without_candidate_or_points(self):
        gs, actions = self._setup({'self': {'hand': ['mito_regiment']}})
        result = self._plan('fieseler_fi_156')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('没有未激活的反制', result['reason'])

        gs, actions = self._setup({'self': {'hand': ['a_bridge_too_far'], 'cp': 1}})
        card = gs.players['self'].hand[0]
        result = self._plan('fieseler_fi_156')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('指挥点不足', result['reason'])
        self.assertFalse(card.counter_activated)
        self.assertEqual(gs.players['self'].command_points, 1)

        gs, actions = self._setup({'self': {'hand': ['careless_talk']}})
        gs.players['self'].hand[0].counter_activated = True
        result = self._plan('fieseler_fi_156')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)

    def test_counter_hook_fires_through_turn_flow(self):
        """集成：`turn_flow.end` ④ 段按 needs_turn_end_hook 真的执行本模板。"""
        gs = build_state(self.facts, {'self': {'cp': 20, 'hand': ['careless_talk'],
                                               'support': ['fieseler_fi_156']},
                                      'opp': {'cp': 20, 'deck': ['mito_regiment']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(3)
        outcome = TurnFlow(gs, actions).end('self')
        rows = outcome['turn_end_board_triggers']
        self.assertEqual([row['template'] for row in rows], ['activate_random_hand_counter'],
                         rows)
        self.assertTrue(rows[0]['result']['ok'], rows[0]['result'])
        self.assertTrue(gs.players['self'].hand[0].counter_activated)


if __name__ == '__main__':
    unittest.main(verbosity=2)
