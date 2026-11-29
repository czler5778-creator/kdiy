# 衍生物边界 v1

日期：2026-11-29

本文件固定衍生物评审 v2 的四类边界，避免把“候选池”说成概率、把“未核交付”说成已定价。

## 1. PAMS：交付歧义

官方牌文：

> 开发 1 张花费不大于 4 的英国指令。将其加入卡组，使其花费为 0。

模拟器现行：

- 先生成一张手牌实例；
- 再复制一份加入卡组。

“开发”是否必须先入手牌，缺客户端/官方规则证据。因此：

```text
assumption = pams_delivery_conflict_prior
points = 1.5（仅占位）
derivative_value = 拒绝（delivery_conflict）
```

不把 PAMS 的产物当成确定手牌收益，也不把来源卡总分加上产物整卡分。

## 2. 同名“惩戒”：拒绝确定映射

旧图谱按名称覆盖，把 `outrage` / `retribution_g` 的开发错误指向 `retribution_l`。现在：

```text
resolution = ambiguous_refused
candidate_ids = 12 个同名候选
```

模拟器同样拒绝结算。没有独立证据前，不选任意一个“惩戒”版本。

`yank` 的总部授予能力仍只是：

```text
resolution = simulator_assumption
```

这是本地模拟器假设，不是官方规则。

## 3. 静态池：合格候选，不是概率

静态池（德国反制 16、英美轰炸机 39、美国精英 28、大西洋护航队 81、英国海军 6、特种单位 17 等）只表示：

> 当前 v219 卡池 + 现有模拟器筛选口径下的合格候选。

它不表示：

- 抽中概率；
- 展示 3 张后的实际选择分布；
- 触发概率；
- 产物在具体对局中的边际效用。

这些都需要 `derivative_value.py` 的显式情景输入，且结果不回写来源卡基础分。

## 4. 对局状态：state_required

当前 11 个事件、10 张卡依赖卡组、手牌、敌方明牌或阵亡记录等状态：

```text
resolution = state_required
```

没有真实状态时保持未决，不伪造候选。完整理论分数对这些事件弃权或降为含假设。

## 5. 当前计数

```text
THEORY_TAKEOVER ok=True
partial: 194
assumed: 998
legacy 兜底: 0
```

8 张旧版 `legacy_named_card_prior` 已逐张改为 `legacy_specific_prior` 或 PAMS 专用假设；不再有统一 1.5 点兜底。

## 重跑

```bash
python -B -X utf8 -m tools.card_analysis.theory_audit
python -B -X utf8 -m tools.card_analysis.derivative_value --card bpf --event 0 --scenario artifacts/card-analysis/bpf-derivative-scenario-20261129.json
python -B -X utf8 -m unittest tools.card_analysis.test_derivative_value tools.card_analysis.test_derivative_model tools.card_analysis.test_theory_audit
```
