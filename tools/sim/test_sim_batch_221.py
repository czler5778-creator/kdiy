"""轮 221 守卫：`tsu_regiment`（部署：指定 1 个单位。亡计：消灭目标单位。）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
import effect_lang

TSU = 'tsu_regiment'
FILLER = '101_infantry_regiment'


class Batch221Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), opp_support=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': list(opp_support)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def kill(self, actions, inst, side='self'):
        return effect_lang.compile_effect('消灭 1 个单位')['run'](actions, side, inst)

    def test_deploy_stores_target_then_death_rattle_kills_it(self):
        gs, actions = self._setup(hand=[TSU], opp_support=[FILLER])
        victim = gs.players['opp'].units_on_board()[0]
        card = gs.players['self'].hand[0]
        result = actions.deploy('self', card, target=victim)
        actions.drain_events(result.get('event'))
        self.assertTrue(result.get('ok'), result)
        tsu = next(u for u in gs.players['self'].units_on_board() if u.card_id == TSU)
        store = getattr(gs, 'stored_targets', None) or {}
        self.assertEqual((store.get(tsu.inst) or (None,))[0], victim.inst,
                         '部署：指定 1 个单位 ⇒ 目标应被存到 gs.stored_targets')
        self.kill(actions, tsu)
        self.assertEqual(victim.zone, 'discard', '亡计：消灭目标单位')

    def test_deploy_without_target_is_refused(self):
        gs, actions = self._setup(hand=[TSU], opp_support=[FILLER])
        card = gs.players['self'].hand[0]
        result = actions.deploy('self', card)          # 未给 target
        actions.drain_events(result.get('event'))
        rows = [r for r in (getattr(gs, 'deploy_triggers', None) or [])
                if r.get('card_id') == TSU]
        self.assertTrue(rows, '部署效果应被派发')
        self.assertFalse((rows[-1].get('result') or {}).get('ok'),
                         '反例：部署未给目标 ⇒ fail-closed 零改动')
        tsu = next(u for u in gs.players['self'].units_on_board() if u.card_id == TSU)
        self.assertNotIn(tsu.inst, getattr(gs, 'stored_targets', {}) or {})

    def test_death_rattle_noop_when_target_already_gone(self):
        gs, actions = self._setup(hand=[TSU], opp_support=[FILLER])
        victim = gs.players['opp'].units_on_board()[0]
        card = gs.players['self'].hand[0]
        res = actions.deploy('self', card, target=victim)
        actions.drain_events(res.get('event'))
        tsu = next(u for u in gs.players['self'].units_on_board() if u.card_id == TSU)
        # 目标先离场（返回手牌），亡计再触发 ⇒ 不消灭任何东西
        actions.retreat('opp', victim)
        self.kill(actions, tsu)
        kinds = [row[0] for row in gs.log]
        self.assertIn('death_destroy_stored_target_gone', kinds,
                      '反例：目标已不在场 ⇒ 记日志跳过（不静默、不误杀）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
