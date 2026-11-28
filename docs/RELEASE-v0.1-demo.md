# KDIY Demo v0.1 — 单卡评审 + 卡组评审/优化 + 智能组建

> 本地优先、确定性、可解释的 KARDS 单卡与卡组工作台。
> 从「看一张卡」到「评一套牌、改一套牌、按目标组一套牌」。

**这不是胜率工具，也不是平衡强度认证。** 本 Demo 是内部功能演示版。

---

## 下载与启动

### 有 DSH 的设备（推荐）

1. 下载下方 `kdiy-portable-20261128-deck-pages-demo.zip`；
2. 解压；
3. 双击 `launch.bat`。

`launch.bat` 会自动查找：

```text
DSH_PYTHON
→ PATH 中已装 pywebview + deepseek_harness 的 Python
→ DSH 自带 Python
→ 任意 python
```

只检查、不启动：

```powershell
launch.bat --check
```

### 普通 Windows

```powershell
pip install -r requirements.txt
python tools\portable\first_run.py --check
python tools\portable\first_run.py
```

### Windows 首次打开提示

如果出现「Internet 安全设置阻止打开一个或多个文件」，这是 Windows 的 Mark-of-the-Web：

- 解压前右键 zip → 属性 → 勾选“解除锁定”；
- 或解压后：

```powershell
Get-ChildItem -Path . -Recurse -File | Unblock-File
```

- 或直接 `python tools\portable\first_run.py`，不点 `.bat`。

### AI 会话（可选）

不配 AI 也能使用：卡牌库、卡组评审、优化、轴重构、智能组建、DIY。

要启用 AI：复制 `ai_key.local.example.json` 为 `ai_key.local.json`，填入 DeepSeek API key，并确保 DSH CLI/profiles 可用。

---

## 5 分钟演示路线

1. **卡牌库**：点「第 101 空降师」→ 看单卡评审；
2. **卡组评审**：贴一套 `%%` 卡组代码 → 看右栏解析/优劣/轴包；
3. **优化**：点「优化」→ 会话出现多卡建议 → 应用 → 看「优化后」代码和矩阵；
4. **轴重构**：会话说「轴重构」→ 选「解场/去除」→ 应用；
5. **智能组建**：选德国+苏联、目标「中速」→ 生成 39 张 → 采用并评审。

---

## 功能

### 卡牌库

- 只列 **1473 张可独立存在卡**；
- 衍生/令牌/老兵形态不单独占列表；
- 卡池、卡包、类型、国家、稀有度、费用筛选；
- 卡图、卡文、费用、攻防、关键词。

### 单卡评审（CardReview）

- 卡面信息；
- 强度解析：身材/关键词/特效/预算/残差/档位/置信度；
- 使用方向；
- 机制与实测；
- 研发链；
- 功能拼凑；
- 数据缺口。

衍生卡（例如「高级德意志帝国研发」）不会作为主卡独立存在：
选中它会回溯到根卡，只在根卡的可衍生列表里出现。

### 卡组评审与优化（DeckReview）

- 粘贴 KARDS `%%` 卡组代码；
- 左栏：
  - 原卡组 / 优化后两行代码（可复制）；
  - 上下两个 **4×10 卡图矩阵**；
  - 模式、风格、目标、最多换几张、解析、优化；
- 右栏 DeckReview：
  - 卡组解析：平均费、卡种、低置信、平均卡组值、稳定性、卡位；
  - 类型/曲线；
  - 结构判断；
  - 优势 / 短板；
  - 轴/包：解场、补牌、跳费、增益、铺场、天气；
  - 使用方向：当前节奏 vs 目标节奏；
  - 起手候选、关键卡；
  - 问题、卡牌摘要。

### 多卡优化

- 默认最多 2 张，可选 1–3；
- 确定性步进：找当前最优换卡 → 应用 → 继续下一步；
- 每一步过官方 `validator`；
- 结果在会话里以按钮出现，点击后更新「优化后代码」和右侧矩阵。

### 轴/包重构

在卡组评审页的会话里说：

```text
轴重构 / 推荐轴 / 换轴
```

系统会根据目标/风格推荐轴，例如：

```text
修改 解场/去除 14→16
修改 补牌/资源 15→17
修改 跳费 13→15
```

点一个轴 → 生成方案 → 点「应用这个轴方案」写回优化后卡组。

### 智能组建

- 主国/盟国/模式/风格/目标/核心卡；
- 生成合法 39 张种子；
- 官方 validator 校验；
- 左栏 4×10 草案预览；
- 右栏组建说明/卡表；
- 「采用并评审」跳到卡组评审页。

### 会话与 DIY

- 本地意图：筛选、看卡、重置、优化、轴重构、智能组建；
- AI 会话只在配置 DSH + key 后可用；
- DIY 复用旧版制作/评审。

---

## 逻辑框架

```text
官方卡库 / 卡文 / 档案
        ↓
L1 模板 + L2 实测
        ↓
单卡占模 v0（身材/关键词/特效/选择）
        ↓
CardReview（单卡内容/强度/方向/研发链/拼凑/置信度）
        ↓
DeckReview（组合/曲线/角色/轴包/稳定性/优劣/方向）
        ↓
优化器 / 轴重构 / 智能组建
        ↓
官方 validator
        ↓
UI + 会话
```

### CardReview 与 DeckReview 不是一套

- **CardReview**：一张卡自身的内容与强度；
- **DeckReview**：卡组级组合、曲线、角色、轴包、稳定性；
- DeckReview 包含每张卡的摘要，但不复制完整 CardReview；
- 点卡再取完整 CardReview。

---

## 核心模型

### 单卡

```text
身材 S = 攻击 + 防御 − 0.4×行动费
关键词 K = 基础值 + 攻击/防御交互
特效 E = 模板/元效果价值 + 卡文补足 + 抉择
V = S + K + E
```

- 档位 = 同类型 × 有效费用 的可收藏基础卡中位数比较；
- 样本不足 → 数据不足；
- 低置信只做筛查，不是结论。

### 衍生/研发

```text
有效费用 = 来源链各阶段费用之和
额外获取 = 有效费用 − 卡面费用
```

- 衍生卡不单独进卡库；
- 研发链显示 base/stage/product；
- 卡组评审计入研发税。

### 卡组

```text
DeckReview =
  曲线 + 类型 + 角色 + 轴包
+ 平均卡组值 + 稳定性 + 卡位
+ 优势/短板/方向
```

轴/包当前是**角色/包轴**：

```text
解场/去除、补牌/资源、跳费、增益/站场、铺场/生成、天气/预报
```

不是旧版 `understanding` 的全部具名协同轴。

### 优化与组建

```text
多卡步进：当前卡组 → 枚举单卡替换 → 官方校验 → 取当前最优 → 应用 → 继续
智能组建：主国/盟国/核心/目标/风格 → 角色缺口/费用目标/质量补位 → 39 张 → 官方校验
```

评分参考：`deck_value` / `confidence` / `consistency` / `slots_saved`、
DeckReview findings、替代性近似、天气包、研发 access_tax。

---

## 截图

### 卡组评审：左栏对照 + 右栏解析

![卡组评审](https://raw.githubusercontent.com/czler5778-creator/kdiy/main/docs/screenshots/review-rich.png)

### 左栏压缩布局：两行代码 + 两个 4×10 矩阵

![卡组对照](https://raw.githubusercontent.com/czler5778-creator/kdiy/main/docs/screenshots/review-compact.png)

### 会话中选轴

![轴选择](https://raw.githubusercontent.com/czler5778-creator/kdiy/main/docs/screenshots/axis-chat.png)

### 智能组建

![智能组建](https://raw.githubusercontent.com/czler5778-creator/kdiy/main/docs/screenshots/build-compact.png)

---

## 已知限制

1. **AI 默认不可用**：需要 key + DSH SDK/CLI；不配仍可用本地分析；
2. **不是胜率工具**：占模 v0 先验，低置信卡多；
3. **智能组建默认忽略收藏/预算**：`inventory_policy=ignore`，不是“只拥有卡”；
4. **轴是角色/包轴**，不是全部具名协同轴；
5. **天气只到基础统计/占位**；
6. **多卡优化是步进贪心**，不是全组合 beam；
7. **卡图需外网**；离线显示占位；
8. **依赖 Python 3.10+**；便携包不是自带 Python 的安装器；
9. **无签名/安装器/自动更新**。

---

## Assets

| 文件 | 说明 |
|---|---|
| `kdiy-portable-20261128-deck-pages-demo.zip` | Demo 便携包 |
| `kdiy-demo-sha256.txt` | 包 SHA256 |

```text
zip 11.9 MB
sha256 0ad504e809b10057150e90110191454497d00ce27456d7cc122f535e000b7d7a
```

## 仓库

- 源码：<https://github.com/czler5778-creator/kdiy>
- 许可证：MIT
- 官方 KARDS 数据/机制库随包；再分发请自行确认 KARDS 数据使用条款。

> 这是一个“可解释的 KARDS 卡组工作台 Demo”：先看清单卡，再看整套，再改、再组；确定性和官方校验优先，AI 可选。
