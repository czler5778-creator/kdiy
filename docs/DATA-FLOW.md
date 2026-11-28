# KDIY 核心数据链与更新影响（生成）

> 由 `python -X utf8 tools/mechanics/data_impact.py --write` 生成；权威、路径和完整 40 类资产仍以 [数据目录](DATA-CATALOG.md) 为准。本图只列有明确来源绑定的核心链，不声称覆盖所有间接依赖。

```mermaid
flowchart LR
  provenance_release["provenance-release"] --> official_db["official-db"]
  provenance_release["provenance-release"] --> profile["profile"]
  provenance_release["provenance-release"] --> official_context["official-context"]
  official_db["official-db"] --> library["library"]
  official_db["official-db"] --> card_semantics["card-semantics"]
  official_db["official-db"] --> version_bundle["version-bundle"]
  profile["profile"] --> version_bundle["version-bundle"]
  official_context["official-context"] --> version_bundle["version-bundle"]
  library["library"] --> derived_relations["derived-relations"]
  library["library"] --> ckb["ckb"]
  library["library"] --> version_bundle["version-bundle"]
  card_semantics["card-semantics"] --> ckb["ckb"]
  card_semantics["card-semantics"] --> version_bundle["version-bundle"]
  ckb["ckb"] --> version_bundle["version-bundle"]
  rulings["rulings"] --> version_bundle["version-bundle"]
```

## 变更后如何查影响

运行 `python -X utf8 tools/mechanics/data_impact.py --changed <目录条目>`。例如 `official-db` 会列出机制库、逐卡语义、CKB 与版本包；先按各条目的再生成命令构建，再由 `tools/card_data/staged_release.py stage` 在隔离根里生成并校验全部必需层，最后 `publish` 原子发布唯一的现役激活指针（`data/provenance/active.json`），用 `version_bundle.py --check` 复核。

## 关键界限

- `battle-feedback` 是玩家报告，直接关联学习案例修订；它不改写官方卡池和机制库。
- 版本包由 `consumer.json`、官方库、规则档、机制库、语义和 CKB 元数据互相核对后生成；有激活指针时全部消费入口读该 generation，没有指针时读仓库物理层。`stage` 期间不写现役层、不切指针；`publish` 只替换指针，旧层与旧 generation 原样保留 ⇒ 回滚是再改一次指针。
- 生成文件与程序门禁只能证明声明范围内的一致性；推荐质量仍需人工评价和实战反馈。
