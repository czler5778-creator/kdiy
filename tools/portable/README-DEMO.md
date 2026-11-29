# KDIY Demo 使用与架构说明

> 版本：`kdiy-portable-20261128-deck-pages-demo`
> 定位：**内部功能 Demo**，不是公开正式版，不是胜率/强度认证工具。

---

## 0. 一句话

KDIY Demo 是一个本地优先的 KARDS 单卡 + 卡组工作台：

```text
看单卡 → 评一套牌 → 改一套牌 → 按目标组一套牌
```

核心分析是**确定性规则 + 官方校验**；AI 会话是可选层，不配置也能演示主要功能。

### AI 评审助手（可选）

AI 评审只依赖 DSH：

```text
DSH CLI
DSH profiles
deepseek_harness
DEEPSEEK_API_KEY 或 ai_key.local.json
```

没有这些时：

- `first_run.py --check` 的 `ai_ready=false`；
- 卡组页 AI 深评会明确提示不可用；
- 程序筛查、优化、组建仍可用。

AI 评审不会执行 shell，只能调用白名单只读工具；换卡必须先过 validator。


---

## 1. 这个 Demo 能做什么

### 卡牌库

- 只列 **1473 张可独立存在卡**；
- 衍生卡/令牌/老兵形态不单独占列表；
- 筛选：卡池、卡包、类型、国家、稀有度、费用；
- 卡图、卡文、费用、攻防、关键词。

### 单卡评审

点一张卡，右栏显示：

- 卡面信息；
- 强度解析：身材/关键词/特效/预算/残差/档位/置信度；
- 使用方向；
- 机制与实测；
- 研发链；
- 功能拼凑；
- 数据缺口。

衍生卡（例如「高级德意志帝国研发」）不会作为主卡独立存在：
选中它会回溯到根卡，只在根卡的可衍生列表里出现。

### 卡组评审与优化

- 粘贴 KARDS `%%` 卡组代码；
- 左栏：
  - 原卡组代码 / 优化后代码两行，各有复制按钮；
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

### DIY

复用旧版 DIY 制作/评审：写规格 → 生成初步评审（官方对标、机制依据、正反场景）。

---

## 2.0 Windows 首次打开提示

如果出现：

```text
打开这些文件可能会对你的计算机有害
你的 Internet 安全设置阻止打开一个或多个文件
```

这是 Windows 的“来自 Internet”标记（Mark-of-the-Web），不是 KDIY 报病毒。

- **推荐**：解压前右键 zip → 属性 → 勾选“解除锁定” → 再解压；
- 已解压：PowerShell 执行 `Get-ChildItem -Path . -Recurse -File | Unblock-File`；
- 或直接 `python tools\portable\first_run.py`，通常不触发 bat 的打开警告；
- `launch.bat` 首次运行会尝试自动清除包内标记，但第一次双击仍可能弹一次。

详见包根目录 `WINDOWS-首次使用.txt`。

## 2. 快速开始

### A. 有 DSH 的设备（推荐）

1. 解压 zip；
2. 双击 `launch.bat`；
3. 首次会：
   - 自动找 DSH CLI；
   - 接 `~/.dsh/profiles`；
   - 找 Python；
   - 生成 `desktop/ai.config.local.json`；
   - 有 pywebview 开窗口，没有则浏览器打开。

`launch.bat` 的 Python 查找顺序：

```text
DSH_PYTHON 环境变量
→ PATH 中已装 pywebview + deepseek_harness 的 Python
→ DSH 自带 Python（<DSH_ROOT>\resources\runtime\primary-runtime\dependencies\python\python.exe）
→ 任意 python
```

只检查、不启动：

```powershell
launch.bat --check
```

### B. 普通 Windows

要求：

- Python 3.10+（本包在 3.13 / DSH 3.12 上验证）；
- 安装依赖：

```powershell
pip install -r requirements.txt
```

启动：

```powershell
python tools\portable\first_run.py --check
python tools\portable\first_run.py
```

或双击 `launch.bat`。

### C. AI 会话（可选）

不配 AI 也能用：

- 卡牌库；
- 卡组评审；
- 多卡优化；
- 轴重构；
- 智能组建；
- DIY。

要启用 AI：

1. 准备 DeepSeek API key；
2. 复制：

```powershell
copy ai_key.local.example.json ai_key.local.json
```

3. 填入：

```json
{"api_key": "sk-..."}
```

4. 确认 DSH CLI 和 profiles 可用，再运行：

```powershell
python tools\portable\first_run.py --check
```

`ai_ready=true` 才表示 AI 会话可用。

---

## 3. 5 分钟演示路线

1. **卡牌库**：点「第 101 空降师」→ 看单卡评审；
2. **卡组评审**：贴一套 `%%` 卡组代码 → 看右栏解析/优劣/轴包；
3. **优化**：点「优化」→ 会话出现多卡建议 → 应用 → 看「优化后」代码和矩阵；
4. **轴重构**：会话说「轴重构」→ 选「解场/去除」→ 应用；
5. **智能组建**：选德国+苏联、目标「中速」→ 生成 39 张 → 采用并评审。

这条路线覆盖：单卡分析、卡组评审、优化、轴重构、智能组建、会话交互。

---

## 4. 逻辑框架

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
- DeckReview 包含每张卡的**摘要**，但不复制完整 CardReview；
- 点卡再取完整 CardReview。

---

## 5. 核心模型（Demo 版）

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

### 优化

```text
多卡步进：
  当前卡组
  → 枚举单卡替换
  → 官方校验
  → 取当前最优
  → 应用
  → 继续下一步（最多 1–3 张）
```

评分参考：

- `deck_value` / `confidence` / `consistency` / `slots_saved`；
- DeckReview findings；
- 替代性近似；
- 天气包；
- 研发 access_tax。

### 智能组建

```text
主国/盟国/核心/目标/风格
  → 候选池
  → 按角色缺口/费用目标/质量补位
  → 39 张
  → 官方 validator
  → 合法种子
```

不是 AI 直接生成；AI 只做解释/对话。

---

## 6. 会话怎么参与

本地意图优先：

```text
基础 步兵       → 筛选
看 <卡名>       → 打开卡
重置            → 清空筛选
优化            → 多卡优化
轴重构/推荐轴   → 轴推荐
组建/生成       → 智能组建
```

AI 只在配置后用于自由问答/解释；不会直接写卡组。

---

## 7. 文件与接口

### 关键文件

```text
desktop/deck_pages.js              卡组双页 UI
desktop/review.js                  单卡 CardReview
desktop/chat.js                    会话本地意图
desktop/app.py                     HTTP API
tools/card_analysis/ability_model.py   单卡占模
tools/card_analysis/deck_review.py     卡组评审
tools/card_analysis/deck_optimizer.py  优化/轴重构/组建
platform/local/card-occupancy-v0.json  全量占模
platform/local/card-dossiers.json      单卡档案
```

### 接口

```text
GET  /api/card/review?id=
POST /api/deck/review
POST /api/deck/optimize
POST /api/deck/rebuild
POST /api/deck/build
```

---

## 8. 已知限制

1. **AI 默认不可用**：需要 key + DSH SDK/CLI；不配仍可用本地分析。
2. **不是胜率工具**：占模 v0 先验，低置信卡多。
3. **智能组建默认忽略收藏/预算**：`inventory_policy=ignore`，不是“只拥有卡”。
4. **轴是角色/包轴**：不是全部具名协同轴。
5. **天气只到基础统计/占位**。
6. **多卡优化是步进贪心**，不是全组合 beam。
7. **卡图需外网**；离线显示占位。
8. **依赖 Python 3.10+**；便携包不是自带 Python 的安装器。
9. **无签名/安装器/自动更新**。

---

## 9. 故障排查

| 现象 | 处理 |
|---|---|
| `未找到 Python` | 安装 Python 3.10+，或设 `DSH_PYTHON` 指向 DSH 自带 python.exe |
| `webview=false` | 会走浏览器 `--no-gui`；或 `pip install pywebview` |
| `deepseek_harness=false` | AI 不可用；`pip install -r requirements.txt` |
| `ai_ready=false` | 检查 key、DSH CLI、profiles、SDK 四项 |
| 卡图空白 | 检查外网/代理；分析不依赖卡图 |
| 端口占用 | `python tools\portable\first_run.py --port 8900` |
| 卡组解析失败 | 确认是 KARDS `%%` 代码；卡表模式只做解析 |

---

## 10. 验收清单

- [ ] `launch.bat --check` 输出 `data_missing: []`
- [ ] 卡牌库显示 1473 张
- [ ] 单卡右栏有强度/方向/研发链
- [ ] 卡组评审右栏有解析/优势/短板/轴包/方向
- [ ] 优化可应用并更新「优化后代码」
- [ ] 轴重构可在会话里选轴并应用
- [ ] 智能组建能生成合法 39 张
- [ ] `ai_ready` 按是否需要 AI 配置

---

## 11. 一句话总结

> **这是一个“可解释的 KARDS 卡组工作台 Demo”：先看清单卡，再看整套，再改、再组；确定性和官方校验优先，AI 可选。**
