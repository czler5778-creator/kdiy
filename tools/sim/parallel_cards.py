"""测试内部的**分片并行**工具（ITEM-0091 提速）：把"逐卡跑一遍引擎"的重活摊到多进程。

为什么需要：`round_kit` 的套件墙钟不是被"套件数量"决定的，而是被**单个**逐卡套件决定的
（实测 8 并发 495s 里 `test_sim_deploy_action_adversarial.py` 独占 490s，串行合计 1081s）。
本模块给这类"逐卡独立"的循环提供统一入口：按 CPU 核数分片、进程池执行、主进程聚合。

约定（避免踩坑）：
  · 工作函数必须是**模块级**可导入对象（Windows 用 spawn，闭包不可 pickle）；
  · 每个分片返回的必须是**可 pickle 的纯数据**；
  · 任何工作进程异常都回传为 `{'error': ...}`，由调用方决定怎么红——**不静默吞掉**。
"""
import os
from concurrent.futures import ProcessPoolExecutor

_MAX_WORKERS = max(1, (os.cpu_count() or 4))


def _run_shard(payload):
    """在子进程里跑一个分片：`(func, items)` → 结果列表。"""
    func, items = payload
    out = []
    for item in items:
        try:
            out.append(func(item))
        except Exception as exc:                              # noqa: BLE001
            out.append({'error': '%s: %s' % (type(exc).__name__, exc), 'item': repr(item)})
    return out


def map_items(func, items, workers=None, min_chunk=8):
    """把 `func(item)` 并行作用到 `items` 上，返回顺序与输入一致的结果列表。

    `workers=None` ⇒ 用 `cpu_count()`（上限 12，避免与 `round_kit --jobs` 互相抢核导致抖动）；
    `items` 太少（< 2*min_chunk）时直接串行，省去进程启动开销。
    """
    items = list(items)
    if not items:
        return []
    # 提速（2026-10-17）：worker 数可显式覆盖——外层并行（`round_kit --jobs N`）与内层分片
    # 会互相抢核（实测本机 20 核、外层 8×内层 12 = 96 进程 ⇒ 重活阶段 174→362s 抖动）。
    # `KARDS_INNER_WORKERS` 让调用方显式配对；不设时保持原行为（min(12, cpu)）。
    env_workers = os.environ.get('KARDS_INNER_WORKERS', '')
    if workers is None and env_workers.isdigit() and int(env_workers) > 0:
        workers = int(env_workers)
    workers = workers or min(12, _MAX_WORKERS)
    if workers <= 1 or len(items) < 2 * min_chunk:
        return _run_shard((func, items))
    shards = [items[i::workers] for i in range(workers)]
    shards = [shard for shard in shards if shard]
    with ProcessPoolExecutor(max_workers=len(shards)) as pool:
        chunks = list(pool.map(_run_shard, [(func, shard) for shard in shards]))
    # 分片是**轮转切分**（items[i::workers]）⇒ 按同一规则拼回原顺序。
    # 注意：必须同时迭代「输入分片」与「结果分片」，早前把两者用一个变量名接收过 ⇒ 结果被卡片 id 覆盖。
    merged = {}
    for index, (item_shard, result_shard) in enumerate(zip(shards, chunks)):
        for offset, value in zip(range(index, len(items), len(shards)), result_shard):
            merged[offset] = value
    return [merged[i] for i in range(len(items))]
