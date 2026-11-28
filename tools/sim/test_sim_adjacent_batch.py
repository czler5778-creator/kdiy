"""`effects_adjacent_batch` 的正反验证（ITEM-0091，相邻关系族批）。

证明：
  ① 注册与顺序：本层 5 个模板已登记、声明了自己的顺序、排在历史 `PRIORITY` 之后（不改任何既有模板）；
  ② 逐张真实牌**整卡**编译到本层模板（改前全部是 `unmatched`）：`66th_independent`／`under_fire`／
     `urban_fighting`／`spearhead`／`calliope`，且 `requires_target`／`player_target`／`amount` 等
     字段与牌文一致；
  ③ **掩码形态**（`mask_trigger_clauses` 把句首触发从句掩成「〇〇〇…，」）仍命中——本仓库最常见的返工点；
  ④ 全池命中集合＝**冻结值**（5 张，一个不多一个不少）；同一进程内把本层摘掉再算一遍，
     逐卡比对胜出模板 ⇒ 只有这 5 张变化，且 `complete` ＋5／`unmatched` −5（改前→改后读数）；
  ⑤ 执行层（3 格以上战线夹具，逐模板断言「中间／邻居／远端」三态）：
     · ① 目标必须真的与 2 单位相邻才消灭（中间 ✓／线端 1 邻居 ✗／隔空位 0 邻居 ✗，拒绝时零改动）；
     · ② 只有「目标＋左右紧邻」受伤并被压制，**远端**与**隔空位**的单位分文不动，友方阵线不动；
     · ③ 只有**相邻且受伤**的单位被消灭（远端受伤但不相邻 ⇒ 存活），行动花费被置为 4（绝对置值）；
     · ④ 被消灭数＝实际消灭数（空位不算），加成落在**场上全体友方**（含另一条战线）；
     · ⑤ 随机分配的候选集＝目标及其相邻，远端永不受影响、同种子可复现；
  ⑥ 反例：合并句/缺句/复数/「与 1 单位相邻」/候选集不是相邻 等**说不清**写法一律不命中；
     12 张真实牌（5 张未建模的：`75th_rifle_regiment`／`decisive_defense`／`orp_general_haller`／
     `support_column`／`463rd_battalion`；7 张已被历史模板胜出的）仍不得被本层命中；
  ⑦ **端到端**（既有通用消费点，不改共享文件）：`Actions.play_order(..., target=)` 真的打出
     `under_fire` 并结算（不给目标则拒绝且零改动、不弃牌）；`Actions.deploy(..., target=)` ＋
     `drain_events(result['event'])` 真的让 `66th_independent` 消灭符合条件的那个目标，
     条件不符时如实拒绝并记进部署回执；
  ⑧ 结构不变式：相邻口径只来自 `position_rules`（本层无第二份左右邻居实现）、逻辑里无卡号、无 `random`。

  ⚠ 交接（本层写域之外，见模块 docstring「同族里已被历史模板吃掉」）：
     `bombing_raid`／`aerosani`／`surazh_gate`／`monty`／`exhaust_all_options`／`vicious_salvo`／
     `8th_marines` 的**相邻小句**被历史模板静默丢弃（层模板永远排在历史 `PRIORITY` 之后 ⇒ 选不上），
     修法在共享文件。本测试只钉「本层没有抢这些牌」，不钉它们各自的胜出结果。

只跑本文件：`python -X utf8 tools/sim/test_sim_adjacent_batch.py`
"""
import ast
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import position_rules  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_adjacent_batch as layer  # noqa: E402

MODULE_PATH = pathlib.Path(layer.__file__)
MINE = tuple(layer.PRIORITY)

# 逐模板命中集合＝**冻结值**（全池 `compile_all` 扫描；改本层必须显式改这里）
PINNED_HITS = {
    'destroy_adjacent_to_units': {'66th_independent'},
    'damage_unit_and_adjacent_then_pin': {'under_fire'},
    'set_action_cost_and_destroy_adjacent_hurt': {'urban_fighting'},
    'destroy_side_unit_and_adjacent_buff_by_count': {'spearhead'},
    'damage_split_target_and_adjacent': {'calliope'},
}
# 整卡胜出结果（改前全部为 None＝unmatched）
CHOSEN = {
    '66th_independent': 'destroy_adjacent_to_units',
    'under_fire': 'damage_unit_and_adjacent_then_pin',
    'urban_fighting': 'set_action_cost_and_destroy_adjacent_hurt',
    'spearhead': 'destroy_side_unit_and_adjacent_buff_by_count',
    'calliope': 'damage_split_target_and_adjacent',
}
# 本层**故意不吃**的真实牌（理由逐条；见模块 docstring 的普查）
REFUSED = (
    ('75th_rifle_regiment', '落点是「加入友方总部相邻处」：HQ 是标量 player.hq，没有位置'),
    ('decisive_defense', '落点是「加入总部相邻处」＋绑定攻击目标：HQ 无位置'),
    ('orp_general_haller', '「转换为“溃军”」＝变形机制（改卡号），ConvertCard 没有消费者'),
    ('support_column', '授予他方的引号能力＋isBuffedByThisCard 账本不存在'),
    ('463rd_battalion', '「同一阵线 1 个敌方目标」＝跨方位置口径，position_rules 没有该函数'),
    ('aerosani', '第一句是「对敌方陆军或总部造成 2 点伤害」，属既有 adjacent_damage 的地盘'),
    ('bombing_raid', '「对 1 个敌方目标造成 3 点伤害…」由既有 damage_any_unit 胜出（相邻小句被丢）'),
    ('surazh_gate', '「压制 1 个单位…」由既有 suppress 胜出（相邻小句被丢）'),
    ('exhaust_all_options', '「压制 1 个单位和其相邻单位…」既有 suppress 只压单体（第二句缺挂账）'),
    ('8th_marines', '「对相邻单位造成 1 点伤害…」由既有 attack_delta 胜出'),
    ('tupolev_tb3', '「加入本单位相邻处」由既有 spawn_adjacent 承担'),
    ('48th_armored_infantry', '「每有 1 个相邻单位，受到的伤害 -2」由既有减伤族承担'),
)
# 合成反例：把「说不清」塞进本层句型（卡池里没有同形真实牌文）——本层**不得**命中
REFUSED_TEXTS = (
    '消灭 1 个与 1 单位相邻的敌方单位。',                        # 「恰好 1／至少 1」口径未核实
    '消灭 2 个与 2 单位相邻的敌方单位。',                        # 复数挑选未建模
    '消灭 1 个与 3 单位相邻的敌方单位。',                        # 同阵线一格最多 2 个相邻单位
    '对 1 个敌方单位和其相邻目标造成 1 点伤害。',                 # 缺第二句 ⇒ 整句锚定，不做半编译
    '对 1 个敌方单位和其相邻目标造成 1 点伤害。压制受到此伤害的单位。抽 1 张牌。',   # 多一句
    '对 2 个敌方单位和其相邻目标造成 1 点伤害。压制受到此伤害的单位。',            # 复数目标
    '使 1 个单位的行动花费为 4。',                               # 缺「消灭其相邻受伤单位」
    '使 1 个单位的行动花费为 0。消灭其相邻受伤单位。',             # 「为 0」由既有 set_cost_zero 承接
    '消灭 1 个友方单位和其相邻单位。',                            # 缺「使友方单位获得…」
    '消灭 1 个友方单位和其相邻单位。使所有友方单位获得 +3+3。',     # 计数来源不是"被消灭单位数"
    '指向 1 个敌方目标，造成 2 点伤害，随机分配至所有敌方目标。',   # 候选集不是"此目标和相邻目标"
    '相邻陆军具有 +2 攻击力。',                                   # 常驻光环，不是本层的触发形状
)
# 其中**整卡**仍不可编译的（其余几张由别的既有模板承接——本层只保证"不是我接的"）
UNCOMPILED_TEXTS = (
    '消灭 1 个与 1 单位相邻的敌方单位。',
    '消灭 2 个与 2 单位相邻的敌方单位。',
    '消灭 1 个与 3 单位相邻的敌方单位。',
    '对 1 个敌方单位和其相邻目标造成 1 点伤害。',
    '对 2 个敌方单位和其相邻目标造成 1 点伤害。压制受到此伤害的单位。',
    '使 1 个单位的行动花费为 4。',
    '消灭 1 个友方单位和其相邻单位。',
)

SUPPORT = 'support'
FRONTLINE = 'frontline'
# 夹具用牌：无牌文、无词条的干净单位（不会引入无关触发链）
PLAIN = '1_infantry_regiment'
# 有官方行动费记录（operation_cost == 1）的普通单位：用于"绝对置值记差量"的读数
OP1 = '112th_infantry_regiment'


def _names(text):
    return [item['name'] for item in effect_lang.compile_all(text)]


class _OpCostNone:
    """测试替身：把某张卡的 operation_cost 伪造成"未记录"，其余委托真实 facts。

    卡池里所有单位的 operation_cost 都是 int（`test_sim_effects_scaling` 已核对），
    所以"没有官方行动费记录 ⇒ 拒绝"这条分支只能用替身覆盖（与那边同一做法）。
    """

    def __init__(self, real, card_id):
        self._real = real
        self._card_id = card_id

    def get(self, card_id):
        row = dict(self._real.get(card_id))
        if card_id == self._card_id:
            row['operation_cost'] = None
        return row

    def is_unit(self, card_id):
        return self._real.is_unit(card_id)

    def __getattr__(self, name):
        return getattr(self._real, name)


def _without_layer():
    """把本层模板从注册表摘掉（返回一个可复用的"改前"读数函数）。

    返回 `(chosen_of, coverage)`：`chosen_of(cid)` 给"改前"胜出模板名，`coverage` 给"改前"总读数。
    调用方必须用 `restore()` 复位（`finally` 里）。
    """
    saved_patterns = list(effect_registry.PATTERNS)
    saved_extra = list(effect_registry._PRIORITY_EXTRA)
    saved_by = dict(effect_registry.BY_NAME)
    effect_registry.PATTERNS[:] = [(n, b) for n, b in saved_patterns if n not in MINE]
    effect_registry._PRIORITY_EXTRA[:] = [n for n in saved_extra if n not in MINE]
    for name in MINE:
        effect_registry.BY_NAME.pop(name, None)

    def restore():
        effect_registry.PATTERNS[:] = saved_patterns
        effect_registry._PRIORITY_EXTRA[:] = saved_extra
        effect_registry.BY_NAME.clear()
        effect_registry.BY_NAME.update(saved_by)

    return restore


class RegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid).get('effect') or '')
                     for cid in cls.facts.catalog.cards}

    def test_layer_module_is_discovered(self):
        self.assertIn('effects_adjacent_batch',
                      effect_registry.state()['discovered_modules'])

    def test_templates_are_registered_in_declared_order(self):
        names = [name for name, _ in effect_registry.PATTERNS]
        for name in MINE:
            self.assertIn(name, names)
        order = list(effect_registry.effect_order())
        positions = [order.index(name) for name in MINE]
        self.assertEqual(positions, sorted(positions), '本层顺序应与 PRIORITY 一致')

    def test_layer_ranks_after_every_historical_template(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical,
                         '历史 PRIORITY 必须原样在前（本层不得抢既有牌的胜出模板）')
        last = len(historical) - 1
        for name in MINE:
            self.assertGreater(order.index(name), last, name)

    def test_layer_declares_its_own_priority(self):
        extra = effect_registry.state()['priority_extra']
        self.assertTrue(set(MINE) <= set(extra))

    def test_assumption_is_reported_by_every_template(self):
        for card_id, template in CHOSEN.items():
            item = next((row for row in effect_lang.compile_all(self.texts[card_id])
                         if row['name'] == template), None)
            self.assertIsNotNone(item, card_id)
            self.assertTrue(item.get('assumption'), template)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid).get('effect') or '')
                     for cid in cls.facts.catalog.cards}

    def _chosen(self, card_id):
        entry = self.facts.get(card_id)
        return effect_lang.compile_effect(entry['effect'].strip(), entry['type'])

    # ── ② 真实牌整卡编译 ──────────────────────────────────────
    def test_real_cards_land_on_this_layer(self):
        for card_id, template in CHOSEN.items():
            with self.subTest(card_id=card_id):
                compiled = self._chosen(card_id)
                self.assertIsNotNone(compiled, self.texts[card_id])
                self.assertEqual(compiled['name'], template)
                self.assertTrue(compiled['requires_target'],
                                '%s 的目标由玩家选（requires_target）' % card_id)

    def test_player_target_is_declared_for_the_two_deploy_effects(self):
        """`66th_independent`／`calliope` 是**部署**效果 ⇒ 必须声明 `player_target`，
        否则 `deploy_effects`／`match_session` 不会把玩家选的目标传进来（既有契约）。"""
        for card_id in ('66th_independent', 'calliope'):
            self.assertTrue(self._chosen(card_id).get('player_target'), card_id)

    def test_wording_readings_are_exact(self):
        self.assertEqual(self._chosen('66th_independent')['required_adjacent'], 2)
        self.assertEqual(self._chosen('under_fire')['amount'], 1)
        self.assertEqual(self._chosen('urban_fighting')['cost'], 4)
        self.assertEqual(self._chosen('calliope')['amount'], 2)
        self.assertEqual(self._chosen('under_fire')['target_side'], '敌方')
        self.assertEqual(self._chosen('calliope')['target_side'], '敌方')

    def test_missing_final_period_is_tolerated(self):
        """与全仓其余模板同一写法：末尾句号可缺（`。?$`）。"""
        text = '对 1 个敌方单位和其相邻目标造成 1 点伤害。压制受到此伤害的单位'
        self.assertEqual((effect_lang.compile_effect(text) or {}).get('name'),
                         'damage_unit_and_adjacent_then_pin')

    # ── ③ 掩码形态 ───────────────────────────────────────────
    def test_masked_form_still_matches(self):
        """`_matches` 要求**掩码后仍命中**，否则命中被丢弃（本仓库最常见返工点）。"""
        cores = {
            '本单位攻击时，消灭 1 个与 2 单位相邻的敌方单位。': 'destroy_adjacent_to_units',
            '本单位攻击时，对 1 个敌方单位和其相邻目标造成 1 点伤害。压制受到此伤害的单位。':
                'damage_unit_and_adjacent_then_pin',
            '本单位攻击时，使 1 个单位的行动花费为 4。消灭其相邻受伤单位。':
                'set_action_cost_and_destroy_adjacent_hurt',
            '本单位攻击时，消灭 1 个友方单位和其相邻单位。使友方单位获得等同于被消灭单位数的攻击力和防御力。':
                'destroy_side_unit_and_adjacent_buff_by_count',
        }
        for text, template in cores.items():
            with self.subTest(template=template):
                masked = effect_lang.mask_trigger_clauses(text)
                self.assertNotEqual(masked, text, '该句含触发从句，掩码必然改变原文')
                self.assertTrue(masked.startswith('〇'), masked)
                self.assertIn(template, _names(text), '原文必须命中')
                self.assertIn(template, _names(masked), '掩码形态必须命中：%s' % masked)

    def test_masked_form_of_the_real_cards_still_matches(self):
        for card_id, template in CHOSEN.items():
            text = self.texts[card_id]
            masked = effect_lang.mask_trigger_clauses(text)
            with self.subTest(card_id=card_id):
                self.assertIn(template, _names(masked), masked)

    # ── ④ 命中集合冻结 ＋ 改前→改后读数 ─────────────────────────
    def test_hit_sets_are_pinned(self):
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                hits = {cid for cid, text in self.texts.items()
                        if text.strip() and template in _names(text)}
                self.assertEqual(hits, set(card_ids))

    def test_layer_changes_exactly_the_five_pinned_cards(self):
        """同一进程内摘掉本层重算：只有这 5 张的胜出模板变化，且总读数 complete ＋5／unmatched −5。"""
        with_card = {}
        for cid, text in self.texts.items():
            if not text.strip():
                continue
            with_card[cid] = (effect_lang.compile_effect(text, self.facts.get(cid).get('type'))
                              or {}).get('name')
        cov_with = effect_lang.coverage_multi(self.facts)
        restore = _without_layer()
        try:
            without = {}
            for cid, text in self.texts.items():
                if not text.strip():
                    continue
                without[cid] = (effect_lang.compile_effect(text,
                                                           self.facts.get(cid).get('type'))
                                or {}).get('name')
            cov_without = effect_lang.coverage_multi(self.facts)
        finally:
            restore()
        changed = {cid: (without[cid], with_card[cid]) for cid in with_card
                   if without[cid] != with_card[cid]}
        self.assertEqual(changed, {cid: (None, template) for cid, template in CHOSEN.items()},
                         '本层只允许改这 5 张（改前均为 unmatched）')
        self.assertEqual(cov_with['unmatched'], cov_without['unmatched'] - len(CHOSEN))
        self.assertEqual(cov_with['complete'], cov_without['complete'] + len(CHOSEN))
        self.assertEqual(cov_with['partial'], cov_without['partial'])

    # ── ⑥ 反例：拒绝的真实牌与说不清的写法 ─────────────────────
    def test_refused_real_cards_are_not_touched_by_this_layer(self):
        for card_id, why in REFUSED:
            with self.subTest(card_id=card_id):
                names = set(_names(self.texts[card_id]))
                self.assertFalse(names & set(MINE),
                                 '%s 被本层误吃：%s（%s）' % (card_id, self.texts[card_id], why))

    def test_unclear_wording_stays_uncompiled(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                self.assertFalse(set(_names(text)) & set(MINE), text)

    def test_unclear_wording_stays_uncompiled_by_anything(self):
        """这几条连别的模板也不接 ⇒ 整卡仍是未命中（零改动）。"""
        for text in UNCOMPILED_TEXTS:
            with self.subTest(text=text):
                self.assertIsNone(effect_lang.compile_effect(text), text)

    def test_unclear_wording_does_not_mutate_state(self):
        """说不清的写法连 `run` 都拿不到：编译期就 None ⇒ 零改动。"""
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]},
                                      'opp': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]}})
        before = [inst.damage for side in ('self', 'opp')
                  for inst in gs.players[side].units_on_board()]
        self.assertIsNone(effect_lang.compile_effect('使 1 个单位的行动花费为 4。'))
        after = [inst.damage for side in ('self', 'opp')
                 for inst in gs.players[side].units_on_board()]
        self.assertEqual(before, after)


class _ExecutionBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid).get('effect') or '')
                     for cid in cls.facts.catalog.cards}

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, card_id):
        compiled = effect_lang.compile_effect(self.texts[card_id].strip(),
                                              self.facts.get(card_id).get('type'))
        self.assertIsNotNone(compiled, self.texts[card_id])
        return compiled

    @staticmethod
    def _lane(gs, side, zone=SUPPORT):
        return gs.players[side].lane(zone)


class DestroyAdjacentToUnitsTests(_ExecutionBase):
    """① `66th_independent`：消灭 1 个「与 2 单位相邻」的敌方单位。"""

    def test_middle_target_is_destroyed_and_only_it(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': [PLAIN]},
            'opp': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN, PLAIN]}})
        lane = self._lane(gs, 'opp')                    # [远端, 左, 目标, 右]
        self.assertEqual(len(position_rules.neighbor_instances(gs, lane[2])), 2)
        result = self._plan('66th_independent')['run'](actions, 'self', target=lane[2])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['adjacent_count'], 2)
        board = gs.players['opp'].units_on_board()
        self.assertEqual(len(board), 3, '只消灭中间那个（左右邻居与远端都在）')
        self.assertNotIn(lane[2], board)
        for survivor in (lane[0], lane[1], lane[3]):
            self.assertIn(survivor, board, '邻居/远端不得被误消灭')
            self.assertEqual(survivor.damage, 0, '这是"消灭"，不是伤害')

    def test_lane_end_target_with_one_neighbour_is_refused(self):
        gs, actions = self._setup({
            'self': {'cp': 20},
            'opp': {'cp': 20, 'support': [PLAIN, PLAIN]}})
        lane = self._lane(gs, 'opp')
        before = list(gs.players['opp'].units_on_board())
        result = self._plan('66th_independent')['run'](actions, 'self', target=lane[0])
        self.assertFalse(result['ok'], result)
        self.assertEqual(result['adjacent_count'], 1)
        self.assertEqual(list(gs.players['opp'].units_on_board()), before, '拒绝时零改动')

    def test_target_separated_by_a_gap_is_refused(self):
        gs, actions = self._setup({
            'self': {'cp': 20},
            'opp': {'cp': 20, 'support': [PLAIN, None, PLAIN, PLAIN]}})
        lane = self._lane(gs, 'opp')                    # [A, 空, C, D]：C 只有右侧 1 个邻居
        self.assertEqual(position_rules.neighbor_instances(gs, lane[2]), [lane[3]],
                         '不跨空位（裁定 R11）')
        before = list(gs.players['opp'].units_on_board())
        result = self._plan('66th_independent')['run'](actions, 'self', target=lane[2])
        self.assertFalse(result['ok'], result)
        self.assertEqual(list(gs.players['opp'].units_on_board()), before)

    def test_friendly_target_is_refused(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]}, 'opp': {'cp': 20}})
        lane = self._lane(gs, 'self')
        before = list(gs.players['self'].units_on_board())
        result = self._plan('66th_independent')['run'](actions, 'self', target=lane[1])
        self.assertFalse(result['ok'], result)
        self.assertIn('阵营', result['reason'])
        self.assertEqual(list(gs.players['self'].units_on_board()), before)

    def test_no_target_is_refused(self):
        gs, actions = self._setup({'self': {'cp': 20}, 'opp': {'cp': 20}})
        result = self._plan('66th_independent')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('需要指定目标', result['reason'])


class DamageAndPinAdjacentTests(_ExecutionBase):
    """② `under_fire`：目标＋紧邻受伤并被压制，远端/隔空位/友方都不动。"""

    def test_three_states_middle_neighbours_far(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': [PLAIN, PLAIN]},
            'opp': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN, PLAIN]}})
        lane = self._lane(gs, 'opp')                    # [远端, 左, 目标, 右]
        far, left, target, right = lane[0], lane[1], lane[2], lane[3]
        result = self._plan('under_fire')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        for inst in (target, left, right):
            self.assertEqual(inst.damage, 1, '目标与左右紧邻各受 1 点（%s）' % inst.inst)
            self.assertTrue(inst.suppressed, '受到此伤害者被压制（%s）' % inst.inst)
        self.assertEqual(far.damage, 0, '"远端"不得受伤')
        self.assertFalse(far.suppressed, '"远端"不得被压制')
        self.assertEqual(sorted(result['damage']), sorted([target.inst, left.inst, right.inst]))
        self.assertEqual(sorted(result['pinned']), sorted([target.inst, left.inst, right.inst]))
        for inst in gs.players['self'].units_on_board():
            self.assertEqual(inst.damage, 0, '友方阵线不在作用域内')
            self.assertFalse(inst.suppressed)

    def test_gap_neighbour_is_not_hit(self):
        """不跨空位：目标左侧是空位时，空位另一侧的 G 不受影响。"""
        gs, actions = self._setup({
            'self': {'cp': 20},
            'opp': {'cp': 20, 'support': [PLAIN, None, PLAIN, PLAIN]}})
        lane = self._lane(gs, 'opp')                    # [G, 空, 目标, 右]
        gap, target, right = lane[0], lane[2], lane[3]
        result = self._plan('under_fire')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gap.damage, 0, '隔空位的单位不是相邻单位（裁定 R11）')
        self.assertFalse(gap.suppressed)
        self.assertEqual(target.damage, 1)
        self.assertEqual(right.damage, 1)

    def test_immune_unit_is_not_reported_as_pinned(self):
        """实际受伤 0（免疫）⇒ 不在"受到此伤害的单位"里，不得报告为已压制。"""
        gs, actions = self._setup({
            'self': {'cp': 20},
            'opp': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]}})
        lane = self._lane(gs, 'opp')
        from immunity import grant_unit
        grant_unit(lane[2], None)                       # 永久免疫（既有写点）
        result = self._plan('under_fire')['run'](actions, 'self', target=lane[2])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage'][lane[2].inst], 0)
        self.assertNotIn(lane[2].inst, result['pinned'])
        self.assertEqual(lane[1].damage, 1)

    def test_no_neighbour_is_a_single_target_hit(self):
        gs, actions = self._setup({
            'self': {'cp': 20}, 'opp': {'cp': 20, 'support': [PLAIN, None]}})
        lane = self._lane(gs, 'opp')
        result = self._plan('under_fire')['run'](actions, 'self', target=lane[0])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage'], {lane[0].inst: 1})
        self.assertEqual(lane[0].damage, 1)


class UrbanFightingTests(_ExecutionBase):
    """③ `urban_fighting`：行动花费置 4，只消灭相邻且受伤的单位。"""

    def test_only_adjacent_hurt_units_are_destroyed(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN, PLAIN]},
            'opp': {'cp': 20}})
        lane = self._lane(gs, 'self')                   # [远端, 受伤左邻, 目标, 完好右邻]
        far, hurt_left, target, clean_right = lane[0], lane[1], lane[2], lane[3]
        far.damage = 2                                  # 受伤但不与目标相邻
        hurt_left.damage = 1
        result = self._plan('urban_fighting')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        board = gs.players['self'].units_on_board()
        self.assertNotIn(hurt_left, board, '相邻且受伤 ⇒ 被消灭')
        self.assertIn(clean_right, board, '相邻但未受伤 ⇒ 存活')
        self.assertIn(far, board, '"远端"虽受伤但不与目标相邻 ⇒ 存活')
        self.assertEqual(result['destroyed'], [hurt_left.inst])
        self.assertEqual(far.damage, 2, '远端不得被顺带处理')

    def test_action_cost_is_set_absolutely(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': [PLAIN, OP1, PLAIN]}, 'opp': {'cp': 20}})
        lane = self._lane(gs, 'self')
        base = self.facts.get(OP1)['operation_cost']
        target = lane[1]
        result = self._plan('urban_fighting')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['action_cost_base'], base)
        self.assertEqual(result['action_cost_delta'], 4 - base)
        self.assertEqual(target.action_cost_delta, 4 - base)
        self.assertEqual(max(0, base + target.action_cost_delta), 4, '绝对置值为 4')

    def test_missing_official_operation_cost_is_refused(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]}, 'opp': {'cp': 20}})
        lane = self._lane(gs, 'self')
        lane[0].damage = 1
        gs.facts = _OpCostNone(self.facts, PLAIN)
        result = self._plan('urban_fighting')['run'](actions, 'self', target=lane[1])
        self.assertFalse(result['ok'], result)
        self.assertIn('行动费', result['reason'])
        board = gs.players['self'].units_on_board()
        self.assertIn(lane[0], board, '拒绝时零改动（相邻受伤单位不得被消灭）')
        self.assertEqual(lane[1].action_cost_delta, 0)


class SpearheadTests(_ExecutionBase):
    """④ `spearhead`：目标＋相邻被消灭，按实际消灭数给场上友方加成。"""

    def test_destroyed_count_and_board_wide_buff(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN, PLAIN],
                     'frontline': [PLAIN]},
            'opp': {'cp': 20, 'support': [PLAIN]}})
        lane = self._lane(gs, 'self')                   # [远端, 左, 目标, 右]
        far, left, target, right = lane[0], lane[1], lane[2], lane[3]
        frontline_unit = self._lane(gs, 'self', FRONTLINE)[0]
        result = self._plan('spearhead')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        board = gs.players['self'].units_on_board()
        self.assertEqual(sorted(result['destroyed']),
                         sorted([target.inst, left.inst, right.inst]))
        self.assertEqual(result['value'], 3)
        self.assertIn(far, board, '"远端"存活')
        for inst, value in ((far, 3), (frontline_unit, 3)):
            self.assertIn(inst, board)
            self.assertEqual(inst.attack_delta, value, '场上友方全体获得 +N 攻击力')
            self.assertEqual(inst.defense_delta, value)
        for inst in gs.players['opp'].units_on_board():
            self.assertEqual((inst.attack_delta, inst.defense_delta), (0, 0),
                             '敌方不获得加成')

    def test_value_counts_only_actually_destroyed_units(self):
        """线端目标只有 0 个邻居（隔空位）⇒ 数量＝1，不是"牌文里写的数量"。"""
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': [PLAIN, None, PLAIN]}, 'opp': {'cp': 20}})
        lane = self._lane(gs, 'self')
        target, other = lane[0], lane[2]
        result = self._plan('spearhead')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['destroyed'], [target.inst])
        self.assertEqual(result['value'], 1)
        self.assertEqual(other.attack_delta, 1, '存活友方按实际消灭数（1）加成')
        self.assertEqual(other.defense_delta, 1)

    def test_enemy_target_is_refused(self):
        gs, actions = self._setup({
            'self': {'cp': 20}, 'opp': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]}})
        lane = self._lane(gs, 'opp')
        before = list(gs.players['opp'].units_on_board())
        result = self._plan('spearhead')['run'](actions, 'self', target=lane[1])
        self.assertFalse(result['ok'], result)
        self.assertIn('阵营', result['reason'])
        self.assertEqual(list(gs.players['opp'].units_on_board()), before)


class DamageSplitAdjacentTests(_ExecutionBase):
    """⑤ `calliope`：2 点伤害随机分配至目标与其相邻（候选受限、可复现）。"""

    def _split_board(self):
        return self._setup({
            'self': {'cp': 20, 'support': [PLAIN]},
            'opp': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN, PLAIN]}})

    def test_only_candidates_take_damage_and_total_is_conserved(self):
        gs, actions = self._split_board()
        lane = self._lane(gs, 'opp')                    # [远端, 左, 目标, 右]
        far, left, target, right = lane[0], lane[1], lane[2], lane[3]
        result = self._plan('calliope')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['assigned'] + result['unassigned'], 2)
        self.assertEqual(sum(result['landed'].values()), 2)
        self.assertEqual(far.damage, 0, '"远端"不在候选集内')
        total = target.damage + left.damage + right.damage
        self.assertEqual(total, 2, '伤害只落在"此目标和相邻目标"上')
        for inst in (target, left, right):
            self.assertIn(inst.inst, result['candidates'])

    def test_same_seed_reproduces_the_same_split(self):
        first = self._split_board()
        second = self._split_board()
        target_a = self._lane(first[0], 'opp')[2]
        target_b = self._lane(second[0], 'opp')[2]
        result_a = self._plan('calliope')['run'](first[1], 'self', target=target_a)
        result_b = self._plan('calliope')['run'](second[1], 'self', target=target_b)
        self.assertEqual(result_a['landed'], result_b['landed'], '同种子必须可复现')

    def test_gap_separated_unit_is_not_a_candidate(self):
        gs, actions = self._setup({
            'self': {'cp': 20},
            'opp': {'cp': 20, 'support': [PLAIN, None, PLAIN]}})
        lane = self._lane(gs, 'opp')
        gap, target = lane[0], lane[2]
        result = self._plan('calliope')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gap.damage, 0, '隔空位不算相邻（裁定 R11）')
        self.assertEqual(target.damage, 2, '没有邻居时 2 点全落在目标上')

    def test_enemy_target_required(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]}, 'opp': {'cp': 20}})
        lane = self._lane(gs, 'self')
        result = self._plan('calliope')['run'](actions, 'self', target=lane[1])
        self.assertFalse(result['ok'], result)
        self.assertIn('阵营', result['reason'])


class WiringTests(_ExecutionBase):
    """**既有通用消费点**已覆盖本层 5 张，不需要改共享文件：

      · 指令（`under_fire`／`urban_fighting`／`spearhead`）→ `Actions.play_order(side, inst, target=)`
        （`requires_target` 的模板会被要求给目标，`play_order` 的 docstring 写明这条契约）；
      · 部署（`66th_independent`／`calliope`）→ `Actions.deploy(..., target=)` →
        `card_rules.DeployEffectRule` 按 `player_target` 把玩家选的目标传进来。
    """

    def test_order_path_plays_under_fire_end_to_end(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'hand': ['under_fire']},
            'opp': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]}})
        card = gs.players['self'].hand[0]
        lane = self._lane(gs, 'opp')
        result = actions.play_order('self', card, target=lane[1])
        self.assertTrue(result.get('ok'), result)
        for inst in (lane[0], lane[1], lane[2]):
            self.assertEqual(inst.damage, 1, inst.inst)
            self.assertTrue(inst.suppressed, inst.inst)
        self.assertIn(card, gs.players['self'].discard, '打出后进弃牌区')
        self.assertTrue(any(row[0] == 'deploy_effect' or row[0] == 'play_order'
                            for row in gs.log))

    def test_order_path_refuses_without_a_target(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'hand': ['under_fire']},
            'opp': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]}})
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card)
        self.assertFalse(result.get('ok'), result)
        for inst in gs.players['opp'].units_on_board():
            self.assertEqual(inst.damage, 0, '拒绝时零改动')
            self.assertFalse(inst.suppressed)
        self.assertIn(card, gs.players['self'].hand, '未结算不得弃牌')

    def test_deploy_path_passes_the_player_target(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'hand': ['66th_independent']},
            'opp': {'cp': 20, 'support': [PLAIN, PLAIN, PLAIN]}})
        card = gs.players['self'].hand[0]
        lane = self._lane(gs, 'opp')
        result = actions.deploy('self', card, SUPPORT, target=lane[1])
        self.assertTrue(result.get('ok'), result)
        # 部署效果由调用方把 `deploy` 事件排空（全仓统一写法）
        actions.drain_events(result['event'])
        self.assertNotIn(lane[1], gs.players['opp'].units_on_board(),
                         '部署时选的中间目标（两侧都有单位）必须被消灭')
        self.assertIn(lane[0], gs.players['opp'].units_on_board())
        self.assertIn(lane[2], gs.players['opp'].units_on_board())

    def test_deploy_path_reports_refusal_when_the_condition_fails(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'hand': ['66th_independent']},
            'opp': {'cp': 20, 'support': [PLAIN]}})
        card = gs.players['self'].hand[0]
        lane = self._lane(gs, 'opp')
        result = actions.deploy('self', card, SUPPORT, target=lane[0])
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        self.assertIn(lane[0], gs.players['opp'].units_on_board(),
                      '线端目标只有 0 个相邻单位 ⇒ 不得被消灭')
        self.assertTrue(any(row.get('result', {}).get('ok') is False
                            for row in getattr(gs, 'deploy_triggers', [])),
                        '拒绝必须如实记进部署回执')


class StructureTests(unittest.TestCase):
    """结构不变式：相邻口径单一来源、逻辑无卡号、无第二个随机源。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.source = MODULE_PATH.read_text(encoding='utf-8')
        tree = ast.parse(cls.source)
        lines = cls.source.splitlines()
        head = tree.body[0] if tree.body else None
        if (isinstance(head, ast.Expr) and isinstance(head.value, ast.Constant)
                and isinstance(head.value.value, str)):
            del lines[head.lineno - 1:head.end_lineno]
        cls.logic = '\n'.join(line for line in lines if not line.lstrip().startswith('#'))
        cls.tree = tree

    def test_adjacency_comes_only_from_position_rules(self):
        self.assertIn('position_rules.neighbor_instances', self.logic,
                      '相邻取数必须走唯一口径')
        self.assertNotIn('lane(', self.logic, '本层不得自己走格子（那是 position_rules 的地盘）')
        self.assertIsNone(re.search(r'index\s*[-+]\s*1', self.logic),
                          '本层不得自己写"左右邻居"')

    def test_logic_has_no_card_ids(self):
        for card_id in CHOSEN:
            self.assertNotIn(card_id, self.logic, '不得硬编码卡号：%s' % card_id)

    def test_only_the_shared_random_source_is_used(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')
        self.assertIn('random_ops.effect_rng', self.logic, '随机源只能是 random_ops')

    def test_writes_go_through_existing_points(self):
        for needle in ('from damage import damage_unit', 'from damage import destroy_unit',
                       'inst.pin(gs)', 'attack_delta', 'defense_delta', 'action_cost_delta'):
            self.assertIn(needle, self.logic, needle)


if __name__ == '__main__':
    unittest.main(verbosity=2)
