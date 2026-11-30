# 全伤害卡统一模型 — 收口报告

状态：**read-only 收口；未写回**（2026-12-01）

## 306 张伤害文本卡

```text
modeled：159
per_trigger：23
conditional_value：4
variable_scenario：31
conditional_pending：14
random_pending：5
not_damage_instance：70
```

合计 306，全部有显式状态；没有静默遗漏。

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
54 张：53 数值 + 1 未定价（yank）
伤害依赖：仅 yank 仍依赖 pending 惩戒变体
```

## 仍显式未定价 19 张

```text
conditional_pending：14
random_pending：5
```

主要是：

- 随机变量伤害（信浓、终焉之行、惩戒变体）；
- 目标不明确的“造成 X 点伤害”；
- 复合自伤/伤害修正/攻击时触发。

这些保留显式未定价，不强行填数。

## 验证

```text
契约/审计测试：15+ 项通过
v30 全量（产品代码）：571 套件 / 5473 测试 / 0 skip
source_unchanged：True
gates：11/11 PASS
871.5s
预览包：c4ac9200…（1408 文件）
```

## 边界

- G4 的 123 张 metadata 写回仍在；53 张三值 metadata 已回滚；没有再写回。
- 本次伤害模型只影响 evaluation tools/预览，不修改 occupancy。
- 19 张 pending 是显式状态，不是遗漏。

## 证据

- `artifacts/card-analysis/damage-card-model-merged-20261201.json`
- `artifacts/card-analysis/derivative-three-value-preview-20261201.json`
- `artifacts/card-analysis/p3-54-damage-audit-20261201.json`
- `artifacts/sim/round-kit-ai-review-v30.json`
