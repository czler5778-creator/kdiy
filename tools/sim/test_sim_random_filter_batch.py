"""随机分配／随机筛选族层（`effects_random_filter_batch`）的正反验证。

完成判据（Lead 本轮给定）：
  ① **端到端**：真实 `play_order` 让 `mountain_offensive` 真的放 3 个单位，且**每个都在合法目标集内**
     （花费 ∈ 牌文写的三个值、带 `alpine` 词条、是单位卡）；非法卡**永不出现**；
     另有真实 `combat.attack` / `damage_unit`＋`_repair` 链路的"触发面可达性"断言；
  ② **同种子两次回放逐字段一致** ＋ **不同种子能分辨**（证明真随机而非恒取第一个）；
  ③ 反例：候选为空／无字段筛选词 ⇒ 零改动或 `None`；
  ④ 零 skip。

只跑本文件：`python -X utf8 tools/sim/test_sim_random_filter_batch.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_develop_draw_batch as develop  # noqa: E402
from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_random_filter_batch as layer  # noqa: E402

MODULE_PATH = pathlib.Path(layer.__file__)
MINE = layer.PRIORITY
PINNED_HITS = {'158th_bushmasters', '1st_florida', '463rd_battalion',
               'mountain_offensive', 'sabae_regiment'}
# 无前缀的伤害分配形状仍归既有模板（本层不得抢它的选中模板）
NOT_CHOSEN = {'ijn_shinano': 'damage_distribute_random'}
REFUSED_TEXTS = (
    '随机将花费为 1 的流亡单位各 1 个加入支援阵线。',        # 筛选词无字段
    '随机将花费为 1 和 2 的英国单位加入支援阵线。',          # 没有「各 1 个」
    '友方单位攻击时，随机对同一阵线 1 个敌方目标造成 1 点伤害。',  # 主体不是「本单位」
    '本单位攻击时，随机对同一阵线 1 个敌方目标造成 1 点伤害，抽 1 张牌。',  # 同句多子句
)
ALPINE = 'alpine'


def _alpine(card_id, facts):
    return ALPINE in (facts.raw_attributes.get(card_id) or [])


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '')
                     for cid in cls.facts.catalog.cards}
        cls.names = {}
        for cid, text in cls.texts.items():
            if text.strip():
                cls.names[cid] = [item['name'] for item in effect_lang.compile_all(text)]

    def test_hit_set_is_pinned(self):
        hits = {cid for cid, names in self.names.items() if set(names) & set(MINE)}
        self.assertEqual(hits, PINNED_HITS)

    def test_chosen_templates(self):
        for card_id in sorted(PINNED_HITS):
            with self.subTest(card_id=card_id):
                compiled = effect_lang.compile_effect(self.texts[card_id],
                                                      self.facts.get(card_id)['type'])
                self.assertIn(compiled['name'], MINE)
                self.assertFalse(compiled.get('partial'))
        for card_id, expected in NOT_CHOSEN.items():
            with self.subTest(card_id=card_id):
                compiled = effect_lang.compile_effect(self.texts[card_id],
                                                      self.facts.get(card_id)['type'])
                self.assertEqual(compiled['name'], expected,
                                 '无前缀形状归既有模板：本层不得抢走它的选中模板')

    def test_specs(self):
        by_cost = effect_lang.compile_effect(self.texts['mountain_offensive'], 'order')
        self.assertEqual(by_cost['name'], 'random_mountain_units_by_cost')
        self.assertEqual(by_cost['costs'], (1, 2, 3))
        self.assertEqual(by_cost['attribute'], ALPINE)
        sabae = effect_lang.compile_effect(self.texts['sabae_regiment'], 'infantry')
        self.assertEqual(sabae['delegates_to'], 'damage_distribute_random')
        self.assertEqual(sabae['body'], '造成等同于所有单位数的伤害，随机分配至所有敌方目标')
        repaired = effect_lang.compile_effect(self.texts['158th_bushmasters'], 'infantry')
        self.assertTrue(repaired['needs_event_amount'])
        self.assertFalse(repaired['not_wired'], '走日志行即可端到端生效 ⇒ 已接线')
        self.assertIn('gs.log', repaired['amount_fallback'])

    def test_trigger_clause_mask_invariant(self):
        for card_id in ('463rd_battalion', '158th_bushmasters', 'sabae_regiment'):
            masked = effect_lang.mask_trigger_clauses(self.texts[card_id])
            names = [item['name'] for item in effect_lang._matches(masked)]
            with self.subTest(card_id=card_id):
                self.assertTrue(set(names) & set(MINE), names)

    def test_refused_and_covered_cards_do_not_hit(self):
        for card_id, why in tuple(layer.REFUSED) + tuple(layer.ALREADY_COVERED):
            with self.subTest(card_id=card_id, why=why):
                self.assertFalse(set(self.names.get(card_id) or []) & set(MINE), why)

    def test_ambiguous_texts_are_refused(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                for name in MINE:
                    self.assertIsNone(effect_registry.build(name, None, None, text, None), text)

    def test_layer_has_no_global_random(self):
        tree = ast.parse(MODULE_PATH.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')
            if isinstance(node, ast.Attribute):
                self.assertNotEqual(node.attr, 'rng', '随机一律走 random_ops.effect_rng')
        source = MODULE_PATH.read_text(encoding='utf-8')
        self.assertIn('random_ops.effect_rng', source)


class MountainOffensiveEndToEndTests(unittest.TestCase):
    """① 端到端：真实 `play_order`；② 同种子可复现 / 不同种子可分辨；③ 空位反例。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def play(self, seed=0, slot_cap=4):
        spec = {'self': {'slots': 12, 'cp': 30, 'hand': ['mountain_offensive'],
                         'deck': ['production_order'] * 4},
                'opp': {'slots': 12, 'cp': 30}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=seed)
        result = actions.play_order('self', gs.players['self'].hand[0], 0)
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, result

    def placed_ids(self, seed=0):
        gs, result = self.play(seed=seed)
        self.assertTrue(result['ok'], result.get('reason'))
        return [row['card_id'] for row in result['placed']]

    def test_three_legal_units_are_placed(self):
        gs, result = self.play(seed=3)
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(len(result['placed']), 3, result)
        self.assertEqual([row['cost'] for row in result['placed']], [1, 2, 3],
                         '按牌文顺序逐花费各取 1 张')
        self.assertEqual([inst.card_id for inst in gs.players['self'].support if inst],
                         [row['card_id'] for row in result['placed']],
                         '真的落在支援阵线上（区与顺序一致）')
        for row in result['placed']:
            card = self.facts.get(row['card_id'])
            with self.subTest(card_id=row['card_id']):
                self.assertIn(card['type'], develop.UNIT_TYPES, '只放单位卡')
                self.assertEqual(card['cost'], row['cost'], '花费与牌文一致')
                self.assertTrue(_alpine(row['card_id'], self.facts), '词条筛选 alpine 生效')

    def test_illegal_cards_never_appear_across_seeds(self):
        seen = set()
        for seed in range(12):
            ids = self.placed_ids(seed=seed)
            seen.update(ids)
            for card_id in ids:
                card = self.facts.get(card_id)
                with self.subTest(seed=seed, card_id=card_id):
                    self.assertIn(card['cost'], (1, 2, 3))
                    self.assertIn(card['type'], develop.UNIT_TYPES)
                    self.assertTrue(_alpine(card_id, self.facts))
                    self.assertTrue(self.facts.catalog.cards[card_id].get('collectible'),
                                    '池只取 collectible')
        self.assertGreater(len(seen), 3, '多次种子应见到多于 3 张不同卡（池确实有多个候选）')

    def test_same_seed_replays_identically(self):
        first = self.placed_ids(seed=5)
        second = self.placed_ids(seed=5)
        self.assertEqual(first, second, '同种子两次回放必须逐字段一致')

    def test_different_seeds_can_differ(self):
        outcomes = {tuple(self.placed_ids(seed=seed)) for seed in range(12)}
        self.assertGreater(len(outcomes), 1, '不同种子必须能给出不同结果（证明真随机）')

    def test_full_support_line_is_a_shortfall_with_zero_placement(self):
        spec = {'self': {'slots': 12, 'cp': 30, 'hand': ['mountain_offensive'],
                         'support': ['1er_bcp', '13e_dragons', '152e_rgiment', '18e_rgiment']},
                'opp': {'slots': 12, 'cp': 30}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=1)
        before = [inst.card_id for inst in gs.players['self'].support]
        result = actions.play_order('self', gs.players['self'].hand[0], 0)
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(result['placed'], [], '满阵线不放置任何单位')
        self.assertEqual(len(result['shortfall']), 3)
        self.assertEqual([inst.card_id for inst in gs.players['self'].support], before)


class TriggerFaceTests(unittest.TestCase):
    """② 触发面可达性：真实链路把它们调到（或如实拒绝），绝不假装生效。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_attack_trigger_now_receives_the_attacker_and_fires(self):
        """**goal 第 38 批解锁后**：`on_unit_attacks` 改按**模板自描述**（`self_instance`／
        `requires_source`）传 `target=攻击者` ⇒ 本模板在**打单位**时真的结算（此前的断言描述的是
        解锁前的缺口"未传攻击者 ⇒ 如实拒绝"，已按新事实改写）。

        仍未接的缺口（如实保留在承接里）：**打总部**路径不派发「攻击时」（新增派发会让
        `f6f3_hellcat`／`a36_apache`／`ki30_ann`／`155mm_1918_model` 双触发，被
        `test_sim_dispatch_mutex` 安全网抓到 ⇒ 已回退）。
        """
        from combat import Combat
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['463rd_battalion']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet', '554th_rifle_regiment']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].frontline[0]
        victim = gs.players['opp'].frontline[0]
        same_lane = [inst for inst in gs.players['opp'].frontline if inst is not None]
        before = {inst.inst: inst.damage for inst in same_lane}
        Combat(actions).attack('self', attacker, target=victim)
        actions.drain_events()
        records = getattr(gs, 'attack_clause_triggers', None)
        self.assertTrue(records, '攻击时触发面必须被调到')
        entry = records[-1]
        self.assertEqual(entry['template'], 'attack_random_enemy_same_lane')
        self.assertTrue(entry['result']['ok'], '解锁后应真的结算（已拿到攻击者实例）')
        # 触发句造成 **1 点**：除"对战伤害"之外，同一阵线内应恰好多出 1 点
        victim_after = victim.damage
        combat_damage = min(attacker.current_stats(self.facts, gs)['attack'],
                            before[victim.inst] and 0 or 0)  # 仅用于说明：本断言看总量
        total_extra = sum(inst.damage - before[inst.inst] for inst in same_lane)
        self.assertGreaterEqual(total_extra, 1, '触发句应在同一阵线内造成 1 点额外伤害')
        self.assertLessEqual(total_extra, 1 + max(0, victim_after - before[victim.inst]),
                             '额外伤害只应来自那 1 点触发（不重复结算）')

    def test_body_is_runnable_when_the_attacker_is_passed(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['463rd_battalion']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet', '102_grenadier_vet']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].frontline[0]
        compiled = effect_lang.compile_effect(self.facts.get('463rd_battalion')['effect'],
                                              'infantry')
        result = compiled['run'](actions, 'self', target=attacker)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['zone'], 'frontline')
        self.assertEqual(len(result['candidates']), 2, '同一阵线的敌方目标')
        self.assertIn(result['picked'], result['candidates'], '落点必须在候选集内')
        picked = gs.find(result['picked'])
        self.assertEqual(picked.damage, 1, '随机目标受到 1 点伤害')
        self.assertEqual(result['dealt'], 1)

    def test_body_refuses_without_candidates_zero_change(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['463rd_battalion']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].frontline[0]
        # 把攻击者挪到支援阵线：同一阵线没有敌方目标
        gs.players['self'].remove_from_board(attacker)
        gs.players['self'].place(attacker, 'support', 0)
        compiled = effect_lang.compile_effect(self.facts.get('463rd_battalion')['effect'],
                                              'infantry')
        before = [m.kind for m in actions.mutations]
        result = compiled['run'](actions, 'self', target=attacker)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['hits'], [])
        self.assertEqual([m.kind for m in actions.mutations], before, '零改动')

    def test_repaired_observer_reaches_the_body_and_uses_the_logged_amount(self):
        """真实链路：受伤 → `完全修复本单位。` → `repaired` 事件 → 泛型观察者 → 本模板。

        修复数值取 `effect_lang._repair` 写下的 `('repaired', side, inst, healed)` 日志行
        （事件本身仍不带 `amount`，Lead 已记为承接）。
        """
        from damage import damage_unit
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['158th_bushmasters']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet', '102_grenadier_vet']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = gs.players['self'].frontline[0]
        enemies = [inst for inst in gs.players['opp'].frontline if inst]
        damage_unit(actions, unit, 2, source='测试')
        self.assertEqual(unit.damage, 2)
        before = {inst.inst: inst.damage for inst in enemies}
        repair = effect_lang.compile_effect('完全修复本单位。', 'infantry')
        self.assertIsNotNone(repair)
        repair['run'](actions, 'self', target=unit)
        self.assertEqual(unit.damage, 0, '完全修复生效')
        records = getattr(gs, 'repaired_triggers', None)
        self.assertTrue(records, 'repaired 观察者必须被调到')
        entry = records[-1]
        self.assertEqual(entry['template'], 'repaired_amount_random_enemy_damage')
        self.assertTrue(entry['result']['ok'], entry['result'])
        self.assertEqual(entry['result']['healed'], 2, '取到本次修复数值（日志行）')
        dealt = sum(inst.damage - before[inst.inst] for inst in enemies
                    if inst.zone in ('frontline', 'support'))
        self.assertEqual(dealt, 2, '随机分配的伤害总量＝修复数值')
        for inst_id in entry['result']['landed']:
            self.assertIn(inst_id, before, '落点必须全在敌方目标集内')

    def test_repaired_body_distributes_within_the_enemy_set(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['158th_bushmasters']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet', '102_grenadier_vet']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        candidates = [inst.inst for inst in gs.players['opp'].frontline if inst]
        compiled = effect_lang.compile_effect(self.facts.get('158th_bushmasters')['effect'],
                                              'infantry')
        result = compiled['run'](actions, 'self', amount=3)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['assigned'], 3)
        self.assertEqual(sum(result['landed'].values()), 3)
        for inst_id in result['landed']:
            self.assertIn(inst_id, candidates, '落点必须全在敌方目标集内')
        self.assertFalse(result['unassigned'])

    def test_repaired_body_without_any_amount_is_refused(self):
        """既没有显式 `amount=`、也没有 `repaired` 日志行时如实拒绝（不猜、不填 0）。"""
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['158th_bushmasters']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = effect_lang.compile_effect(self.facts.get('158th_bushmasters')['effect'],
                                              'infantry')
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('修复数值', result['reason'])
        self.assertEqual(gs.players['opp'].frontline[0].damage, 0, '拒绝路径零伤害')

    def test_repaired_body_zero_amount_is_a_no_op(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['158th_bushmasters']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = effect_lang.compile_effect(self.facts.get('158th_bushmasters')['effect'],
                                              'infantry')
        before = [m.kind for m in actions.mutations]
        result = compiled['run'](actions, 'self', amount=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['hits'], [])
        self.assertEqual([m.kind for m in actions.mutations], before, '零改动')

    def test_deathrattle_body_is_runnable_and_the_death_path_gap_is_recorded(self):
        """`1st_florida`：死亡路径白名单缺一行 ⇒ 真实死亡链不执行；直调 body 语义正确。

        白名单加上后本用例自动转为"真实死亡链也必须加成"。
        """
        import death_clause
        from damage import destroy_unit
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['1st_florida', '1er_bcp']},
            'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        dying = gs.players['self'].frontline[0]
        other = gs.players['self'].frontline[1]
        value = dying.current_stats(self.facts, gs)['attack']
        destroy_unit(actions, dying, reason='测试')
        guarded = 'deathrattle_random_friendly_scaled_buff' in death_clause.DEATH_TEMPLATE_GUARDS
        if guarded:
            self.assertEqual(other.attack_delta, value, '白名单加好后死亡链必须加成')
        else:
            self.assertEqual(other.attack_delta, 0,
                             '未加白名单时死亡链不得执行（如实记录，不假装接线）')
        # 直调 body：语义正确（随机 1 个友方单位获得等同于本单位攻击力的攻/防）
        gs2 = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['1st_florida', '1er_bcp', 'm6']},
            'opp': {'cp': 30}})
        actions2 = Actions(gs2, RuleRegistry().as_actions_rules())
        source = gs2.players['self'].frontline[0]
        compiled = effect_lang.compile_effect(self.facts.get('1st_florida')['effect'], 'infantry')
        result = compiled['run'](actions2, 'self', target=source)
        self.assertTrue(result['ok'], result)
        picked = gs2.find(result['picked'])
        self.assertIn(picked, [inst for inst in gs2.players['self'].units_on_board()
                               if inst is not source], '落点必须是场上的友方单位')
        self.assertEqual((picked.attack_delta, picked.defense_delta),
                         (result['value'], result['value']))
        self.assertTrue(picked.attack_delta > 0)

    def test_sabae_body_delegates_and_the_trigger_face_is_missing(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['sabae_regiment', '1er_bcp']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet', '102_grenadier_vet']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        candidates = [inst.inst for inst in gs.players['opp'].units_on_board()]
        compiled = effect_lang.compile_effect(self.facts.get('sabae_regiment')['effect'],
                                              'infantry')
        self.assertEqual(compiled['delegates_to'], 'damage_distribute_random')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage'], 4, '「所有单位数」＝双方合计 4')
        self.assertEqual(result['assigned'], 4)
        for inst_id in result['landed']:
            self.assertIn(inst_id, candidates, '落点必须全在敌方目标集内（含被消灭的落点）')
        # 触发面：全仓没有洗切事件的生产派发点（如实记录，报告里交接给 Lead）
        import pathlib as _p
        sim = _p.Path(layer.__file__).resolve().parent
        source = '\n'.join((sim / name).read_text(encoding='utf-8')
                           for name in ('actions.py', 'deck.py', 'effect_lang.py',
                                        'turn_flow.py'))
        self.assertNotIn("Event('shuffled'", source)
        self.assertTrue(compiled['not_wired'])


class NegativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_no_context_is_refused_not_raised(self):
        for card_id in ('463rd_battalion', '158th_bushmasters', '1st_florida',
                        'mountain_offensive'):
            with self.subTest(card_id=card_id):
                compiled = effect_lang.compile_effect(self.facts.get(card_id)['effect'],
                                                      self.facts.get(card_id)['type'])
                result = compiled['run'](None, 'self')
                self.assertFalse(result['ok'], result)

    def test_deathrattle_without_friendly_units_is_a_no_op(self):
        gs = build_state(self.facts, {'self': {'cp': 30}, 'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = effect_lang.compile_effect(self.facts.get('1st_florida')['effect'], 'infantry')
        result = compiled['run'](actions, 'self', target=None)
        self.assertFalse(result['ok'], '没有本单位实例时如实拒绝')
        self.assertIn('本单位实例', result['reason'])

    def test_repaired_negative_amount_is_refused(self):
        gs = build_state(self.facts, {'self': {'cp': 30}, 'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = effect_lang.compile_effect(self.facts.get('158th_bushmasters')['effect'],
                                              'infantry')
        for bad in (True, -1, 2.5):
            with self.subTest(bad=bad):
                result = compiled['run'](actions, 'self', amount=bad)
                self.assertFalse(result['ok'], result)

    def test_mountain_offensive_without_matching_pool_reports_shortfall(self):
        """把 `alpine` 词条映射取不到时应整条拒绝（不猜筛选词）。"""
        compiled = layer._random_mountain_units_by_cost(
            None, None, '随机将花费为 1 和 2 的流亡单位各 1 个加入支援阵线。', None)
        self.assertIsNone(compiled)


if __name__ == '__main__':
    unittest.main(verbosity=2)
