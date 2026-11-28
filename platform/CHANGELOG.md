# 变更日志（镜像指针）

本项目的**平台程序**安装在 `collab-system/platform/`，平台版本变更日志的原始文件是
[`collab-system/platform/CHANGELOG.md`](../collab-system/platform/CHANGELOG.md)。
`verify_version_line.py` 也是相对平台程序目录解析 `CHANGELOG.md`。

本文件只是一个**路径指针**，用于让工作项 `ITEM-0095` 验收条文里写的
`platform/CHANGELOG.md` 可解析（`items.pointers` 门禁：改动/引用必须能落地）。
它不重复记录任何版本节；版本节以 `collab-system/platform/CHANGELOG.md` 为唯一来源，
其中与 ITEM-0094／ITEM-0095 相关的版本节是：

- `## 1.3.39 · 2026-10-11 · 「你要做什么／你应该验证什么」两栏分工 ＋ 补充资料填写框（ITEM-0094／ITEM-0095）`

本项目的 `platform/` 目录存的是**项目数据**（`data.json`、`followups.json`、
`workpool-*.json`、`local/`），不是平台程序。
