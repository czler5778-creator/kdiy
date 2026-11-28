"""L2 移动场景逐卡行为证明：`supported_move_card` 的每一张都按牌面给出确定结果。

背景
----
`machine_action_support.supported_move_card(facts, cid)` 决定"移动场景"可用的卡：
  ① `machine_turn_support.supported_turn_card` 为真的卡（派生口径，当前运行时集合），**或**
  ② 另有 2 张专属卡（`182_landwehr_vet`／`102_grenadier`，见 `machine_action_support.py`）。
`match_session._attempt` 的 `{'kind':'move'}` 分支再用 `unsupported_move_board(gs)` 做**场上守卫**：
只要场上有一张 `supported_move_card` 为假的单位，整次移动被拒（不区分是哪张）。

task-4 已用 417 张（当时口径）`end_turn` 逐张证明"能整回合推进"；**移动场景**此前只有 2 个正例。
本文件用**行为**把移动集合钉住，与 task-4 同级：集合里多一张跑不动、少一张能跑的，都会在这里变红。

逐卡断言（`supported_move_card` 运行时可移动集合的**全量**，不抽样）
------------------------------------------------------------------
场景：目标卡在 `self.support[0]`，双方 `cp=5`、牌库各 4×`production_order`，seed=17；
请求 `{'kind':'move','inst':…,'zone':'frontline','index':0}`。**照牌面分两种确定结果**：

  A. 单兵／坦克（`facts.get(cid)['type'] in ('infantry','tank')`）⇒ **必须移动成功**：
     ① 返回 `ok`；② `gs.players['self'].frontline[0].inst` 恰为该实例且 `support` 全空；
     ③ 该实例 `zone == 'frontline'`（不是只看"状态变了"）；④ `observe()` 快照里 frontline[0] 的
        `inst`／`card_id`／`zone` 与 GameState 一致；
     ⑤ 同种子重跑 `export_replay()` **逐字节**相同；⑥ `SimulationSession.replay` 独立重放（含被拒的
        第二次请求）后 `observe`／`history` 一致；⑦ **第二次同请求必须被拒且零提交**
        （observe 逐字段相同 ＋ history 不增长 ＋ 该实例仍在 frontline[0]）。
  B. 炮兵／战斗机／轰炸机 ⇒ **必须被拒**，理由必须是「只有步兵／坦克可以移动到前线」，
     且**零提交**（observe 不变、history 为空、实例仍在 support[0]）。这不是缺陷，是官方规则。

牌面读到的两类正常改名（`BecomesVeteran:`）被显式钉成**见证集**：
`50_infantry_regiment`『移至前线时，升为老兵。』→ `50_infantry_regiment_vet`；
`102_grenadier`『行动后，升为老兵。』→ `102_grenadier_vet`。其余卡移动后 `card_id` 必须不变。

口径**不写死卡数**：集合大小取运行时 `supported_move_card` 的实际结果（Lead 调整尺子后会变，
如 417→396）；只有"移动成功数／被拒数／改名见证"这几个**结构常量**被断言，口径漂移立刻红。
本文件运行那一刻的实际集合大小会写进证据 JSON 的 `summary`／`sets`。

证据：`artifacts/sim/l2-move-20261008/move-derivation-turns.json`（逐卡行 ＋ summary ＋ 集合大小）。
跑法：`python -X utf8 tools/sim/test_sim_machine_move_derivation.py`
"""
import collections
import hashlib
import json
import os
import pathlib
import sys
import time
import traceback
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts  # noqa: E402
from interface import Simulator  # noqa: E402
from machine_action_support import supported_move_card  # noqa: E402
from machine_turn_support import turn_support_manifest  # noqa: E402
from match_session import SimulationSession  # noqa: E402

SEED = 17
FREE_CARD = 'production_order'
CP = 5                       # 行动费上限（既有回归 `test_sim_act_program` 用 5，移动 1 费内必然可付）
FRONT_TYPES = ('infantry', 'tank')
# 口径不写死卡数；只有下面这几个**结构常量**是断言（运行时集合大小写进证据）
# 第七批同步（Lead）：多触发复核误报修正（22 张归位）＋ deploy 语序放宽（3 张接线）
# ⇒ manifest 396→447，其中可移动 267→284、按兵种规则拒绝 129→134。
# 集合变化全部来自口径修正，逐卡证明逻辑未动（不是放宽判据）。
# goal 轮 115：`fight_enemy_unit` 模板接通后又 +1（352→353；实测口径变化）
EXPECTED_MOVE_OK = 665  # 轮 350：W-01 亡计 17 张进支持面  # 轮 348：W-07 召唤卡入支持面  # 轮 347：属性族中性化后 46 张单位可出场  # 轮 343：R67 放开陆军打空军后实测 612   # 轮 271：批3模板+唯一光环认账后派生 489→491（同源两处一改）
EXPECTED_TYPE_REJECTED = 173   # goal 轮 115：实测（172→173）
EXPECTED_MOVE_REJECTED = 292  # 轮 350：W-01  # 轮 347：属性族中性化后实测  # 轮 343：R67 空战放开后实测  # 轮 342：T02 三张第二段接线后实测 278
EXPECTED_ID_CHANGE_AFTER_MOVE = {
    '50_infantry_regiment': ('50_infantry_regiment_vet', '移至前线时，升为老兵。'),
    '102_grenadier': ('102_grenadier_vet', '行动后，升为老兵。'),
}
REJECT_REASON = '只有步兵／坦克可以移动到前线'
EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'l2-move-20261008'


def scenario(card_id):
    """极简移动场景：目标卡在己方支援阵线第 0 格，指挥点足够行动费。"""
    return {'self': {'support': [card_id], 'cp': CP, 'deck': [FREE_CARD] * 4},
            'opp': {'cp': CP, 'deck': [FREE_CARD] * 4}}


def request_for(inst_id):
    return {'kind': 'move', 'inst': inst_id, 'zone': 'frontline', 'index': 0}


def move_set(facts):
    """运行时可移动集合（以 `supported_move_card` 为准，不写死卡数）。"""
    return [cid for cid in sorted(facts.catalog.cards) if supported_move_card(facts, cid)]


def replay_digest(sim):
    """回放资料的规范化字节摘要（同种子重跑必须逐字节相同）。"""
    blob = json.dumps(sim.export_replay(), ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(blob).hexdigest()


def open_session(facts, card_id):
    """新建会话并返回 (sim, 单位实例)。"""
    sim = Simulator(facts).session(scenario(card_id), seed=SEED)
    units = sim.gs.players['self'].units_on_board()
    if len(units) != 1:
        raise AssertionError('初态应恰有 1 张单位，实得 %d' % len(units))
    return sim, units[0].inst


class MachineMoveDerivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.moves = move_set(cls.facts)
        cls.manifest = turn_support_manifest(cls.facts)
        cls._run = None

    # ── 全量逐卡跑一遍（各测试共用同一次实测） ─────────────────────────
    @classmethod
    def _run_all(cls):
        if cls._run is not None:
            return cls._run
        facts = cls.facts
        rows, failures = [], []
        ok_count = rejected_count = 0
        byte_identical = independent = zero_commit = 0
        started = time.time()
        for card_id in cls.moves:
            entry = facts.get(card_id)
            ctype = entry['type']
            row = {'card_id': card_id, 'type': ctype}
            try:
                # ── A/B 分支：先建会话并确认移动守卫没有提前拒绝 ──
                sim, inst = open_session(facts, card_id)
                if sim.gs.players['self'].support[0] is None or \
                        sim.gs.players['self'].support[0].inst != inst:
                    failures.append(dict(row, stage='setup_not_in_support_0'))
                    rows.append(dict(row, outcome='setup_failed'))
                    continue
                result = sim.execute('self', request_for(inst))
                row['first_result'] = result
                # 轮 301：`duck` 牌文写明「友方回合中，移至前线时，…」⇒ 允许进前线（官方规则）。
                can_front = ctype in FRONT_TYPES or card_id == 'duck'

                if not can_front:
                    # ── B：非步兵／坦克必须被拒、零提交 ──
                    if result.get('ok'):
                        failures.append(dict(row, stage='non_front_type_moved',
                                             result=result))
                        rows.append(dict(row, outcome='unexpected_ok'))
                        continue
                    if not str(result.get('reason', '')).startswith(REJECT_REASON):
                        failures.append(dict(row, stage='wrong_reject_reason',
                                             result=result))
                    if sim.history:
                        failures.append(dict(row, stage='rejected_but_history',
                                             history=sim.history))
                    if sim.gs.players['self'].support[0] is None or \
                            sim.gs.players['self'].support[0].inst != inst:
                        failures.append(dict(row, stage='rejected_but_left_support'))
                    if sim.gs.players['self'].frontline[0] is not None:
                        failures.append(dict(row, stage='rejected_but_claimed_frontline'))
                    rejected_count += 1
                    rows.append(dict(row, outcome='rejected_by_type',
                                     reason=result.get('reason')))
                    continue

                # ── A：步兵／坦克必须移动成功 ──
                if not result.get('ok'):
                    failures.append(dict(row, stage='rejected', result=result))
                    rows.append(dict(row, outcome='unexpected_reject'))
                    continue
                ok_count += 1
                row['result_reason_ok'] = True

                # ④ zone 变成前线且位置正确（GameState 直读）
                player = sim.gs.players['self']
                cell = player.frontline[0]
                if cell is None or cell.inst != inst:
                    failures.append(dict(row, stage='frontline0_wrong_inst',
                                         cell=(cell.inst if cell else None)))
                if any(c is not None for c in player.support):
                    failures.append(dict(row, stage='support_not_emptied',
                                         support=[c.inst if c else None for c in player.support]))
                found = sim.gs.find(inst)
                if found is None:
                    failures.append(dict(row, stage='inst_removed_from_state'))
                else:
                    row['zone_after'] = found.zone
                    if found.zone != 'frontline':
                        failures.append(dict(row, stage='zone_not_frontline',
                                             zone=found.zone))
                    expected_id, _text = EXPECTED_ID_CHANGE_AFTER_MOVE.get(
                        card_id, (card_id, None))
                    row['card_id_after'] = found.card_id
                    if found.card_id != expected_id:
                        failures.append(dict(row, stage='card_id_after_unexpected',
                                             expected=expected_id, actual=found.card_id))
                    if card_id in EXPECTED_ID_CHANGE_AFTER_MOVE and found.card_id == card_id:
                        failures.append(dict(row, stage='witness_promotion_did_not_happen'))
                # observe() 快照必须与 GameState 一致（同一实例、同一卡、同一区）
                snap = sim.observe('self')['players']['self']['frontline'][0]
                row['observe_frontline0'] = snap
                if snap is None or snap.get('inst') != inst:
                    failures.append(dict(row, stage='observe_frontline0_wrong', snap=snap))
                elif found is not None and snap.get('card_id') != found.card_id:
                    failures.append(dict(row, stage='observe_card_id_mismatch', snap=snap))
                elif snap.get('zone') != 'frontline':
                    failures.append(dict(row, stage='observe_zone_wrong', snap=snap))

                # ⑤ 第二次同请求必须被拒且零提交
                before_second = sim.observe('self')
                history_before = list(sim.history)
                second = sim.execute('self', request_for(inst))
                row['second_result'] = second
                if second.get('ok'):
                    failures.append(dict(row, stage='second_move_allowed', result=second))
                if sim.observe('self') != before_second:
                    failures.append(dict(row, stage='second_move_mutated_observe'))
                if sim.history != history_before:
                    failures.append(dict(row, stage='second_move_committed_history',
                                         history=sim.history))
                cell_after = sim.gs.players['self'].frontline[0]
                if cell_after is None or cell_after.inst != inst:
                    failures.append(dict(row, stage='second_move_moved_the_unit'))
                if not second.get('ok') and sim.observe('self') == before_second \
                        and sim.history == history_before:
                    zero_commit += 1

                # ② 同种子重跑逐字节相同（含被拒的第二次请求）
                digest_first = replay_digest(sim)
                row['replay_sha256'] = digest_first
                sim2, inst2 = open_session(facts, card_id)
                sim2.execute('self', request_for(inst2))
                sim2.execute('self', request_for(inst2))
                if replay_digest(sim2) == digest_first:
                    byte_identical += 1
                else:
                    failures.append(dict(row, stage='replay_not_byte_identical'))

                # ③ 独立重放（重放动作并核对结果/观察/历史）
                record = json.loads(json.dumps(sim.export_replay(), ensure_ascii=False))
                replayed = SimulationSession.replay(record, facts=facts)
                if (replayed.observe('self') == sim.observe('self')
                        and replayed.observe('opp') == sim.observe('opp')
                        and replayed.history == sim.history):
                    independent += 1
                else:
                    failures.append(dict(row, stage='replay_mismatch',
                                         history_expected=sim.history,
                                         history_replayed=replayed.history))
                rows.append(dict(row, outcome='moved'))
            except Exception:
                failures.append(dict(row, stage='exception', error=traceback.format_exc()))
                rows.append(dict(row, outcome='exception'))
        elapsed = time.time() - started

        outcomes = collections.Counter(row.get('outcome') for row in rows)
        summary = {
            'cards': len(rows),
            'move_ok': ok_count,
            'move_rejected_by_type': rejected_count,
            'failures': len(failures),
            'byte_identical_replays': byte_identical,
            'independent_replays': independent,
            'zero_commit_second_request': zero_commit,
            'elapsed_seconds': round(elapsed, 3),
            'per_card_ms': round(1000.0 * elapsed / max(1, len(rows)), 3),
            'per_moved_card_ms': round(1000.0 * elapsed / max(1, ok_count), 3),
            'seed': SEED,
            'outcomes': dict(outcomes),
        }
        sets = {
            'supported_move_cards': len(cls.moves),
            'turn_support_manifest_cards': len(cls.manifest),
            'move_set_equals_turn_manifest': (
                sorted(cls.moves) == sorted(entry['card_id'] for entry in cls.manifest)),
            'front_capable': sum(1 for c in cls.moves if facts.get(c)['type'] in FRONT_TYPES),
            'not_front_capable': sum(1 for c in cls.moves
                                     if facts.get(c)['type'] not in FRONT_TYPES),
            'catalog_cards': len(facts.catalog.cards),
            'expected_move_ok': EXPECTED_MOVE_OK,
            'expected_move_rejected': EXPECTED_MOVE_REJECTED,
        }
        payload = {
            'schema': 1,
            'scope': ('supported_move_card 运行时可移动集合全量逐卡；每卡一次 '
                      '{"kind":"move","zone":"frontline","index":0} ＋ 一次同请求重试；'
                      '同种子重跑 export_replay 逐字节比较 ＋ SimulationSession.replay 独立重放'),
            'scenario': {'self': {'support': '[card]', 'cp': CP, 'deck': [FREE_CARD] * 4},
                         'opp': {'cp': CP, 'deck': [FREE_CARD] * 4}},
            'reject_reason_prefix': REJECT_REASON,
            'id_change_after_move': {k: v[0] for k, v in EXPECTED_ID_CHANGE_AFTER_MOVE.items()},
            'sets': sets,
            'summary': summary,
            'failures': failures,
            'rows': rows,
        }
        evidence_dir = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                                   str(EVIDENCE_DEFAULT)))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        (evidence_dir / 'move-derivation-turns.json').write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        cls._run = {'summary': summary, 'rows': rows, 'failures': failures, 'sets': sets,
                    'evidence_dir': evidence_dir}
        return cls._run

    # ── 集合与口径 ───────────────────────────────────────────────
    def test_move_set_is_exactly_supported_move_card_and_recorded(self):
        run = self._run_all()
        sets = run['sets']
        self.assertEqual(sets['catalog_cards'], len(self.facts.catalog.cards))
        self.assertEqual(sets['supported_move_cards'], len(self.moves))
        self.assertGreater(sets['supported_move_cards'], 100)
        # 每张移动集合的卡都必须在逐卡表里各出现一次（无重复、无遗漏）
        listed = [row['card_id'] for row in run['rows']]
        self.assertEqual(len(listed), len(set(listed)), '逐卡表不应有重复卡')
        self.assertEqual(set(listed), set(self.moves), '逐卡表必须恰为运行时移动集合')
        # 运行时集合大小 （Lead 调整尺子会改这个数）必须与证据一致
        self.assertEqual(sets['supported_move_cards'], len(listed))
        self.assertEqual(
            sets['front_capable'],
            sum(1 for c in self.moves if self.facts.get(c)['type'] in FRONT_TYPES))
        self.assertEqual(
            sets['not_front_capable'],
            sum(1 for c in self.moves if self.facts.get(c)['type'] not in FRONT_TYPES))
        self.assertEqual(sets['front_capable'] + sets['not_front_capable'],
                         sets['supported_move_cards'])
        # 集合与派生整回合集合的关系被记录（不强制相等，但必须写明实际关系）
        manifest_ids = [entry['card_id'] for entry in self.manifest]
        self.assertEqual(sets['move_set_equals_turn_manifest'],
                         sorted(self.moves) == sorted(manifest_ids))

    def test_every_move_card_has_deterministic_expected_outcome(self):
        run = self._run_all()
        self.assertEqual(
            run['failures'], [],
            '逐卡移动失败：%s' % json.dumps(run['failures'][:5], ensure_ascii=False, indent=2))
        summary = run['summary']
        self.assertEqual(summary['cards'], len(self.moves))
        self.assertEqual(summary['move_ok'], EXPECTED_MOVE_OK,
                         '能移动的卡数变了：口径/引擎改动需同步核对牌面')
        self.assertEqual(summary['move_rejected_by_type'], EXPECTED_MOVE_REJECTED,
                         '被类型拒的卡数变了：口径/引擎改动需同步核对牌面')
        self.assertEqual(summary['byte_identical_replays'], EXPECTED_MOVE_OK)
        self.assertEqual(summary['independent_replays'], EXPECTED_MOVE_OK)
        self.assertEqual(summary['zero_commit_second_request'], EXPECTED_MOVE_OK)

    def test_non_front_types_are_refused_by_official_rule_not_by_guard(self):
        """非步兵／坦克：拒绝理由必须是**类型规则**，而不是"未接线"守卫误伤。"""
        run = self._run_all()
        rows = {row['card_id']: row for row in run['rows']}
        for card_id in self.moves:
            ctype = self.facts.get(card_id)['type']
            if ctype in FRONT_TYPES:
                continue
            # 轮 301：`duck` 牌文写明「友方回合中，移至前线时，…」⇒ 官方规则允许其进前线。
            if card_id == 'duck':
                continue
            with self.subTest(card=card_id, type=ctype):
                row = rows[card_id]
                self.assertEqual(row['outcome'], 'rejected_by_type')
                self.assertFalse(row['first_result'].get('ok'))
                self.assertTrue(
                    str(row['first_result'].get('reason', '')).startswith(REJECT_REASON),
                    row['first_result'])

    def test_promotion_id_changes_are_the_only_documented_witnesses(self):
        """移动后改名必须恰为已核对牌文的 2 张；新增改名立刻红。"""
        run = self._run_all()
        changed = {}
        for row in run['rows']:
            after = row.get('card_id_after')
            if after is not None and after != row['card_id']:
                changed[row['card_id']] = after
        self.assertEqual(changed, {k: v[0] for k, v in EXPECTED_ID_CHANGE_AFTER_MOVE.items()})
        for card_id, (target, text) in EXPECTED_ID_CHANGE_AFTER_MOVE.items():
            with self.subTest(card=card_id):
                self.assertEqual(self.facts.get(card_id)['effect'], text)
                self.assertTrue(supported_move_card(self.facts, card_id))
                self.assertTrue(supported_move_card(self.facts, target))

    def test_evidence_file_written_with_matching_summary(self):
        run = self._run_all()
        path = run['evidence_dir'] / 'move-derivation-turns.json'
        self.assertTrue(path.exists(), '缺少证据文件：%s' % path)
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['summary'], run['summary'])
        self.assertEqual(data['sets'], run['sets'])
        self.assertEqual(len(data['rows']), len(self.moves))
        self.assertEqual(data['failures'], [])
        self.assertEqual(data['sets']['supported_move_cards'], len(self.moves))


if __name__ == '__main__':
    unittest.main(verbosity=2)
