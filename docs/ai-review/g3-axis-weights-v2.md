# G3 轴权重 v2（幅度）

状态：**magnitude_calibrated；未写 occupancy**（2026-12-01）

来源：所有者“1 没问题 / 都没问题”，按拟议默认幅度落地：

```text
1 解场 > 补牌：明显 1.3×
2 补牌 > 跳费：轻微 1.1×
3 单卡去除 > 宽场生成：明显 1.3×
4 主国倾向 > 套牌适配：轻微 1.1×
5 快硬解 vs 慢回场：明显 1.3× 翻转
6 21 解场 / 6 补牌：优先补牌
```

## 权重

```text
draw            1.00
ramp            0.91
removal         1.30
weather         0.80
single_removal  1.30
wide_generation 1.00
nation_prior    1.10
deck_fit        1.00
```

环境：

```text
快：hard_removal 1.30 / recurring 1.00
慢：hard_removal 1.00 / recurring 1.30
```

## 优先级

```text
removal_copies >= 18 且 draw_copies <= 6 → draw
draw_copies >= 10 且 removal_copies < 10 → removal
其他 → balanced
```

## 边界

- 这是序关系 + 幅度，不是胜率拟合；
- 1.1 / 1.3 / 1.6 是显式幅度，不是回归系数；
- 不改卡牌分，不改 occupancy。

## 验证

```text
test_axis_weights：6 项通过
```
