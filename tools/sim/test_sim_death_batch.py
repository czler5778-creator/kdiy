"""亡计「同批同时离场」的回归测试（第二十八批）。

**依据**：所有者 A1 客户端读数（2026-10-10）——同批死亡 4 张（含 1 张「友方亡计触发两次」来源，
该来源自身无亡计）→ 亡计结算 **6** 次；即 3 张有亡计者各触发 2 次 ⇒ **同批同时离场的来源仍计入**
（与 PLAYER-015「亡计生效时被消灭的单位不算已离场」一致）。

实现口径：**同一次效果结算＝一个批次**（当前接线点＝群体伤害执行器 aoe_damage_all）。
"""
import sys
import pathlib as _pathlib
import unittest

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                    # noqa: E402
from scenario import build_state                              # noqa: E402
from actions import Actions                                   # noqa: E402
from triggers import RuleRegistry                             # noqa: E402
from effect_lang import compile_effect                        # noqa: E402
from death_rules import supported_death_kind                  # noqa: E402

MULT = '友方亡计触发两次'
AOE = '对所有敌方单位造成 99 点伤害。'


def _cards(facts):
    source = [cid for cid, c in facts.catalog.cards.items() if MULT in (c.get('effect') or '')]
    death = [cid for cid, c in facts.catalog.cards.items()
             if '亡计' in (c.get('effect') or '')
             and supported_death_kind(cid, c.get('effect') or '') is not None]
    return source, death


def _count_death_triggers(units):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': 20, 'support': list(units)}, 'opp': {'cp': 20}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    seen = []
    original = actions.queue_event

    def spy(event):
        seen.append(event)
        return original(event)

    actions.queue_event = spy
    compiled = compile_effect(AOE, 'order')
    compiled['run'](actions, 'opp')
    return len([e for e in seen
                if 'death_trigger' in str(getattr(e, 'kind', None) or getattr(e, 'name', None))])


class DeathBatchTests(unittest.TestCase):
    def setUp(self):
        self.facts = CardFacts()
        self.source, self.death = _cards(self.facts)
        if not self.source or len(self.death) < 3:
            self.skipTest('卡池素材不足（需要 1 张翻倍来源 + 3 张有冻结亡计的卡）')

    def test_same_batch_source_still_counts(self):
        """4 死（1 来源无亡计 + 3 有亡计）→ 3×2 = 6（所有者读数）。"""
        units = [self.source[0]] + self.death[:3]
        self.assertEqual(_count_death_triggers(units), 6,
                         '同批同时离场的翻倍来源必须仍计入（所有者 A1 读数＝6；W-01 后复测仍为 6）')

    def test_without_source_is_single(self):
        """对照：无来源 → 3 次。"""
        self.assertEqual(_count_death_triggers(self.death[:3]), 3, '无来源时不得翻倍')


if __name__ == '__main__':
    unittest.main(verbosity=2)
