"""适配层：把机制执行器的结论接进卡组分析（`understanding.synthesize`）。

设计要点：
- 只做**有界执行**（`max_iter` 小），耗时实测 <5ms，不会拖慢分析；
- 引擎识别与执行都带规则来源；含未确认规则时结论标注为暂定；
- 任何异常都不抛给上层——机制执行是**补充层**，失败不得拖垮整轮分析
  （但失败原因必须写进结果，不允许静默）。
"""
from engines import SLOT_ACTION_CP, SLOT_DEPLOY_RETREAT
from interface import Simulator

# 执行上限：分析路径用有界值；需要精确迭代数时由调用方单独跑大值
ANALYSIS_MAX_ITER = 8


def _mechanism_scan_impl(counts, max_iter=ANALYSIS_MAX_ITER):
    """对一副牌做机制扫描：识别引擎 + 有界执行。

    返回 {'engines': [...], 'runs': [...], 'note': ...}；异常写入 'error' 而不是抛出。
    """
    try:
        sim = Simulator()
        engines = sim.inspect(counts)
    except Exception as error:  # noqa: BLE001 — 补充层失败不得拖垮分析，但要如实记录
        return {'engines': [], 'runs': [], 'error': '%s: %s' % (type(error).__name__, str(error)[:160]),
                'note': '机制扫描失败，本轮分析不包含执行级结论'}
    runs = []
    for engine in engines:
        if not engine.get('available'):
            continue
        for card_id in (engine.get('loop_card_ids') or [])[:1]:
            try:
                # 执行需要"手上还有可部署的同名件"才能观察重复；按牌文上限补足手牌副本，
                # 并**如实标注这是为了演示循环而补的**，不是牌组事实。
                hand_copies = max(3, int(counts.get(card_id, 1)))
                if engine['kind'] == SLOT_ACTION_CP:
                    # 回蓝量取决于在场同国单位数：牌组里有几张就用几张（上限 6），并说明
                    garrison = min(6, max(0, len(counts) - 1))
                    result = sim.run(counts, card_id, max_iter=max_iter, garrison=garrison,
                                     units_on_field=1 + garrison)
                    assumption = ('在场德国单位数取 %d（按牌组卡位数估算，非实测场面）'
                                  % (1 + garrison))
                else:
                    result = sim.run(counts, card_id, max_iter=max_iter,
                                     hand_copies=hand_copies)
                    assumption = '手牌按 %d 张同名件补齐以便观察重复（非牌组事实）' % hand_copies
                trimmed = _trim(result)
                trimmed['assumption'] = assumption
                runs.append(trimmed)
            except (NotImplementedError, KeyError, ValueError, TypeError) as error:
                # 这些是"机制尚未建模"的正常情形 → 如实记录
                runs.append({'status': 'not_modeled', 'card_id': card_id, 'engine': engine['kind'],
                             'error': '%s: %s' % (type(error).__name__, str(error)[:160])})
            except Exception as error:  # noqa: BLE001
                # 其它异常＝**代码 bug**，必须能被看见，不能伪装成"未建模"
                runs.append({'status': 'BUG', 'card_id': card_id, 'engine': engine['kind'],
                             'error': '%s: %s' % (type(error).__name__, str(error)[:200]),
                             'note': '这是执行器自身的缺陷，不是牌组问题；请登记修复'})
    return {
        'engines': [{'kind': e['kind'], 'available': e['available'], 'verdict': e['verdict'],
                     'missing': e.get('missing') or []} for e in engines],
        'runs': runs,
        'note': '机制执行结论来自 tools/sim（状态迁移＋触发结算）；'
                'max_iter 为安全阀，不代表循环有限；不产出胜率',
    }


def _trim(result):
    """只保留给 AI 用的要点，避免把逐步明细塞进上下文。"""
    if result.get('status') != 'ok':
        return {'status': result.get('status'), 'verdict': result.get('verdict'),
                'missing': result.get('missing')}
    observed = dict(result.get('observed') or {})
    observed.pop('on_field_units_baseline', None)
    return {'status': 'ok', 'kind': result.get('kind'), 'verdict': result.get('verdict'),
            'observed': observed, 'confidence': result.get('confidence'),
            'rule_sources': result.get('rule_sources'), 'scope': result.get('scope')}


# SCAN-COST（轮 391）：机制扫描是纯函数（牌组→引擎识别+有界执行），按输入缓存结果；
# 返回深拷贝，调用方修改不会污染缓存。进程重启后自动失效。
from functools import lru_cache as _lru_cache
import copy as _copy


@_lru_cache(maxsize=256)
def _scan_cached(key, max_iter):
    return _mechanism_scan_impl(dict(key), max_iter=max_iter)


def mechanism_scan(counts, max_iter=ANALYSIS_MAX_ITER):
    key = tuple(sorted((k, int(v)) for k, v in counts.items()))
    return _copy.deepcopy(_scan_cached(key, max_iter))
