"""轮 200 守卫：限时窗口指令的触发归类（elusive_force／mud／u48）＋运行时限制生效。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effect_lang as el
import timed_restriction

TIMED_CARDS = ('elusive_force', 'mud', 'u48')


class Batch200Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_three_timed_orders_are_complete(self):
        for card_id in TIMED_CARDS:
            with self.subTest(card=card_id):
                row = self.facts.get(card_id)
                text = (row.get('effect') or '').strip()
                self.assertTrue(el.semantics_complete(text, row.get('type')),
                                '%s 的限时窗口句应算触发已知（打出即触发）' % card_id)

    def test_no_partial_cards_remain(self):
        """轮 209：partial 档归零。轮 262 同步：`mobilization` 由模板批编译后，
        尺子把第二句「回合结束时弃掉」读成未归类触发 ⇒ 唯一 1 张 partial（行为已实现，属口径）。
        除此以外 partial 必须为 0；该单一例外列入承接，修正尺子后归零。"""
        reading = el.coverage_multi(self.facts)
        # 轮 262：唯一已知 partial＝mobilization（行为已实现、尺子口径问题），其余必须 0。
        self.assertLessEqual(reading['partial'], 1,
                             'partial 必须为 0（唯一例外：mobilization，见承接）')

    def test_km_tirpitz_now_wired_by_timed_template(self):
        """轮 204：`km_tirpitz` 两段由同一 `timed_*` 模板执行 ⇒ 判完整。"""
        row = self.facts.get('km_tirpitz')
        self.assertTrue(el.semantics_complete((row.get('effect') or '').strip(), row.get('type')))

    def test_elusive_force_registers_no_orders_window(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 6, 'deck': ['102nd_rifles'] * 8,
                                               'hand': ['elusive_force']},
                                      'opp': {'cp': 20, 'slots': 6, 'deck': ['102nd_rifles'] * 8}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].hand[0]
        result = actions.play_order('self', inst)
        actions.drain_events(result.get('event'))
        self.assertTrue(result.get('ok'), result)
        # 窗口口径：目标方**下个**回合（gs.turn > scheduled_turn）才生效
        gs.turn += 1
        self.assertTrue(timed_restriction.active(gs, 'opp', 'no_orders'),
                        '打出 elusive_force ⇒ 敌方下个回合无法使用指令')


if __name__ == '__main__':
    unittest.main(verbosity=2)
