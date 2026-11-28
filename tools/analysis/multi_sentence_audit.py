"""**多句丢句**审计（ITEM-0091 轮 55）：找出"整段编译只认领第一句、其余句子被忽略"的卡。

与轮 48 的 `silent_clause_audit`（引号授予段）互补：这里不要求有引号——
`shelling`「压制所有敌方单位，对其造成 1 点伤害。**敌方失去 1 个指挥点槽。**」就是典型：
整段编译成 `suppress_all_typed`（只管第一句），第二句**静默丢失**，两把尺都看不见。

判据（逐卡）：
  · 把牌文按「。」切成句子（引号内的「。」不断句）；
  · 整段 `compile_effect` 得 T；若 T 为空 ⇒ 交给"编译缺口"分析，不在本审计范围；
  · 逐句单独 `compile_effect`，得到句子模板集合 S；
  · **命中**（`dropped_sentences`）：存在句子 s，其单独模板 ≠ T 的模板，且 **T 的模板源文本里不含 s**
    ⇒ s 很可能被整段编译忽略了。
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
from effect_lang import compile_effect  # noqa: E402
from facts import CardFacts  # noqa: E402


def split_sentences(text):
    """按「。」「；」断句，但**不切引号内部**（否则专有能力被撕开）。"""
    out, buf, in_quote = [], [], False
    for ch in text or '':
        if ch in '“”"':
            in_quote = not in_quote
        if ch in '。；' and not in_quote:
            buf.append(ch)
            sentence = ''.join(buf).strip()
            if sentence:
                out.append(sentence)
            buf = []
            continue
        buf.append(ch)
    tail = ''.join(buf).strip()
    if tail:
        out.append(tail)
    return out


# **另有消费路径**的句子前缀／形状：亡计（`death_rules`）、部署（部署路径）、钳击（`pincer_rules`）、
# 条件与触发从句（`mask_trigger_clauses`／各触发层）。这些句子"整段没认领"是**正常的**，不算丢句。
HANDLED_PREFIXES = ('亡计：', '部署：', '钳击：', '移除：', '抉择：')
CONDITION_RE = re.compile(r'^(若|如果|若如此做|否则)')
TRIGGER_HEAD_RE = re.compile(r'^[^，。]{2,40}?[时后][，,]')
# 独立效果句的常见起始（避免把"对抗陆军时，…"这类从句误判为效果句）
EFFECT_START = ('对', '使', '抽', '消灭', '压制', '抑制', '失去', '获得', '将', '造成', '随机',
                '开发', '复制', '返回', '召唤', '恢复', '修复', '升为', '弃', '洗', '移动')
# 标记型模板（编译标记，本身不执行）：出现它们说明该句由别的层消费
MARKER_TEMPLATES = ('pincer_ability_marker', 'pincer_bonus_marker', 'pincer_group_buff',
                    'dispatch_marker', 'restriction_standing_marker', 'targeting_surcharge_marker',
                    'action_cost_aura_marker')


def _is_handled_elsewhere(sentence):
    stripped = sentence.strip()
    if stripped.startswith(HANDLED_PREFIXES):
        return True
    if CONDITION_RE.match(stripped):
        return True
    if TRIGGER_HEAD_RE.match(stripped):
        return True
    if not stripped.startswith(EFFECT_START):
        return True
    return False


def audit():
    facts = CardFacts()
    rows = []
    for cid in facts.catalog.cards:
        row = facts.get(cid)
        text = (row.get('effect') or '').strip()
        if not text:
            continue
        sentences = split_sentences(text)
        if len(sentences) < 2:
            continue
        compiled = compile_effect(text, row.get('type'))
        if compiled is None:
            continue
        template = compiled.get('name')
        dropped = []
        for sentence in sentences:
            sub = compile_effect(sentence, row.get('type'))
            if sub is None:
                continue
            if sub.get('name') == template:
                continue
            if sub.get('name') in MARKER_TEMPLATES:
                continue
            if _is_handled_elsewhere(sentence):
                continue
            dropped.append({'sentence': sentence, 'template': sub.get('name')})
        if dropped:
            rows.append({'card_id': cid, 'type': row.get('type'), 'whole_template': template,
                         'text': text, 'dropped': dropped})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    rows = audit()
    payload = {'schema': 1,
               'basis': '整段编译的模板未覆盖、但该句**单独可编译**的句子（多句正文丢句）',
               'cards': len(rows), 'rows': rows}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                                        encoding='utf-8')
        print('已写', a.json)
    print('命中卡数:', len(rows))
    for row in rows[:20]:
        print('  %-26s 整段=%-28s 丢 %d 句：%s' % (
            row['card_id'], row['whole_template'], len(row['dropped']),
            ' ｜ '.join('%s→%s' % (d['sentence'][:22], d['template']) for d in row['dropped'])))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
