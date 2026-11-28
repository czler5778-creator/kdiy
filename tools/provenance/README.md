# 数据更新与参考卡组来源管理

本地管理入口 `tools/provenance/manage.py`，不访问网络，不自动认定最新版本。使用项目 Python 运行。

- `capture input.json`：输入 `version`（官方整数版本）、`cards`（cardId 到官方完整 node 的映射）、`source`、`captured_at`（YYYY-MM-DD）；写入内容哈希快照，不覆盖历史。
- `diff BEFORE_SHA AFTER_SHA`：保存新增、移除与逐字段前后差异。原始 node 的 json 字段包含效果等完整字段。
- `reference reference.json`：输入恰好 `deck,date,game_version,release,mode,source,sample`；未知元数据显式 null。mode 为 standard/classic。sample 为 `{ "count": 1, "kind": "construction", "description": "样本获取方法与局限" }`，kind 可为 construction/human_review/match，不能混为胜率。source 填出处链接及定位说明；只登记授权的官方卡牌卡组。
- `inspect RELEASE_SHA standard`：输出可用记录和排除原因；未知、版本或模式不符、未来日期或超过30天排除。30天是本地保守策略，可通过修改 store.py 并复验调整，不声称官方更新周期。
- `verify_item0014.py --record`：重跑24项断言并回写本项登记册。合成样本只在临时目录，不进入真实参考库。

`bootstrap.py` 将已核实官方218的1646卡和官方217的3张局部历史样本导入历史；两者差异不代表完整217→218更新。已有原始来源文件仍保留。`data/provenance/consumer.json` 显式绑定218，新增快照不会切换推荐。消费者逐卡核对完整 node、卡池与规则版本，任一不符拒绝推荐。

更新流程：保存新官方采集及核实证据 → capture → diff → 检查模式/规则/ID映射及效果变化 → 完成依赖模块与固定版本代码迁移 → 重新运行原有验收 → 显式更改 consumer 绑定。当前推荐代码仍固定218，不支持仅切换一个指针升级，也不自动抓取未来版本。参考来源登记不证明来源内容真实，样本自报和模型输出的语义质量仍需后续人工/实战工作项验证。

推荐结果与模型上下文包含 provenance、快照、来源、排除理由；当前参考数据0条，依据为 cards_and_rules_only，environment_strength=unknown，measured_win_rate=null。系统提示禁止虚构环境强度或将曲线评分当胜率；程序不声称已经验证模型文本的语义合规。

回滚：移除 engine.py 中本项 store 导入、release_id/快照一致性检查、provenance 字段与追加提示；build.py 移除 store 导入、provenance 赋值，并将 _construct 恢复为 construct、移除包装函数。先回退消费者代码，再归档新增 tools/provenance 和 data/provenance；原始官方库/规则不改。登记册仅恢复 artifacts/item-0014/register-before.json 对应0014行，不回退整张登记册，不覆盖其他会话更新。保留验收记录作为历史。
