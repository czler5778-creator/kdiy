"""轮 419：具名取牌口径 `NAMED-1`／`DRAW-1`／`SHUFFLE-1` 的规范测试。

规范文本：`docs/rules/ITEM-0091-牌文取牌口径.md`
机读契约：`data/rules/named-target-contract.json`
实现：`tools/sim/named_target.py`

跑：python -X utf8 tools/sim/test_named_target_419.py
"""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

import named_target  # noqa: E402
from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from effect_lang import compile_effect  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

SPEC_DOC = ROOT / 'docs' / 'rules' / 'ITEM-0091-牌文取牌口径.md'
CONTRACT = ROOT / 'data' / 'rules' / 'named-target-contract.json'
REACHABILITY = ROOT / 'artifacts' / 'sim' / 'full-pool-20261016' / 'draw-named-reachability-419.json'

# 与 `tools/sim/draw_named_reachability_419.py` 同一套句式（此处用于零漂移回归，不改口径）
_DRAW_NAMED = re.compile(r'抽 *(\d+) *张[“"]([^”"]+)[”"]')
_SHUFFLE_NAMED = re.compile(r'将 *(\d+) *张[“"]([^”"]+)[”"]洗入卡组')
_ADD_NAMED_SUPPORT = re.compile(r'将 *(\d+) *个[“"]([^”"]+)[”"]加入支援阵线')
_ADD_NAMED_ITEMS = re.compile(
    r'将 *(?P<items>(?:\d+ *[张个][“"][^”"]+[”"]'
    r'(?: *(?:和/或|以及|和|、) *)?)+) *加入(?:手牌|手中)')
_ITEM = re.compile(r'(\d+) *[张个][“"]([^”"]+)[”"]')


class StubFacts:
    """最小 facts 替身：只提供 `named_target` 需要的两个面（catalog.cards／raw_attributes）。"""

    class _Catalog:
        def __init__(self, cards):
            self.cards = cards

    def __init__(self, cards, attributes=None):
        self.catalog = self._Catalog(cards)
        self.raw_attributes = attributes or {}

    def get(self, card_id):
        return self.catalog.cards[card_id]


def _stub(*entries):
    """entries: (card_id, name, attributes)。"""
    cards = {cid: {'name': name} for cid, name, _attrs in entries}
    attrs = {cid: list(a) for cid, _n, a in entries}
    return StubFacts(cards, attrs)


class RuleUnitTests(unittest.TestCase):
    """NAMED-1 的四条规则：正例与反例。"""

    def test_rule1_unique_name_resolves_to_that_card(self):
        facts = _stub(('a_card', '唯一名', []), ('b_card', '别的名', []))
        target = named_target.resolve(facts, '唯一名')
        self.assertTrue(target.ok)
        self.assertEqual(target.card_id, 'a_card')
        self.assertEqual(target.status, 'unique')
        self.assertEqual(target.candidates, ('a_card',))
        self.assertEqual(target.rule, 'NAMED-1')

    def test_rule2_base_version_wins_by_attribute_channel(self):
        facts = _stub(('panzer_ib', '一号坦克 B 型', []),
                      ('panzer_ib_vet', '一号坦克 B 型', ['VeteranOf:panzer_ib']))
        # 字典序上 panzer_ib < panzer_ib_vet，但本条要证明的是**属性通道**独立生效：
        # 故意把变体 id 排到前面（'zz_vet' 前缀更小不可能，改用 id 字典序逆转的样本）。
        facts2 = _stub(('a_veteran', '同名', ['VeteranOf:a_base']),
                       ('z_base', '同名', []))
        self.assertEqual(named_target.resolve(facts, '一号坦克 B 型').card_id, 'panzer_ib')
        self.assertEqual(named_target.resolve(facts2, '同名').card_id, 'z_base',
                         '基础版优先必须先于"字典序最小"生效')
        self.assertTrue(named_target.is_variant(facts, 'panzer_ib_vet'))
        self.assertFalse(named_target.is_variant(facts, 'panzer_ib'))

    def test_rule2_base_version_wins_by_id_suffix_channel(self):
        facts = _stub(('z_unit', '同名', []), ('a_unit_vet', '同名', []))
        self.assertEqual(named_target.resolve(facts, '同名').card_id, 'z_unit',
                         '_vet 后缀也是变体（不依赖属性层是否带 VeteranOf:）')

    def test_rule3_lexicographic_min_among_bases(self):
        facts = _stub(('t34_1942_b', 'T-34 1942', []), ('t34_1942', 'T-34 1942', []))
        self.assertEqual(named_target.resolve(facts, 'T-34 1942').card_id, 't34_1942',
                         '两张都不是老兵 ⇒ 取卡 id 字典序最小，与插入顺序无关')
        facts_reversed = _stub(('t34_1942', 'T-34 1942', []), ('t34_1942_b', 'T-34 1942', []))
        self.assertEqual(named_target.resolve(facts_reversed, 'T-34 1942').card_id, 't34_1942',
                         '结果不得随 dict 插入顺序改变')

    def test_rule4_missing_name_is_refused(self):
        facts = _stub(('a_card', '甲', []))
        target = named_target.resolve(facts, '不存在的名')
        self.assertFalse(target.ok)
        self.assertIsNone(target.card_id)
        self.assertEqual(target.status, 'missing')
        self.assertIn('卡池里没有', target.reason)

    def test_blank_name_is_refused(self):
        facts = _stub(('a_card', '甲', []))
        for blank in ('', '   ', None):
            with self.subTest(blank=blank):
                self.assertFalse(named_target.resolve(facts, blank).ok)

    def test_predicate_filters_before_ranking(self):
        facts = _stub(('z_base', '甲', []),
                      ('b_vet', '甲', ['VeteranOf:z_base']),
                      ('a_vet', '甲', ['VeteranOf:z_base']))
        picked = named_target.resolve(facts, '甲', predicate=lambda cid: cid != 'z_base')
        self.assertTrue(picked.ok)
        self.assertEqual(picked.card_id, 'a_vet',
                         '筛掉基础版后，剩下的变体仍按规范顺序取（字典序最小，不是随便取一个）')
        self.assertEqual(picked.candidates, ('a_vet', 'b_vet'))

    def test_predicate_that_filters_everything_is_refused(self):
        facts = _stub(('a_base', '甲', []))
        target = named_target.resolve(facts, '甲', predicate=lambda cid: False)
        self.assertFalse(target.ok)
        self.assertEqual(target.status, 'filtered-empty')

    def test_resolve_card_id_returns_none_on_miss(self):
        facts = _stub(('a_card', '甲', []))
        self.assertEqual(named_target.resolve_card_id(facts, '甲'), 'a_card')
        self.assertIsNone(named_target.resolve_card_id(facts, '乙'))


class RealCatalogTests(unittest.TestCase):
    """真实 1646 张卡池上的规范行为（含"零行为漂移"回归）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_same_name_groups_are_resolved_deterministically(self):
        groups = {}
        for cid, raw in self.facts.catalog.cards.items():
            groups.setdefault(raw.get('name'), []).append(cid)
        multi = {name: ids for name, ids in groups.items() if len(ids) > 1}
        self.assertEqual(len(multi), 48, '同名多卡组数变了 ⇒ 规范与卡池都需复核')
        for name, ids in multi.items():
            with self.subTest(name=name):
                picked = named_target.resolve(self.facts, name)
                self.assertTrue(picked.ok)
                self.assertIn(picked.card_id, ids)
                self.assertEqual(set(picked.candidates), set(ids),
                                 'candidates 必须给出全部同名卡（可审计）')
                self.assertEqual(named_target.resolve(self.facts, name).card_id,
                                 picked.card_id, '同一输入必须给出同一结果')

    def test_known_instances_pick_the_base_version(self):
        self.assertEqual(named_target.resolve(self.facts, 'T-34 1942').card_id, 't34_1942')
        self.assertEqual(named_target.resolve(self.facts, '一号坦克 B 型').card_id, 'panzer_ib')
        self.assertEqual(named_target.resolve(self.facts, 'T-70').card_id, 't70')
        self.assertEqual(named_target.resolve(self.facts, '旋风').card_id, 'cyclone')
        self.assertEqual(named_target.resolve(self.facts, '惩戒').card_id, 'retribution')

    def test_variant_channels_agree_on_the_real_catalog(self):
        suffix = {cid for cid in self.facts.catalog.cards
                  if cid.endswith(named_target.VARIANT_ID_SUFFIXES)}
        attr = {cid for cid in self.facts.catalog.cards
                if named_target.is_variant(self.facts, cid)}
        self.assertEqual(len(attr), 44, '老兵变体数变了 ⇒ 属性通道口径需复核')
        self.assertEqual(suffix, attr, '两条变体通道必须一致（不一致时取并集：现在的实现是"任一命中"）')

    def test_catalog_iteration_order_is_sorted(self):
        """让"旧写法（迭代第一张）"与"NAMED-1"相等的前提条件，必须被测试盯住。"""
        order = list(self.facts.catalog.cards)
        self.assertEqual(order, sorted(order))

    def test_zero_drift_against_the_old_iteration_first_pick(self):
        """全池具名引用逐条比对：旧取法（迭代第一张）＝ 新取法（NAMED-1）。

        计数口径与 `tools/sim/draw_named_reachability_419.py` 一致：四种句式**各自**搜索、
        各自计名（同一张卡命中两种句式时计两次），所以总数是 115 而不是句式命中数 67。
        """
        groups = {}
        for cid, raw in self.facts.catalog.cards.items():
            groups.setdefault(raw.get('name'), []).append(cid)
        drift, missing, total = [], [], 0
        for cid in sorted(self.facts.catalog.cards):
            text = (self.facts.get(cid).get('effect') or '').strip()
            if not text:
                continue
            names = []
            for pattern in (_DRAW_NAMED, _SHUFFLE_NAMED, _ADD_NAMED_SUPPORT):
                match = pattern.search(text)
                if match:
                    names.append(match.group(2))
            match = _ADD_NAMED_ITEMS.search(text)
            if match:
                names.extend(name for _count, name in _ITEM.findall(match.group('items')))
            for name in names:
                total += 1
                old = (groups.get(name) or [None])[0]
                new = named_target.resolve_card_id(self.facts, name)
                if old is None:
                    missing.append((cid, name))
                elif old != new:
                    drift.append((cid, name, old, new))
        self.assertEqual(missing, [], '牌文引用了卡池里没有的卡名')
        self.assertEqual(drift, [], 'NAMED-1 与旧取法出现漂移 ⇒ 必须逐条核查后更新规范')
        contract = json.loads(CONTRACT.read_text(encoding='utf-8'))
        self.assertEqual(total, contract['named_references_total'],
                         '具名引用条数变了 ⇒ 可达性枚举与契约都要重跑')
        self.assertEqual(total, 115)

    def test_enumerated_ambiguities_are_reachable(self):
        payload = json.loads(REACHABILITY.read_text(encoding='utf-8'))
        self.assertEqual(payload['result'], 'PASS')
        self.assertEqual(payload['cards_total'], 1646)
        for key in ('draw_named_same_name_multi_copy', 'shuffle_named_into_deck_method',
                    'add_named_same_name_different_card'):
            self.assertTrue(payload['reachable'][key]['reachable'], key)
        rows = {row['card_id']: row for row in payload['same_name_multi_card_rows']}
        self.assertEqual(set(rows), {'iron_victory', 'panzer_ib_vet', 't60'})
        for row in rows.values():
            with self.subTest(card=row['card_id']):
                self.assertTrue(row['same_name_multi_card'])
                self.assertIn(named_target.resolve(self.facts, row['named']).card_id,
                              row['target_card_ids'])


class ContractTests(unittest.TestCase):
    def test_machine_contract_matches_the_module(self):
        payload = json.loads(CONTRACT.read_text(encoding='utf-8'))
        module = named_target.contract()
        for key in ('schema', 'ruling_id', 'item', 'task', 'spec_doc', 'implementation',
                    'rules', 'variant_channels', 'note', 'unverified', 'existing_precedent'):
            with self.subTest(key=key):
                self.assertEqual(payload[key], module[key])
        self.assertEqual([row['name'] for row in payload['rules']],
                         ['unique', 'base_preferred', 'lexicographic_min', 'missing_refused'])
        self.assertEqual(payload['named_reference_drift'], 0)

    def test_spec_doc_exists_and_names_all_three_rules(self):
        text = SPEC_DOC.read_text(encoding='utf-8')
        for token in ('NAMED-1', 'DRAW-1', 'SHUFFLE-1', '未核实', '客户端未核'):
            with self.subTest(token=token):
                self.assertIn(token, text)
        for artifact in ('tools/sim/named_target.py',
                         'data/rules/named-target-contract.json',
                         'tools/sim/test_named_target_419.py'):
            self.assertIn(artifact, text)


class WiringTests(unittest.TestCase):
    """效果层真的走同一份规范（不是只在文档里写着）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _state(self):
        gs = build_state(self.facts, {'self': {'support': [None, None, None, None]}})
        return gs, Actions(gs, {})

    def test_add_named_to_hand_picks_the_base_version(self):
        gs, actions = self._state()
        compiled = compile_effect('将 1 张“一号坦克 B 型”加入手牌。')
        self.assertEqual(compiled['name'], 'add_named_to_hand')
        self.assertEqual(compiled['named_rule'], 'NAMED-1')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual([c.card_id for c in gs.players['self'].hand], ['panzer_ib'],
                         '必须加入基础版 panzer_ib，不是 panzer_ib_vet')

    def test_add_named_to_hand_keeps_the_all_or_nothing_guard(self):
        gs, actions = self._state()
        result = compile_effect('将 1 张“铁锤”和 1 张“不存在的卡”加入手牌。')['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertEqual(gs.players['self'].hand, [], '一项缺名 ⇒ 整句零状态改动')

    def test_shuffle_named_uses_named_rule_and_really_shuffles(self):
        gs, actions = self._state()
        actions.deck = Deck(gs, None, seed=0)
        actions.deck.load('self', ['mito_regiment', 't80'])
        before = [c.card_id for c in gs.players['self'].deck]
        compiled = compile_effect('将 1 张“神风特攻队”洗入卡组。')
        self.assertEqual(compiled['name'], 'shuffle_named_into_deck')
        self.assertEqual(compiled['named_rule'], 'NAMED-1')
        self.assertEqual(compiled['shuffle_rule'], 'SHUFFLE-1')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result.get('reason'))
        after = [c.card_id for c in gs.players['self'].deck]
        self.assertEqual(len(after), len(before) + 1)
        self.assertIn('kamikaze', after)
        self.assertEqual(result['shuffled'], 1)
        self.assertIn('SHUFFLE-1', result['assumption'])
        # 同一 seed 的可复现性：洗切是确定性的，不是"每次都不一样"
        gs2, actions2 = self._state()
        actions2.deck = Deck(gs2, None, seed=0)
        actions2.deck.load('self', ['mito_regiment', 't80'])
        compile_effect('将 1 张“神风特攻队”洗入卡组。')['run'](actions2, 'self')
        self.assertEqual(after, [c.card_id for c in gs2.players['self'].deck])

    def test_draw_named_counts_both_same_name_versions(self):
        """`T-34 1942` 在牌库里有两张不同卡 ⇒ 都算命中（牌文引用的是卡名）。"""
        gs, actions = self._state()
        actions.deck = Deck(gs, None, seed=0)
        actions.deck.load('self', ['t34_1942', 't34_1942_b', 'mito_regiment'])
        compiled = compile_effect('抽 2 张“T-34 1942”。')
        self.assertEqual(compiled['name'], 'draw_named')
        self.assertEqual(compiled['named_rule'], 'DRAW-1')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(sorted(c.card_id for c in gs.players['self'].hand),
                         ['t34_1942', 't34_1942_b'])
        self.assertEqual([c.card_id for c in gs.players['self'].deck], ['mito_regiment'])

    def test_draw_named_short_count_changes_nothing(self):
        gs, actions = self._state()
        actions.deck = Deck(gs, None, seed=0)
        actions.deck.load('self', ['t34_1942', 'mito_regiment'])
        before = [c.card_id for c in gs.players['self'].deck]
        result = compile_effect('抽 2 张“T-34 1942”。')['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertEqual([c.card_id for c in gs.players['self'].deck], before)
        self.assertEqual(gs.players['self'].hand, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
