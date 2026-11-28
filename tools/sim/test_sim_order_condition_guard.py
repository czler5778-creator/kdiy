"""指令打出路径的「未建模条件」fail-closed 守卫回归（第十一批）。

依据：`Actions.play_order` 此前**没有**条件守卫（`turn_flow`／`event_hooks`／`death_rules`／
`deploy_effects` 都有），于是 77 张含条件标记的指令会被编译成非条件感知模板并**无条件结算**
（其中 57 张被第二把尺计作「打出即结算」）。例如
`air_superiority`「对 1 个单位造成 1 点伤害。若有友方空军，改为造成 3 点伤害。」——
没有友方空军时也会按 1 点执行（条件被丢），有友方空军时也只会执行 1 点。

判据：含条件标记且模板非条件感知 ⇒ **拒绝且零状态改动**（不扣费、不弃牌、不结算）；
条件感知模板或无条件文本 ⇒ 行为不变。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import actions  # noqa: E402
import turn_flow  # noqa: E402

# 含条件标记、整卡模板非条件感知的真实指令（此前会无条件结算）
# 轮 225：`air_superiority`／`bomber_run`／`critical_damage` 已有**条件感知模板**（两支在 run 内求值）
# ⇒ 不再是"被拒的未建模条件"。用仍未建模的 `armaments` 顶替。
# 轮 226：`attrition`／`direct_hit` 已有条件感知模板 ⇒ 换成仍未建模的 `breakthrough`。
# 轮 275：`buzz_bomb` 由 clause_chain 接管并认账（主句伤害 + 目标条件抽牌）⇒ 从 fail-closed 清单移出。
# 轮 295：`armaments` 的「改为」替换语义已由 clause_chain 接管并认账 ⇒ 从 fail-closed 清单移出。
# 轮 296：`breakthrough` 的结果绑定+群组临时行动费已接管并认账 ⇒ fail-closed 清单清空。
CONDITIONAL_ORDERS = ()
# 不含条件标记的真实指令（行为必须不变）
PLAIN_ORDERS = ('balloon_bombs', 'the_land_girls')


class PlayOrderConditionGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def play(self, card_id, target=None):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 20, 'hand': [card_id]},
            'opp': {'slots': 12, 'cp': 20, 'support': ['102nd_rifles'], 'hq': 20},
        })
        actions_ = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].hand[0]
        before = {'cp': gs.players['self'].command_points,
                  'hand': len(gs.players['self'].hand),
                  'discard': len(gs.players['self'].discard),
                  'opp_hq': gs.players['opp'].hq}
        result = actions_.play_order('self', inst, target=target)
        after = {'cp': gs.players['self'].command_points,
                 'hand': len(gs.players['self'].hand),
                 'discard': len(gs.players['self'].discard),
                 'opp_hq': gs.players['opp'].hq}
        return result, before, after

    def test_condition_bearing_orders_are_refused_with_zero_change(self):
        for card_id in CONDITIONAL_ORDERS:
            with self.subTest(card=card_id):
                result, before, after = self.play(card_id)
                self.assertFalse(result.get('ok'), (card_id, result))
                self.assertIn('未建模条件', result.get('reason') or '', card_id)
                self.assertEqual(before, after,
                                 '%s 被拒时必须零状态改动（不扣费/不弃牌/不结算）' % card_id)

    def test_plain_orders_still_play(self):
        """对照：不含条件标记的指令照常结算（守卫不得做成一刀切）。"""
        result, before, after = self.play('the_land_girls')
        self.assertTrue(result.get('ok'), result)
        self.assertNotEqual(before, after, '无条件的指令应当真的改变状态')

    def test_guard_source_matches_turn_flow(self):
        """守卫 pattern 必须与 `turn_flow` 的同名常量相同（同口径，防漂移）。"""
        self.assertEqual(actions._UNMODELED_COND_RE.pattern,
                         turn_flow._UNMODELED_COND_RE.pattern)

    def test_condition_aware_templates_match_the_conditional_layer(self):
        import re
        here = pathlib.Path(__file__).resolve().parent
        registered = list(re.findall(r"@pattern\('([^']+)'\)",
                                     (here / 'effects_conditional.py').read_text(encoding='utf-8')))
        # goal 第 39 批：**允许第二个条件层**参与——凡自声明 `CONDITION_AWARE` 的层模块都算进来
        # （`effects_conditional_combined` 的"带条件的二段式指令"整句处理条件，不再需要 fail-closed）。
        import effects_conditional_combined
        registered.extend(effects_conditional_combined.CONDITION_AWARE)
        self.assertEqual(tuple(actions._CONDITION_AWARE_TEMPLATES), tuple(registered))

    def test_guard_runs_before_payment(self):
        """守卫必须在**扣费之前**：否则被拒的指令会白扣指挥点。"""
        result, before, after = self.play('armaments')
        self.assertFalse(result.get('ok'))
        self.assertEqual(before['cp'], after['cp'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
