"""规则来源标签：L1 机制执行器的每条规则都必须带来源，未确认的不得当结论。"""
from dataclasses import dataclass

# 来源等级（由高到低）
OWNER = '所有者实测'        # 所有者亲口确认或实测过
CARD_TEXT = '牌文原文'      # 直接读牌文可得
OFFICIAL = '官方文档'       # 官方规则手册/Wiki/说明
UNCONFIRMED = '未确认'      # 本项目的解释，未经所有者或官方确认

CONFIDENT = (OWNER, CARD_TEXT, OFFICIAL)


@dataclass(frozen=True)
class Sourced:
    """一条带来源的规则/事实。"""
    value: object
    source: str
    basis: str = ''

    @property
    def confirmed(self):
        return self.source in CONFIDENT

    def as_dict(self):
        return {'value': self.value, 'source': self.source, 'basis': self.basis,
                'confirmed': self.confirmed}


class Undecidable(Exception):
    """遇到未建模的牌文/规则：必须抛错，禁止静默通过（L1 原则 3）。"""

    def __init__(self, what, missing_rule=None):
        self.what = what
        self.missing_rule = missing_rule
        super().__init__('不可判定：%s%s' % (what, '（缺少规则：%s）' % missing_rule if missing_rule else ''))


def collect_sources(rules):
    """汇总一批规则的来源，供输出标注"结论基于哪些规则、其中几条未确认"。"""
    total = len(rules)
    unconfirmed = [r for r in rules if not r.confirmed]
    return {'total': total, 'unconfirmed': len(unconfirmed),
            'unconfirmed_basis': [r.basis for r in unconfirmed],
            'trustworthy': not unconfirmed}
