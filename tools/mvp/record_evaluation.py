# -*- coding: utf-8 -*-
"""人工评价录入（ITEM-0015）。

学习案例（platform/local/deck-learning.json）现在支持四维评价、接受/拒绝原因、前后卡组与模型，
但网页表单还没暴露这些字段；本工具提供**可执行的录入入口**（不依赖 UI）：

  python -X utf8 tools/mvp/record_evaluation.py --case <case_id> --revision 3 \
      --legality 4 --legality-note "合法但缺核心" \
      --goal-fit 3 --goal-fit-note "目标满足一半" \
      --explanation 4 --explanation-note "解释与轴一致" \
      --usability 2 --usability-note "换牌太多难以照做" \
      --accepted false --reason "解释对但不可用" \
      --model-id deepseek --model-name DeepSeek --model deepseek-chat

做法：读当前案例最新修订 → 复制 draft → 写入 evaluation/decision/model（可选 --before/--after 卡组代码）
→ 走 LearningStore.save 生成新修订（带 expected_revision 防覆盖）。打印新修订号。
"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mvp'))

from engine import Catalog  # noqa: E402
from learning import default_store  # noqa: E402

DIMENSIONS = ('legality', 'goal_fit', 'explanation', 'usability')


def build_draft(case, args):
    draft = dict(case['revisions'][-1]['draft'])
    draft['evaluation'] = {dim: {'score': getattr(args, dim + '_score'),
                                 'note': getattr(args, dim + '_note')}
                           for dim in DIMENSIONS}
    draft['decision'] = {'accepted': args.accepted, 'reason': args.reason or ''}
    if args.before or args.after:
        draft['decks'] = {key: value for key, value in
                          (('before', args.before), ('after', args.after)) if value}
    if args.model_id:
        draft['model'] = {'id': args.model_id, 'name': args.model_name,
                          'model': args.model}
    return draft


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', required=True)
    parser.add_argument('--legality', dest='legality_score', type=int, required=True)
    parser.add_argument('--goal-fit', dest='goal_fit_score', type=int, required=True)
    parser.add_argument('--explanation', dest='explanation_score', type=int, required=True)
    parser.add_argument('--usability', dest='usability_score', type=int, required=True)
    for dim in DIMENSIONS:
        parser.add_argument('--%s-note' % dim.replace('_', '-'),
                            dest=dim + '_note', required=True)
    parser.add_argument('--accepted', choices=('true', 'false'), required=True)
    parser.add_argument('--reason', default='')
    parser.add_argument('--before', default='')
    parser.add_argument('--after', default='')
    parser.add_argument('--model-id', default='')
    parser.add_argument('--model-name', default='')
    parser.add_argument('--model', default='')
    parser.add_argument('--store', default='')
    args = parser.parse_args(argv)
    args.accepted = args.accepted == 'true'

    catalog = Catalog()
    store = default_store() if not args.store else type(default_store())(args.store)
    case = store.get(args.case)
    if case is None:
        print('案例不存在：%s' % args.case)
        return 1
    draft = build_draft(case, args)
    saved = store.save(catalog, {'draft': draft, 'case_id': args.case,
                                 'expected_revision': case['revisions'][-1]['revision']})
    print('已记录评价：案例 %s 新修订 %d（四维 %s）'
          % (args.case, saved['revisions'][-1]['revision'],
             ', '.join('%s=%d' % (dim, getattr(args, dim + '_score')) for dim in DIMENSIONS)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
