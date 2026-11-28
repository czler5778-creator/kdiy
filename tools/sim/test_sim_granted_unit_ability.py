"""按**收口后的实现**重写本批测试（只断言已验证的部分 + 明确拒绝未打通的形状）。

口径（goal 第 34 批收口）：`unit_ability` 只接"有已核对消费者"的形状——**光环**（编译结果带 `aura`，
消费者 `auras._source_text`）与**被动**（模板在 `passives.PASSIVE_TEMPLATES`，消费者
`suppress_passives._source_text`）；**触发型**（攻击后／回合结束）消费者入口未打通 ⇒ **如实拒绝**。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import grant_ability

# 光环形状的授予（`self_attack_per_adjacent` 带 `aura` 规格 ⇒ 有消费者）
AURA_GRANT = '使 1 个友方单位获得：“每有 1 个相邻单位，具有 +2 攻击力。”'


class GrantedUnitAbilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support=('irish_guards', '4th_guards_rifles')):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': list(support)},
                                      'opp': {'cp': 30, 'support': ['102nd_rifles']}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_aura_shaped_grant_is_accepted_with_its_consumer(self):
        planned = grant_ability.plan_grant(AURA_GRANT)
        self.assertIsNotNone(planned, '光环形状的授予应被接受（消费者已切 grant-aware）')
        self.assertEqual(planned['kind'], 'unit_ability')
        self.assertEqual(planned['targets'], 'one_friendly')
        self.assertEqual(planned['shape'], 'aura')
        self.assertIn('auras._source_text', ' '.join(planned['consumers']))

    def test_trigger_shaped_grants_are_refused_honestly(self):
        """触发型授予只接**消费者已逐片化**的触发头（轮 134/135：攻击敌方总部后／对敌方总部造成伤害时／
        友方回合开始/结束时）；其它触发头（开发事件、HQ 能力等）消费者入口仍未打通 ⇒ 继续如实拒绝。"""
        # 轮 134/135（W-02 余量）：这些卡的逐片消费者已接（event_hooks 两条入口／turn_flow begin⑤、end④-b）
        # ⇒ 不再拒绝；运行时证据见 test_sim_grant_trigger_batch.py／test_sim_grant_turn_batch.py。
        for cid in ('seek_and_destroy', 'defeat_in_detail', 'frontal_defense',
                    'stealth_mission', 'support_column'):
            with self.subTest(cid=cid):
                self.assertIsNotNone(
                    grant_ability.plan_grant(self.facts.get(cid)['effect'].strip()), cid)
        for cid in ('contest_doctrine',):
            with self.subTest(cid=cid):
                self.assertIsNone(
                    grant_ability.plan_grant(self.facts.get(cid)['effect'].strip()),
                    '%s 的消费者入口未打通 ⇒ 必须拒绝而不是挂一个永不触发的能力' % cid)

    def test_store_and_accessor_scope(self):
        gs, actions = self._setup()
        planned = grant_ability.plan_grant(AURA_GRANT)
        chosen = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == 'irish_guards')
        other = next(i for i in gs.players['self'].units_on_board()
                     if i.card_id == '4th_guards_rifles')
        actions._grant_to_target(chosen, planned)
        self.assertEqual(chosen.granted_ability_text, [planned['inner']])
        self.assertEqual(other.granted_ability_text, [], '单体作用域不得外溢')
        printed = gs.facts.get('irish_guards')['effect']
        self.assertEqual(gs.facts.effective_text(chosen), printed,
                         '全局 effective_text 必须保持印刷文本')
        self.assertIn(planned['inner'], gs.facts.grant_aware_text(chosen),
                      'grant-aware 版本应含授予内容')

    def test_board_scope_writes_every_friendly_unit(self):
        gs, actions = self._setup()
        planned = dict(grant_ability.plan_grant(AURA_GRANT), targets='all_friendly')
        actions._grant_to_board('self', planned)
        for unit in gs.players['self'].units_on_board():
            with self.subTest(unit=unit.card_id):
                self.assertTrue(unit.granted_ability_text)

    def test_without_grant_nothing_is_stored(self):
        gs, _actions = self._setup()
        for unit in gs.players['self'].units_on_board():
            self.assertEqual(unit.granted_ability_text, [])

    def test_same_seed_replay_of_the_grant_is_identical(self):
        snapshots = []
        for _ in range(2):
            gs, actions = self._setup()
            planned = grant_ability.plan_grant(AURA_GRANT)
            chosen = next(i for i in gs.players['self'].units_on_board()
                          if i.card_id == 'irish_guards')
            actions._grant_to_target(chosen, planned)
            snapshots.append(tuple((u.card_id, tuple(u.granted_ability_text))
                                   for u in gs.players['self'].units_on_board()))
        self.assertEqual(snapshots[0], snapshots[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
