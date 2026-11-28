"""派生口径逐卡行为证明：`turn_support_manifest` 的每一张都能走完机器整回合。

口径背景（task-4 / ITEM-0091 口径 A 第②项）
--------------------------------------------
`tools/sim/machine_turn_support.py` 已从「93 张逐卡白名单」改为**按已接线能力派生**：
单位 ＋ 无未解决词条 ＋ 属性在回合中性清单内 ＋（空牌文 或 第二把尺 state 含「已接线」）。
本文件用**行为**把派生集合钉住——多放一张跑不动的卡、或少放一张能跑的卡，都会在这里变红，
而不是只在白名单里悄悄改数。

逐卡断言（`turn_support_manifest(facts)` 全量，**不抽样**）
---------------------------------------------------------
① `end_turn` 返回 ok：场上没有任何「未接线」单位把整回合挡住；
② 同种子重跑 `export_replay()` **逐字节**相同，且 `SimulationSession.replay` 能独立重放；
③ 卡的归向可解释：在场（support/frontline）／弃牌区／手牌／牌库／已离场（实例不再属于任何区）。
   **不要求「一定活着」**——`komet`（友方回合结束时返回手牌）与 `t34_1942_b`（回合结束时消灭本单位）
   按牌文合法离场；离场集合被显式钉成常量，将来多出第 3 张离场卡就会变红。

场景（与既有回归同一口径）：该卡在 `self.support`，双方牌库各 4×`production_order`，seed=17，
执行一次 `end_turn`（`self` 结束 → `opp` 开始）。

证据：`artifacts/sim/l2-turn-20261008/derivation-turns.json`（逐卡行 ＋ summary）。
跑法：`python -X utf8 tools/sim/test_sim_machine_turn_derivation.py`
"""
import collections
import hashlib
import json
import pathlib
import sys
import time
import traceback
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from facts import DECK, DISCARD, HAND, SUPPORT, FRONTLINE, CardFacts  # noqa: E402
from interface import Simulator  # noqa: E402
from match_session import SimulationSession  # noqa: E402
from machine_turn_support import (UNIT_TYPES, turn_support_manifest,  # noqa: E402
                                  turn_support_report)

SEED = 17
EVIDENCE_DIR = ROOT / 'artifacts' / 'sim' / 'l2-turn-20261008'
FREE_CARD = 'production_order'
# 归向桶：在场 / 弃牌区 / 手牌 / 牌库 / 已离场（实例不再属于任何区）
DISPOSITIONS = ('on_board', 'discard', 'hand', 'deck', 'removed')
# 已逐张核对牌文的合法离场（本场景 = self.support + 单次 end_turn）
OFF_BOARD_EXPECTED = {
    'komet': ('hand', '友方回合结束时，将本单位返回手牌。'),
    't34_1942_b': ('discard', '回合结束时，消灭本单位。'),
    # goal 第 26 批：「回合结束时，转换为“X”。」的**旧实例**进 removed 区（换卡＝同卡位新实例），
    # 这是牌文口径（`convert_self_to_named` 的 assumption）；两型互为转化目标，故都离场。
    'mosquito_b_mk_iv': ('removed', '回合结束时，转换为“蚊式 F Mk II”。'),
    'mosquito_f_mk_ii': ('removed', '回合结束时，转换为“蚊式 B Mk IV”。'),
}


def scenario(card_id):
    """极简机器回合初态：目标卡在 self.support，双方牌库存活牌。"""
    return {'self': {'support': [card_id], 'deck': [FREE_CARD] * 4},
            'opp': {'deck': [FREE_CARD] * 4}}


def locate(gs, inst_id):
    """按**真实容器**定位实例（不看 inst.zone 缓存）。

    返回 (bucket, where, zone)；bucket ∈ DISPOSITIONS，removed = 任何区都找不到。
    """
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


def advance(facts, card_id):
    """新建会话 → 取该卡实例 → 执行一次 end_turn。返回 (sim, inst_id, result)。"""
    sim = Simulator(facts).session(scenario(card_id), seed=SEED)
    units = sim.gs.players['self'].units_on_board()
    if len(units) != 1:
        raise AssertionError('初态应恰有 1 张单位，实得 %d' % len(units))
    inst = units[0].inst
    return sim, inst, sim.execute(sim.gs.active, {'kind': 'end_turn'})


def replay_digest(sim):
    """回放的规范化字节摘要（同种子重跑必须逐字节相同）。"""
    blob = json.dumps(sim.export_replay(), ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(blob).hexdigest()


class MachineTurnDerivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.manifest = turn_support_manifest(cls.facts)
        cls._run = None

    @classmethod
    def _run_all(cls):
        """全量逐卡跑一遍（两个测试共用同一次实测，避免重复 417 次会话）。"""
        if cls._run is not None:
            return cls._run
        facts = cls.facts
        rows, failures = [], []
        byte_identical = independent = 0
        started = time.time()
        for entry in cls.manifest:
            card_id = entry['card_id']
            row = {'card_id': card_id, 'verdict_reason': entry['reason']}
            try:
                sim, inst, result = advance(facts, card_id)
                row['ok'] = bool(result.get('ok'))
                row['result_reason'] = result.get('reason')
                if not row['ok']:
                    failures.append(dict(row, stage='rejected', result=result))
                    rows.append(row)
                    continue
                bucket, where, zone = locate(sim.gs, inst)
                row['disposition'] = bucket
                row['where'] = where
                rows.append(row)
                found = sim.gs.find(inst)
                if bucket == 'removed':
                    if found is not None:
                        failures.append(dict(row, stage='removed_but_found',
                                             zone=found.zone))
                elif found is None or found.zone != zone:
                    failures.append(dict(row, stage='container_zone_mismatch',
                                         found_zone=(found.zone if found else None)))
                # ② 同种子重跑逐字节相同
                digest = replay_digest(sim)
                row['replay_sha256'] = digest
                sim2, _, _ = advance(facts, card_id)
                if replay_digest(sim2) == digest:
                    byte_identical += 1
                else:
                    failures.append(dict(row, stage='replay_not_byte_identical'))
                # ②b 独立回放（重放动作并核对结果/观察）
                replayed = SimulationSession.replay(sim.export_replay(), facts=facts)
                if (replayed.observe('self') == sim.observe('self')
                        and replayed.observe('opp') == sim.observe('opp')):
                    independent += 1
                else:
                    failures.append(dict(row, stage='replay_observation_mismatch'))
            except Exception:
                failures.append(dict(row, stage='exception', error=traceback.format_exc()))
                rows.append(row)
        elapsed = time.time() - started
        dispositions = collections.Counter(
            row.get('disposition', 'none') for row in rows)
        summary = {
            'cards': len(rows),
            'ok': sum(1 for row in rows if row.get('ok')),
            'failures': len(failures),
            'byte_identical_replays': byte_identical,
            'independent_replays': independent,
            'elapsed_seconds': round(elapsed, 3),
            'per_card_ms': round(1000.0 * elapsed / max(1, len(rows)), 3),
            'seed': SEED,
            'dispositions': dict(dispositions),
        }
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            'schema': 1,
            'scope': ('turn_support_manifest 全量逐卡；每卡一次 end_turn；'
                      '同种子重跑 export_replay 逐字节比较 ＋ SimulationSession.replay 独立重放'),
            'scenario': {'self': {'support': '[card]', 'deck': [FREE_CARD] * 4},
                         'opp': {'deck': [FREE_CARD] * 4}},
            'catalog_cards': len(facts.catalog.cards),
            'manifest_cards': len(cls.manifest),
            'dispositions_allowed': list(DISPOSITIONS),
            'off_board_expected': {k: v[0] for k, v in OFF_BOARD_EXPECTED.items()},
            'summary': summary,
            'failures': failures,
            'rows': rows,
        }
        (EVIDENCE_DIR / 'derivation-turns.json').write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        cls._run = {'summary': summary, 'rows': rows, 'failures': failures}
        return cls._run

    def test_manifest_equals_supported_set_and_is_all_units(self):
        supported = {row['card_id'] for row in turn_support_report(self.facts)
                     if row['supported']}
        listed = [entry['card_id'] for entry in self.manifest]
        self.assertEqual(len(listed), len(set(listed)), 'manifest 不应有重复卡')
        self.assertEqual(set(listed), supported, 'manifest 必须恰为派生支持的集合')
        self.assertGreater(len(listed), 50)
        for card_id in listed:
            with self.subTest(card=card_id):
                self.assertIn(self.facts.get(card_id)['type'], UNIT_TYPES)

    def test_every_manifest_card_completes_a_machine_turn_and_replays_identically(self):
        run = self._run_all()
        self.assertEqual(
            run['failures'], [],
            '逐卡机器回合失败：%s' % json.dumps(run['failures'][:5], ensure_ascii=False, indent=2))
        summary = run['summary']
        self.assertEqual(summary['cards'], len(self.manifest))
        self.assertEqual(summary['ok'], len(self.manifest), '每张卡都必须 ok（未被守卫拒绝）')
        self.assertEqual(summary['byte_identical_replays'], len(self.manifest))
        self.assertEqual(summary['independent_replays'], len(self.manifest))
        for row in run['rows']:
            with self.subTest(card=row['card_id']):
                self.assertIn(row.get('disposition'), DISPOSITIONS, row)

    def test_off_board_dispositions_are_documented_self_effects(self):
        run = self._run_all()
        observed = {row['card_id']: row['disposition'] for row in run['rows']
                    if row.get('disposition') != 'on_board'}
        self.assertEqual(observed, {card: bucket for card, (bucket, _)
                                    in OFF_BOARD_EXPECTED.items()},
                         '离场集合必须恰为已核对牌文的那几张；新增离场卡需先核对牌文')
        for card_id, (_, text) in OFF_BOARD_EXPECTED.items():
            with self.subTest(card=card_id):
                self.assertEqual(self.facts.get(card_id)['effect'], text)
        self.assertEqual(run['summary']['dispositions'].get('on_board'),
                         len(self.manifest) - len(OFF_BOARD_EXPECTED))

    def test_rejected_units_are_refused_and_absent_from_manifest(self):
        report = {row['card_id']: row for row in turn_support_report(self.facts)}
        families = {}
        for card_id in sorted(self.facts.catalog.cards):
            if self.facts.get(card_id)['type'] not in UNIT_TYPES:
                continue
            if report[card_id]['supported']:
                continue
            families.setdefault(report[card_id]['reason'].split(' ')[0], card_id)
        # 轮 350（W-01）：亡计 17 张接入后，单位理由族已全部清空。
        self.assertEqual(set(families), set())
        for reason, card_id in sorted(families.items()):
            with self.subTest(card=card_id, reason=reason):
                sim = Simulator(self.facts).session(scenario(card_id), seed=SEED)
                before = sim.observe('self')
                result = sim.execute('self', {'kind': 'end_turn'})
                self.assertFalse(result['ok'], result)
                self.assertEqual(sim.observe('self'), before)
                self.assertEqual(sim.history, [])
                self.assertEqual(sim.legal_actions('self'), [])

    def test_evidence_file_written_with_matching_summary(self):
        run = self._run_all()
        path = EVIDENCE_DIR / 'derivation-turns.json'
        self.assertTrue(path.exists(), '缺少证据文件：%s' % path)
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['manifest_cards'], len(self.manifest))
        self.assertEqual(data['summary'], run['summary'])
        self.assertEqual(len(data['rows']), len(self.manifest))
        self.assertEqual(data['failures'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
