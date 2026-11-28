"""亡计类授予回归（第三十四批，ITEM-0091 授予族第二片）。

**只接两张**（其余亡计类授予需卡级/元机制，如实推迟）：
  · greater_purpose「使所有友方单位获得：“亡计：抽 1 张牌。”」→ 授予存储；
    **现行执行由 death_rules.resolve_death 读取 granted_deathrattles 并 pop 一次**。
    batch-53 冻结快照保留旧缺陷；当前源码修复见 ITEM-0093 回归。
  · duty_is_a_mountain「使所有友方单位获得：“本单位的亡计额外触发一次。”」→ 授予标记，
    消费者是 death_rules.death_multiplier_sources（本批新增读取）。
"""
import sys
import pathlib as _pathlib
import unittest

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                    # noqa: E402
from scenario import build_state                               # noqa: E402
from actions import Actions                                    # noqa: E402
from triggers import RuleRegistry                              # noqa: E402
from damage import damage_unit                                 # noqa: E402
import death_rules                                             # noqa: E402


class DeathrattleGrantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _kill_with_grant(self, victim_card):
        gs = build_state(self.facts, {'self': {'cp': 12, 'hand': ['greater_purpose'],
                                               'support': [victim_card],
                                               'deck': ['production_order'] * 6}, 'opp': {'cp': 0}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        played = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(played['ok'], played.get('reason'))
        self.assertEqual(len(played['granted_to']), 1, '应授予在场的那个友方单位')
        self.assertTrue(played['granted_to'][0].startswith(victim_card))
        victim = [u for u in gs.players['self'].units_on_board() if u.card_id == victim_card][0]
        hand_before = len(gs.players['self'].hand)
        damage_unit(actions, victim, 99)
        return len(gs.players['self'].hand) - hand_before

    def test_granted_deathrattle_fires_exactly_once(self):
        """用**本身没有亡计**的单位做受试者 → 只应因被授予的亡计抽 1 张。

        注：先前误用 102nd_rifles（它自带「亡计：抽 1 张牌。」）→ 实测 +2 是正确的
        （自有 1 ＋ 授予 1），不是缺陷。
        """
        self.assertEqual(self._kill_with_grant('16th_rifles'), 1,
                         '被授予的亡计「抽 1 张牌」必须执行且只执行一次')

    def test_granted_deathrattle_adds_to_the_units_own_deathrattle(self):
        """阳性交叉验证：自带亡计的 102nd_rifles → 自有 1 ＋ 授予 1 ＝ 2。"""
        self.assertEqual(self._kill_with_grant('102nd_rifles'), 2,
                         '自有亡计与被授予亡计应各自结算一次')

    def test_duty_is_a_mountain_marks_multiplier(self):
        gs = build_state(self.facts, {'self': {'cp': 12, 'hand': ['duty_is_a_mountain'],
                                               'support': ['61st_infantry_regiment']}, 'opp': {'cp': 0}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        played = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(played['ok'], played.get('reason'))
        flags = getattr(gs, 'granted_flags', {}) or {}
        marked = [key for key, values in flags.items()
                  if key.startswith('61st_infantry_regiment') and '本单位的亡计额外触发一次' in values]
        self.assertEqual(len(marked), 1, '被授予的翻倍标记必须写在在场单位上')
        self.assertEqual(death_rules.death_multiplier_sources(actions, 'self'), marked,
                         '被授予的翻倍标记必须被死亡层读到')


if __name__ == '__main__':
    unittest.main(verbosity=2)
