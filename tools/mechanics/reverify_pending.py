# -*- coding: utf-8 -*-
"""21 项「待验证」重验表（ITEM-0096-RETIRED-STATUS-BACKLOG / 所有者裁决 3A：全量重验，不批量关闭）。

本模块只做**机器可做的两件事**：
  1. 为每个待验证项**定位候选验证器**（tools/ 下 `test_*` / `verify_*` 脚本，按标题关键词打分）；
  2. 对已确认的映射**实跑**并记录退出码与末行输出。

它**不**替每项验收点下结论：verdict 必须逐点对照"这次读数覆盖了哪一点"，由人/下一轮逐项做。
产物：`artifacts/audit/reverify-423.json`（项 / 验收点数 / 候选验证器 / 实跑结果 / 诚实限制）。

跑：
  python -X utf8 tools/mechanics/reverify_pending.py --write          # 定位 + 实跑 + 写产物
  python -X utf8 tools/mechanics/reverify_pending.py --write --locate-only
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts' / 'audit' / 'reverify-423.json'
TOOLS = ROOT / 'tools'

# 已人工确认的候选验证器（按项）。空列表＝本轮没有确认的验证器，只能靠关键词定位。
CONFIRMED = {
    'ITEM-0010': ['tools/mvp/test_strategy_build.py', 'tools/mvp/test_deck_scenarios.py'],
    'ITEM-0015': ['tools/mvp/test_learning.py', 'tools/mvp/test_corrections.py'],
    'ITEM-0017': ['tools/mechanics/test_library.py'],
    'ITEM-0055': ['tools/mvp/test_provider_diagnostics.py'],
    'ITEM-0056': ['tools/mvp/test_strategy.py'],
    'ITEM-0058': ['tools/mvp/test_corrections.py'],
    'ITEM-0063': ['tools/mvp/test_corrections.py'],
    'ITEM-0064': ['tools/mvp/test_radar.py'],
    'ITEM-0065': ['tools/mvp/test_understanding.py'],
    'ITEM-0066': ['tools/mvp/verify_understanding.py'],
    'ITEM-0067': ['tools/mvp/verify_understanding.py', 'tools/mvp/test_understanding.py'],
    'ITEM-0068': ['tools/mvp/derive.py'],
    'ITEM-0069': ['tools/mvp/audit_axis_coverage.py'],
    'ITEM-0070': ['tools/sim/test_sim_grant_consumer_audit.py'],
    'ITEM-0071': ['tools/sim/test_sim_grant_consumer_audit.py'],
    'ITEM-0072': ['tools/mvp/test_understanding.py', 'tools/mvp/audit_axis_features.py'],
    'ITEM-0073': ['tools/mvp/audit_axis_features.py'],
    'ITEM-0074': ['tools/mvp/verify_understanding.py'],
    'ITEM-0075': ['tools/mvp/audit_axis_features.py', 'tools/mvp/axis_features.py'],
    'ITEM-0076': ['tools/mvp/audit_axis_coverage.py'],
    'ITEM-0078': [],
}

# 关键词定位用（标题里的可检索术语）；只在没有 confirmed 或做候选补充时使用
KEYWORDS = {
    'ITEM-0010': ['从零组卡', '收藏', 'strategy_build', 'collection'],
    'ITEM-0015': ['人工评价', '样例', '反馈', 'learning'],
    'ITEM-0017': ['机制知识库', 'library', '时序'],
    'ITEM-0055': ['provider', '深度解析', '失败原因'],
    'ITEM-0056': ['整组思路', '策略', 'strategy'],
    'ITEM-0058': ['断水', '纠错', 'corrections'],
    'ITEM-0063': ['纠错', 'corrections', '平台'],
    'ITEM-0064': ['雷达', 'radar', '九轴'],
    'ITEM-0065': ['漏交', '降级', 'understanding'],
    'ITEM-0066': ['object Object', '主轴', '关键牌', 'understanding'],
    'ITEM-0067': ['主轴', '断水', '意图覆盖', 'understanding'],
    'ITEM-0068': ['派生池', 'derive', 'can_create'],
    'ITEM-0069': ['子类别', '海军', '坦克', 'subclass'],
    'ITEM-0070': ['词条', 'keyword', 'printed'],
    'ITEM-0071': ['词条', 'mechanisms', 'combat'],
    'ITEM-0072': ['虚轴', '打法原型', 'axis_features'],
    'ITEM-0073': ['守护', '中速', 'axis'],
    'ITEM-0074': ['散件', '功能桶', 'understanding'],
    'ITEM-0075': ['双视角', 'axis_features', 'pool-axes'],
    'ITEM-0076': ['轴登记', 'axis_coverage'],
    'ITEM-0078': ['B4', '阈值敏感性', '复制池'],
}


def pending_items():
    sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
    import core
    return [item for item in core.registry() if item.get('status') == '待验证']


def acceptance_points(item):
    sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
    import core
    return core.acceptance_points(item.get('acceptance') or '')['points']


def locate(item):
    """按关键词给 tools/ 下的 test_*/verify_*/audit_*/CLI 脚本打分，返回前 3 个候选。"""
    words = KEYWORDS.get(item['id'], [])
    title = item.get('title') or ''
    scored = []
    for path in TOOLS.rglob('*.py'):
        name = path.name
        if not re.match(r'(test_|verify_|audit_)|(_test|_verify)', name):
            continue
        try:
            text = path.read_text(encoding='utf-8', errors='replace')[:20000]
        except OSError:
            continue
        score = sum(2 for word in words if word and word in name)
        score += sum(1 for word in words if word and word in text)
        score += sum(1 for word in words if word and word in title) // 2
        if score:
            scored.append((score, path.relative_to(ROOT).as_posix()))
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [{'path': path, 'score': score} for score, path in scored[:3]]


def run_one(rel, timeout=900):
    path = ROOT / rel
    if not path.exists():
        return {'command': rel, 'exists': False, 'exit_code': None, 'tail': ''}
    try:
        completed = subprocess.run([sys.executable, '-X', 'utf8', str(path)],
                                   cwd=str(ROOT), capture_output=True, text=True,
                                   encoding='utf-8', errors='replace', timeout=timeout)
        tail = [line for line in (completed.stdout or '').splitlines() if line.strip()][-1:] 
        err = [line for line in (completed.stderr or '').splitlines() if line.strip()][-1:]
        return {'command': rel, 'exists': True, 'exit_code': completed.returncode,
                'tail': (tail or err or [''])[0][:160]}
    except subprocess.TimeoutExpired:
        return {'command': rel, 'exists': True, 'exit_code': 'timeout', 'tail': ''}


def report(run=True, locate_only=False):
    items = pending_items()
    rows = []
    for item in items:
        points = acceptance_points(item)
        confirmed = CONFIRMED.get(item['id'], [])
        runs = [] if (locate_only or not run) else [run_one(rel) for rel in confirmed]
        if runs and all(row.get('exit_code') == 0 for row in runs):
            status = 'verifier_pass'
        elif runs and any(row.get('exit_code') not in (0, None) for row in runs):
            status = 'verifier_fail'
        elif confirmed:
            status = 'mapped_not_run'
        else:
            status = 'no_confirmed_verifier'
        rows.append({
            'item': item['id'],
            'title': item.get('title'),
            'acceptance_points': len(points),
            'confirmed_verifiers': confirmed,
            'runs': runs,
            'locate_candidates': locate(item),
            'status': status,
            'coverage': 'unverified',  # 验证器通过 ≠ 验收点逐条满足；需逐点对照
        })
    summary = {}
    for row in rows:
        summary[row['status']] = summary.get(row['status'], 0) + 1
    checks = {
        'twenty_one_items': len(rows) == 21,
        'all_have_points': all(row['acceptance_points'] >= 1 for row in rows),
        'all_statused': all(row['status'] in ('verifier_pass', 'verifier_fail',
                                              'mapped_not_run', 'no_confirmed_verifier')
                            for row in rows),
        'located_for_all': all(row['locate_candidates'] for row in rows),
    }
    return {
        'schema': 1, 'task': 'reverify-pending', 'round': 423,
        'result': 'PASS' if all(checks.values()) else 'FAIL',
        'checks': checks,
        'summary': summary,
        'status_meaning': {'verifier_pass': '确认映射的验证器实跑退出 0（不代表验收点逐条满足）',
                           'verifier_fail': '确认映射的验证器实跑非 0：要么真缺口，要么跑不起来（需看读数）',
                           'mapped_not_run': '有映射但本轮未跑',
                           'no_confirmed_verifier': '没有确认的验证器，只有关键词定位候选'},
        'items': rows,
        'limits': [
            '本表只给"候选验证器 + 实跑读数"，**不等于**逐条验收通过：每项的验收点需单独对照读数说明覆盖范围',
            'confirmed 映射是人工挑的候选，可能覆盖不全（例如一个测试只覆盖 6 点里的 2 点）',
            'locate_candidates 只是关键词候选，未验证其与本项验收点的关系',
            '实跑含真实子进程；超时或环境依赖（浏览器等）会导致 fail，需按原因区分"真失败"与"跑不起来"',
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--locate-only', action='store_true')
    args = parser.parse_args(argv)
    data = report(run=not args.locate_only, locate_only=args.locate_only)
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    compact = {row['item']: {'status': row['status'],
                             'points': row['acceptance_points'],
                             'runs': [{'cmd': run['command'], 'exit': run['exit_code']}
                                      for run in row['runs']],
                             'candidates': [cand['path'] for cand in row['locate_candidates']]}
               for row in data['items']}
    print(json.dumps({'result': data['result'], 'checks': data['checks'],
                      'summary': data['summary'], 'items': compact},
                     ensure_ascii=False, indent=1))
    return 0 if data['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
