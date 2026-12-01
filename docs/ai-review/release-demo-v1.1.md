# DEMO V1.1 发布说明

日期：2026-12-01  
类型：**Demo 补丁版**  
基线：DEMO V1（`de22a89`）

## 修复

启动器在中文 Windows 下执行：

```text
cmd /c mklink /J ...
```

原实现用 `text=True` 读取子进程输出，遇到 GBK 中文报：

```text
UnicodeDecodeError: 'utf-8' codec can't decode byte 0xcf
```

已改为按字节捕获，不再解码 mklink 输出。启动不再抛该异常。

## AI key

包内不包含 key；首次启动会提示输入，或设置：

```text
DEEPSEEK_API_KEY
```

或包根目录：

```text
ai_key.local.json
```

未配置时程序筛查仍可用，AI 评审不可用。

## 验证

```text
v36：571 套件 / 5473 测试 / 0 skip
source_unchanged=True
gates 11/11 PASS
870.5s
```

## 包

```text
dist/portable/kdiy-portable-20261201-demo-v1.1
1412 文件 / 54.2 MB
zip 12.2 MB
SHA-256 bf72ee57d04ab7b7d7c096a4a0cf3ab0cc27998dfff02ee674a0aa6171f78274
```

包内：

```text
SELFTEST OK (54 checks)
THEORY_CONSISTENCY PASS
REVIEW_READINESS_OK
DERIVED_CARDS_PASS
first_run --check ok（key_present=false，符合“密钥不随包”）
```

## 边界

与 DEMO V1 相同：G4 123 + 93（54 combined 写回已回滚），G3 幅度权重，情景假设未校准胜率。
