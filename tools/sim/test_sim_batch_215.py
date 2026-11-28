"""轮 215 守卫：73rd_infantry_regiment「部署：触发上个友方回合开始后所有被消灭的友方单位的亡计」。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import damage
import effect_lang

SEVENTY_THIRD = '73rd_infantry_regiment'
MITO = 'mito_regiment'          # 亡计：对敌方总部 2 点伤害
FILLER = '101_infantry_regiment'


class Batch215Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), support_self=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def kill(self, actions, inst, side='self'):
        return effect_lang.compile_effect('消灭 1 个单位')['run'](actions, side, inst)

    def test_replays_recent_friendly_deathrattle(self):
        gs, actions = self._setup(hand=[SEVENTY_THIRD], support_self=[MITO])
        mito = next(u for u in gs.players['self'].units_on_board() if u.card_id == MITO)
        hq_before = gs.players['opp'].hq
        self.kill(actions, mito)
        self.assertEqual(gs.players['opp'].hq, hq_before - 2, '亡计被正常结算一次')
        # 部署 73rd ⇒ 重放刚才 mito 的亡计
        card = gs.players['self'].hand[0]
        result = actions.deploy('self', card)
        actions.drain_events(result.get('event'))
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['opp'].hq, hq_before - 4, '73rd 部署重放该亡计 ⇒ 再打 2 点')

    def test_no_recent_death_no_replay(self):
        gs, actions = self._setup(hand=[SEVENTY_THIRD])
        hq_before = gs.players['opp'].hq
        card = gs.players['self'].hand[0]
        result = actions.deploy('self', card)
        actions.drain_events(result.get('event'))
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['opp'].hq, hq_before, '反例：没有被消灭的友方单位 ⇒ 不重放')
        replayed = [row for row in gs.log if row[0] == 'deploy_deathrattle_replay_73rd']
        self.assertTrue(replayed and replayed[-1][2] == [], replayed)


if __name__ == '__main__':
    unittest.main(verbosity=2)
