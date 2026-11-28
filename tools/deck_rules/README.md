# 卡组规则与玩家约束校验

仅依赖 Python 标准库；纯本地校验，数据库只读。支持 `standard`（标准构筑/排位）和 `classic`（经典 PvP 队列），绑定已核实版本 `218 / v53 - Ring of fire`。输出 `valid`、`invalid` 或 `indeterminate`，包含错误码、JSON 路径、卡牌 ID、实际值和限制值。任何未知项不能返回 valid。

```powershell
$rulePython = 'C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
& $rulePython tools/deck_rules/build_profile.py --verify
& $rulePython tools/deck_rules/test_validator.py
& $rulePython tools/deck_rules/validate.py artifacts/item-0005/valid-standard.json --output artifacts/item-0005/example-result.json
```

命令行退出码：0 合法；1 明确违规；2 信息不足/不支持的版本或模式；3 文件、JSON 或配置错误。Python 调用 `validator.validate(payload)`，不修改输入，不合成卡牌，不消耗库存或万能牌。完整合法输入见 `artifacts/item-0005/valid-standard.json`，不支持直接输入卡组代码（ITEM-0004 尚未实现）。

输入契约：

```json
{
  "game_version": 218,
  "mode": "standard",
  "deck": {
    "main": "Germany", "ally": null, "hq": "Danzig",
    "cards": [{"card_id": "card_id_from_official_catalog", "count": 1}]
  },
  "original_deck": {"main": "Germany", "ally": null, "hq": "Danzig", "cards": []},
  "constraints": {
    "locked_cards": [], "max_replacements": 3,
    "inventory_policy": "craft", "inventory_complete": false,
    "inventory": {"card_id_from_official_catalog": 0},
    "wildcards": {"Standard": 4, "Limited": 3, "Special": 2, "Elite": 1}
  }
}
```

上面是字段示意，非合法39张样例。国家用官方 `shortName`（Germany、Britain、Soviet、USA、Japan、France、Italy、Poland、Finland、Anzac），主国必须具备 `allyOnly=false`；总部必须是该主国官方上下文中的 `hq`。总部隐含一张，不能放进普通卡数组，首版不区分总部外观。`ally=null` 允许纯主国构筑。

规则口径：

- 普通卡39张 + 总部1张；盟国最多12张；Standard/Limited/Special/Elite 各最多4/3/2/1。多行同ID先合并计数。
- 可构筑资格由官方列表 `showSpawnables=false` 核实：1,517 个可构筑ID、129 个被排除ID。不会仅因为属性中出现 `OnlySpawnable` 就拒绝可构筑卡。
- 流亡卡可使用原国家或流亡国家，与主国匹配优先计入主国，否则匹配盟国计入盟国。盟国槽位拒绝精英卡，依据官方构筑器实际检查。
- 标准模式拒绝预备卡；经典允许预备卡。官方帮助页说明经典入口仅在所选卡组有预备卡时显示，因此经典队列校验对没有预备卡的卡组返回 `CLASSIC_QUEUE_UNAVAILABLE`。这是队列适用性，不表示此卡组不能在其他允许全卡池的模式对战。
- `original_deck` 只做结构校验和差量计算，不要求其当前模式合法，允许修复包含预备卡等违规的原卡组；但它也必须有39张普通卡和正确总部。修改时固定主国/盟国/总部。
- 锁定ID要求新卡组保留原卡组同ID的全部副本，可以增加副本。不存在于原卡组的锁定ID拒绝。换卡量按副本计算：`max(移除副本总数, 加入副本总数)`；同长度合法卡组两者相等，不按不同卡名计数。锁定/换卡上限需要原卡组。
- 库存策略 `ignore`（默认，仅检查游戏规则；输出 skipped）、`owned_only`（只用已拥有牌）、`craft`（允许预算内合成）。提供库存或预算必须显式选择策略，不能静默忽略。
- 拥有数量为玩家提供的绝对副本数；不因为原卡组包含某牌就默认拥有。`inventory_complete=false` 时未列出ID为未知；只有用户明确提供完整库存（true）才把未列出ID视为0。
- 合成缺口为 `max(新卡组数量 - 已拥有数量, 0)`，不能回收移除卡来抵扣，也不把不同稀有度万能牌互相兑换。官方合成规则为一张对应稀有度万能牌合成一张卡。成本、拥有数或所需预算桶缺失均拒绝确认预算，绝不默认为0。原始 `can_create` 字段是卡牌效果能生成的其他卡列表，不是合成价格或合成权限，未用于预算计算。

来源及本地证据：官方 [Nations](https://support.kards.com/hc/en-us/articles/360026461872-Nations)、[Cards](https://support.kards.com/hc/en-us/articles/360026768151-Cards)、[Game Modes](https://support.kards.com/hc/en-us/articles/27800508740249-Game-Modes)、[Reserve Pool](https://support.kards.com/hc/en-us/articles/27801161099545-Reserve-Pool)、[Wildcards](https://support.kards.com/hc/en-us/articles/27799746557337-Wildcards-and-Creating-Cards)，以及官方构筑器公开源码与查询。页面、查询响应和哈希保存在 `artifacts/item-0005/sources`；规则数据与来源保存在 `data/rules/kards-v218.json`。`build_profile.py --verify` 会从证据重新计算配置并与已保存配置完全比较。

限制：这是采集时版本的本地规则判断，未调用客户端或服务器接受真实卡组，不验证代码可导入；不是实时自动同步服务。新版本必须重新核实数据和规则。ITEM-0003 的发布许可问题仍保留；本任务不更改其空推荐视图或宣称可用于公开上线。
