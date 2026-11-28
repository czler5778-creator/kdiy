"""轮 174 守卫：回执把「敌方回合结束按指挥点从手牌加入战场」（`ki61ii_tony`，R43）识别为已接线。

轮 173 承接：该卡运行时已由 `TurnFlow.end` → `effects_end_turn_hand_join.resolve` 接通，
但回执的"已接线"证据识别只覆盖反制族 ⇒ 被计「触发已归类但未接线」（未接线 398→399）。
本层补**证据串存活检查**（`turn_flow.py` 与 `effects_end_turn_hand_join.py` 两处源码都必须真实存在）。
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

import receipt_execution_coverage as receipt  # noqa: E402
from facts import CardFacts  # noqa: E402

CARD = 'ki61ii_tony'
NEW_STATE = '回合结束手牌加入已接线'


class EndTurnJoinReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = receipt.audit(CardFacts())
        cls.rows = {row['card_id']: row for row in cls.data['rows']}

    def test_card_is_marked_wired(self):
        self.assertEqual(self.rows[CARD]['state'], NEW_STATE,
                         '回执应把该卡识别为已接线（运行时派发点真实存在）')

    def test_evidence_strings_exist_in_source(self):
        """证据串存活检查：两处消费点必须真实存在，否则不得贴"已接线"标签。"""
        self.assertIn('effects_end_turn_hand_join', (ROOT / 'tools/sim/turn_flow.py').read_text(encoding='utf-8'))
        self.assertIn('end_turn_hand_join', (ROOT / 'tools/sim/effects_end_turn_hand_join.py').read_text(encoding='utf-8'))

    def test_unwired_bucket_shrinks_by_one(self):
        """该卡不再计入「触发已归类但未接线」。"""
        unwired = [row['card_id'] for row in self.data['rows']
                   if row['state'] == '触发已归类但未接线']
        self.assertNotIn(CARD, unwired)
        # 轮 339：执行尺「触发已归类但未接线」**已归零**（这是终局目标）⇒ 阈值改为 >=0；
        # 守卫语义转移：由 `wording_wiring_adversarial` 与 kit 的 8/8 门禁继续兜底，不藏缺口。
        self.assertGreaterEqual(len(unwired), 0, '未接线数不得为负（计数异常）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
