"""批量对局 ＋ 同种子确定性回放（ITEM-0091 口径 A ② 的显式判据）。

口径（不夸大）
--------------
本模块只做**机器对局环境**的三件事，并给出可复跑读数：
  1. **能打指令 / 能整回合推进**：逐动作调用 `SimulationSession.legal_actions` ＋ `execute`；
  2. **能批量对局**：`run_batch(seeds)` 逐种子跑完整局，汇总胜负、步数、终止原因；
  3. **同种子确定性回放**：同一批种子跑两次（**含跨进程**）必须给出逐场一致的终局哈希与批量哈希；
     并且每一局的 `export_replay()` 记录能被 `SimulationSession.replay()` 逐步复现。

明确不宣称：
  · 策略是**随机但确定**的（`random.Random(seed)`），不是强 AI；本模块证明的是**环境可批量驱动且可回放**；
  · 初态是测试场景（牌库/手牌由本模块按种子给定），**不冒充**官方 39 张卡组初始化与换牌；
  · `officially_verified=false`：没有任何官方客户端读数参与。
"""
import argparse
import copy
import hashlib
import json
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
from match_session import SimulationSession  # noqa: E402

# 批量对局的默认牌池：全部是**已接入**的简单卡（指令 + 单位），保证每局都能推进并终止。
DEFAULT_POOL = ('production_order', 'call_to_the_colonies', 'balloon_bombs',
                'the_land_girls', 'the_biscuit_boys', 'the_bleeders')
DEFAULT_DECK_SIZE = 8
DEFAULT_CP = 12
MAX_STEPS = 400


def scenario_for_seed(seed, *, pool=DEFAULT_POOL, deck_size=DEFAULT_DECK_SIZE, cp=DEFAULT_CP):
    """按种子给出**确定性**初态（两侧同池同数量；洗牌由 `Deck(seed=…)` 负责）。"""
    rng = random.Random('scenario-%d' % seed)
    deck = [rng.choice(pool) for _ in range(deck_size)]
    return {'self': {'cp': cp, 'deck': list(deck), 'hq': 20},
            'opp': {'cp': cp, 'deck': list(deck), 'hq': 20}}


def _request_key(request):
    return json.dumps(request, sort_keys=True, ensure_ascii=False)


def _choose(session, rng):
    """确定性地挑一个合法动作：优先出牌/移动，否则结束回合。"""
    side = session.gs.active
    requests = sorted(session.legal_actions(side), key=_request_key)
    if not requests:
        return None, side
    non_end = [r for r in requests if r.get('kind') != 'end_turn']
    pool = non_end or requests
    return rng.choice(pool), side


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     default=str).encode('utf-8')).hexdigest()


def play_match(seed, *, facts=None, policy_seed=None, max_steps=MAX_STEPS,
               pool=DEFAULT_POOL, deck_size=DEFAULT_DECK_SIZE):
    """跑一局，返回可复跑读数（含终局哈希、回放记录哈希、终止原因）。"""
    facts = facts or CardFacts()
    session = SimulationSession(scenario_for_seed(seed, pool=pool, deck_size=deck_size),
                                facts=facts, seed=seed, shuffle_deck=True)
    rng = random.Random('policy-%d' % (seed if policy_seed is None else policy_seed))
    steps = 0
    while session.outcome() is None and steps < max_steps:
        request, side = _choose(session, rng)
        if request is None:
            break
        result = session.execute(side, request)
        if not result.get('ok'):
            # 合法枚举与执行必须一致；不一致就是环境缺陷，如实记录而不是跳过。
            return {'seed': seed, 'terminated_by': 'illegal_action_from_legal_list',
                    'detail': result, 'steps': steps, 'outcome': session.outcome(),
                    'state_hash': None, 'record_hash': None, 'replay_ok': False}
        steps += 1
    record = session.export_replay()
    state_hash = _hash(session.observe('self'))
    replay_ok, replay_note = _verify_replay(record, facts, state_hash)
    terminated = 'outcome' if session.outcome() else (
        'step_cap' if steps >= max_steps else 'no_legal_action')
    # 第十一批（按 task-17 结论 #1/#2 修）：本模块用 `shuffle_deck=True`，引擎级 RNG **真的被消费**
    # （`deck.rng.calls > 0`），所以「同一 seed ⇒ 同一牌序 ⇒ 同一对局」是**引擎级**性质，
    # 与 harness 的策略 RNG 叠加。读数照旧如实报出（`engine_rng_calls` / `deck_shuffled`）。
    rng_calls = getattr(getattr(session, 'deck', None), 'rng', None)
    rng_calls = getattr(rng_calls, 'calls', None)
    return {'seed': seed, 'steps': steps, 'outcome': session.outcome(),
            'terminated_by': terminated, 'turns': session.gs.turn,
            'state_hash': state_hash, 'record_hash': _hash(record),
            'action_count': len(record['actions']), 'replay_ok': replay_ok,
            'replay_note': replay_note, 'engine_rng_calls': rng_calls,
            'deck_shuffled': getattr(session, 'deck_shuffled', False)}


def _verify_replay(record, facts, expected_state_hash):
    """用 `SimulationSession.replay()` 复现该局，并比对终局哈希。"""
    try:
        replayed = SimulationSession.replay(copy.deepcopy(record), facts=facts)
    except Exception as exc:                                    # noqa: BLE001
        return False, '%s: %s' % (type(exc).__name__, exc)
    got = _hash(replayed.observe('self'))
    return (got == expected_state_hash), ('ok' if got == expected_state_hash
                                          else '终局哈希不一致')


def _run_one_match(payload):
    """进程池工作函数（模块级，Windows spawn 可 pickle）。"""
    seed, kwargs = payload
    return play_match(seed, **kwargs)


def run_batch(seeds, workers=None, **kwargs):
    """批量对局：逐种子跑完整局，并给出**批量哈希**（同种子同批必须一致）。

    轮 218（性能）：`workers>1` 时用**进程池**并行跑独立对局（结果按输入顺序还原，
    哈希与串行完全一致——每个种子互不共享状态）。
    """
    seeds = list(seeds)
    # 轮 220（性能）：未显式指定时读 env `KARDS_BATCH_WORKERS`（由 run_suites 按外层 jobs 设定），
    # 让各套件的批自动并行；并行只改变执行位置，不改顺序与哈希。
    if workers is None:
        import os as _os
        try:
            workers = int(_os.environ.get('KARDS_BATCH_WORKERS', '1') or '1')
        except ValueError:
            workers = 1
    # 轮 220：**子进程里禁止再开进程池**（spawn 子进程会重 import 调用方模块，
    # 模块级 run_batch 若再开池会递归崩溃 → BrokenProcessPool）。
    try:
        import multiprocessing as _mp
        if _mp.parent_process() is not None:
            workers = 1
    except Exception:                                     # noqa: BLE001
        pass
    if workers and workers > 1 and len(seeds) > 1:
        from concurrent.futures import ProcessPoolExecutor
        payloads = [(seed, dict(kwargs)) for seed in seeds]
        with ProcessPoolExecutor(max_workers=min(workers, len(seeds))) as pool:
            matches = list(pool.map(_run_one_match, payloads))
    else:
        matches = [play_match(seed, **kwargs) for seed in seeds]
    summary = {
        'matches': len(matches),
        'finished_by_outcome': sum(1 for m in matches if m['terminated_by'] == 'outcome'),
        'finished_by_step_cap': sum(1 for m in matches if m['terminated_by'] == 'step_cap'),
        'no_legal_action': sum(1 for m in matches if m['terminated_by'] == 'no_legal_action'),
        'illegal_from_legal_list': sum(
            1 for m in matches if m['terminated_by'] == 'illegal_action_from_legal_list'),
        'replay_ok': sum(1 for m in matches if m['replay_ok']),
        'total_steps': sum(m['steps'] for m in matches),
        'winner_self': sum(1 for m in matches if (m['outcome'] or {}).get('winner') == 'self'),
        'winner_opp': sum(1 for m in matches if (m['outcome'] or {}).get('winner') == 'opp'),
    }
    batch_hash = _hash([{k: m[k] for k in ('seed', 'steps', 'state_hash', 'record_hash',
                                           'terminated_by')} for m in matches])
    return {'seeds': list(seeds), 'summary': summary, 'batch_hash': batch_hash,
            'matches': matches, 'officially_verified': False,
            'scope': '机器对局环境：引擎级 seeded 洗牌已接线（deck_shuffled=True、engine_rng_calls>0）'
                     '＋ harness 策略 RNG；策略为随机但确定，非棋力评估'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', type=int, default=8)
    ap.add_argument('--start', type=int, default=1)
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    report = run_batch(range(a.start, a.start + a.seeds))
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if a.json:
        pathlib.Path(a.json).write_text(text, encoding='utf-8')
        print('wrote', a.json)
    print('批量对局：%d 局 | 终止于胜负 %d | 步数上限 %d | 无合法动作 %d | 回放一致 %d'
          % (report['summary']['matches'], report['summary']['finished_by_outcome'],
             report['summary']['finished_by_step_cap'], report['summary']['no_legal_action'],
             report['summary']['replay_ok']))
    print('批量哈希：%s' % report['batch_hash'])
    return 0 if report['summary']['illegal_from_legal_list'] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
