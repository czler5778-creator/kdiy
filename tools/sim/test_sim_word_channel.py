"""可判筛选词通道的守卫测试（goal 通道级）。

被测链条：`card_word_filters.matches_word`（族批新建，逐词有裁定依据）
  → `auras` 规格的 `word` 键（`_matches` 里 `None` **不得**当匹配）
  → `effects_group_modifier_batch` 组装 `aura` 时**必须复制** `word`（否则目标集退化成"所有友方"）。

真实卡：`yak_9_pl`「使所有友方**流亡**单位具有闪击。」（R23：流亡＝卡池 `exile` 字段非空）
  · 正例：流亡单位（`yak_9_pl` 自身、`pzl_37_o`）应获得闪击；
  · 反例：非流亡单位（`bt7`）**不得**获得；
  · `None` 不变式：依据不足的词（研发／明牌／构筑之外的／相近）**不得**让 `_matches` 返回真。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import card_word_filters as cwf
import effects_group_modifier_batch as layer

SOURCE = 'yak_9_pl'          # 使所有友方流亡单位具有闪击
EXILED = 'hurricane_pl'      # 流亡（R23：`exile` 字段非空，16 张之一）
PLAIN = 'bt7'                # 非流亡
UNRESOLVED = ('研发', '明牌', '构筑之外的', '相近')


class WordChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': [SOURCE, EXILED, PLAIN]},
                                      'opp': {}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_layer_copies_the_word_key(self):
        row = self.facts.get(SOURCE)
        compiled = layer._group_aura_modifier(None, None, row['effect'].strip(), SOURCE)
        self.assertEqual(compiled['needs_slots'], [], '可判词不应再算缺槽')
        self.assertFalse(compiled['not_wired'])
        self.assertEqual(compiled['aura'].get('word'), '流亡',
                         '`word` 必须真的进 `aura`（漏了就会加成所有友方）')

    def test_only_the_exiled_units_get_the_grant(self):
        gs, actions = self._setup()
        keywords = Combat(actions).keywords
        exiled = next(i for i in gs.players['self'].units_on_board() if i.card_id == EXILED)
        plain = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        self.assertIn('blitz', keywords(exiled), '流亡单位应获得闪击（正例）')
        self.assertNotIn('blitz', keywords(plain), '非流亡单位不得获得（反例）')

    def test_unresolved_words_never_match(self):
        gs, _actions = self._setup()
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        for word in UNRESOLVED:
            with self.subTest(word=word):
                self.assertIsNone(cwf.matches_word(self.facts, unit, word),
                                  '依据不足的词必须返回 None（不得猜）')
                # `auras._matches` 必须把 None 当**不匹配**（否则会把"不确定"当"命中"结算）
                self.assertFalse(auras._matches(gs, unit, {'word': word}))

    def test_resolved_word_judges_by_the_ruling_basis(self):
        gs, _actions = self._setup()
        exiled = next(i for i in gs.players['self'].units_on_board() if i.card_id == EXILED)
        plain = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        self.assertIs(cwf.matches_word(self.facts, exiled, '流亡'), True)
        self.assertIs(cwf.matches_word(self.facts, plain, '流亡'), False)
        self.assertIsNotNone(cwf.word_basis('流亡'), '每个可判词都要能报出依据')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            keywords = Combat(actions).keywords
            snaps.append(tuple(sorted((i.card_id, 'blitz' in keywords(i))
                                      for i in gs.players['self'].units_on_board())))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
