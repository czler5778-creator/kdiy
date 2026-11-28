"""R41 被动触发选靶复核工具回归（goal 轮 165）。

所有者裁定 R41：被动触发**不会**有"需要玩家选靶"的效果；选靶只在使用时（指令打出/单位部署）。
本工具对全池「模板声明 requires_target」的卡做三分类，并冻结**当前结论**：
  · 指令使用时选靶（合法）；
  · 单位部署时选靶（合法）；
  · 被动触发 + 牌文点名对象（疑似）——当前仅 `1st_marines`，且其对象是**唯一的总部**（确定性对象，非玩家选择）⇒ 非误绑。
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

import passive_target_audit  # noqa: E402


class PassiveTargetAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = passive_target_audit.audit()

    def test_four_buckets_present(self):
        for key in ('passive_requires_target', 'trigger_no_player_target',
                    'order_requires_target', 'unit_deploy_requires_target'):
            self.assertIn(key, self.data)

    def test_only_one_suspect_and_it_is_a_deterministic_object(self):
        suspects = self.data['passive_requires_target']
        self.assertEqual([row['card_id'] for row in suspects], ['1st_marines'])
        row = suspects[0]
        self.assertIn('友方总部', row['text'],
                      'R41：被动触发只允许确定性对象（友方唯一总部）或事件上下文，不得是玩家选择')
        self.assertFalse(row['use_time'])

    def test_legal_buckets_are_substantial(self):
        # 下限只做量级守卫（新增卡会自然增长，不需要精确 pin）
        self.assertGreaterEqual(len(self.data['order_requires_target']), 200)
        self.assertGreaterEqual(len(self.data['unit_deploy_requires_target']), 100)


if __name__ == '__main__':
    unittest.main(verbosity=2)
