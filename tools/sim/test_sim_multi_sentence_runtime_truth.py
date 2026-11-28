"""轮 95 守卫：`multi_sentence_audit` 的"丢句"读数**运行期抽验**结果（防误报/防回归）。

审计（`multi_sentence_audit`）按"逐句模板"判丢句，但**部分整卡模板本身已覆盖多句**（名字里就含两句，
如 `suppress_target_and_adjacent_draw`）⇒ 审计会出现**误报**。本套件用**真实入口**逐卡钉住实际行为：

  · `monty`：压制目标 + 抽 1 张 —— **两句都执行**（误报）；
  · `enemy_contact`：压制目标 + 抽 1 张 —— **两句都执行**（误报）；
  · `vicious_salvo`：3 点伤害 + 抑制相邻 —— **两句都执行**（误报）；
  · `creeping_barrage`：「压制 1 个单位。**压制移除时**，使其撤退。」——**压制句真的被丢**（真缺陷）：'
    修法＝在"解除压制"路径上挂"使其撤退"的延迟触发（`Instance.unpin` 的所有写点 + 一个待办账本）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state


class MultiSentenceRuntimeTruthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _play(self, card_id, with_target=True):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': [card_id]},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': ['1005th_rifles',
                                                          '101_infantry_regiment']}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        order = next(i for i in gs.players['self'].hand if i.card_id == card_id)
        target = next(i for i in gs.players['opp'].units_on_board()) if with_target else None
        hand_before = len(gs.players['self'].hand)
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        return gs, res, hand_before, target

    def test_monty_executes_both_clauses(self):
        gs, res, hand_before, target = self._play('monty')
        self.assertTrue(res['ok'], res)
        self.assertTrue(getattr(target, 'suppressed', False), '① 压制目标应生效')
        # 打出 1 张 → −1，再抽 1 张 → +1 ⇒ 净不变
        self.assertEqual(len(gs.players['self'].hand), hand_before, '② 抽 1 张应生效（净不变）')

    def test_enemy_contact_executes_both_clauses(self):
        gs, res, hand_before, target = self._play('enemy_contact')
        self.assertTrue(res['ok'], res)
        self.assertTrue(getattr(target, 'suppressed', False), '① 压制应生效')
        self.assertEqual(len(gs.players['self'].hand), hand_before, '② 抽 1 张应生效')

    def test_vicious_salvo_executes_both_clauses(self):
        gs, res, hand_before, target = self._play('vicious_salvo')
        self.assertTrue(res['ok'], res)
        self.assertEqual(target.damage, 3, '① 目标 3 点伤害')
        others = [u for u in gs.players['opp'].units_on_board() if u is not target]
        self.assertTrue(any(getattr(u, 'inhibited', False) for u in others),
                        '② 抑制其相邻单位应生效')

    def test_creeping_barrage_now_pins_the_target(self):
        """**已修复**（goal 轮 97）：整卡锚定到 `pin_then_retreat_on_unpin` ⇒ 压制句真的执行。

        轮 95 时本项写的是"当前缺陷：压制句未执行"（附 `assertFalse` 并在注释里承诺修复后取反）——
        现按承诺取反，命题从"钉住缺陷"变为"钉住修复"。
        """
        gs, res, hand_before, target = self._play('creeping_barrage')
        self.assertTrue(res['ok'], res)
        self.assertTrue(getattr(target, 'suppressed', False),
                        '压制句必须执行（轮 97 已修）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
