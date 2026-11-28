"""**R41 被动触发选靶审计**（ITEM-0091，goal 轮 165）。

所有者裁定 R41（2026-10-18，原话）：
  「H2被动触发不会有"需要玩家选靶"的效果，除非特殊点名在使用时（指令的使用，单位的部署）进行选靶」
⇒ 判据：
  · 指令（order）：使用时选靶**合法**；
  · 单位/构筑物（非 order）：**部署时**选靶合法（"单位的部署"属使用时）；但若效果由**被动触发**派发
    （受击/被消灭/回合结束/出牌观察…）且模板声明 `requires_target`，属**绑定错误**——除非该派发点
    把事件上下文（攻击者/被消灭者/目标）作为 target 传入（那就是"事件上下文选靶"，不是玩家选靶，合法）。

本工具输出三类：
  `passive_requires_target`：非指令 + 被动触发从句 + requires_target ⇒ 疑似绑定错误（需逐条判"事件上下文/误绑"）；
  `order_requires_target`：指令使用时选靶（合法，仅供计数）；
  `unit_deploy_requires_target`：非指令且无触发从句 ⇒ 部署时选靶（合法）。
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

from facts import CardFacts                       # noqa: E402
from effect_lang import compile_effect, mask_trigger_clauses  # noqa: E402

# 牌文里**真的要求选一个对象**的动词/结构（模板级 requires_target 只是候选信号，不是判据）
TARGET_TEXT_RE = re.compile(
    r'对 *1 *个|使 *1 *个|使友方|使敌方|选择|指向 *1 *个|将 *1 *个|修复 *1 *个|消灭 *1 *个|撤退 *1 *个|对敌方')
# 「使用时」从句（R41 明说合法）：部署/使用/打出时选靶
USE_TIME_CLAUSE_RE = re.compile(r'^(部署|使用|打出|动员|钳击)[：:]')
# 不需要玩家选靶的形态：随机、事件上下文（其/该/此）、自身
AUTO_OR_CONTEXT_RE = re.compile(r'随机|其|该|此|本单位|自身')


def audit():
    facts = CardFacts()
    passive, no_object, orders, deploy = [], [], [], []
    for card_id in sorted(facts.catalog.cards):
        card = facts.get(card_id)
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        compiled = compile_effect(text, card.get('type'))
        if not compiled or not compiled.get('requires_target'):
            continue
        masked = mask_trigger_clauses(text)
        has_trigger = masked != text
        # 分类（R41）：
        #   ① 使用时机（部署/使用/打出）→ 选靶合法；
        #   ② 被动触发但对象是"随机/其/该/此/本单位" → 自动或事件上下文，合法；
        #   ③ 被动触发且牌文点名"对 1 个/使 1 个…" → **疑似绑定错误**（需逐条判事件上下文）；
        head = text.split('，')[0] if '，' in text else text
        use_time = bool(USE_TIME_CLAUSE_RE.match(head)) or card.get('type') == 'order'
        effect_part = masked if has_trigger else text
        needs_object = bool(TARGET_TEXT_RE.search(effect_part))
        auto_context = bool(AUTO_OR_CONTEXT_RE.search(effect_part))
        row = {'card_id': card_id, 'type': card.get('type'), 'template': compiled['name'],
               'trigger': has_trigger, 'use_time': use_time,
               'needs_object': needs_object, 'auto_or_context': auto_context,
               'self_instance': bool(compiled.get('self_instance')),
               'text': text}
        if card.get('type') == 'order':
            orders.append(row)
        elif not has_trigger:
            deploy.append(row)
        elif needs_object and not auto_context and not use_time:
            passive.append(row)
        else:
            no_object.append(row)
    return {'passive_requires_target': passive,
            'trigger_no_player_target': no_object,
            'order_requires_target': orders,
            'unit_deploy_requires_target': deploy}


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description='R41 被动触发选靶审计')
    parser.add_argument('--json', default='')
    args = parser.parse_args(argv)
    data = audit()
    print('被动触发 + requires_target（R41 疑似绑定错误）：%d' % len(data['passive_requires_target']))
    for row in data['passive_requires_target']:
        print('  %-24s %-10s %-34s self=%s | %s'
              % (row['card_id'], row['type'], row['template'], row['self_instance'], row['text'][:48]))
    print('指令使用时选靶（合法）：%d' % len(data['order_requires_target']))
    print('单位部署时选靶（合法）：%d' % len(data['unit_deploy_requires_target']))
    if args.json:
        path = pathlib.Path(args.json)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        print('明细 →', path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
