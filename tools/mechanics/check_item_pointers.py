"""Pointer gate (project adapter) -- the engine lives in the collaboration system's L4 layer.

Kept as a project entry point so existing pipelines and the gate registry keep working, but it no longer
implements its own checker: `collab-system/platform/l4/pointers.py` owns the rule

    "改动工作项引用的东西后，要同时修改工作项的指向"

and this file only supplies the project's declaration and its work items.
"""
import argparse, json, pathlib, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
import core, l4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    decl = l4.facts.declaration(ROOT)
    summary = l4.pointers.summary(ROOT, decl, core.registry())
    # 轮 423：工作区/派生快照一致性并入本门禁（不新增门禁编号）——平台 gate 此前把
    # docCounts/scratchDirty/brokenRefs 声明为"未检查"，等于没有防线。
    sys.path.insert(0, str(ROOT / 'tools/mechanics'))
    import workspace_guard
    workspace = workspace_guard.check()
    summary['workspace'] = workspace
    if workspace['problems']:
        summary['problems'] = list(summary.get('problems') or []) + \
            ['workspace: ' + problem for problem in workspace['problems']]
        summary['result'] = 'FAIL'
    summary['rule'] = ('改动工作项引用的对象后，必须同步修改工作项的指向；派生快照/文档计数/scratch/'
                       '临时文件/学习回路来源也必须同步（workspace 段）；否则本门禁失败')
    summary['engine'] = 'collab-system/platform/l4/pointers.py + tools/mechanics/workspace_guard.py'
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if summary['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
