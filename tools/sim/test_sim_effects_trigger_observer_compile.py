# -*- coding: utf-8 -*-
"""`effects_trigger_observer_compile` 的验收用例（task-43：触发观察者族编译桥）。

覆盖：
  ① 12 张卡逐卡「`compile_all` 非空 ＋ `semantics_complete` 为 True ＋ `compile_effect` 选中本层模板」；
  ② **掩码形态**（`effect_lang._matches` 会把触发从句掩成 〇 再跑一遍）同样命中；
  ③ **方向正确**：摘掉本层模板后 12 张仍是 unmatched（`compile_all` 为空）且 `semantics_complete` 仍为 True
     ⇒ 补模板是 unmatched→complete，**不是** unmatched→partial；
  ④ **不吞近邻**：全池扫描下每条模板的命中集恰为自己的卡；既有邻居卡模板不变；近似错误写法被拒；
  ⑤ `run` 契约：登记回执（`ok`、`registered`、`state_changed=False`、`not_wired=True`）、零状态改动、两种调用形状。
"""
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
if (_HERE / 'effect_lang.py').exists():
    _TOOLS_SIM = _HERE
else:
    _TOOLS_SIM = _HERE.parent / 'tools' / 'sim'
sys.path.insert(0, str(_TOOLS_SIM))

import effect_lang as el                              # noqa: E402
import effect_registry as er                          # noqa: E402
import effects_trigger_observer_compile as layer      # noqa: E402
from actions import Actions                           # noqa: E402
from facts import CardFacts                           # noqa: E402
from scenario import build_state                      # noqa: E402
from triggers import RuleRegistry                     # noqa: E402

FACTS = CardFacts()
MY_TEMPLATES = tuple(layer.COVERED.values())
MY_CARD_IDS = tuple(layer.COVERED)


def _names(text):
    return tuple(sorted(item['name'] for item in el.compile_all(text or '')))


def _matched_names(text):
    return tuple(sorted(item['name'] for item in el._matches(text or '')))


def _snapshot_without_layer():
    """摘表复位（＝本层不存在）后的逐卡 compile_all 名集合，随后原样装回。"""
    saved = list(er.PATTERNS)
    saved_by_name = {name: er.BY_NAME[name] for name in MY_TEMPLATES if name in er.BY_NAME}
    saved_extra = list(er._PRIORITY_EXTRA)
    try:
        er.PATTERNS[:] = [(n, b) for n, b in er.PATTERNS if n not in MY_TEMPLATES]
        for name in MY_TEMPLATES:
            er.BY_NAME.pop(name, None)
            while name in er._PRIORITY_EXTRA:
                er._PRIORITY_EXTRA.remove(name)
        rows = {}
        for cid in MY_CARD_IDS:
            text = (FACTS.get(cid).get('effect') or '').strip()
            rows[cid] = {'names': _names(text),
                         'semantics': el.semantics_complete(text, FACTS.get(cid).get('type')),
                         'txt': text}
        return rows
    finally:
        er.PATTERNS[:] = saved
        er.BY_NAME.update(saved_by_name)
        er._PRIORITY_EXTRA[:] = saved_extra


class _Base(unittest.TestCase):
    def arena(self, spec):
        gs = build_state(FACTS, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def chosen(self, card_id):
        row = FACTS.get(card_id)
        return el.compile_effect((row.get('effect') or '').strip(), row.get('type'))


class ModuleContractTests(_Base):
    def test_twelve_cards_mapped_to_unique_templates(self):
        self.assertEqual(len(layer.COVERED), 12)
        self.assertEqual(len(set(MY_TEMPLATES)), 12, '模板名必须唯一')
        for name in MY_TEMPLATES:
            self.assertFalse(name.startswith('choice_'), '不得用 choice_ 前缀：%s' % name)
            self.assertIn(name, er.BY_NAME, name)
            names = [n for n, _ in er.PATTERNS if n == name]
            self.assertEqual(len(names), 1, '模板必须只注册一次：%s' % name)

    def test_skipped_and_refused_lists_are_documented(self):
        self.assertIn('6th_airlanding_brigade', layer.SKIPPED_ALREADY_BRIDGED)
        self.assertEqual(layer.REFUSED_SEMANTICS_INCOMPLETE, {},
                         '本批 12 张 semantics_complete 全为 True ⇒ 无放弃项')

    def test_priority_declared_after_every_historical_template(self):
        order = list(er.effect_order())
        historical = list(el.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        last = len(historical) - 1
        extra = er.state()['priority_extra']
        for name in MY_TEMPLATES:
            with self.subTest(template=name):
                self.assertIn(name, order)
                self.assertGreater(order.index(name), last)
                self.assertIn(name, extra)


class CompileRulerTests(_Base):
    def test_each_card_compiles_to_this_layer_and_stays_complete(self):
        for cid, template in layer.COVERED.items():
            with self.subTest(card=cid):
                row = FACTS.get(cid)
                text = (row.get('effect') or '').strip()
                self.assertTrue(el.semantics_complete(text, row.get('type')),
                                '先决条件：semantics_complete 必须为 True')
                plans = el.compile_all(text)
                self.assertTrue(plans, 'compile_all 必须非空')
                self.assertIn(template, [item['name'] for item in plans])
                chosen = el.compile_effect(text, row.get('type'))
                self.assertIsNotNone(chosen)
                self.assertEqual(chosen['name'], template, cid)
                self.assertFalse(chosen.get('partial'), '不得被推成 partial：%s' % cid)

    def test_masked_form_still_hits(self):
        """`_matches` 的掩码守卫：原文命中 ⇒ 掩码后也必须命中（生产路径先剥「授予他方」引号能力）。"""
        for cid, template in layer.COVERED.items():
            with self.subTest(card=cid):
                text = (FACTS.get(cid).get('effect') or '').strip()
                stripped = el.strip_granted_abilities(text)
                self.assertIn(template, _matched_names(text), '原文未命中：%s' % text)
                self.assertIn(template, _matched_names(stripped), '剥离后未命中：%s' % stripped)
                masked = el.mask_trigger_clauses(stripped)
                self.assertIn(template, _matched_names(masked), '掩码未命中：%s' % masked)

    def test_layer_turns_unmatched_into_complete_not_partial(self):
        """摘表后 12 张全是 unmatched（compile_all 空）且 semantics_complete 仍 True ⇒ 方向正确。"""
        before = _snapshot_without_layer()
        for cid, template in layer.COVERED.items():
            with self.subTest(card=cid):
                self.assertEqual(before[cid]['names'], (), '摘表后应为 unmatched')
                self.assertTrue(before[cid]['semantics'], '触发时机本来就已归类')
                after = self.chosen(cid)
                self.assertEqual(after['name'], template)
                self.assertFalse(after.get('partial'))


class NeighborTests(_Base):
    def test_hit_sets_are_exactly_the_twelve_cards(self):
        hits = {}
        for cid in FACTS.catalog.cards:
            text = (FACTS.get(cid) or {}).get('effect') or ''
            if not text.strip():
                continue
            for name in _names(text):
                if name in MY_TEMPLATES:
                    hits.setdefault(name, set()).add(cid)
        self.assertEqual(hits, {template: {cid} for cid, template in layer.COVERED.items()},
                         '每条模板的命中集必须恰为自己的卡（不吞近邻）')

    def test_existing_bridge_and_neighbour_cards_keep_their_templates(self):
        """批次 3 的既有编译桥卡与同形近邻仍由各自模板承接。"""
        expected = {
            '6th_airlanding_brigade': 'static_airlanding_damage_bridge',
            'sdf': 'static_guard_aura_bridge',
            'echelon': 'static_attacked_buff_bridge',
            '38th_independent': 'static_pincer_copy_bridge',
        }
        for cid, template in expected.items():
            with self.subTest(card=cid):
                chosen = self.chosen(cid)
                self.assertIsNotNone(chosen, cid)
                self.assertEqual(chosen['name'], template, cid)
                self.assertNotIn(chosen['name'], MY_TEMPLATES)

    def test_near_miss_wordings_are_refused(self):
        refuse = (
            '回合结束时，若本单位是本回合唯一部署的单位，使行动费用为 0。',      # 费用≠花费
            '友方洗切卡组时，具有 -1 行动花费，直到回合结束。',                  # 缺「友方」
            '友方单位行动后，行动每花费 2 个指挥点，使其获得一次 +1+1。',        # 花费数值不符
            '我方单位行动后，行动每花费 1 个指挥点，使其获得一次 +1+1。',        # 我方≠友方
            '使支援阵线 1 个友方单位获得：“移至前线时，获得 +3+3。”',            # 数值不符
            '使支援阵线 1 个友方单位获得：“移至前线时，获得 +2+2”',              # 缺句号（形态不同）
            '使 1 个友方单位获得：“本单位交战并存活后，将 2 个“军团”加入支援阵线。”',
            '友方单位攻击并消灭敌方单位时，随机将 1 张敌方手牌转换为“计划”。',    # 转换目标不符
            '本单位攻击后，移除本单位。将 1 张具有双倍攻击力和防御力的复制加入手牌。',
            '揭示：处于隐蔽状态下友方回合每结束两次，获得一次 +2+1。',            # 频率不符
        )
        for text in refuse:
            with self.subTest(text=text):
                self.assertFalse(set(_matched_names(text)) & set(MY_TEMPLATES), text)


class RunContractTests(_Base):
    def test_run_returns_registration_receipt_without_state_change(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['102nd_rifles']},
                                  'opp': {'cp': 20}})
        unit = gs.players['self'].lane('support')[0]
        for cid, template in layer.COVERED.items():
            with self.subTest(card=cid):
                plan = self.chosen(cid)
                before = (len(gs.log), len(actions.mutations), unit.attack_delta,
                          unit.defense_delta)
                out_a = plan['run'](actions, 'self')
                out_b = plan['run'](actions, 'self', target=unit, choice=0, amount=2)
                after = (len(gs.log), len(actions.mutations), unit.attack_delta,
                         unit.defense_delta)
                self.assertEqual(after, before, '编译桥 run 不得改状态：%s' % cid)
                for out in (out_a, out_b):
                    self.assertIsInstance(out, dict)
                    self.assertTrue(out.get('ok'))
                    self.assertEqual(out.get('card'), cid)
                    self.assertEqual(out.get('template'), template)
                    self.assertTrue(out.get('not_wired'))
                    self.assertFalse(out.get('state_changed'))
                    self.assertTrue(out.get('registered'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
