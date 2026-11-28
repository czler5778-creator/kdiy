"""计数开发层测试：真实牌文正例／反例 ＋ **同名歧义如实拒绝** ＋ **零半结算**。

本层的两个风险点：
  1. **同名歧义**——点名不等于唯一定位（实测点名的那一族有 12 张同名、效果各不相同的卡）。
     集成反馈前这里曾"取卡池第一张"，那是被明令禁止的近似；现在断言**整条拒绝**并给 candidates。
  2. **半结算**——生成 N 张时手牌放不下一半就写一半，是隐蔽的状态污染。所有拒绝路径都用
     整表快照断言零改动（手牌／牌库／弃牌／阵线／日志／实例计数器）。

正例／反例都按卡号从真实卡池取牌文；"唯一定位"的正例用**卡池实测唯一**的名字动态构造，
不写死卡名；命中清单冻结，卡池一变先红。
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_develop_counted  # noqa: E402
from actions import Actions  # noqa: E402
from facts import HAND_LIMIT, CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_develop_counted.py'
TEMPLATE = 'develop_counted'

# 逐牌冻结清单：本模板在真实卡池里的全部命中（两张都点到了同名多卡的名字 → 执行必拒绝）
PINNED_HITS = ('outrage', 'retribution_g')

# 同族但是**另一种**写法／另有条件的真实牌文：本模板必须不命中
REAL_REFUSALS = (
    ('yank', '授予他方引号能力里的"再开发"，是条件重复不是本牌效果'),
    ('bpf', '"从…中开发"是 effects_generate.develop_named 的形状＋第二条开发子句'),
    ('15_aufklrung', '按类别开发：没有引号具名（池需要派生层）'),
    ('air_land_sea', '开发卡组中的牌：池不是点名的卡'),
    ('contest_doctrine', '开发德国中型或重型坦克：子类别未建模'),
    ('pilot_escape', '开发主国空军：主国是运行时信息'),
)

HISTORICAL_OWNS = (
    ('抽 1 张牌。', 'draw'),
    ('将 1 张“铁锤”加入手中。', 'add_named_to_hand'),
    ('从“爆破”、“计划”和“生产”中开发 1 张。', 'develop_named'),
)


def _snapshot(gs):
    """零改动断言用的完整状态快照（含实例计数器：它变了就说明已经 new_instance 过）。"""
    players = {}
    for side in ('self', 'opp'):
        player = gs.players[side]
        players[side] = {
            'hand': [(i.inst, i.card_id) for i in player.hand],
            'deck': [(i.inst, i.card_id) for i in player.deck],
            'discard': [(i.inst, i.card_id) for i in player.discard],
            'support': [None if i is None else (i.inst, i.card_id) for i in player.support],
            'frontline': [None if i is None else (i.inst, i.card_id) for i in player.frontline],
            'hq': player.hq,
        }
    return {'players': players, 'log': list(gs.log),
            'inst_counter': getattr(gs, '_inst_counter', None)}


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _names(self, card_id):
        text = self.facts.get(card_id)['effect']
        return [item['name'] for item in effect_lang.compile_all(text)], text

    def test_real_card_positives_compile(self):
        for card_id in PINNED_HITS:
            with self.subTest(card_id=card_id):
                names, text = self._names(card_id)
                self.assertIn(TEMPLATE, names, '%s 未命中：%s' % (card_id, text))
                self.assertEqual(effect_lang.compile_effect(text)['name'], TEMPLATE, text)

    def test_hit_set_is_pinned(self):
        found = set()
        for card_id in self.facts.catalog.cards:
            names, _ = self._names(card_id)
            if TEMPLATE in names:
                found.add(card_id)
        self.assertEqual(found, set(PINNED_HITS))

    def test_same_family_real_texts_are_refused(self):
        for card_id, why in REAL_REFUSALS:
            with self.subTest(card_id=card_id):
                names, text = self._names(card_id)
                self.assertNotIn(TEMPLATE, names, '%s（%s）被误命中：%s' % (card_id, why, text))

    def test_granted_ability_is_not_this_cards_effect(self):
        """授予能力引号里的"再开发 1 张“…”"不是本牌效果，直接调构造器也不得命中。"""
        text = self.facts.get('yank')['effect']
        self.assertIn('开发', text)
        self.assertNotIn('开发', effect_lang.strip_granted_abilities(text),
                         '授予能力应先被剥离，剥离后不该剩下"开发"')
        self.assertIsNone(effects_develop_counted._develop_counted(None, None, text, None))

    def test_clause_head_and_tail_anchoring(self):
        """整句锚定：条件重复／句中追加／多名字／0 张一律不编译。"""
        refused = (
            '若友方开发过，再开发 1 张“甲”。',
            '抽 1 张牌，然后开发 1 张“甲”。',
            '开发 2 张“甲”和“乙”。',
            '开发 0 张“甲”。',
            '开发 1 张“甲”，抽 1 张牌。',
        )
        for text in refused:
            with self.subTest(text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertNotIn(TEMPLATE, names, text)
        for text in ('开发 1 张“甲”。', '部署：开发 2 张“甲”。'):
            with self.subTest(text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertIn(TEMPLATE, names, text)

    def test_parameters_are_extracted(self):
        text = self.facts.get('retribution_g')['effect']
        expected_name = re.findall(r'[“"]([^”"]+)[”"]', text)[0]
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], TEMPLATE)
        self.assertEqual(compiled['count'], 2)
        self.assertEqual(compiled['card_name'], expected_name)
        self.assertFalse(compiled['requires_choice'],
                         '同名歧义走拒绝、池唯一时无选择可言 → 不需要 choice')
        self.assertFalse(compiled['requires_target'])

    def test_trigger_classification_is_reported_consistently(self):
        """`开发 2 张` 未被触发分类器归类 → 该牌只能算 partial；partial 必须与触发判定一致。

        触发分类表在 effects_catalog（不在本层写域），这里只断言两者不矛盾，
        因此以后补了归类也不会把这条测试变成假红。
        """
        text = self.facts.get('retribution_g')['effect']
        known = effect_lang.trigger_known(text)[0]
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], TEMPLATE)
        self.assertEqual(bool(compiled.get('partial')), not known)

    def test_historical_templates_keep_winning(self):
        for text, expected in HISTORICAL_OWNS:
            with self.subTest(text=text):
                compiled = effect_lang.compile_effect(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], expected, text)

    def test_priority_is_declared_and_stays_after_history(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        self.assertIn(TEMPLATE, order)
        self.assertGreater(order.index(TEMPLATE), len(historical) - 1)
        self.assertIn(TEMPLATE, effect_registry.state()['priority_extra'])

    def test_module_does_not_hardcode_card_names_or_ids(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        for token in ('outrage', 'retribution_g', '惩戒'):
            self.assertNotIn(token, source, '池必须按牌文点名解析，不得硬编码：%s' % token)


class SameNameAmbiguityTests(unittest.TestCase):
    """同名歧义：点名**不足以**唯一定位时，整条拒绝而不是取第一张。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self):
        gs = build_state(self.facts, {'self': {'cp': 20}})
        actions = Actions(gs, {})
        actions.rng = Rng(7)
        return gs, actions

    def _pool(self, name):
        return [cid for cid, raw in self.facts.catalog.cards.items()
                if raw.get('name') == name]

    def test_named_pool_really_is_ambiguous(self):
        """先证明"歧义"是实测事实：同名多卡且**效果各不相同**（所以不能取第一张）。"""
        for card_id in PINNED_HITS:
            text = self.facts.get(card_id)['effect']
            name = re.findall(r'[“"]([^”"]+)[”"]', text)[0]
            pool = self._pool(name)
            with self.subTest(card_id=card_id):
                self.assertGreater(len(pool), 1, '卡池里"%s"若已唯一，本测试应改成唯一分支' % name)
                effects = {self.facts.get(cid)['effect'] for cid in pool}
                self.assertGreater(len(effects), 1,
                                   '同名卡效果相同才可以"取第一张"；这里不同 → 必须拒绝')

    def test_ambiguous_name_is_refused_with_candidates_and_zero_change(self):
        for card_id in PINNED_HITS:
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect']
                name = re.findall(r'[“"]([^”"]+)[”"]', text)[0]
                compiled = effect_lang.compile_effect(text)
                self.assertEqual(compiled['name'], TEMPLATE, text)
                gs, actions = self._arena()
                before = _snapshot(gs)
                result = compiled['run'](actions, 'self')
                self.assertFalse(result['ok'], text)
                self.assertIn('同名歧义', result['reason'])
                self.assertEqual(result['candidates'], self._pool(name))
                self.assertEqual(result['added'], [])
                self.assertEqual(result['developed'], [])
                self.assertEqual(_snapshot(gs), before, '拒绝时不得有任何状态改动')
                self.assertEqual(actions.rng.calls, 0, '本模板没有可掷随机的池，不得消耗 rng')


class UniqueNameExecutionTests(unittest.TestCase):
    """唯一定位分支：卡池实测唯一的具名 → 生成 N 张；空间不足则整条拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        # 数据驱动地挑一个**卡池唯一**的卡名（不写死卡名）
        names = {}
        for card_id, raw in cls.facts.catalog.cards.items():
            names.setdefault(raw.get('name'), []).append(card_id)
        cls.unique_name, cls.unique_id = next(
            (name, ids[0]) for name, ids in names.items()
            if len(ids) == 1 and name and len(name) >= 2)

    def _text(self, count):
        return '部署：开发 %d 张“%s”。' % (count, self.unique_name)

    def _arena(self, hand=None):
        gs = build_state(self.facts, {'self': {'cp': 20, 'hand': list(hand or [])}})
        return gs, Actions(gs, {})

    def test_unique_name_generates_one_copy(self):
        compiled = effect_lang.compile_effect(self._text(1))
        self.assertEqual(compiled['name'], TEMPLATE, self._text(1))
        gs, actions = self._arena()
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['pool_size'], 1)
        self.assertEqual(result['developed'], [self.unique_id])
        self.assertEqual([inst.card_id for inst in gs.players['self'].hand], [self.unique_id])
        self.assertEqual(gs.players['self'].hand[0].zone, 'hand')
        self.assertEqual([row[0] for row in gs.log], ['develop_counted'])

    def test_unique_name_generates_two_distinct_instances(self):
        compiled = effect_lang.compile_effect(self._text(2))
        gs, actions = self._arena()
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2)
        self.assertEqual(len(gs.players['self'].hand), 2)
        self.assertEqual({inst.card_id for inst in gs.players['self'].hand}, {self.unique_id})
        self.assertEqual(len({inst.inst for inst in gs.players['self'].hand}), 2,
                         '两张必须是不同实例')

    def test_hand_capacity_is_prechecked_atomically(self):
        """剩 1 格、要生成 2 张 → 整条拒绝；不得先放进 1 张（半结算）。"""
        compiled = effect_lang.compile_effect(self._text(2))
        gs, actions = self._arena(hand=['mito_regiment'] * (HAND_LIMIT.value - 1))
        before = _snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('手牌空间不足', result['reason'])
        self.assertIn('需要 2 张', result['reason'])
        self.assertEqual(result['added'], [])
        self.assertEqual(_snapshot(gs), before, '不得只放进 1 张')

    def test_full_hand_is_refused_with_zero_change(self):
        compiled = effect_lang.compile_effect(self._text(1))
        gs, actions = self._arena(hand=['mito_regiment'] * HAND_LIMIT.value)
        before = _snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('手牌空间不足', result['reason'])
        self.assertEqual(_snapshot(gs), before)

    def test_exactly_fitting_hand_is_allowed(self):
        compiled = effect_lang.compile_effect(self._text(1))
        gs, actions = self._arena(hand=['mito_regiment'] * (HAND_LIMIT.value - 1))
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), HAND_LIMIT.value)

    def test_missing_named_card_is_refused_with_zero_change(self):
        text = '部署：开发 1 张“不存在的卡”。'
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], TEMPLATE, text)
        gs, actions = self._arena(hand=['mito_regiment'])
        before = _snapshot(gs)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('卡池里没有', result['reason'])
        self.assertEqual(result['pool_size'], 0)
        self.assertEqual(result['candidates'], [])
        self.assertEqual(_snapshot(gs), before)

    def test_assumption_reports_the_unverified_items(self):
        compiled = effect_lang.compile_effect(self._text(1))
        gs, actions = self._arena()
        result = compiled['run'](actions, 'self')
        self.assertIn('同名', result['assumption'])
        self.assertIn('洗切', result['assumption'])
        self.assertIn('能力类 15', result['assumption'])


class ConditionalClauseRegressionTests(unittest.TestCase):
    """独立验证 IND-0091-005 的回归（Lead 第四十七批并入正式套件）。

    红例：`若是海军，开发 1 张“F2A 水牛”。` 曾被当成**无条件立刻开发**并真的把牌送进手牌。
    根因：掩码只替换从句正文、**保留逗号**，于是掩码形式仍落在"子句头"，守卫通过，
    而选中的对象来自原文那次编译结果 → 条件被丢弃。修法：子句头**不再允许逗号之后**。
    """

    def test_conditional_clause_is_not_an_unconditional_develop(self):
        from effect_lang import compile_effect
        for text in ('若是海军，开发 1 张“F2A 水牛”。',
                     '若指挥点槽数不少于 6，开发 2 张“惩戒”。'):
            with self.subTest(text=text):
                self.assertIsNone(compile_effect(text),
                                  '带条件从句的句子不得编译成"立刻开发"')

    def test_plain_develop_still_compiles(self):
        from effect_lang import compile_effect
        self.assertIsNotNone(compile_effect('开发 1 张“惩戒”。'))
        self.assertIsNotNone(compile_effect('亡计：开发 2 张“惩戒”。'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
