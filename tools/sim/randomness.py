"""L1 随机与隐藏信息：确定性随机源 ＋ 看牌／情报的可见性模型。

设计原则（可回放）：
- **确定性**：所有随机来自 `rng.Random(seed)`，同一 seed 结果可复现（回执里带 seed）；
- **隐藏信息**：对手手牌默认不可见（`visible=False`），只有"情报(X)"等效果才揭示指定张数；
  执行器**不使用**隐藏信息做决策，只把它标为不可见，避免"偷看对手手牌"式结论。
"""
import random

from sources import OFFICIAL, Sourced

SOURCE_DETERMINISM = Sourced('所有随机来自固定 seed 的伪随机源，保证同 seed 可复现',
                             OFFICIAL, '本项目口径：可回放优先（不是官方规则）')
SOURCE_INTEL = Sourced('情报(X)：显示对手 X 张非明牌手牌', OFFICIAL, '项目规则手册·情报')


class Rng:
    def __init__(self, seed=0):
        self.seed = seed
        self.random = random.Random(seed)
        self.calls = 0

    def shuffle(self, items):
        self.calls += 1
        copied = list(items)
        self.random.shuffle(copied)
        return copied

    def pick(self, items, count):
        self.calls += 1
        items = list(items)
        return self.random.sample(items, min(count, len(items)))

    def choose(self, items):
        self.calls += 1
        return self.random.choice(list(items)) if items else None

    def as_dict(self):
        return {'seed': self.seed, 'calls': self.calls,
                'note': '同 seed 可复现；执行器不使用隐藏信息做决策'}


def intel_count(facts, inst):
    """该单位的情报(X)值（0 表示无）。"""
    for attr in facts.effective_attributes(inst):
        if isinstance(attr, str) and attr.startswith('intel'):
            digits = ''.join(ch for ch in attr if ch.isdigit())
            return int(digits) if digits else 1
    return 0


def visible_hand(facts, player, viewer_side, intel=0, hidden_cards=None):
    """对手手牌的可见性模型：默认全部不可见；`intel` 张被揭示（不指定是哪些）。"""
    if player.side == viewer_side:
        return [{'inst': i.inst, 'card_id': i.card_id, 'visible': True} for i in player.hand]
    hidden = hidden_cards if hidden_cards is not None else []
    shown = min(intel, len(player.hand))
    out = []
    for index, inst in enumerate(player.hand):
        visible = index < shown
        out.append({'inst': inst.inst, 'card_id': inst.card_id if visible else None,
                    'visible': visible})
    return out
