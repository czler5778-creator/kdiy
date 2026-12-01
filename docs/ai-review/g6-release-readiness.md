# G6 Release Readiness（只读审计）

状态：**未发布；条件性 ready**（2026-12-01）

## 已满足

```text
P3 四问：accepted
G5.1 衍生物全局契约：PASS
G5 四任务盲评：PASS
G4：177 数值 + 39 显式未定价；无静默 null
v34 全量：571 套件 / 5473 测试 / 0 skip
source_unchanged：True
gates：11/11 PASS
```

预览包：

```text
dist/portable/kdiy-portable-20261130-ai-review-v6-preview
1412 文件 / 54.2 MB / zip 12.3 MB
SHA-256 e5f427c318e2e2843bb566e3d2fc30b3f291ff35c393aba7eff5d18fa27d07ca
包内 SELFTEST OK (54 checks)
THEORY_CONSISTENCY PASS
REVIEW_READINESS_OK
DERIVED_CARDS_PASS
```

## 未满足 / 未裁决

```text
G4：39 张 event_unpriced 仍是显式未定价
G3：仅 owner_pairwise_recorded，未做全量数值校准
G6：没有正式 Release tag / 所有者发布签字
```

## G4 的 39 张是什么

不是伤害卡 pending，而是**源卡衍生事件**：

```text
candidate_partial_theory_prior
candidate_opposing_or_hand_state_required
unresolved_state_required / ambiguous / delivery_conflict / missing
```

它们需要候选池理论值或对手手牌/明牌状态，不能靠再加参数安全填数。

## 发布前必须由所有者决定

1. 接受 G4 的 `177 + 39` 边界，还是继续补 39 张；
2. 接受 G3 的序关系/条件矩阵为最终权重，还是补第二轮 pairwise；
3. 是否把当前预览包升级为正式 Release。

## 建议

- **不直接打 Release tag**；
- 先让所有者确认 G4/G3 边界；
- 确认后再做正式 Release：版本号、发布说明、最终包 hash、回滚点。

## 证据

- `artifacts/sim/round-kit-ai-review-v34.json`
- `artifacts/card-analysis/derivative-unpriced-ledger-20261201.json`
- `docs/ai-review/g3-axis-weights-v1.md`
- `docs/ai-review/damage-model-final.md`
