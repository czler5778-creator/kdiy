# -*- coding: utf-8 -*-
"""合法 39 张卡组初始化（W-19）。

口径来源（L2 官方事实，不询问所有者）：
  · `data/rules/kards-v218.json`（官方支持站/官方构筑器核实，ITEM-0005）：
    非总部卡 39 张、盟国最多 12 张、按稀有度副本上限 Standard 4／Limited 3／Special 2／Elite 1、
    盟国不得含精英、经典模式要求预备卡；
  · 校验复用 `tools/deck_rules/validator.validate`（同一规则配置，避免第二份口径）。

输出可直接喂给 `scenario.build_state` 的卡组 id 列表，或作为 structured deck payload 交给 deck_rules 校验器。
"""
import random
import sys
from collections import Counter

ROOT = None

ASSUMPTION = ('构筑口径＝data/rules/kards-v218.json（官方 v218 支持站/构筑器核实）；'
              '本模块只负责**合法**卡组生成，不代表强度/推荐；模式差异按 profile 的 rules 执行。')


def _validator():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    if str(root / "tools" / "deck_rules") not in sys.path:
        sys.path.insert(0, str(root / "tools" / "deck_rules"))
    import validator
    return validator


def load_profile():
    return _validator().load_profile()


def _candidates(profile, main, ally, mode):
    rules = profile["rules"]
    cards = profile["cards"]
    pool = []
    for cid, row in cards.items():
        if not row.get("collectible"):
            continue
        faction = row.get("faction")
        if faction not in (main, ally):
            continue
        if ally is not None and faction == ally:
            if row.get("rarity") == "Elite" and not rules.get("ally_elite_allowed"):
                continue
        if mode == "standard" and row.get("reserved"):
            continue
        if mode == "classic" and rules.get("classic_requires_reserve") and not row.get("reserved"):
            continue
        pool.append((cid, row))
    return pool


def build_deck(main, ally=None, mode="standard", seed=0, size=None):
    """生成一份**可校验通过**的卡组 payload（结构同 deck_rules 输入）。"""
    profile = load_profile()
    rules = profile["rules"]
    size = size or rules["non_hq_count"]
    if ally is not None and ally == main:
        raise ValueError("盟国不能与主国相同")
    pool = _candidates(profile, main, ally, mode)
    if not pool:
        raise ValueError("该主国/盟国在 %s 模式下没有可构筑卡" % mode)
    limits = rules.get("copy_limits") or {}
    rng = random.Random(seed)

    # 每张卡按稀有度上限铺开成"候选副本"，洗牌后贪心取，保证确定性
    slots = []
    for cid, row in pool:
        limit = int(limits.get(row.get("rarity"), 1))
        for _ in range(limit):
            slots.append((cid, row))
    rng.shuffle(slots)
    chosen = Counter()
    ally_chosen = 0
    ally_max = rules.get("ally_max", 12)
    order = []
    for cid, row in slots:
        if sum(chosen.values()) >= size:
            break
        if ally is not None and row.get("faction") == ally:
            if ally_chosen >= ally_max:
                continue
            ally_chosen += 1
        chosen[cid] += 1
        if cid not in order:
            order.append(cid)
    if sum(chosen.values()) < size:
        raise ValueError("候选池不足以组成 %d 张：%d" % (size, sum(chosen.values())))
    payload = {
        "game_version": profile["game_version"],
        "mode": mode,
        "deck": {
            "main": main,
            "ally": ally,
            "hq": profile["nations"][main]["hq"],
            "cards": [{"card_id": cid, "count": chosen[cid]} for cid in order],
        },
    }
    result = _validator().validate(payload, profile)
    if not result.get("valid"):
        raise ValueError("生成的卡组未通过官方规则校验：%s" % result.get("issues"))
    return payload


def deck_ids(payload):
    """payload → 39 张卡的 id 列表（保持条目顺序，重复按 count 展开）。"""
    out = []
    for entry in payload["deck"]["cards"]:
        out.extend([entry["card_id"]] * entry["count"])
    return out


def scenario_players(payload, opp_payload=None, hq_hp=20):
    """给 `scenario.build_state` 的玩家 spec：39 张卡组（总部身份见 payload['deck']['hq']）。

    注意：`build_state` 的 `hq` 字段是**总部生命值**，不是总部 id；总部身份由 deck payload 负责。
    """
    def spec(p):
        return {"deck": deck_ids(p), "hq": hq_hp}
    return {"self": spec(payload), "opp": spec(opp_payload or payload)}
