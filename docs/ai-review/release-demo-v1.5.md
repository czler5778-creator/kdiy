# DEMO V1.5 发布说明

日期：2026-12-02  
类型：**G4 prior 拆解补齐**

## 写回

只写通过双重检查的 43 张：

```text
1) decomposition status = balanced
2) context_value.card_value(card) == new_total ±0.001
```

写：

```text
combined_value = total_points - generation_prior + Σ event_value
```

不写：

```text
total_points
effects_detail
derivative_contribution
```

结果：

```text
before：5a529ca5
after：333d50a7
backup：platform/local/card-occupancy-v0-before-prior-20261202.json
G4：123 + 93 → 166 + 50
```

## 仍保留 11 张

```text
7  partial_theory_prior（card_value=None）
3  negative_effect（event_value 为负）
1  yank（recurring_engine，0 / 7.424 / 30）
```

加 39 张 event_unpriced：`50`。

## 验证

```text
v39：571 套件 / 5473 测试 / 0 skip
source_unchanged=True
gates 11/11 PASS
903.0s
```

包内：

```text
SELFTEST OK (54 checks)
THEORY_CONSISTENCY PASS
REVIEW_READINESS_OK
DERIVED_CARDS_PASS
```

## 包

```text
dist/portable/kdiy-portable-20261202-demo-v1.5
1413 文件 / 54.2 MB
zip 12.2 MB
SHA-256 b4f713bd8f1c5dc0a8602bc965db28b5b6a2954133c26cba02d444e9b71386fd
```

## 边界

- 166 是 combined_value 数值，不是胜率；
- 11 + 39 都有显式原因；
- 3 张 negative 不强行写 1.6；
- V1–V1.3 的 G4 错误，V1.4 是回滚版，V1.5 才是补齐版。
