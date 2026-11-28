"""`card_word_filters` 的正反用例（筛选词判定器·通道级）。

证明（逐条对应交付要求）：
  ① `matches_word` 单一入口：实例与卡号字符串都吃、未知词／空词／池外卡号一律 `None`；
  ② **每个已解析词用真实卡**正例＋反例，并把**命中集合冻结**（张数＋sha256[:16]，全池逐卡判定）；
  ③ 依据逐词可查（`word_basis` 指向裁定编号／字段名），缺依据的词返回 `None` 且**没有一张卡为 True**；
  ④ 裁定边界：**新裁定（2026-10-17）已取消 R22 对 `hms_talbot` 的排除**（现按前缀算海军）、R29 的 `queens_own` **不属于**特种（`kings_own_scottish` 是）、
     R15 的老兵本体卡**不是**老兵（`_vet` 才是）、《主国》缺上下文 `None`／给上下文才判；
  ⑤ 实例级口径：词条类走 `keywords.has_word`（授予／移除会改变答案）；
  ⑥ 只读：同一输入重复调用逐字段一致，不修改实例与卡池；零 skip。
"""
import hashlib
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts, Instance                        # noqa: E402
import effect_lang                                           # noqa: E402
import keywords                                              # noqa: E402

import card_word_filters as wf                              # noqa: E402

# 参照物：与 `effect_lang` 的既有常量同源（不是重抄名单）
SPECIAL_IDS = frozenset(effect_lang.SPECIAL_UNIT_IDS)

# 冻结读数：word -> (命中张数, 命中集合 sha256[:16], 正例卡号, 反例卡号)
# 全池逐卡用 matches_word 判定后计算；`主国` 用 context={'main_nation': 'USA'}。
PINNED = {
    '精英': (275, 'fc88ce3c6247e9ff', '101st_airborne', '1005th_rifles'),
    # goal 轮 89（所有者 2026-10-17 新裁定）：海军＝**纯牌名前缀**（含 HMAS／德国潜艇 `U-`），
    # 并取消 R22 对 `hms_talbot` 的排除 ⇒ 命中集合由 24 张变为 29 张（+HMAS 1／+U- 3／+hms_talbot 1）
    '海军': (29, 'd8e1653c77a215d2', 'hms_belfast', '1005th_rifles'),
    '流亡': (16, '36185b76746e40f8', '1st_grenadier_regiment', '1005th_rifles'),
    '特种': (17, '9b1ee038839b47ae', '10th_para_battalion', '1005th_rifles'),
    '突击队': (6, 'bfc2731c20217ee6', 'no_10_commando', '1005th_rifles'),
    '老兵': (44, '0debaa3a57ca8587', '102_grenadier_vet', '1005th_rifles'),
    '闪击': (196, '4fcaf295963c7fe2', '101st_airborne', '1005th_rifles'),
    '烟幕': (50, '45d8afeacfe94848', '104th_infantry_regiment', '1005th_rifles'),
    '守护': (124, 'df72d6a4552cc3f2', '101st_bezhitsa', '1005th_rifles'),
    '伏击': (44, 'e1e1d1c9b851d0b9', '1005th_rifles', '101_infantry_regiment'),
    '山地': (18, 'f8c540224aea3c23', '136_gebirgsjger', '1005th_rifles'),
    '隐蔽': (11, 'dbc4ff5b2c3184ef', '101st_bezhitsa', '1005th_rifles'),
    '隐秘': (11, 'dbc4ff5b2c3184ef', '101st_bezhitsa', '1005th_rifles'),
    '冲击': (33, 'df608686fadcc043', '102_grenadier', '1005th_rifles'),
    '狂热': (44, '1ebc068e8cfaa1a1', '111th_indian_brigade', '1005th_rifles'),
    '重甲': (51, '9274b2608e601956', 'a24_banshee', '1005th_rifles'),
    '钳击': (15, '7fff2ded981ac954', '101_infantry_regiment', '1005th_rifles'),
    '动员': (8, '56162c7d20317cde', '1st_airborne', '1005th_rifles'),
    '协力': (26, '5e05ed383d1ff323', '18_infantry_regiment', '1005th_rifles'),
    '打捞': (9, 'c83329e2af7fdfa7', '118th_mixed_regiment', '1005th_rifles'),
    '主国': (284, 'b45b8584d62b7290', '101st_airborne', '1005th_rifles'),
}
CONTEXT = {'主国': {'main_nation': 'USA'}}
REQUIRED = ('精英', '海军', '流亡', '特种', '主国', '老兵', '山地', '守护', '隐蔽',
            '冲击', '烟幕', '伏击', '闪击')


def digest(ids):
    return hashlib.sha256(('\n'.join(ids)).encode('utf-8')).hexdigest()[:16]


class BasisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_required_words_are_all_covered_with_a_basis(self):
        described = wf.describe()
        self.assertEqual(described['required_missing'], [])
        for word in REQUIRED:
            with self.subTest(word=word):
                basis = wf.word_basis(word)
                self.assertTrue(basis, word)
        self.assertIn('R21', wf.word_basis('精英'))
        self.assertIn('R22', wf.word_basis('海军'))
        self.assertIn('R23', wf.word_basis('流亡'))
        self.assertIn('R26', wf.word_basis('特种'))
        self.assertIn('R24', wf.word_basis('主国'))
        self.assertIn('R15', wf.word_basis('老兵'))
        self.assertIn('KEYWORD_NAMES', wf.word_basis('山地'))

    def test_resolved_and_unresolved_lists_agree_with_the_judges(self):
        self.assertEqual(wf.describe()['resolved_count'], len(wf.RESOLVED))
        self.assertEqual(set(wf.RESOLVED) | set(wf.CONTEXT_DEPENDENT) | set(wf.UNRESOLVED),
                         set(wf.word_basis(w) and w for w in list(wf.RESOLVED)
                             + list(wf.CONTEXT_DEPENDENT) + list(wf.UNRESOLVED)))
        for word in ('研发', '明牌', '构筑之外的', '相近'):
            with self.subTest(word=word):
                self.assertIn(word, wf.UNRESOLVED)
                self.assertTrue(wf.UNRESOLVED[word])

    def test_unresolved_words_are_never_true_for_any_card(self):
        """缺依据的词：**没有任何一张卡**判 True，全部 None（判不出 ≠ 不匹配）。"""
        for word in sorted(wf.UNRESOLVED):
            values = set()
            for card_id in self.facts.catalog.cards:
                values.add(wf.matches_word(self.facts, card_id, word))
            with self.subTest(word=word):
                self.assertEqual(values, {None}, word)

    def test_unknown_words_and_bad_inputs_return_none(self):
        cases = (('不存在的词', 'mito_regiment'), ('', 'mito_regiment'),
                 ('   ', 'mito_regiment'), ('精英', 'no_such_card'), ('精英', None), (None, 'mito_regiment'))
        for word, inst in cases:
            with self.subTest(word=word, inst=inst):
                self.assertIsNone(wf.matches_word(self.facts, inst, word))


class PinnedHitSetTests(unittest.TestCase):
    """② 命中集合冻结：每个已解析词在全池的命中张数与摘要。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _hit_ids(self, word):
        context = CONTEXT.get(word)
        return [cid for cid in sorted(self.facts.catalog.cards)
                if wf.matches_word(self.facts, cid, word, context) is True]

    def test_every_pinned_word_matches_the_frozen_reading(self):
        self.assertEqual(set(PINNED), set(wf.RESOLVED) | set(wf.CONTEXT_DEPENDENT))
        for word, (count, want_digest, positive, negative) in PINNED.items():
            with self.subTest(word=word):
                hit = self._hit_ids(word)
                self.assertEqual(len(hit), count, word)
                self.assertEqual(digest(hit), want_digest, word)
                self.assertIn(positive, hit, '%s 正例 %s 未被命中' % (word, positive))
                self.assertNotIn(negative, hit, '%s 反例 %s 被误命中' % (word, negative))

    def test_resolved_words_are_never_none_for_pool_cards(self):
        for word in list(wf.RESOLVED) + list(wf.CONTEXT_DEPENDENT):
            context = CONTEXT.get(word)
            with self.subTest(word=word):
                for card_id in ('mito_regiment', 'a_few_good_men', 'hms_hermes'):
                    self.assertIsInstance(wf.matches_word(self.facts, card_id, word, context),
                                          bool, '%s/%s' % (word, card_id))


class FieldSemanticsTests(unittest.TestCase):
    """正例的**字段**必须真的成立（不是把判据抄一遍就算过）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_elite_is_rarity_field(self):
        self.assertEqual(self.facts.catalog.cards['101st_airborne'].get('rarity'), 'Elite')
        self.assertNotEqual(self.facts.catalog.cards['1005th_rifles'].get('rarity'), 'Elite')
        self.assertTrue(wf.matches_word(self.facts, '101st_airborne', '精英'))
        self.assertFalse(wf.matches_word(self.facts, '1005th_rifles', '精英'))

    def test_navy_is_name_prefix_with_the_r22_exclusion(self):
        for card_id in ('hms_belfast', 'hms_hermes', 'uss_archerfish', 'ijn_shinano'):
            with self.subTest(card_id=card_id):
                name = self.facts.catalog.cards[card_id].get('name') or ''
                self.assertTrue(name.upper().startswith(effect_lang.NAVY_NAME_PREFIXES), name)
                self.assertTrue(wf.matches_word(self.facts, card_id, '海军'))
        # goal 轮 89（所有者 2026-10-17）：海军＝**纯牌名前缀**规则 ⇒ 旧 R22 对 `hms_talbot` 的排除**作废**，
        # 它现在按前缀算海军牌（旧断言写的是新裁定**之前**的读数，按事实同步）
        self.assertTrue(wf.matches_word(self.facts, 'hms_talbot', '海军') is True,
                        '新裁定下 hms_talbot 按前缀算海军')
        self.assertFalse(wf.matches_word(self.facts, 'fw_190_jagdbomber', '海军'))

    def test_exile_is_the_exile_field(self):
        for card_id in ('1st_grenadier_regiment', 'm_s_406'):
            with self.subTest(card_id=card_id):
                self.assertTrue(self.facts.catalog.cards[card_id].get('exile'))
                self.assertTrue(wf.matches_word(self.facts, card_id, '流亡'))
        self.assertFalse(wf.matches_word(self.facts, 'mito_regiment', '流亡'))

    def test_special_follows_the_ruling_id_list(self):
        self.assertTrue(SPECIAL_IDS)
        self.assertTrue(wf.matches_word(self.facts, '10th_para_battalion', '特种'))
        self.assertTrue(wf.matches_word(self.facts, 'kings_own_scottish', '特种'),
                        'R29：kings_own_scottish 属于特种')
        self.assertFalse(wf.matches_word(self.facts, 'queens_own', '特种'),
                         'R29：queens_own 不属于特种')
        self.assertFalse(wf.matches_word(self.facts, 'mito_regiment', '特种'))

    def test_commando_is_the_ruling_subset_of_special_ids(self):
        commandos = {cid for cid in SPECIAL_IDS if cid.endswith('_commando')}
        self.assertEqual(len(commandos), 6)
        for card_id in sorted(commandos):
            with self.subTest(card_id=card_id):
                self.assertTrue(wf.matches_word(self.facts, card_id, '突击队'))
        self.assertFalse(wf.matches_word(self.facts, 'ox_and_bucks', '突击队'),
                         '伞兵／边民团是特种但不是突击队')

    def test_veteran_is_the_veteranof_token_and_base_is_not_veteran(self):
        raw = self.facts.raw_attributes.get('102_grenadier_vet') or []
        self.assertTrue(any(str(a).startswith('VeteranOf:') for a in raw), raw)
        self.assertTrue(wf.matches_word(self.facts, '102_grenadier_vet', '老兵'))
        self.assertFalse(wf.matches_word(self.facts, '102_grenadier', '老兵'),
                         'R15：本体卡不是老兵')
        base_raw = self.facts.raw_attributes.get('102_grenadier') or []
        self.assertFalse(any(str(a).startswith('VeteranOf:') for a in base_raw), base_raw)

    def test_attribute_words_follow_the_keyword_name_table(self):
        samples = {'闪击': ('blitz', '101st_airborne'), '烟幕': ('smokescreen', '104th_infantry_regiment'),
                   '守护': ('guard', '101st_bezhitsa'), '伏击': ('ambush', '1005th_rifles'),
                   '山地': ('alpine', '136_gebirgsjger'), '隐蔽': ('covert', '101st_bezhitsa'),
                   '冲击': ('shock', '102_grenadier'), '狂热': ('fury', '111th_indian_brigade'),
                   '钳击': ('pincer', '101_infantry_regiment'), '动员': ('mobilize', '1st_airborne'),
                   '协力': ('bond', '18_infantry_regiment'), '打捞': ('salvage', '118th_mixed_regiment')}
        for word, (key, card_id) in samples.items():
            with self.subTest(word=word, card_id=card_id):
                self.assertEqual(keywords.attribute_for_word(word), key, word)
                attributes = self.facts.catalog.cards[card_id].get('attributes') or []
                self.assertIn(key, attributes, (word, attributes))
                self.assertTrue(wf.matches_word(self.facts, card_id, word))
        armor = self.facts.catalog.cards['a24_banshee'].get('attributes') or []
        self.assertTrue(any(a.startswith('heavyArmor') for a in armor), armor)
        self.assertEqual(keywords.attribute_for_word('重甲'), 'heavyArmor')
        self.assertTrue(wf.matches_word(self.facts, 'a24_banshee', '重甲'))

    def test_main_nation_needs_build_context(self):
        self.assertIsNone(wf.matches_word(self.facts, 'mito_regiment', '主国'))
        self.assertIsNone(wf.matches_word(self.facts, 'mito_regiment', '主国', {'deck': ['mito_regiment']}))
        self.assertFalse(wf.matches_word(self.facts, 'mito_regiment', '主国', {'main_nation': 'USA'}))
        self.assertTrue(wf.matches_word(self.facts, 'mito_regiment', '主国', {'main_nation': 'Japan'}))
        self.assertTrue(wf.matches_word(self.facts, 'a_few_good_men', '主国', {'main_nation': 'USA'}))


class InterfaceTests(unittest.TestCase):
    """① 入口形态：实例／卡号都吃；⑤ 实例级口径；⑥ 只读。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_accepts_instance_or_card_id(self):
        inst = Instance('probe#1', '136_gebirgsjger', 'self')
        self.assertTrue(wf.matches_word(self.facts, inst, '山地'))
        self.assertTrue(wf.matches_word(self.facts, '136_gebirgsjger', '山地'))
        self.assertFalse(wf.matches_word(self.facts, inst, '闪击'))

    def test_keyword_words_are_instance_level(self):
        """授予／移除词条必须改变答案（走 keywords.has_word 的 effective_attributes）。"""
        inst = Instance('probe#2', '1005th_rifles', 'self')   # 卡面只有伏击，没有闪击
        self.assertFalse(wf.matches_word(self.facts, inst, '闪击'))
        inst.granted_keywords = {'blitz'}
        self.assertTrue(wf.matches_word(self.facts, inst, '闪击'), '授予闪击后应命中')
        inst.removed_keywords = {'blitz'}
        self.assertFalse(wf.matches_word(self.facts, inst, '闪击'), '移除闪击后不应命中')
        self.assertTrue(wf.matches_word(self.facts, inst, '伏击'), '伏击不受影响')
        self.assertFalse(wf.matches_word(self.facts, inst, '精英'),
                         '卡级词不看实例修正（精英仍是 False）')

    def test_is_read_only_and_deterministic(self):
        inst = Instance('probe#3', '101st_airborne', 'self')
        before = (inst.damage, set(inst.granted_keywords or ()), set(inst.removed_keywords or ()),
                  inst.zone, inst.owner)
        first = [wf.matches_word(self.facts, inst, word) for word in REQUIRED]
        second = [wf.matches_word(self.facts, inst, word) for word in REQUIRED]
        self.assertEqual(first, second, '同一输入必须逐字段一致')
        self.assertEqual((inst.damage, set(inst.granted_keywords or ()),
                          set(inst.removed_keywords or ()), inst.zone, inst.owner), before)

    def test_any_and_all_combinators(self):
        self.assertTrue(wf.matches_any(self.facts, 'hms_hermes', ['海军', '不存在的词']))
        self.assertIsNone(wf.matches_any(self.facts, 'mito_regiment', ['山地', '不存在的词']),
                          '没有 True 且出现判不出 ⇒ None（拒绝优先）')
        self.assertFalse(wf.matches_any(self.facts, 'mito_regiment', ['山地', '海军']))
        self.assertTrue(wf.matches_all(self.facts, '101st_airborne', ['精英', '闪击']))
        self.assertFalse(wf.matches_all(self.facts, '101st_airborne', ['精英', '山地']))
        self.assertIsNone(wf.matches_all(self.facts, '101st_airborne', ['精英', '不存在的词']))

    def test_describe_is_consistent(self):
        described = wf.describe()
        self.assertEqual(described['resolved_count'], len(wf.RESOLVED))
        self.assertEqual(described['required_missing'], [])
        self.assertEqual(set(described['context_dependent']), set(wf.CONTEXT_DEPENDENT))
        self.assertEqual(set(described['unresolved']), set(wf.UNRESOLVED))
        self.assertEqual(set(described['basis']), set(wf.RESOLVED) | set(wf.CONTEXT_DEPENDENT))


if __name__ == '__main__':
    unittest.main(verbosity=2)
