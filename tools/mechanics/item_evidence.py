# -*- coding: utf-8 -*-
"""重建 ITEM-0091 的工作项 evidence（供 digest 工具与登记册核对共用）。

为什么需要：`core.update_item` 只允许整字段替换 evidence；直接把 evidence 改写成一句摘要会
**毁掉 followup_digest 所需的逐轮段落**（test_sim_followup_digest 要求 ≥20 段）。
本模块从 `docs/STATE.md`（每轮收尾的权威记录）抽取最近 N 轮的「2026-10-22 ITEM-0091 轮 N」段落，
重排成 digest 可识别的 `；日期 轮 N（标题）：正文` 形式，再追加当前轮摘要。
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATE = ROOT / "docs" / "STATE.md"

SECTION_RE = re.compile(r"^(?P<date>\d{4}-\d{2}-\d{2})\s+ITEM-0091\s+轮\s*(?P<round>\d+)"
                        r"（(?P<title>[^）]*)）：?\s*$", re.M)

CURRENT = ("；2026-10-22 轮 376（**真实连锁放开＋ITEM-0031 收口**，所有者授权全量放开）："
           "match_session 对全部兵种单位开放攻击（移除 _simple_attack_unit 白名单与观察者守卫），"
           "反制×亡计真实链 5/5 consistent；批量基线重定（batch_hash 9b4597…，步数 822→1181）；"
           "ITEM-0031 三条验收按 bot 逐条完成（item0031-acceptance.json，kit b376 PASS 8/8）；"
           "W-33 已关闭；219 双尺 1553/0/0、执行未接线 0、turn_manifest 959；剩余缺口 CKB 与 W-32。")



def _sections():
    text = STATE.read_text(encoding="utf-8")
    matches = list(SECTION_RE.finditer(text))
    out = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        body = re.sub(r"\n{2,}", "\n", body).strip()
        out.append((match.group("date"), int(match.group("round")),
                    match.group("title").strip(), body))
    return out


def build_evidence(rounds=24):
    sections = _sections()
    # STATE 是「新在上」的倒序文件；按轮号排序后再取最近 N 轮。
    picked = sorted(sections, key=lambda s: s[1])[-rounds:]
    lines = []
    for date, round_no, title, body in picked:
        # 取前 3 行正文，压成一行摘要（digest 的 summarize 只用标题+读数，正文保留供追溯）
        parts = [line.strip("· ").strip() for line in body.splitlines() if line.strip()]
        brief = "；".join(parts[:3])[:420]
        lines.append("；%s 轮 %d（%s）：%s" % (date, round_no, title, brief))
    if CURRENT not in lines:
        lines.append(CURRENT)
    return "\n".join(lines)


if __name__ == "__main__":
    print(build_evidence()[:1200])
