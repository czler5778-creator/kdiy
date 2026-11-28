"""轮 241 守卫：R48（弃牌默认口径）与 R49（转化不继承）的**结构性**核查。

R48（所有者原文）：「没有额外描述下是我方手牌弃掉，随机还是选择是需要额外描述的。」
R49（所有者原文）：「转化是把 a 变成 b 卡（b 卡最原本的数据），不继承任何东西。」

本轮不做新实现，而是把两条裁定的**现有实现事实**固化为守卫（避免后续轮次无意破坏）：
  · R49：`effects_transform_batch._convert` 必须用 `gs.new_instance(new_card_id, ...)` 造**全新实例**
    并把旧实例移入 `REMOVED`（⇒ 天然不继承伤害/加成/关键词），不得改成"原地改 card_id"。
  · R48：既有弃牌模板只在牌文**显式**写「随机／最左／选择／指定」时才按该口径处理；
    裸「弃 1 张牌」不得被随机化（必须 fail-closed 或按控制者自己手牌处理）。
"""
import inspect
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effects_transform_batch as transform_layer
from facts import CardFacts


class R49TransformGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = inspect.getsource(transform_layer._convert)

    def test_conversion_creates_brand_new_instance(self):
        self.assertIn('gs.new_instance(new_card_id, owner, zone)', self.source,
                      'R49：转化必须造 b 卡**全新实例**（原始数据）')

    def test_old_instance_is_removed_not_remapped(self):
        self.assertIn('old.move_to(REMOVED)', self.source,
                      'R49：旧实例必须移出（不继承任何状态）')
        self.assertNotIn('old.card_id = new_card_id', self.source,
                         'R49：不得原地改 card_id（那会继承伤害/加成）')

    def test_no_state_copy_from_old(self):
        for token in ('old.attack_delta =', 'old.damage = ', 'old.granted_keywords'):
            self.assertNotIn(token, self.source, 'R49：不得从旧实例复制状态：%s' % token)


class R48DiscardDefaultGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.sim = pathlib.Path(__file__).resolve().parent

    def test_bare_discard_cards_are_not_randomised(self):
        """裸「弃 1 张牌」不得被当成随机弃（R48：随机需显式描述）。"""
        for path in sorted(self.sim.glob('*.py')):
            if path.name.startswith('test_'):
                continue
            text = path.read_text(encoding='utf-8')
            for match in re.finditer(r'弃 *1 *张牌', text):
                window = text[max(0, match.start() - 24):match.end() + 24]
                if '随机' not in window and 'random' not in window.lower():
                    # 只允许出现在注释/文档里；出现在正则字面量里即要求人工核对
                    self.assertNotIn('re.compile', window,
                                     '%s 里出现未加「随机」的弃牌正则，需按 R48 复核：%r'
                                     % (path.name, window))

    def test_pool_has_no_ambiguous_bare_discard_instruction(self):
        """卡池里裸「弃 1 张牌」只应是观察者文本（当前池仅 `b5n_kate`）。"""
        hits = []
        for cid in sorted(self.facts.catalog.cards):
            text = (self.facts.get(cid).get('effect') or '').replace('\r', ' ').strip()
            if re.search(r'弃 *(?:掉)? *1 *张牌', text) and not any(
                    word in text for word in ('随机', '最左', '选择', '指定')):
                hits.append(cid)
        self.assertEqual(hits, ['b5n_kate'],
                         'R48：裸弃牌指令应已按"控制者自己手牌"实现或是观察者；出现新卡需复核')


if __name__ == '__main__':
    unittest.main(verbosity=2)
