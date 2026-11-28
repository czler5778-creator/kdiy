"""亡计批次的**顺序无关性**回归（验证方 IND-B51-001）。

**缺陷原状**：`damage_all_by_action_cost`（rasputitsa）缺 begin/end_death_batch 时，
同一棋盘、只把「友方亡计触发两次」来源放在阵线**第 1 位 vs 最后一位**，亡计结算次数不同
（验证方实测 2 vs 4）——结果依赖阵线顺序。

**本回归**：同一棋盘只换阵线顺序，亡计结算次数必须**相同**且 > 0。
"""
import sys
import pathlib as _pathlib
import unittest

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                    # noqa: E402
from scenario import build_state                               # noqa: E402
from actions import Actions                                    # noqa: E402
from triggers import RuleRegistry                              # noqa: E402
from effect_lang import compile_effect                         # noqa: E402
from death_rules import supported_death_kind                   # noqa: E402

MULT = '友方亡计触发两次'


def _cards(facts):
    source = [cid for cid, c in facts.catalog.cards.items() if MULT in (c.get('effect') or '')]
    death = [cid for cid, c in facts.catalog.cards.items()
             if '亡计' in (c.get('effect') or '')
             and supported_death_kind(cid, c.get('effect') or '') is not None]
    aoe = [cid for cid, c in facts.catalog.cards.items()
           if (compile_effect(c.get('effect') or '', c.get('type')) or {}).get('name')
           == 'damage_all_by_action_cost']
    return source, death, aoe


def _death_count(aoe_text, arrangement):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': 20, 'support': list(arrangement)}, 'opp': {'cp': 20}})
    for unit in gs.players['self'].units_on_board():
        # 预置伤害：任何 >0 的伤害都足以致死（消除"伤害量不足"这一无关变量）
        unit.damage = max(0, unit.current_stats(facts)['defense'] - 1)
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    seen = []
    original = actions.queue_event

    def spy(event):
        seen.append(event)
        return original(event)

    actions.queue_event = spy
    compiled = compile_effect(aoe_text, 'order')
    compiled['run'](actions, 'opp')          # 由 opp 打出：该执行器会扫双方棋盘
    return len([e for e in seen
                if 'death_trigger' in str(getattr(e, 'kind', None) or getattr(e, 'name', None))])


class DeathBatchOrderIndependenceTests(unittest.TestCase):
    def setUp(self):
        self.facts = CardFacts()
        self.source, self.death, self.aoe = _cards(self.facts)
        if not self.source or len(self.death) < 3 or not self.aoe:
            self.skipTest('卡池素材不足（需 1 来源 + 3 存活亡计 + 1 张 damage_all_by_action_cost）')

    def test_action_cost_aoe_is_order_independent(self):
        text = self.facts.get(self.aoe[0])['effect'].strip()
        four = [self.source[0]] + self.death[:3]
        first = _death_count(text, four)
        last = _death_count(text, list(reversed(four)))
        self.assertGreater(first, 0, '批次内必须有亡计结算（否则本回归无意义）')
        self.assertEqual(first, last,
                         '同一棋盘只换阵线顺序时结果必须相同（验证方 IND-B51-001：原为 2 vs 4）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
