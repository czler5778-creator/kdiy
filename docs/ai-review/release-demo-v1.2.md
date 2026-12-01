# DEMO V1.2 发布说明

日期：2026-12-01  
类型：**Demo 补丁版：DSH headless 回退**  
基线：DEMO V1.1（`625e74e`）

## 新增

`desktop/ai_bridge.py` 现在支持：

```text
backend: auto
有 KDIY/DEEPSEEK key → 现有 SDK 流式
无 key → DSH headless（复用 DSH 凭据 ref）
两者都不可用 → 明确错误
```

无 key 时读取：

```text
~/.dsh/.credentials.yaml 的 DEEPSEEK_API_KEY ref
```

只用于子进程环境，不写回 KDIY，不打印密钥。

## 边界

- headless 是整段返回，不是细粒度流式；
- 需要本机有可用的 DSH headless CLI；
- 当前 CLI 回退路径优先 `D:\DSHLL\resources\runtime\cli\bin\dsh.cmd`，可用 `KDIY_DSH_HEADLESS_CLI` 覆盖；
- 这只解决“复用 DSH 登录态”，不代表 DSH headless 在所有机器都可用。

## 验证

```text
v37：571 套件 / 5473 测试 / 0 skip
source_unchanged=True
gates 11/11 PASS
936.2s
```

手动：

```text
无 key，强制 headless → HEADLESS_A_OK
status: backend=auto, ai_ready=true, headless_ready=true, key_present=false
```

## 包

```text
dist/portable/kdiy-portable-20261201-demo-v1.2
1412 文件 / 54.2 MB
zip 12.2 MB
SHA-256 f4f190e4fa08e79a6e36ef171539bacd697d3c13bb396ebb19b90fd2659eb179
```

包内：

```text
SELFTEST OK (54 checks)
THEORY_CONSISTENCY PASS
REVIEW_READINESS_OK
DERIVED_CARDS_PASS
```
