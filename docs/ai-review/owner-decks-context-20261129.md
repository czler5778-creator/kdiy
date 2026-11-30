# 所有者最新参考卡组上下文分析（2026-11-29，含 t 级）

性质：只读上下文分析。**tier 是所有者给的强度标记，不是胜率，也不是卡组宽度**；board_width 是启发式铺场能力筛查，不是胜负预测。

来源：`data/quality/owner-reference-decks-2026-11-29.json`。
文件共 **21** 条，其中 **20** 条可解析；`de-pl-walk` 条代码不合法，见文末。

## 总览

```text
strong 8 / medium 9 / weak 3
```

| 卡组 | t 级 | 主国/盟国 | 单位 | 低费 | 低费占比 | 产出 | 增益 | 宽度 |
|---|---|---|---:|---:|---:|---:|---:|---|
| `de-au-ramp` 德澳大跳(随星所遇) | t0.5 | Germany/Anzac | 19 | 10 | 0.526 | 8 | 3 | **weak** |
| `su-au-aggro` 苏澳进攻(腾腾mtt) | t0.5 | Soviet/Anzac | 29 | 25 | 0.862 | 8 | 7 | **strong** |
| `de-jp-removal` 德日前家移除(腾腾mtt) | t1 | Germany/Japan | 25 | 15 | 0.600 | 5 | 11 | **medium** |
| `jp-su-otk` 日苏拼死otk(失其本心八幡) | t1 | Japan/Soviet | 22 | 20 | 0.909 | 9 | 5 | **strong** |
| `uk-au-meteor` 英澳流星(基准线) | t1 | Britain/Anzac | 12 | 7 | 0.583 | 12 | 2 | **weak** |
| `jp-au-aggro` 日澳快攻(卡牌的力量) | t1.5 | Japan/Anzac | 30 | 27 | 0.900 | 1 | 13 | **strong** |
| `jp-su-aggro` 日苏快攻(失其本心八幡) | t1.5 | Japan/Soviet | 31 | 26 | 0.839 | 6 | 6 | **strong** |
| `su-fr-control` 苏法控制(失其本心八幡) | t1.5 | Soviet/France | 21 | 15 | 0.714 | 15 | 8 | **medium** |
| `su-us-aggro` 苏美快攻(失其本心八幡) | t1.5 | Soviet/USA | 29 | 23 | 0.793 | 9 | 6 | **strong** |
| `uk-de-control` 英德控铺(腾腾mtt) | t1.5 | Britain/Germany | 24 | 15 | 0.625 | 10 | 10 | **medium** |
| `us-su-aggro` 美苏快攻(失其本心八幡) | t1.5 | USA/Soviet | 27 | 22 | 0.815 | 8 | 8 | **strong** |
| `de-fi-cars` 德芬车(腾腾mtt) | t2 | Germany/Finland | 21 | 20 | 0.952 | 0 | 13 | **strong** |
| `jp-fr-resist` 日法抵抗(三好薪王灰烬) | t2 | Japan/France | 20 | 14 | 0.700 | 13 | 1 | **medium** |
| `jp-pl-bomb` 日波炸槽(常见构筑) | t2 | Japan/Poland | 18 | 13 | 0.722 | 3 | 12 | **medium** |
| `jp-us-death-otk` 日美亡计otk(米基哈) | t2 | Japan/USA | 6 | 5 | 0.833 | 4 | 2 | **weak** |
| `uk-pl-mill` 英波断水(常见构筑) | t2 | Britain/Poland | 24 | 14 | 0.583 | 14 | 3 | **medium** |
| `de-fr-miracle` 德法奇迹(SOB-liu) | t3 | Germany/France | 15 | 10 | 0.667 | 5 | 5 | **medium** |
| `de-it-burn` 德意直伤(不太想电离的CH3COOH) | t3 | Germany/Italy | 18 | 14 | 0.778 | 4 | 8 | **medium** |
| `de-pl-walk` | t3 | 解析失败 | - | - | - | - | - | `parse_error` |
| `su-pl-mid` 苏波中速(煎饼1) | t3 | Soviet/Poland | 30 | 17 | 0.567 | 11 | 6 | **medium** |
| `us-au-empty` 美澳没牌(皇东来) | t3 | USA/Anzac | 21 | 21 | 1.000 | 0 | 10 | **strong** |

## t 级 × 宽度

| t 级 | strong | medium | weak |
|---|---:|---:|---:|
| t0.5 | 1 | 0 | 1 |
| t1 | 1 | 1 | 1 |
| t1.5 | 4 | 2 | 0 |
| t2 | 1 | 3 | 1 |
| t3 | 1 | 3 | 0 |

## 结论

1. **t0.5 不等于能铺场**：`de-au-ramp`（t0.5）为 weak，`su-au-aggro`（t0.5）为 strong；强度标记和宽度是两个维度。
2. 你点名的宽卡组在 strong 里：`su-au-aggro`、`jp-su-aggro`、`jp-su-otk`、`jp-au-aggro`、`su-us-aggro`、`us-su-aggro`；另有 `de-fi-cars`、`us-au-empty` 也是 strong。
3. weak 的 `de-au-ramp`、`uk-au-meteor`、`jp-us-death-otk` 不能因为主国单位数量够就推成铺场组合；虎王德国铺场在德澳大跳应为 `not_active`。
4. strong 只说明“有足够单位/低费/产出/增益”的结构基础，不等于该卡组应该带虎王；例如 `de-fi-cars` 是车/移动体系，组合件与曲线仍需单独判断。
5. medium 卡组（`de-jp-removal`、`uk-de-control`、`su-fr-control`、`uk-pl-mill`、`jp-fr-resist`、`jp-pl-bomb`、`de-it-burn`、`de-fr-miracle`、`su-pl-mid`）不能按 strong 处理；需要看具体组合件与费用兑现。

## 解析失败

- `de-pl-walk`（t3）：`InputError: 卡牌导入ID必须恰为两字符`

请所有者补发该卡组代码；本报告未把它算入 strong/medium/weak 统计。
