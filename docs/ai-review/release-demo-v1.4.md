# DEMO V1.4 发布说明

日期：2026-12-02  
类型：**修正版：回滚错误 combined 写回 + 接入轴权重内核**

## 重要修正

DEMO V1–V1.3 的包里，54 张 preview expected 曾写入 `combined_value`。  
这是错的：preview 是 **derivative contribution**，不是 combined card value。

已回滚：

```text
occupancy：7e7ee8cb → 5a529ca5
G4：177 + 39 → 123 + 93
```

`reich_research` 等递归衍生卡恢复原值；`desktop.test_ai_review` 回归通过。

**V1–V1.3 不应再用于 G4 敏感评审；请用 V1.4。**

## 内核改进

`deck_review` 现在输出：

```text
axis_weighted:
  score
  components[removal/draw/ramp]
  weights
  gaps
```

它使用 G3 的显式幅度权重（1.1/1.3/1.6），并遵守：

```text
removal >=18 且 draw <=6 → 优先补牌
draw >=10 且 removal <10 → 优先补解场
```

AI prompt 升到 `ai-review/25`，规则 27 明确：  
`axis_weighted` 是筛选分，不是胜率，不得写成“更强/胜率更高”。

## 验证

```text
v38：571 套件 / 5473 测试 / 0 skip
source_unchanged=True
gates 11/11 PASS
1062.4s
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
dist/portable/kdiy-portable-20261202-demo-v1.4
1412 文件 / 54.2 MB
zip 12.2 MB
SHA-256 c51e9db764b7a4a80923fd63c93a11bdd54a62916be0d51aedbfd6b064bf5374
```

## 边界

- G4 仍是 123 + 93；
- 54 张 derivative metadata 尚未写回，需先定义 combined 公式；
- headless 整段返回，不是流式；
- 仍是 Demo，不是生产 Release。
