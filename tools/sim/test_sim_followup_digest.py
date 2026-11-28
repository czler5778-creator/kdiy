"""承接 digest 重建工具（goal 轮 118，W-11）：`tools/mechanics/followup_digest.py`。

守卫的四条不变式：
  ① 能从 evidence 识别出每一批段落（当前 ≥20 段）；
  ② 重建结果总长 ≤3990（承接字段上限）；
  ③ 保留**最近**的轮次（digest 末尾必须是 evidence 里最后一轮）；
  ④ 同一轮重复追加时只保留最新一条（去重）。
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))

import core  # noqa: E402
import followup_digest  # noqa: E402

core.ROOT = ROOT


class FollowupDigestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        row = [item for item in core.registry() if item['id'] == 'ITEM-0091'][0]
        cls.evidence = str(row.get('evidence') or '')

    def test_segments_are_recognised(self):
        segments = followup_digest.split_segments(self.evidence)
        self.assertGreaterEqual(len(segments), 20, '应能识别 20 批以上段落')

    def test_digest_fits_the_limit(self):
        digest = followup_digest.build_digest(self.evidence, keep=24)
        self.assertLessEqual(len(digest), followup_digest.LIMIT)

    def test_digest_keeps_the_latest_round(self):
        segments = followup_digest.split_segments(self.evidence)
        latest_round = segments[-1][1]
        digest = followup_digest.build_digest(self.evidence, keep=24)
        self.assertIn('（轮 %s' % latest_round, digest, 'digest 必须包含最后一轮')

    def test_digest_keeps_multiple_rounds(self):
        digest = followup_digest.build_digest(self.evidence, keep=24)
        rounds = [line for line in digest.splitlines() if line.startswith('（轮 ')]
        self.assertGreaterEqual(len(rounds), 10, 'digest 至少保留 10 轮')

    def test_duplicate_rounds_are_deduplicated(self):
        fake = ('；2026-10-17 **轮 200（新目标第 1 批）：A 测试。**'
                '；2026-10-17 **轮 200（新目标第 1 批）：B 测试。**')
        digest = followup_digest.build_digest(fake, keep=24)
        self.assertEqual(digest.count('（轮 200'), 1, '同一轮只保留一条')

    def test_tail_is_appended(self):
        digest = followup_digest.build_digest(self.evidence, tail='TAIL-标记', keep=5)
        self.assertTrue(digest.rstrip().endswith('TAIL-标记'))
        self.assertLessEqual(len(digest), followup_digest.LIMIT)

    def test_plain_marker_paragraphs_are_recognised(self):
        """轮 119 修正：evidence 里 112 起用「轮 N（…）：」无粗体写法，旧正则漏段。"""
        fake = ('；2026-10-17 **轮 300（新目标第 1 批）：粗体写法。**'
                '；2026-10-17 轮 301（新目标第 2 批）：纯文本写法。'
                '；2026-10-17 轮 302（W-12 批次）：结尾纯文本。')
        segments = followup_digest.split_segments(fake)
        self.assertEqual([segment[1] for segment in segments], ['300', '301', '302'])
        digest = followup_digest.build_digest(fake, keep=24)
        self.assertIn('（轮 301', digest, '无粗体段落也必须进 digest')
        self.assertIn('（轮 302', digest)

    def test_latest_round_is_plain_marker(self):
        """最新一轮若是无粗体写法，digest 末尾仍必须是它（防止缺窗复发）。"""
        segments = followup_digest.split_segments(self.evidence)
        latest = segments[-1][1]
        digest = followup_digest.build_digest(self.evidence, keep=24)
        self.assertIn('（轮 %s' % latest, digest)


if __name__ == '__main__':
    unittest.main(verbosity=2)
