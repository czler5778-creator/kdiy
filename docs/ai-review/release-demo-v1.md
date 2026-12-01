# DEMO V1 发布说明

日期：2026-12-01  
类型：**Demo Release（非生产正式版）**

## 内容

- KDIY AI Review 桌面预览包；
- P3 四问 accepted；
- G5.1 衍生物全局契约 PASS；
- G5 四任务盲评 PASS；
- G4：123 数值 + 93 显式未定价（54 张三值 combined 写回已回滚，见 g4-boundary-frozen）；
- G3：序关系 + 幅度权重（1.1/1.3/1.6），非胜率拟合；
- 全伤害卡统一模型：306 张全部有状态，0 纯 pending。

## 验证

```text
571 套件 / 5473 测试 / 0 skip
source_unchanged=True
gates 11/11 PASS
874.7s
```

## 包

```text
dist/portable/kdiy-portable-20261201-demo-v1
1412 文件 / 54.2 MB
zip 12.2 MB
SHA-256 6b4fe0bcdb1fc9349dbf7945a5f2e9e2775fac92f68c7bd827741c29b859fb07
```

包内：

```text
SELFTEST OK (54 checks)
THEORY_CONSISTENCY PASS
REVIEW_READINESS_OK
DERIVED_CARDS_PASS
示例卡组 39/19 probe_ok=19 / probe_failed=0
```

## 已知边界

1. G4 仍有 93 张源卡衍生事件/旧 prior 显式未定价；
2. G3 是显式幅度权重，不是胜率校准；
3. 31 张变量/5 张随机/yank recurring 使用情景假设；
4. 这是 Demo，不是正式生产 Release。

## 回滚点

- 代码：`5de5d4e`
- 上一个预览包：`dist/portable/kdiy-portable-20261130-ai-review-v6-preview.zip`
  SHA-256 `e5f427c318e2e2843bb566e3d2fc30b3f291ff35c393aba7eff5d18fa27d07ca`
- occupancy：`7e7ee8cb...`
