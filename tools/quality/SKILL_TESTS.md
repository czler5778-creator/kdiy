# kards 项目专属 skill 测试

`test_skill_split.py` 自 `collab-system` 1.3.39 的本地改动归位（ITEM-0417，2026-10-29），
断言对象是**本项目** `.agents/skills` 的 40 套库，不是通用平台数据，因此不并入协作系统平台。

运行（项目根）：

```text
python -X utf8 tools/quality/test_skill_split.py --root "D:\项目\kards DIY"
```

负向自检：

```text
python -X utf8 tools/quality/test_skill_split.py --root "D:\项目\kards DIY" --negver
```

脚本默认从同目录相对的 `collab-system-1366/platform`（或旧 `collab-system/platform`）导入平台
`core`/`skill_ops`；如安装目录改名，请同步修改文件头 `_PROGRAM`。
