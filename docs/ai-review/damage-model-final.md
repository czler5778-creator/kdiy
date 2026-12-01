# 全伤害卡统一模型 — 收口报告

状态：**read-only 收口；未写回**（2026-12-01）

## 306 张伤害文本卡

```text
modeled：168
per_trigger：26
conditional_value：4
variable_scenario：31
random_scenario：5
not_damage_instance：72
```

合计 306，全部有显式状态；merged 模型 **conditional_pending=0 / random_pending=0**。

## 统一模型

```text
单体 / 所有目标 / 所有单位 / 所有陆军或空军 / 前线或支援阵线
固定随机分配 / 随机变量 / 相邻双目标
单位 HP 分布（442 副本，95.93% ≤6）
单位价值 6.3，有效单位价值 6.2878
期望单位数 3.25，最大 9
总部权重 >10 0.7 / 6-10 1.0 / ≤5 2.5
总部血量分布 20/15/10/5/1
choice=max；加入手牌扣打出成本 ×0.6
```

## 54 张三值

```text
54 张：全部数值（yank 用 recurring_engine）
伤害依赖：0 张 pending
```

洋基周刊：

```text
floor 0
expected 7.42368
ceiling 30
per_cycle 2.812 × 5.5 回合 × 0.6 触发 × 0.8 存活
```

## 仍显式未定价 0 张

19 张原 pending 的处置：

- 13 张条件/触发/目标不明确卡已建模或排除；
- 5 张随机变量已给 random_scenario 值；
- 1 张 3.7 英寸榴弹炮按每次攻击触发值建模；
- yank 用 recurring_engine 模型。

这些是**情景假设值**，不是实测概率；但不再有静默或纯 pending 的伤害卡。

## 验证

```text
契约/审计测试：16 项通过
v34 全量（产品代码）：571 套件 / 5473 测试 / 0 skip
source_unchanged：True
gates：11/11 PASS
1007.9s
预览包：e5f427c3…（1412 文件）
```

## 边界

- G4 保持 **123 数值 + 93 显式未定价**；54 张 preview 值是 derivative contribution，不能直接写 combined_value，已回滚。
- 本次伤害模型只影响 evaluation tools/预览；没有再写 occupancy。
- 31 张变量 + 5 张随机 + yank 是情景假设，未校准胜率。

## 证据

- `artifacts/card-analysis/damage-card-model-merged-20261201.json`
- `artifacts/card-analysis/derivative-three-value-preview-20261201.json`
- `artifacts/card-analysis/p3-54-damage-audit-20261201.json`
- `artifacts/sim/round-kit-ai-review-v34.json`
