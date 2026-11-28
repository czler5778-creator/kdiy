"""`effects_trigger_timing_batch` 的正反验证（ITEM-0091，触发时机／阶段族批）。

证明：
  ① 注册与顺序：4 个模板已登记、声明了自己的顺序、排在历史 `PRIORITY` 之后（不改任何既有模板）；
  ② **触发面确实已存在**：每张正例的牌文都真的被既有执行器的头部正则命中
     （`on_order_played` 的 `ENEMY_ORDER_RE`／`on_unit_moved` 的 `MOVE_FRONTLINE_RE`／
     `on_unit_killed` 的 `KILL_CLAUSE_RE`／`DeployEffectRule` 的 `DEPLOY_HEAD_RE`）——
     这是"本层不需要 Lead 改共享文件"的判据本身；
  ③ 5 张真实牌**整卡**编译到本层模板（改前全部 unmatched），字段与牌文一致；
  ④ 掩码形态（`mask_trigger_clauses` 把句首触发从句换成等长 〇）仍命中——本仓库最常见返工点；
  ⑤ 全池命中集合＝冻结值；同一进程内摘掉本层再算一遍：只有这 5 张变化，
     `complete` ＋5／`unmatched` −5；
  ⑥ **端到端真的触发**（不走测试替身）：
     · `shibata_regiment`／`utsunomiya_regiment`：敌方用 `Actions.play_order` 打出指令 ⇒
       敌方总部掉血（1／2）；**友方**打出指令 ⇒ 零改动（观察者只认敌方指令）；
     · `342_fsiliers`：`Movement.move` 移至前线 ⇒ 双方前线单位 +2 攻击力，支援阵线不动；
     · `windhund_division`：`Combat.attack` 消灭目标 ⇒ 行动额度被重置（`can_act('attack')` 变 True），
       同一攻击者**没消灭**目标时额度保持已用（对照）；
     · `95th_rifle_regiment`：`Actions.deploy` ＋ `drain_events` ⇒ 目标 1 伤 ＋ 本方总部 1 伤；
       不给目标 ⇒ 如实拒绝、零改动；
  ⑦ 反例：本层**必须不碰**的 20 张族内真实牌（触发面缺失或效果缺写入点，清单见模块 docstring
     「交接」）＋ 合成写法（错阵营头／「后」／复数目标／N>1 击杀条件）一律不命中；
  ⑧ 结构不变式：逻辑里无卡号、无 `random`、写入只走既有写点（`damage_unit`／`damage_hq`／
     `attack_delta`／行动额度字段）。

只跑本文件：`python -X utf8 tools/sim/test_sim_trigger_timing_batch.py`
"""
import ast
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import event_hooks  # noqa: E402
from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from deploy_effects import DEPLOY_HEAD_RE  # noqa: E402
from facts import CardFacts  # noqa: E402
from movement import Movement  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_trigger_timing_batch as layer  # noqa: E402

MODULE_PATH = pathlib.Path(layer.__file__)
MINE = tuple(layer.PRIORITY)

# 逐模板命中集合＝**冻结值**（全池 `compile_all` 扫描；改本层必须显式改这里）
PINNED_HITS = {
    'damage_enemy_hq_on_enemy_order': {'shibata_regiment', 'utsunomiya_regiment'},
    'buff_frontline_all_on_move': {'342_fsiliers'},
    'reset_action_quota_on_kill': {'windhund_division'},
    'damage_unit_and_own_hq_on_deploy': {'95th_rifle_regiment'},
}
# 整卡胜出结果（改前全部为 None＝unmatched）＋ 它借用的**既有触发面头部**
CHOSEN = {
    'shibata_regiment': 'damage_enemy_hq_on_enemy_order',
    'utsunomiya_regiment': 'damage_enemy_hq_on_enemy_order',
    '342_fsiliers': 'buff_frontline_all_on_move',
    'windhund_division': 'reset_action_quota_on_kill',
    '95th_rifle_regiment': 'damage_unit_and_own_hq_on_deploy',
}
FACE_HEAD = {
    'shibata_regiment': event_hooks.ENEMY_ORDER_RE,
    'utsunomiya_regiment': event_hooks.ENEMY_ORDER_RE,
    '342_fsiliers': event_hooks.MOVE_FRONTLINE_RE,
    'windhund_division': event_hooks.KILL_CLAUSE_RE,
    '95th_rifle_regiment': DEPLOY_HEAD_RE,
}
# 本层**故意不碰**的族内真实牌（触发面缺失／效果缺写入点；理由见模块 docstring「交接」）
REFUSED = (
    ('pzl_p_7', '观察者目标绑定：`on_unit_moved_observers` 只把「将其/使其」传 target'),
    ('type_95_hago', '「双方使用指令时」这个头 `on_order_played` 没有'),
    ('lightning_strike', '`TRIGGERS_ON_DRAW` 是模板名＋「敌方每抽」白名单'),
    ('whirlwind', '「敌方指向或攻击本单位时」只被 +N 花费那条消费'),
    ('bm13n_us6', '没有「本单位被攻击时」自指头'),
    ('sniped', '没有「敌方单位攻击时」观察者头'),
    ('kingfisher', '`ATTACK_AFTER_RE` 不收「攻击敌方总部后」，且「预报」未建模'),
    ('panther_d', '「攻击时」拿不到本次伤害量，追加总部伤害要改 combat'),
    ('hudson_mk_iii', '「奋战」译名依据缺失＋「直到回合结束」词条无到期账本'),
    ('type_89_chiro', '「改为受到等量伤害」要在总部加防写入点做替换钩子'),
    ('retaliation', '友方总部受伤没有事件（damage_hq 只写 log/mutation）'),
    ('royal_ulster_rifles', '同上（总部受伤无事件）'),
    ('sisu', '同上（总部受伤无事件）'),
    ('hms_talbot', '「即将受到致命伤害时」需要伤害前钩子'),
    ('6th_airlanding_brigade', '"改为造成 3 点"是伤害替换，需要战斗伤害前置钩子'),
    ('22nd_marines_vet', '需要卡组顶类别判定＋伤害倍率写入点'),
    ('24th_uan', '回合结束＋「若」被 turn_flow 的 fail-closed 守卫挡住'),
    ('macchi_c_202', '同上（回合结束＋条件）'),
    ('fw_190_f9', '同上（敌方回合结束＋条件）'),
    # goal 轮 120（W-01）：`hummel`／`list_regiment` 已由 `effects_conditional_deploy_retreat`
    # 接管（条件感知模板＋`condition_modeled` 放行），从本层 REFUSED 移除。
    ('4th_brigade_nz', '同上（部署＋条件，且「抽牌直至手牌数为 3」形状缺）'),
    ('14th_brigade_nz', '同上（部署＋条件）'),
    ('qf_40mm_mk_iii', '同上（部署＋条件）'),
    ('bryansk_irregulars', '亡计：`death_clause.DEATH_TEMPLATE_GUARDS` 是共享白名单'),
    ('ilyushin_il10', '亡计＋「上一个被消灭的友方陆军」账本缺失'),
    ('kokuras_sword', '亡计＋条件＋「获得此效果」复制能力'),
    ('kurume_regiment', '亡计＋「结束回合」写入点缺失'),
    ('t3476d', '亡计＋具名抽取＋减费组合'),
    ('73rd_infantry_regiment', '部署：重放亡计需要跨回合死亡账本＋白名单'),
    ('114th_infantry_regiment', '「亡计触发两次」缺消费点'),
    ('13e_dragons', '「无法被部署」是部署许可（负向权限）'),
    ('152e_rgiment', '同上（部署许可）'),
    ('raf_mitchell', '「收缴」在 keywords.UNRESOLVED（未核实）'),
    ('mobilization', '「抽 N 张单位」筛选抽牌＋延迟自我弃牌'),
    ('repel_the_attack', '群体撤退＋「结束回合」写入点＋手牌位置条件'),
    ('3rd_kure_snlf', '没有"洗切卡组"事件'),
    ('35th_rifle_regiment', '费用光环的回合内开关＋被消灭账本'),
)
# 合成反例：把「说不清」塞进本层句型
REFUSED_TEXTS = (
    '友方使用指令时，对其总部造成 1 点伤害。',        # 头阵营写反（本层只认「敌方使用指令时」）
    '敌方使用指令后，对其总部造成 1 点伤害。',        # 「后」不是本层承接的时点
    '敌方使用指令时，对敌方总部造成 1 点伤害。',      # 宾语位不同（「其」≠「敌方」）
    '移至前线时，使前线所有友方单位获得 +2 攻击力。',  # 范围写成"所有友方"（另有归属）
    '移至前线时，使前线所有单位获得 2 攻击力。',      # 缺 `+`
    '本单位消灭 2 个单位后，能再次行动。',            # N>1 的击杀条件无法由单次派发验证
    '本单位攻击并消灭单位时，能再次行动。',            # 「时」不是本层承接的时点（只接「后」）
    '部署：对 2 个单位和友方总部造成 1 点伤害。',      # 复数目标挑选未建模
)

FRONTLINE = 'frontline'
SUPPORT = 'support'
PLAIN = '1_infantry_regiment'
ORDER_CARD = 'convoy_hx_175'          # 「抽 2 张牌。」→ 既有 draw 模板，无目标、无副作用


def _names(text):
    return [item['name'] for item in effect_lang.compile_all(text)]


def _without_layer():
    """把本层模板从注册表摘掉，返回 `restore()`（对照读数用）。"""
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


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid).get('effect') or '')
                     for cid in cls.facts.catalog.cards}

    def _chosen(self, card_id):
        entry = self.facts.get(card_id)
        return effect_lang.compile_effect(entry['effect'].strip(), entry['type'])

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())


class RegistrationTests(_Base):
    def test_layer_module_is_discovered(self):
        self.assertIn('effects_trigger_timing_batch',
                      effect_registry.state()['discovered_modules'])

    def test_templates_registered_in_declared_order(self):
        names = [name for name, _ in effect_registry.PATTERNS]
        for name in MINE:
            self.assertIn(name, names)
        order = list(effect_registry.effect_order())
        positions = [order.index(name) for name in MINE]
        self.assertEqual(positions, sorted(positions))

    def test_layer_ranks_after_every_historical_template(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        last = len(historical) - 1
        for name in MINE:
            self.assertGreater(order.index(name), last, name)

    def test_layer_declares_its_own_priority(self):
        self.assertTrue(set(MINE) <= set(effect_registry.state()['priority_extra']))

    def test_assumption_is_reported_by_every_template(self):
        for card_id, template in CHOSEN.items():
            item = next((row for row in effect_lang.compile_all(self.texts[card_id])
                         if row['name'] == template), None)
            self.assertIsNotNone(item, card_id)
            self.assertTrue(item.get('assumption'), template)


class CompileTests(_Base):
    def test_real_cards_land_on_this_layer(self):
        for card_id, template in CHOSEN.items():
            with self.subTest(card_id=card_id):
                compiled = self._chosen(card_id)
                self.assertIsNotNone(compiled, self.texts[card_id])
                self.assertEqual(compiled['name'], template)

    def test_wording_readings_are_exact(self):
        self.assertEqual(self._chosen('shibata_regiment')['amount'], 1)
        self.assertEqual(self._chosen('utsunomiya_regiment')['amount'], 2)
        self.assertEqual(self._chosen('342_fsiliers')['attack'], 2)
        self.assertEqual(self._chosen('95th_rifle_regiment')['amount'], 1)
        self.assertEqual(self._chosen('95th_rifle_regiment')['hq_word'], '友方')
        self.assertTrue(self._chosen('95th_rifle_regiment')['player_target'])
        self.assertFalse(self._chosen('shibata_regiment')['requires_target'])
        self.assertFalse(self._chosen('342_fsiliers')['requires_target'])
        self.assertTrue(self._chosen('windhund_division')['requires_target'])
        self.assertFalse(self._chosen('windhund_division')['requires_victim'],
                         '杀伤触发要把**攻击者自己**当 target，不是被消灭者')

    def test_every_positive_is_matched_by_an_existing_trigger_head(self):
        """② 判据本身：牌文必须真被既有执行器的头部正则命中（否则本层就是死模板）。"""
        for card_id, head in FACE_HEAD.items():
            with self.subTest(card_id=card_id):
                self.assertTrue(head.match(self.texts[card_id]),
                                '%s 的触发头没被既有执行器认：%s' % (card_id, self.texts[card_id]))

    def test_masked_form_still_matches(self):
        for card_id, template in CHOSEN.items():
            text = self.texts[card_id]
            masked = effect_lang.mask_trigger_clauses(text)
            with self.subTest(card_id=card_id):
                if masked != text:
                    self.assertTrue(masked.startswith('〇'), masked)
                self.assertIn(template, _names(masked), masked)

    def test_missing_trailing_period_is_tolerated(self):
        text = '部署：对 1 个单位和友方总部造成 1 点伤害'
        self.assertEqual((effect_lang.compile_effect(text) or {}).get('name'),
                         'damage_unit_and_own_hq_on_deploy')

    def test_hit_sets_are_pinned(self):
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                hits = {cid for cid, text in self.texts.items()
                        if text.strip() and template in _names(text)}
                self.assertEqual(hits, set(card_ids))

    def test_layer_changes_exactly_the_five_pinned_cards(self):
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
                without[cid] = (effect_lang.compile_effect(text, self.facts.get(cid).get('type'))
                                or {}).get('name')
            cov_without = effect_lang.coverage_multi(self.facts)
        finally:
            restore()
        changed = {cid: (without[cid], with_card[cid]) for cid in with_card
                   if without[cid] != with_card[cid]}
        self.assertEqual(changed, {cid: (None, template) for cid, template in CHOSEN.items()})
        self.assertEqual(cov_with['unmatched'], cov_without['unmatched'] - len(CHOSEN))
        self.assertEqual(cov_with['complete'], cov_without['complete'] + len(CHOSEN))
        self.assertEqual(cov_with['partial'], cov_without['partial'])

    def test_refused_real_cards_are_not_touched(self):
        for card_id, why in REFUSED:
            with self.subTest(card_id=card_id):
                names = set(_names(self.texts[card_id]))
                self.assertFalse(names & set(MINE),
                                 '%s 被本层误吃：%s（%s）' % (card_id, self.texts[card_id], why))

    def test_unclear_wording_is_refused(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                self.assertFalse(set(_names(text)) & set(MINE), text)


class OrderObserverTests(_Base):
    """① 「敌方使用指令时，对其总部造成 N 点伤害」——真的走 play_order → order_played。"""

    def _board(self, observer):
        return self._setup({
            'self': {'cp': 20, 'support': [observer]},
            'opp': {'cp': 20, 'hand': [ORDER_CARD], 'deck': [PLAIN, PLAIN, PLAIN]}})

    def _play(self, gs, actions, side):
        card = gs.players[side].hand[0]
        result = actions.play_order(side, card)
        self.assertTrue(result.get('ok'), result)
        return result

    def test_enemy_order_damages_its_own_hq(self):
        gs, actions = self._board('shibata_regiment')
        before_self, before_opp = gs.players['self'].hq, gs.players['opp'].hq
        self._play(gs, actions, 'opp')
        self.assertEqual(gs.players['opp'].hq, before_opp - 1, '「其」＝打出指令的一方')
        self.assertEqual(gs.players['self'].hq, before_self, '观察者总部不受影响')
        records = getattr(gs, 'order_played_triggers', None) or []
        self.assertTrue(any(row.get('template') == 'damage_enemy_hq_on_enemy_order'
                            for row in records), records)
        self.assertTrue(any(row[0] == 'hq_damage' and row[1] == 'opp' for row in gs.log))

    def test_amount_two_variant(self):
        gs, actions = self._board('utsunomiya_regiment')
        before = gs.players['opp'].hq
        self._play(gs, actions, 'opp')
        self.assertEqual(gs.players['opp'].hq, before - 2)

    def test_friendly_order_does_not_trigger(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': ['shibata_regiment'], 'hand': [ORDER_CARD],
                     'deck': [PLAIN, PLAIN, PLAIN]},
            'opp': {'cp': 20}})
        before_self, before_opp = gs.players['self'].hq, gs.players['opp'].hq
        self._play(gs, actions, 'self')
        self.assertEqual(gs.players['self'].hq, before_self)
        self.assertEqual(gs.players['opp'].hq, before_opp, '只有"敌方"打出指令才触发')
        self.assertFalse(getattr(gs, 'order_played_triggers', None))


class FrontlineMoveTests(_Base):
    """② 「移至前线时，使前线所有单位获得 +N 攻击力」——真的走 movement.move。"""

    def test_move_to_frontline_buffs_frontline_units(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': ['342_fsiliers'], 'frontline': [PLAIN]},
            'opp': {'cp': 20, 'support': [PLAIN]}})
        mover = next(i for i in gs.players['self'].units_on_board()
                     if i.card_id == '342_fsiliers')
        own_front = gs.players['self'].lane(FRONTLINE)[0]
        support_units = [i for i in gs.players['opp'].units_on_board() if i.zone == SUPPORT]
        result = Movement(actions).move('self', mover, FRONTLINE, index=1, as_action=False)
        self.assertTrue(result.get('ok'), result)
        for inst in (mover, own_front):
            self.assertEqual(inst.attack_delta, 2, inst.inst)
        self.assertEqual(own_front.attack_delta, 2, '先在前线的友方单位也在作用域内')
        for inst in support_units:
            self.assertEqual(inst.attack_delta, 0, '支援阵线不在作用域内（%s）' % inst.inst)
        self.assertTrue(any(row[0] == 'frontline_buff_on_move' for row in gs.log))

    def test_moving_to_support_does_not_trigger(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'frontline': ['342_fsiliers', PLAIN]},
            'opp': {'cp': 20, 'support': [PLAIN]}})
        mover = gs.players['self'].lane(FRONTLINE)[0]
        front_peer = gs.players['self'].lane(FRONTLINE)[1]
        result = Movement(actions).move('self', mover, SUPPORT, as_action=False)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(front_peer.attack_delta, 0, '只有"移至前线"才触发')
        self.assertFalse(any(row[0] == 'frontline_buff_on_move' for row in gs.log))

    def test_both_sides_reading_by_direct_run(self):
        """R3 口径（「所有」无阵营词 ⇒ 含双方）：对局里前线独占，故用直接调用验这条读数。"""
        gs, actions = self._setup({
            'self': {'cp': 20, 'frontline': [PLAIN, PLAIN]},
            'opp': {'cp': 20, 'frontline': [PLAIN], 'support': [PLAIN]}})
        compiled = self._chosen('342_fsiliers')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['value'], 2)
        for inst in [i for i in gs.players['self'].lane(FRONTLINE) if i is not None]:
            self.assertEqual(inst.attack_delta, 2)
        self.assertEqual(gs.players['opp'].lane(FRONTLINE)[0].attack_delta, 2,
                         'R3：双方前线都在作用域内')
        self.assertEqual(gs.players['opp'].lane(SUPPORT)[0].attack_delta, 0)


class KillResetTests(_Base):
    """③ 「本单位攻击并消灭单位后，能再次行动」——真的走 combat.attack → on_unit_killed。"""

    def _attack(self, victim_defense_delta=0):
        gs, actions = self._setup({
            'self': {'cp': 20, 'frontline': ['windhund_division']},
            'opp': {'cp': 20, 'support': [PLAIN]}})
        attacker = gs.players['self'].units_on_board()[0]
        victim = gs.players['opp'].units_on_board()[0]
        victim.defense_delta = victim_defense_delta
        result = Combat(actions).attack('self', attacker, target=victim)
        self.assertTrue(result.get('ok'), result)
        return gs, actions, attacker, victim, result

    def test_kill_resets_the_action_quota(self):
        # 攻击者 5 攻 vs 目标 2 防 ⇒ 本次攻击确认消灭（触发条件成立）
        gs, actions, attacker, victim, _ = self._attack()
        self.assertEqual(victim.zone, 'discard', '夹具必须真的消灭目标')
        self.assertEqual((attacker.action_used, attacker.move_used, attacker.attack_used),
                         (0, 0, 0), '行动额度被重置')
        can_act, reason = Movement(actions).can_act(attacker, 'attack')
        self.assertTrue(can_act, '重置后应能再次行动（%s）' % reason)
        records = getattr(gs, 'kill_clause_triggers', None) or []
        self.assertTrue(any(row.get('template') == 'reset_action_quota_on_kill'
                            for row in records), records)
        self.assertEqual(records[-1].get('target_passed'), 'self')

    def test_no_kill_keeps_the_quota_used(self):
        # 目标 +10 防 ⇒ 本次攻击没消灭，触发条件不成立
        gs, actions, attacker, victim, _ = self._attack(victim_defense_delta=10)
        self.assertNotEqual(victim.zone, 'discard', '本对照里目标必须存活')
        self.assertEqual(attacker.attack_used, 1, '没有消灭 ⇒ 不重置')
        can_act, reason = Movement(actions).can_act(attacker, 'attack')
        self.assertFalse(can_act, '额度仍已用尽：%s' % reason)
        self.assertFalse(any(row.get('template') == 'reset_action_quota_on_kill'
                             for row in (getattr(gs, 'kill_clause_triggers', None) or [])))


class DeployDamageTests(_Base):
    """④ 「部署：对 1 个单位和友方总部造成 1 点伤害」——真的走 deploy → DeployEffectRule。"""

    def test_deploy_damages_target_and_own_hq(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'hand': ['95th_rifle_regiment']},
            'opp': {'cp': 20, 'support': [PLAIN, PLAIN]}})
        card = gs.players['self'].hand[0]
        target = gs.players['opp'].lane(SUPPORT)[1]
        before_self, before_opp = gs.players['self'].hq, gs.players['opp'].hq
        result = actions.deploy('self', card, SUPPORT, target=target)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        self.assertEqual(target.damage, 1, '被选的单位挨 1 点')
        self.assertEqual(gs.players['self'].hq, before_self - 1, '「友方总部」＝施放者总部（自伤）')
        self.assertEqual(gs.players['opp'].hq, before_opp, '敌方总部不受影响')
        self.assertEqual(gs.players['opp'].lane(SUPPORT)[0].damage, 0, '只有被选的那个单位挨打')

    def test_deploy_without_target_refuses_with_zero_change(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'hand': ['95th_rifle_regiment']},
            'opp': {'cp': 20, 'support': [PLAIN]}})
        card = gs.players['self'].hand[0]
        before_self = gs.players['self'].hq
        result = actions.deploy('self', card, SUPPORT)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        self.assertEqual(gs.players['self'].hq, before_self, '拒绝时零改动（总部不掉血）')
        self.assertEqual(gs.players['opp'].lane(SUPPORT)[0].damage, 0)
        records = getattr(gs, 'deploy_triggers', None) or []
        self.assertTrue(any((row.get('result') or {}).get('ok') is False for row in records),
                        '拒绝必须如实记进部署回执')


class StructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = MODULE_PATH.read_text(encoding='utf-8')
        tree = ast.parse(cls.source)
        lines = cls.source.splitlines()
        head = tree.body[0] if tree.body else None
        if (isinstance(head, ast.Expr) and isinstance(head.value, ast.Constant)
                and isinstance(head.value.value, str)):
            del lines[head.lineno - 1:head.end_lineno]
        cls.logic = '\n'.join(line for line in lines if not line.lstrip().startswith('#'))
        cls.tree = tree

    def test_logic_has_no_card_ids(self):
        for card_id in CHOSEN:
            self.assertNotIn(card_id, self.logic, '不得硬编码卡号：%s' % card_id)

    def test_no_second_random_source(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')

    def test_writes_go_through_existing_points(self):
        for needle in ('from damage import damage_hq', 'damage_unit', 'damage_hq',
                       'attack_delta', 'action_used', 'move_used', 'attack_used'):
            self.assertIn(needle, self.logic, needle)

    def test_no_new_trigger_face_is_invented(self):
        """本层只借既有头部；不得自己新增派发点关键字（那样就是"假装接线"）。"""
        for invented in ('def on_', 'drain_events(', 'queue_event('):
            self.assertNotIn(invented, self.logic, invented)
        self.assertIsNone(re.search(r'Event\(', self.logic),
                          '本层不派发新事件（触发面由既有执行器提供）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
