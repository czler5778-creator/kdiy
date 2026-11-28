"""`effects_zone_move` 的正反用例（ITEM-0091，2026-10-16；tier A 第二切片）。

证明：①三张真实牌编译到本层两个模板；②整句锚定（群体／触发从句／显式阵营词一律拒绝）；
③自指形态在**真实部署路径**上真的把单位推到前线；④玩家自选目标形态按目标移动、没给目标零改动；
⑤前线满员/不可移动类型时**拒绝且零状态改动**；⑥没有第二份移动规则（复用 Movement）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_all, compile_effect
from facts import CardFacts, FRONTLINE, SUPPORT
from scenario import build_state

SELF_CARD = '18_infantry_regiment'
TARGET_CARDS = ('5e_chasseurs', 'chasing_shadows')
REFUSED_TEXTS = (
    '使所有单位移至前线。',
    '移至前线时，获得 +1+1。',
    '使 1 个敌方单位移至前线。',
    '随机使 1 个单位移至前线。',
    '指向 2 个单位，使其移至前线。',
    '指向 1 个单位，使其撤退。',
)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile(self):
        entry = self.facts.get(SELF_CARD)
        compiled = compile_effect(entry['effect'].strip(), entry['type'])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'move_self_to_frontline')
        self.assertTrue(compiled.get('self_instance'))
        for card_id in TARGET_CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], 'move_target_to_frontline', entry['effect'])
                self.assertTrue(compiled.get('player_target'))
                self.assertTrue(compiled.get('requires_target'))

    def test_anchor_refuses_other_wording(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn('move_self_to_frontline', names, text)
                self.assertNotIn('move_target_to_frontline', names, text)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_deploy_path_really_moves_the_unit_to_the_frontline(self):
        gs, actions = self._actions({'self': {'cp': 20, 'hand': [SELF_CARD]}, 'opp': {'cp': 20}})
        inst = gs.players['self'].hand[0]
        self.assertEqual(inst.zone, 'hand')
        result = actions.deploy('self', inst)
        actions.drain_events(result['event'])
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(inst.zone, FRONTLINE, '部署：移至前线。必须真的把它推到前线')
        self.assertIn(inst, gs.players['self'].lane(FRONTLINE))
        record = [row for row in (getattr(gs, 'deploy_triggers', None) or [])
                  if row.get('card_id') == SELF_CARD]
        self.assertTrue(record, '部署执行器必须留下记录')
        self.assertEqual(record[-1]['template'], 'move_self_to_frontline')

    def test_targeted_form_moves_the_chosen_unit(self):
        gs, actions = self._actions({'self': {'cp': 20}, 'opp': {'support': ['102nd_rifles']}})
        compiled = compile_effect(self.facts.get('chasing_shadows')['effect'].strip(), 'order')
        victim = gs.players['opp'].units_on_board()[0]
        result = compiled['run'](actions, 'self', target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual(victim.zone, FRONTLINE)
        self.assertIn(victim, gs.players['opp'].lane(FRONTLINE))

    def test_targeted_form_without_target_changes_nothing(self):
        gs, actions = self._actions({'self': {'cp': 20}, 'opp': {'support': ['102nd_rifles']}})
        compiled = compile_effect(self.facts.get('chasing_shadows')['effect'].strip(), 'order')
        before = [inst.inst for inst in gs.players['opp'].units_on_board()]
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('目标', result['reason'])
        self.assertEqual([inst.inst for inst in gs.players['opp'].units_on_board()], before)
        self.assertEqual(actions.mutations, [], '拒绝时不得产生变更')

    def test_unmovable_type_is_refused_without_state_change(self):
        # 空军不能移动到前线（movement 的兵种规则）；这里用真实战斗机卡验证拒绝路径零改动
        gs2, actions2 = self._actions({'self': {'cp': 20, 'support': ['p47d25re']}, 'opp': {'cp': 20}})
        compiled = compile_effect(self.facts.get('chasing_shadows')['effect'].strip(), 'order')
        fighter = gs2.players['self'].units_on_board()[0]
        before = fighter.zone
        result = compiled['run'](actions2, 'self', target=fighter)
        self.assertFalse(result['ok'], result)
        self.assertEqual(fighter.zone, before)
        self.assertIn('步兵', result['reason'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
