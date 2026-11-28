"""多触发逐段复核回归（ITEM-0091-RECEIPT-MULTI-TRIGGER-COVERAGE，第六批）。

背景：per-card state 原本按"命中的那条触发"给，一张牌**追加**一条未接线从句后仍读作「已接线」
（task-4 反例）。本文件钉住修正后的行为：

  ①被复核移出的卡必须**真的**带未接线段（逐段用同一个判据复算，不是只看状态名）；
  ②逐段都有落点的多触发卡**必须留在已接线**（例如 `102nd_rifles`）；
  ③反例注入：给一张已接线卡追加一条未接线从句 → 复核必须把它移出（用合成 row 直接驱动扫描）；
  ④**集合钉死**：当前移出 24 张，多一张少一张都要显式更新（口径变化不得静默）；
  ⑤L2 派生必须与复核一致：被移出的单位不得出现在 `turn_support_manifest` 里。
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
import machine_turn_support  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402

# 第七批实测移出的 **2 张**（触发级：引擎 trigger_known 判 unknown）。
# 第六批旧实现曾移出 24 张，但 task-11 对抗性验证证明其中 4 张是**误伤**（续写句继承 部署 触发）、
# 16 张**标注指错段**；Lead 据此改为复用引擎自己的触发裁决，并把误伤卡变成回归守卫
# （见 test_sim_multi_trigger_adversarial.py）。数量变化必须显式改这里并说明原因。
PINNED_UNWIRED = set()
    # 轮 342/343：T02 五张认账（kv2/the_rangers/national_fire_service/t19/inf2）、
    # 轮 343 R67 后 c6n_saiun 反制封印接消费者 ⇒ 多触发缺口清零。新增缺口必须显式加回这里并说明。
# 第六批旧实现误伤、现已修好的卡（新实现不得再移出）
FORMER_FALSE_ALARMS = ('336th_guards_naval', '106th_infantry_regiment',
                       '36th_cavalry', '654th_rifles')


class MultiTriggerCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = receipt.audit(cls.facts)
        cls.rows = {row['card_id']: row for row in cls.report['rows']}
        cls.moved = {card_id for card_id, row in cls.rows.items()
                     if row['state'] == receipt.MULTI_TRIGGER_UNWIRED_STATE}

    def test_moved_set_is_pinned(self):
        self.assertEqual(self.moved, PINNED_UNWIRED,
                         '多触发复核的移出集合变了：收紧/放宽都必须显式更新本清单并说明')

    def test_moved_cards_really_have_an_unwired_segment(self):
        for card_id in sorted(self.moved):
            row = self.rows[card_id]
            segments = row.get('unwired_segments') or []
            self.assertTrue(segments, card_id)
            self.assertEqual(segments,
                             receipt._unknown_trigger_sentences(self.facts, card_id), card_id)
            text = self.facts.get(card_id)['effect'] or ''
            for segment in segments:
                self.assertIn(segment, text, '%s 的标注必须是牌文原文子串' % card_id)
            self.assertIn('已接线', row.get('was_state') or '',
                          '只有原本读作已接线的卡才会被复核移出')

    def test_former_false_alarms_stay_wired(self):
        """第六批旧实现误伤过的 4 张：必须留在已接线（对抗性验证回归守卫）。"""
        for card_id in FORMER_FALSE_ALARMS:
            self.assertNotIn(card_id, self.moved, card_id)
            self.assertIn('已接线', self.rows[card_id]['state'])

    def test_fully_covered_multi_trigger_card_stays_wired(self):
        """`102nd_rifles`：回合开始＋亡计两段都有落点 → 必须留在已接线。"""
        row = self.rows['102nd_rifles']
        self.assertIn('已接线', row['state'])
        self.assertEqual(receipt._unknown_trigger_sentences(self.facts, '102nd_rifles'), [])
        # 当年被判误伤的续写句样例：整卡触发都有依据 → 不在移出集合
        self.assertEqual(receipt._unknown_trigger_sentences(
            self.facts, '336th_guards_naval'), [])

    def test_injected_unwired_clause_is_caught(self):
        """反例注入：给已接线卡追加一条**引擎判不出触发**的从句 → 必须被移出。

        注意不能随便挑从句：第六批已把「（友方|敌方）回合结束时，抽 1 张牌。」接上，
        而「被敌方指令指向时，反制。」这类由 `trigger_known` 归入从句、整卡仍判 known。
        这里用引擎自身的 unknown 判定挑句子（实测 `如果两者都有，改为获得 +3+3` 属 unknown）。
        """
        card_id = '102nd_rifles'
        injected = '如果两者都有，改为获得 +3+3。'
        text = '友方回合开始时，升为老兵。亡计：抽 1 张牌。' + injected
        row = {'card_id': card_id, 'state': '回合开始已接线', 'basis': 'x'}
        facts = _FactsWithText(self.facts, card_id, text)
        unknown = receipt._unknown_trigger_sentences(facts, card_id)
        self.assertIn(injected.rstrip('。'), [s.rstrip('。') for s in unknown],
                      '注入句必须被引擎判为 unknown（实测基准；若口径变化需显式更新）')
        scanned = receipt._scan_multi_trigger(facts, {}, [row])
        self.assertEqual(row['state'], receipt.MULTI_TRIGGER_UNWIRED_STATE)
        self.assertEqual(scanned[0]['unwired'], unknown)

    def test_l2_derivation_excludes_moved_units(self):
        manifest = {row['card_id'] for row in machine_turn_support.turn_support_manifest(self.facts)}
        for card_id in sorted(self.moved):
            if self.facts.get(card_id)['type'] in machine_turn_support.UNIT_TYPES:
                self.assertNotIn(card_id, manifest, card_id)

    def test_scan_does_not_touch_non_wired_rows(self):
        """复核只收紧"已接线"的行：缺口/有意拒绝的卡状态不得被改写。"""
        for card_id, row in self.rows.items():
            if row['state'] == receipt.MULTI_TRIGGER_UNWIRED_STATE:
                self.assertIn('已接线', row['was_state'])
            if row.get('was_state'):
                self.assertEqual(row['state'], receipt.MULTI_TRIGGER_UNWIRED_STATE)


class _FactsWithText:
    """只替换某张卡的牌文，其余转发给真 facts（用于注入反例）。"""

    def __init__(self, facts, card_id, text):
        self._facts = facts
        self._card_id = card_id
        self._text = text
        self.catalog = facts.catalog
        self.raw_attributes = facts.raw_attributes

    def get(self, card_id):
        row = dict(self._facts.get(card_id))
        if card_id == self._card_id:
            row['effect'] = self._text
        return row

    def __getattr__(self, name):
        return getattr(self._facts, name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
