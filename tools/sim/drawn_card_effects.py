"""“抽取：”卡自身的抽到事件计划（ITEM-0020 / RULE-KARDS-0006）。

官方对象全集由当前官方卡池逐卡冻结为四张。共用生命周期是：牌从牌库进入手牌后，
`Deck.draw` 发出一次 `drawn` 事件；本层只执行“抽取：”标记的子句。其余常驻或打出效果
继续由原有路径处理，不能因为同卡存在一个可执行模板就把整张牌近似执行。

三张已可执行：
* `4th_alabama`：抽到后给场上友方单位本回合 +1 攻击；
* `pb2y_coronado`：抽到后向支援阵线加入 F2A 水牛，后续常驻光环不在此时执行。
* `strike_group`：抽到后从牌库检索 1 张空军，后续打出时群体加成不提前执行。

一张保持 fail-closed：
* `resistance_b` 需要“自动使用”及友方压制目标选择。
"""
import re

import effect_lang


FAMILY = {
    '4th_alabama': {
        'text': '抽取：使所有友方单位具有 +1 攻击力，直到回合结束。',
        'template': 'group_temporary_stat',
    },
    'pb2y_coronado': {
        'text': '抽取：将 1 个“F2A 水牛”加入支援阵线。\\r\\n友方战斗机具有 +1 攻击力。',
        'template': 'add_named_to_support',
    },
    'resistance_b': {
        'text': '抽取：使用。失去 1 个指挥点。对友方总部造成 1 点伤害。压制 1 个友方单位。抽 1 张牌。',
        'blocked': '缺少“抽到时自动使用”与友方压制目标选择原语',
    },
    'strike_group': {
        'text': '抽取：抽 1 张空军。\\r\\n使所有友方空军获得 +1+1。',
        'template': 'draw_filtered',
    },
}


def official_family(facts):
    """从卡池重新列出全部“抽取：”对象，供全集漂移测试。"""
    return tuple(sorted(card_id for card_id in facts.catalog.cards
                        if (facts.get(card_id).get('effect') or '').strip().startswith('抽取：')))


def adjudicate(facts, card_id):
    """返回该卡的抽取裁决；非本族或牌文漂移返回 None。"""
    spec = FAMILY.get(card_id)
    if spec is None:
        return None
    text = (facts.get(card_id).get('effect') or '').strip()
    if text != spec['text']:
        return {'card_id': card_id, 'state': 'blocked', 'reason': '官方牌文版本已变化'}
    if spec.get('blocked'):
        return {'card_id': card_id, 'state': 'blocked', 'reason': spec['blocked']}

    # 只取“抽取：”后的第一段。换行后的正文属于常驻或打出效果，不能在抽到时执行。
    first = text.replace('\\r\\n', '\n').replace('\r\n', '\n').split('\n', 1)[0]
    clause = re.sub(r'^抽取：', '', first).strip()
    compiled = next((item for item in effect_lang.compile_all(clause)
                     if item['name'] == spec['template']), None)
    if compiled is None:
        return {'card_id': card_id, 'state': 'blocked',
                'reason': '抽取子句不再命中预期模板 %s' % spec['template']}
    return {'card_id': card_id, 'state': 'executable', 'clause': clause,
            'template': spec['template'], 'compiled': compiled}


def executable_card_ids(facts):
    return tuple(sorted(card_id for card_id in FAMILY
                        if (adjudicate(facts, card_id) or {}).get('state') == 'executable'))


def resolve(actions, side, inst):
    """结算一个刚进入手牌的本族实例，返回结构化结果；未知语义零状态变化。"""
    decision = adjudicate(actions.gs.facts, inst.card_id)
    if decision is None:
        return None
    if decision['state'] != 'executable':
        return {'card_id': inst.card_id, 'source': inst.inst, 'ok': False,
                'state': 'blocked', 'reason': decision['reason']}
    result = decision['compiled']['run'](actions, side)
    return {'card_id': inst.card_id, 'source': inst.inst, 'ok': bool(result.get('ok')),
            'state': 'resolved', 'template': decision['template'], 'result': result}
