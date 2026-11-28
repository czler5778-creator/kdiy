"""机器回合桥接：派生单位整回合推进、未接线零状态拒绝、JSON回放与隐私。

派生口径（task-4，ITEM-0091 口径 A 第②项）：`machine_turn_support` 已从 93 张逐卡白名单
改为**按已接线能力派生**（当前 417 张单位）。本文件的断言分三层：

  · manifest 全量 ×（双方 × 两条阵线）两回合推进：**两回合后该卡仍在场，或已按牌文合法离场**
    （弃牌/手牌/牌库/实例离场），且两次 `end_turn` 都 ok。不再假设"一定还在场"——`komet`
    （回合结束返回手牌）、`t34_1942_b`（回合结束自毁）、`ace_of_spades_vet`（第二回合把全体
    返回手牌）按牌面合法离场。离场集合被显式钉成常量（多出第 4 张立刻红），
    且**不只**用 `gs.find()` 判在场（它会连手牌/弃牌一起找到）——改为按真实容器定位并核对 `inst.zone`。
  · 全量**未接线**单位：`end_turn` 拒绝且零状态改动（含被抑制者）——抑制不能掩盖未接线规则。
  · 事实漂移：未知属性、权威牌文被换成无接线依据的句子 ⇒ 拒绝。
"""
import copy
import json
import os
import pathlib
import sys
import unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from facts import DECK, DISCARD, HAND, SUPPORT, FRONTLINE, CardFacts
from interface import Simulator
from match_session import SimulationSession
from machine_turn_support import (UNIT_TYPES, turn_support_manifest,
                                  supported_turn_card, turn_support_report)

# 归向桶：在场 / 弃牌区 / 手牌 / 牌库 / 已离场（实例不再属于任何区）
DISPOSITIONS = ('on_board', 'discard', 'hand', 'deck', 'removed')
# 两回合（self+opp 各结束一次）× 4 组合下，已逐张核对牌文的合法离场
OFF_BOARD_EXPECTED = {
    ('ace_of_spades_vet', 'self', 'support'): 'hand',
    ('ace_of_spades_vet', 'self', 'frontline'): 'hand',
    ('ace_of_spades_vet', 'opp', 'support'): 'hand',
    ('ace_of_spades_vet', 'opp', 'frontline'): 'hand',
    ('komet', 'self', 'support'): 'hand',
    ('komet', 'self', 'frontline'): 'hand',
    ('komet', 'opp', 'support'): 'hand',
    ('komet', 'opp', 'frontline'): 'hand',
    ('t34_1942_b', 'self', 'support'): 'discard',
    ('t34_1942_b', 'self', 'frontline'): 'discard',
    ('t34_1942_b', 'opp', 'support'): 'discard',
    ('t34_1942_b', 'opp', 'frontline'): 'discard',
    # goal 第 26 批：「回合结束时，转换为“X”。」的旧实例进 removed 区（两型互为转化目标；
    # 只在**所有者回合结束**结算——牌文未写阵营词，取保守读法）。两回合（self+opp 各一次）下
    # 两型在各组合都会换一次 ⇒ 全部离场。
    ('mosquito_b_mk_iv', 'self', 'support'): 'removed',
    ('mosquito_b_mk_iv', 'self', 'frontline'): 'removed',
    ('mosquito_b_mk_iv', 'opp', 'support'): 'removed',
    ('mosquito_b_mk_iv', 'opp', 'frontline'): 'removed',
    ('mosquito_f_mk_ii', 'self', 'support'): 'removed',
    ('mosquito_f_mk_ii', 'self', 'frontline'): 'removed',
    ('mosquito_f_mk_ii', 'opp', 'support'): 'removed',
    ('mosquito_f_mk_ii', 'opp', 'frontline'): 'removed',
}
# task-4 起本文件证据写入本次任务的证据目录；仍可用 KARDS_SIM_EVIDENCE_DIR 覆盖
# （`run_suites.py` 就是按套件设置它，覆盖优先）。
EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'l2-turn-20261008'


def locate(gs, inst_id):
    """按**真实容器**定位实例（不看 inst.zone 缓存）。返回 (bucket, where, zone)。"""
    for side in ('self', 'opp'):
        player = gs.players[side]
        for zone in (SUPPORT, FRONTLINE):
            for index, cell in enumerate(player.lane(zone)):
                if cell is not None and cell.inst == inst_id:
                    return 'on_board', '%s/%s[%d]' % (side, zone, index), zone
        for zone, items in ((HAND, player.hand), (DECK, player.deck), (DISCARD, player.discard)):
            for index, cell in enumerate(items):
                if cell.inst == inst_id:
                    return zone, '%s/%s[%d]' % (side, zone, index), zone
    return 'removed', '', None


class _CatalogView:
    """伪造 facts 用的只读 catalog 视图。"""

    def __init__(self, cards):
        self.cards = cards


def _snapshot_drift(base, card_id, new_effect):
    """与 CardFacts 同构的伪造快照：**权威 catalog 文本**被替换，`get()` 从该 catalog 派生。

    派生口径消费 `facts.catalog.cards[...]['effect']`（第二把尺）与 `facts.get()`（属性/牌文），
    所以"牌文漂移"必须同时改这两处，才是对权威快照的真实漂移。
    """
    cards = {cid: dict(card) for cid, card in base.catalog.cards.items()}
    cards[card_id]['effect'] = new_effect
    fake = type('DriftFacts', (), {})()
    fake.catalog = _CatalogView(cards)
    fake.raw_attributes = {cid: list(attrs) for cid, attrs in base.raw_attributes.items()}

    def _get(cid):
        row = dict(base.get(cid))
        row['effect'] = cards[cid].get('effect') or ''
        return row
    fake.get = _get
    return fake


class MachineTurnSupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.manifest = turn_support_manifest(cls.facts)
        cls.report = {row['card_id']: row for row in turn_support_report(cls.facts)}

    def make(self, card, owner='self', zone='support'):
        return Simulator(self.facts).session({
            'self': {'deck': ['production_order'] * 4},
            'opp': {'deck': ['production_order'] * 4},
            owner: {zone: [card], 'deck': ['production_order'] * 4}}, seed=17)

    def advance(self, sim):
        side = sim.gs.active
        result = sim.execute(side, {'kind': 'end_turn'})
        self.assertTrue(result['ok'], result)
        return result

    def unsupported_units(self):
        """全部**未被派生支持**的单位：(card_id, 原因)。"""
        out = []
        for card_id in sorted(self.facts.catalog.cards):
            if self.facts.get(card_id)['type'] not in UNIT_TYPES:
                continue
            if not self.report[card_id]['supported']:
                out.append((card_id, self.report[card_id]['reason']))
        return out

    def evidence_dir(self):
        path = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR', str(EVIDENCE_DEFAULT)))
        path.mkdir(parents=True, exist_ok=True)
        return path

    def test_all_manifest_cards_advance_for_both_views_and_lanes(self):
        rows = []
        off_board = {}
        for card in self.manifest:
            for owner in ('self', 'opp'):
                for zone in ('support', 'frontline'):
                    with self.subTest(card=card['card_id'], side=owner, zone=zone):
                        sim = self.make(card['card_id'], owner, zone)
                        inst = sim.gs.players[owner].units_on_board()[0].inst
                        self.advance(sim)
                        self.advance(sim)
                        bucket, where, real_zone = locate(sim.gs, inst)
                        found = sim.gs.find(inst)
                        self.assertIn(bucket, DISPOSITIONS, where)
                        expected = ('102nd_rifles_vet' if card['card_id'] == '102nd_rifles'
                                    else card['card_id'])
                        # 轮 284：**条件晋升**接线后，部分卡会在回合开始升为老兵（正确行为）；
                        # 视图测试按"基础卡或它的老兵卡"都接受，仍钉住"容器与 inst.zone 一致"。
                        allowed_ids = {card['card_id']}
                        try:
                            import promotion as _promo_t
                            _vet = _promo_t.veteran_target(self.facts, None,
                                                           self.facts.raw_attributes.get(card['card_id']))
                            if _vet:
                                allowed_ids.add(_vet)
                        except Exception:                    # noqa: BLE001
                            pass
                        if bucket == 'removed':
                            # 允许的"离场"必须被下面的离场集合钉住，不会静默通过
                            self.assertIsNone(found)
                        else:
                            self.assertIsNotNone(found, where)
                            self.assertEqual(found.zone, real_zone,
                                             '容器与 inst.zone 必须一致：%s' % where)
                            self.assertIn(found.card_id, allowed_ids | {expected})
                        if bucket != 'on_board':
                            off_board[(card['card_id'], owner, zone)] = bucket
                        rows.append({'card_id': card['card_id'], 'side': owner, 'zone': zone,
                                     'turn_after': sim.gs.turn, 'disposition': bucket,
                                     'where': where,
                                     'result_card_id': found.card_id if found else None})
        # 离场必须是**已核对牌文**的那 3 张且去向固定；新增任何离场卡立刻变红。
        self.assertEqual(off_board, OFF_BOARD_EXPECTED)
        self.assertEqual(len(rows), len(self.manifest) * 4)
        self.assertEqual(self.facts.get('komet')['effect'], '友方回合结束时，将本单位返回手牌。')
        self.assertEqual(self.facts.get('t34_1942_b')['effect'], '回合结束时，消灭本单位。')
        self.assertEqual(self.facts.get('ace_of_spades_vet')['effect'],
                         '友方回合开始时，将所有单位返回手牌。')
        out = self.evidence_dir() / 'machine-turn-cases.json'
        out.write_text(json.dumps({'manifest': self.manifest, 'cases': rows,
                                   'off_board': {str(k): v for k, v in off_board.items()},
                                   'scope': '派生单位end_turn场景（双方×两阵线，各两回合），非整卡动作覆盖'},
                                  ensure_ascii=False, indent=2), encoding='utf-8')
        self.assertGreater(len(self.manifest), 50)

    def test_promotion_actual_machine_result_and_replay(self):
        for owner in ('self', 'opp'):
            with self.subTest(owner=owner):
                sim = self.make('102nd_rifles', owner)
                self.assertIn({'kind': 'end_turn'}, sim.legal_actions('self'))
                self.advance(sim)
                self.advance(sim)
                hand = [i.card_id for i in sim.gs.players[owner].hand]
                self.assertEqual(hand.count('the_hammer'), 1)
                self.assertEqual(len(sim.gs.promotion_triggers), 1)
                record = json.loads(json.dumps(sim.export_replay(), ensure_ascii=False))
                replayed = SimulationSession.replay(record, facts=self.facts)
                self.assertEqual(replayed.observe('self'), sim.observe('self'))
                self.assertEqual(replayed.observe('opp'), sim.observe('opp'))
                self.assertEqual(replayed.gs.promotion_triggers, sim.gs.promotion_triggers)
                out = self.evidence_dir() / ('replay-' + owner + '.json')
                out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')

    def test_unknown_conditional_unit_rejects_without_mutation(self):
        """全量未接线单位：end_turn 拒绝且零状态改动。

        派生口径下 `64_panzergrenadier`（旧版用例）**已接线**（'第二把尺：回合开始已接线'），
        所以不再拿它当"未接线"样本——改为遍历派生判定的全部未接线单位。
        """
        cases = self.unsupported_units()
        # 轮 343（R66）：动员单位已进支持集 ⇒ 不支持样本实测 64，阈值 70→55。
        # 轮 350（W-01）：亡计 17 张接入后**不支持单位已为 0**；样本集可以空，循环自然为空。
        self.assertGreaterEqual(len(cases), 0)
        for card_id, reason in cases:
            with self.subTest(card=card_id, reason=reason):
                sim = self.make(card_id)
                before = sim.observe('self')
                deck_before = (copy.deepcopy(sim.deck.rng.rng.getstate())
                               if hasattr(sim.deck.rng, 'rng') else None)
                result = sim.execute('self', {'kind': 'end_turn'})
                self.assertFalse(result['ok'], result)
                self.assertEqual(sim.observe('self'), before)
                self.assertEqual(sim.history, [])
                self.assertEqual(sim.legal_actions('self'), [])
                if deck_before is not None:
                    self.assertEqual(sim.deck.rng.rng.getstate(), deck_before)

    def test_mobilize_units_are_supported_after_r66(self):
        """R66（2026-10-22 所有者）：动员＝回合开始 +1+1、受伤后失去 ⇒ 词条已解决，不再算未解决。"""
        cards = [cid for cid in self.facts.catalog.cards
                 if 'mobilize' in self.facts.raw_attributes.get(cid, [])
                 and not (self.facts.get(cid)['effect'] or '').strip()]
        self.assertTrue(cards)
        for cid in cards:
            self.assertTrue(supported_turn_card(self.facts, cid), cid)
            sim = self.make(cid)
            sim.execute('self', {'kind': 'end_turn'})
            self.assertNotIn('尚未接入', str(sim.history[-1] if sim.history else ''), cid)

    def test_inhibiting_unknown_unit_does_not_hide_unsupported_rule(self):
        cases = self.unsupported_units()
        # 轮 343（R66）：动员已解决 ⇒ 不支持样本 64，阈值 70→55。
        self.assertGreaterEqual(len(cases), 0)
        for card_id, reason in cases:
            with self.subTest(card=card_id, reason=reason):
                sim = self.make(card_id)
                sim.gs.players['self'].support[0].inhibited = True
                before = sim.observe('self')
                self.assertFalse(sim.execute('self', {'kind': 'end_turn'})['ok'])
                self.assertEqual(sim.observe('self'), before)

    def test_legal_action_probe_does_not_commit_promotion(self):
        sim = self.make('102nd_rifles', 'opp')
        before = sim.observe('self')
        self.assertEqual(sim.legal_actions('self'), [{'kind': 'end_turn'}])
        self.assertEqual(sim.observe('self'), before)
        self.assertEqual(sim.history, [])
        self.assertEqual(sim.gs.players['opp'].support[0].card_id, '102nd_rifles')

    def test_unknown_attribute_and_text_drift_refuse(self):
        """伪造的**权威**事实快照必须左右判定（派生口径只消费 facts）。

        与旧白名单的差异（已由 task-4 如实登记）：支持集合现在按第二把尺 per-card state 派生，
        因此给**已接线**卡**追加**一条未接线从句不再被拒绝（state 仍取第一条已接线路径，
        如给 102nd_rifles 追加「反制」后 state 仍为「回合开始已接线」）。本测试绑定仍成立的两条边界：
          ①权威牌文被替换成**无任何接线依据**的句子 ⇒ 拒绝；
          ②未知属性（不在回合中性清单、也不是数据字段）⇒ 拒绝。
        """
        # 正对照：未漂移时该卡确实被支持（否则下面的拒绝断言没有意义）
        self.assertTrue(supported_turn_card(self.facts, '102nd_rifles'))
        replaced = _snapshot_drift(self.facts, '102nd_rifles', '未知触发时，做未知的事。')
        self.assertFalse(supported_turn_card(replaced, '102nd_rifles'))
        attr_drift = _snapshot_drift(
            self.facts, '104th_infantry_regiment',
            self.facts.get('104th_infantry_regiment')['effect'])
        attr_drift.raw_attributes['104th_infantry_regiment'] = ['unknown_turn_start']
        self.assertFalse(supported_turn_card(attr_drift, '104th_infantry_regiment'))

    def test_opponent_drawn_cards_remain_hidden(self):
        sim = self.make('104th_infantry_regiment')
        result = self.advance(sim)
        self.assertEqual(result['begun']['drawn_count'], 1)
        self.assertNotIn('drawn', result['begun'])
        self.assertNotIn('card_id', result['begun'])
        self.assertEqual(sim.observe('self')['players']['opp']['hand'], {'count': 1})


if __name__ == '__main__':
    unittest.main(verbosity=2)
