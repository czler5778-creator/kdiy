"""轮 184 守卫：air_escort／savoiamarchetti_sm_79／swift_victory／monsoon_rain。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state
from effect_lang import compile_effect

PLAIN = '101_infantry_regiment'
OTHER = '102nd_rifles'


def _deploy_unit_ids(facts):
    """卡池里"有非指向部署效果"的单位（测试夹具用，避免硬编码）。"""
    import re
    head = re.compile(r'^\s*(?:部署|战吼)\s*[：:]')
    found = []
    for card_id in sorted(facts.catalog.cards):
        row = facts.get(card_id)
        if row.get('type') not in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
            continue
        text = (row.get('effect') or '')
        match = head.match(text)
        if not match:
            continue
        body = text[match.end():].strip()
        compiled = compile_effect(body, row.get('type'))
        if compiled is not None and not compiled.get('requires_target'):
            found.append(card_id)
    return found


class Batch184Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.deploy_units = _deploy_unit_ids(cls.facts)

    def _setup(self, hand=(), support_self=(), support_opp=(), opp_hand=(), opp_deck=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': list(opp_deck) or ['102nd_rifles'] * 8,
                                              'hand': list(opp_hand),
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _order(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    def _card(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    def test_bindings(self):
        cases = {'air_escort': 'trigger_all_nontargeted_deploys',
                 'savoiamarchetti_sm_79': 'trigger_one_nontargeted_deploy',
                 'swift_victory': 'damage_then_enemy_deck_attack',
                 'monsoon_rain': 'both_remove_two_most_expensive'}
        for card_id, template in cases.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                self.assertEqual(compile_effect((card.get('effect') or '').strip(),
                                                card.get('type'))['name'], template)

    def test_air_escort_replays_non_targeted_deploys(self):
        self.assertTrue(self.deploy_units, '卡池应存在非指向部署单位')
        unit = self.deploy_units[0]
        gs, actions = self._setup(hand=['air_escort'], support_self=[unit, PLAIN])
        result = actions.play_order('self', self._order(gs, 'air_escort'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        oks = [row for row in result['results'] if row.get('ok')]
        skipped = [row for row in result['results'] if row.get('skipped')]
        self.assertTrue(oks, '至少重放 1 个非指向部署效果：%s' % result['results'])
        self.assertTrue(any('不是部署效果' in row.get('skipped', '') for row in skipped),
                        '反例：无部署效果的单位应被跳过')

    def test_savoiamarchetti_replays_one_targeted_deploy(self):
        # 它是轰炸机 ⇒ 走**部署**路径（部署效果由 deploy_effects 派发），不是 play_order
        unit = self.deploy_units[0]
        gs, actions = self._setup(hand=['savoiamarchetti_sm_79'], support_self=[unit])
        friendly = next(i for i in gs.players['self'].units_on_board() if i.card_id == unit)
        result = actions.deploy('self', self._card(gs, 'savoiamarchetti_sm_79'),
                                target=friendly)
        actions.drain_events(result.get('event'))
        self.assertTrue(result.get('ok'), result)
        triggers = [row for row in getattr(gs, 'deploy_triggers', [])
                    if 'savoiamarchetti' in str(row) or 'trigger_one_nontargeted' in str(row)]
        self.assertTrue(triggers, '部署效果应被派发：%s' % getattr(gs, 'deploy_triggers', None))
        # 反例：不给目标 ⇒ 部署效果如实拒绝（部署本身仍成立）
        gs2, actions2 = self._setup(hand=['savoiamarchetti_sm_79'], support_self=[unit])
        result2 = actions2.deploy('self', self._card(gs2, 'savoiamarchetti_sm_79'))
        actions2.drain_events(result2.get('event'))
        self.assertTrue(result2.get('ok'), result2)
        rows2 = getattr(gs2, 'deploy_triggers', []) or []
        self.assertTrue(any('需要指定' in str(row) or 'False' in str(row) for row in rows2),
                        '反例：无目标时效果应拒绝：%s' % rows2)

    def test_swift_victory_damages_and_buffs_enemy_deck(self):
        gs, actions = self._setup(hand=['swift_victory'], support_opp=[OTHER])
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == OTHER)
        deck_before = [i.attack_delta for i in gs.players['opp'].deck]
        own_deck_before = [i.attack_delta for i in gs.players['self'].deck]
        result = actions.play_order('self', self._order(gs, 'swift_victory'), target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.damage, 3)
        self.assertTrue(all(delta == before + 3 for delta, before in
                            zip([i.attack_delta for i in gs.players['opp'].deck], deck_before)),
                        '敌方卡组所有单位 +3 攻击力')
        self.assertEqual([i.attack_delta for i in gs.players['self'].deck], own_deck_before,
                         '反例：自己的卡组不受影响')

    def test_monsoon_rain_removes_two_most_expensive_each_side(self):
        gs, actions = self._setup(hand=['monsoon_rain', PLAIN, PLAIN],
                                  opp_hand=[PLAIN, PLAIN, PLAIN],
                                  support_self=[OTHER], support_opp=[OTHER])
        result = actions.play_order('self', self._order(gs, 'monsoon_rain'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['removed']), 4, '双方各移除 2 张')
        for row in result['removed']:
            self.assertIn(row['zone'], ('hand', 'board'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
