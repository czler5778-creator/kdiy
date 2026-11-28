"""错模板修正 + 实例授予（goal 轮 58）：`7075_aluminium`
「将 3 张“A6M2 零战”加入手中，使其花费为 0，获得：“亡计：将 1 张本单位的复制加入手中，使其花费为 0。”」。

**修正的错模板**：此前该卡被 `set_cost_zero`（或 `add_named_to_hand`）认领——前者需要目标、只改花费、
**从不加手牌**，后者会丢掉"花费为 0"与授予尾句 ⇒ 主动效果整段丢失（两把尺都看不见）。
本批：新模板 `add_named_cards_cost_zero`（加入 + 置 0 + 容忍编译侧残句）＋`plan_instance_grant`
（从**原文**取「，获得：“…”」）＋`play_order` 把授予挂到**主句刚创建的手牌实例**上。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
from damage import destroy_unit
import grant_ability

CARD = '7075_aluminium'
TOKEN = 'a6m2_zero'


class AddNamedCostZeroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, play=True):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': [CARD]},
                                      'opp': {'cp': 30, 'support': ['irish_guards']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        if play:
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            result = actions.play_order('self', order)
            assert result['ok'], result
            return gs, actions, result
        return gs, actions, None

    def test_compiles_to_the_correct_template_not_the_wrong_one(self):
        compiled = compile_effect((self.facts.get(CARD)['effect'] or '').strip(), 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'add_named_cards_cost_zero',
                         '不得再被 set_cost_zero／add_named_to_hand 抢走（错模板会丢主动效果）')
        # 对照：真正的 `set_cost_zero` 形状仍归它
        twin = compile_effect('使其花费为 0。', 'order')
        self.assertEqual((twin or {}).get('name'), 'set_cost_zero')

    def test_three_cards_are_added_at_zero_cost(self):
        gs, _actions, result = self._setup()
        added = result.get('added') or []
        self.assertEqual(len(added), 3, '应加入 3 张')
        instances = [i for i in gs.players['self'].hand if i.card_id == TOKEN]
        self.assertEqual(len(instances), 3)
        for inst in instances:
            self.assertEqual(inst.current_cost(gs.facts, gs=gs), 0,
                             '每张都应"花费为 0"')

    def test_the_instance_grant_lands_on_those_hand_cards(self):
        gs, _actions, result = self._setup()
        grant = result.get('instance_grant') or {}
        self.assertEqual(grant.get('kind'), 'deathrattle')
        self.assertEqual(sorted(grant.get('granted') or []), sorted(result['added']))
        store = gs.granted_deathrattles or {}
        for iid in result['added']:
            self.assertIn(iid, store, '每张新实例都应挂上授予亡计')

    def test_granted_deathrattle_fires_when_that_card_dies(self):
        gs, actions, result = self._setup()
        token = next(i for i in gs.players['self'].hand if i.card_id == TOKEN)
        deploy = actions.deploy('self', token)
        if deploy.get('event'):
            actions.drain_events(deploy['event'])
        actions.drain_events()
        hand_before = len(gs.players['self'].hand)
        destroy_unit(actions, token, reason='守卫测试：授予亡计')
        actions.drain_events()
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1,
                         '授予亡计的内层「将 1 张本单位的复制加入手中」应真的生效')

    def test_without_playing_nothing_is_granted(self):
        gs, _actions, _ = self._setup(play=False)
        self.assertFalse(getattr(gs, 'granted_deathrattles', None), '未打出时不得有授予（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, _actions, result = self._setup()
            snaps.append((sorted(result['added']),
                          [i.current_cost(gs.facts, gs=gs)
                           for i in gs.players['self'].hand if i.card_id == TOKEN]))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
