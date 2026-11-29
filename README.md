# KDIY — KARDS 单卡与卡组工作台

> 仓库：<https://github.com/czler5778-creator/kdiy>
> Demo 下载：<https://github.com/czler5778-creator/kdiy/releases/latest>

> 本地优先、确定性、可解释的 KARDS 分析与组卡工具。
> 从「看一张卡」到「评一套牌、改一套牌、按目标组一套牌」。

> 当前状态：**内部 Demo**。占模/评审仍是 v0 先验，不是胜率或平衡结论。

## 功能

### 卡牌库

- 只列 **1473 张可独立存在卡**；衍生/令牌/老兵形态不单独进列表；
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

### 卡组评审与优化（DeckReview）

- 粘贴 KARDS `%%` 卡组代码；
- 原卡组 / 优化后两行代码（可复制）；
- 上下两个 4×10 卡图矩阵；
- 右栏：卡组解析、类型/曲线、结构判断、优势/短板、轴包、使用方向、起手、关键卡、问题、卡牌摘要；
- 多卡步进优化（默认 1–3 张）；
- 轴/包重构：在会话里说「轴重构 / 推荐轴」，选轴后应用；
- 每步都过官方 `validator`；
- 备选首换：优化器返回最多 2 条第一手备选；
- 威胁覆盖：空军/指令/铺场未识别时进入“优先修改”；
- 校准集：`platform/local/deck-review-calibration-v2.json`（120 副 severity 卡组）。

### 智能组建

- 主国/盟国/模式/风格/目标/核心卡；
- 生成合法 39 张种子；
- 官方 validator；
- 采用并评审。

### AI 评审助手（可选）

- 卡组页「AI 深评」：AI 读取确定性证据，调用白名单工具，输出结构化评审；
- 评审包含结论、摘要、置信度、证据、与程序分歧、换卡建议；
- 换卡必须先过 validator；非法项会被过滤；
- 先验批判只进入提案队列，不自动写回；
- 没有 key/DSH 时保留程序筛查，AI 面板明确提示不可用；
- 架构与验收见 [docs/ai-review/](docs/ai-review/README.md)。

### 会话与 DIY

- 本地意图：筛选、看卡、重置、优化、轴重构、智能组建；
- AI 会话可选，需要 DSH + API key；
- DIY 复用旧版制作/评审。

## 快速开始

### 有 DSH 的设备

1. 下载 Release 中的 `kdiy-portable-*.zip`；
2. 解压；
3. 双击 `launch.bat`。

`launch.bat` 会自动查找：

```text
DSH_PYTHON
→ PATH 中已装 pywebview + deepseek_harness 的 Python
→ DSH 自带 Python
→ 任意 python
```

只检查：

```powershell
launch.bat --check
```

### 从源码运行（Windows）

```powershell
git clone https://github.com/czler5778-creator/kdiy.git
cd kdiy
pip install -r requirements.txt
python tools\portable\first_run.py --check
python tools\portable\first_run.py
```

AI 可选：复制 `ai_key.local.example.json` 为 `ai_key.local.json` 并填入 key；不配置仍可用本地分析。

### Windows 首次打开提示

如果出现“Internet 安全设置阻止打开一个或多个文件”，这是 Windows 的 Mark-of-the-Web：

- 解压前右键 zip → 属性 → 勾选“解除锁定”；
- 或解压后：

```powershell
Get-ChildItem -Path . -Recurse -File | Unblock-File
```

- 或直接 `python tools\portable\first_run.py`，不点 `.bat`。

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

### CardReview 与 DeckReview

- **CardReview**：一张卡自身的内容与强度；
- **DeckReview**：卡组级组合、曲线、角色、轴包、稳定性；
- DeckReview 包含每张卡的摘要，但不复制完整 CardReview；
- 点卡再取完整 CardReview。

## 核心模型

```text
身材 S = 攻击 + 防御 − 0.4×行动费
关键词 K = 基础值 + 攻击/防御交互
特效 E = 模板/元效果价值 + 卡文补足 + 抉择
V = S + K + E
```

- 档位 = 同类型 × 有效费用 的可收藏基础卡中位数比较；
- 研发：有效费用 = 来源链各阶段费用之和；额外获取 = 有效费用 − 卡面费用；
- 卡组：曲线/类型/角色/轴包 + 卡组值/稳定性/卡位；
- 优化：多卡步进，每步官方校验；
- 组建：按角色缺口/费用目标/质量补位，再官方校验。

当前轴/包是**角色/包轴**：解场、补牌、跳费、增益、铺场、天气；不是全部具名协同轴。

## 目录

```text
desktop/                桌面壳与前端
  deck_pages.js         卡组双页 UI
  review.js             单卡 CardReview
  chat.js               会话本地意图
  app.py                HTTP API
tools/card_analysis/    单卡占模 / 卡组评审 / 优化器
tools/mvp/              旧引擎与构筑校验
tools/sim/              模拟器
data/cards/             官方卡库 sqlite
data/mechanics/         运行所需机制库（仅 v219）
platform/local/         占模、档案、评审状态
docs/                   任务与证据
```

## 构建便携包

```powershell
python tools\portable\build_package.py --name kdiy-portable-YYYYMMDD
```

产物在 `dist/portable/`，不进入 git。

## DeckReview 校准

`deck_calibration.py` 用 120 副 severity 卡组检查评级/优先修改：

```powershell
python -B -X utf8 -m tools.card_analysis.deck_calibration --write-report
```

当前结果（详见 [review-validation-v1.md](docs/review-validation-v1.md)）：

```text
valid: 120/120
within one band: 93/120 (77.5%)
issue hit in top changes: 86/120 (71.7%)
exact band: 9/120 (7.5%)
severity order: 100%
defect separated from base: 46/119 (38.7%)
```

结论：优先修改比总分更敏感；severity 方向正确，但绝对等级仍不可信，也不是胜率。

## 评审契约

```powershell
python -B -X utf8 -m tools.card_analysis.review_contract
python -B -X utf8 -m tools.card_analysis.optimizer_contract
python -B -X utf8 -m tools.card_analysis.review_robustness
```

- 单卡：分项和 = 总分；重叠只计一次；unknown 清零，未建模显式弃权；
- 优化器：建议必变好、合法、确定性、首换支配备选；
- 稳健性：120 副 × 64 组权重，mean Spearman 0.994。

## 衍生物边界

- PAMS 的开发/入卡组交付歧义保留，不给确定估值；
- 同名“惩戒”保持 `ambiguous_refused`；
- 静态候选池是“合格候选”，不是概率；
- 动态候选保持 `state_required`。

详见 [derivative-boundaries-v1.md](docs/derivative-boundaries-v1.md)。

## 验证

```powershell
python -B -X utf8 -m unittest tools.card_analysis.test_deck_review_p0 tools.card_analysis.test_deck_calibration tools.card_analysis.test_theory_audit tools.card_analysis.test_theory_queue desktop.test_theory_review tools.card_analysis.test_theory_consistency tools.card_analysis.test_theory_overlap
python -B -X utf8 -m tools.card_analysis.deck_calibration
python -B -X utf8 -m tools.card_analysis.theory_iteration
python -B -X utf8 tools/mechanics/gates.py --json
```

GitHub Actions 在 `.github/workflows/verify.yml` 跑不依赖浏览器的测试/校准/理论迭代。

## 已知限制

1. AI 默认不可用：需要 key + DSH SDK/CLI；无 key 时 AI 深评降级，程序筛查仍可用；
2. 不是胜率工具：占模 v0 先验，低置信卡多；评级是结构筛查，120 副校准 exact band 仅 7.5%；
3. 智能组建默认忽略收藏/预算；
4. 轴是角色/包轴，不是全部具名协同轴；
5. 天气只到基础统计/占位；
6. 多卡优化是步进贪心，不是全组合 beam；
7. 卡图需外网；
8. 依赖 Python 3.10+；
9. 无签名/安装器/自动更新。

## 安全

- 仓库不包含 API key、`ai.config.local.json`、`.czlh` 或本地 DPAPI 配置；
- 不要提交 `ai_key.local.json`；
- 发现敏感信息请先在本地删除并轮换 key。

## License

MIT。见 [LICENSE](LICENSE)。
