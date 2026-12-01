# DEMO V1.3 发布说明

日期：2026-12-02  
类型：**功能补丁：无 key 也能启动 AI（DSH headless）**

## 修复

`first_run.py` 现在会检测 DSH headless：

```text
有 key → 正常
无 key 但 DSH headless 可用 → 不弹 key 输入，直接标记 AI 可用
两者都没有 → 才提示配置 key
```

`--check` 新增：

```json
{"headless_ready": true, "ai_ready": true, "key_present": false}
```

## 验证

```text
包内 SELFTEST OK (54 checks)
first_run --check ok
ai_ready=true
headless_ready=true
key_present=false
```

## 包

```text
dist/portable/kdiy-portable-20261202-demo-v1.3
1412 文件 / 54.2 MB
zip 12.2 MB
SHA-256 bb4dba56608fbae5dd5f251d9cd567a9b82e7cd8b5a40e14c50aa194ae4e26b8
```

## 边界

- headless 仍依赖本机 DSH CLI；
- 整段返回，不是细粒度流式；
- 生产 Release 仍未发布。
