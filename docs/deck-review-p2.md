# DeckReview P2（威胁覆盖矩阵）

分支：`lead/card-review-v2`  
状态：启发式框架，已接入右栏；不是规则保证。

## 输出

```json
"threat_coverage": {
  "matrix": [
    {"threat": "ground", "label": "地面单位", "status": "通用去除", "count": 7, "answers": []},
    {"threat": "air", "label": "空军/轰炸", "status": "未识别", "count": 0, "answers": []},
    {"threat": "wide", "label": "铺场/宽场", "status": "有候选答案", "count": 1, "answers": []}
  ],
  "confidence": "low",
  "note": "按卡文关键词匹配；未识别不等于无法回答，需人工确认目标规则"
}
```

威胁：

```text
ground  地面单位
air     空军/轰炸
order   指令/反制
wide    铺场/宽场
heavy   重甲/高防
counter 反制
```

## 逻辑

- 主角色 `removal` → 地面单位通用去除；
- 卡文含空军/战斗机/轰炸机/飞机 → 空军候选；
- 卡文含所有/相邻/群体/随机 → 宽场候选；
- 卡文含重甲/护甲/高防 → 重甲候选；
- 反制/干扰卡含指令/反制 → 指令/反制候选；
- 未识别不写成“无解”，明确标“未识别”。

## UI

右栏新增“威胁覆盖”表：

```text
威胁        状态       候选答案
地面单位    通用去除   步兵…、达努塔…
空军/轰炸   未识别     —
铺场/宽场   有候选答案 亡命之计
```

## 边界

这是 P2 的**框架**，不是完整规则推理：

- 卡文没写目标类型，不代表不能回答；
- 没有按实际目标合法性逐条校验；
- 需要人工/规则层确认；
- 置信度固定 low。

## 验证

```text
P0/P1a/P1b/P2 tests: 8/8
P0 + Codex theory: 33/33
SELFTEST OK (54 checks)
UI probe: 18/18
```

## 下一步

- 用规则目标字段替换卡文关键词；
- 加入实际目标合法性校验；
- 与对局日志/人类评审校准。
