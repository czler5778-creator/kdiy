"""M0 自检：搭出"别4 OTK"的初始状态并打印（可重跑）。

跑：python -X utf8 tools/sim/demo_be4_state.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
from scenario import build_state, describe  # noqa: E402

facts = CardFacts()
gs = build_state(facts, {
    'self': {
        'slots': 12, 'cp': 12,
        # 别-4 #1（已贴背水一战）＋金泽联队在支援阵线
        'support': ['beriev_be4', 'kanazawa_regiment', None, None],
        'protect': {0: ['无法撤退']},
        # 手牌：别-4 #2、#3 ＋监视 ＋背水一战
        'hand': [('beriev_be4', 2), 'surveil', 'no_retreat'],
    },
})
print('=== 别4 OTK 初始状态（M0 构造）===')
print(describe(gs))
print()
print('=== 关键读数（用于对照所有者口述）===')
me = gs.players['self']
be4 = [i for i in me.units_on_board() if i.card_id == 'beriev_be4']
print('场上别-4：%d 张；其中被"无法撤退"保护的：%d 张'
      % (len(be4), sum(1 for i in be4 if '无法撤退' in i.protect_flags)))
print('支援阵线空位：%d（容量 %d）' % (me.free_slots('support'), 4))
print('手牌别-4：%d 张' % sum(1 for i in me.hand if i.card_id == 'beriev_be4'))
print('指挥点：%d（一回合上限 12）' % me.command_points)
print()
print('=== 部署费预览（按在场减费件数量）===')
base = facts.get('beriev_be4')['cost']
for on_board in range(3):
    print('  在场别-4 %d 张 → 第 %d 张部署费 = max(0, %d - 2×%d) = %d'
          % (on_board, on_board + 1, base, on_board, max(0, base - 2 * on_board)))
