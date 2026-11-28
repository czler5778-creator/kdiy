# 显示器分辨率守护（2560x1440）

## 为什么需要
这台机器唯一/主要的显示器会被 **GameViewer（UU 远程）** 反复切回 1024x768：
远程会话建立时创建虚拟显示器（`\\.\DISPLAY9`）或恢复物理显示器（`\\.\DISPLAY5`）时，
分辨率掉到 1024x768，屏幕可用区域变小。手动改回 2560x1440 后几分钟内又会被改回去。

## 方案
常驻守护：每 2 秒检查一次主显示器，发现低于 1920x1080 就切回 2560x1440（该显示器支持的最高刷新率）。
- 低于 1920x1080 才处理：故意设置的 1080p 及以上不会被抢；
- 2 分钟内连续修正 5 次判定为"拉锯"，自动退避 60 秒，避免反复闪屏；
- 所有修正写入日志。

## 文件
| 文件 | 作用 |
| --- | --- |
| `display-lib.ps1` | Win32 显示模式读写（EnumDisplayDevices/EnumDisplaySettings/ChangeDisplaySettingsEx） |
| `watch-display.ps1` | 常驻守护循环（计划任务调用） |
| `fix-display.ps1` | 一次性修复，手动用 |

## 计划任务
- 任务名：`KardsDisplayGuard`
- 触发：登录时 + 每 5 分钟（进程退出或异常后会自动拉起；`MultipleInstances=IgnoreNew` 保证单实例）
- 日志：`%LOCALAPPDATA%\KardsDisplayGuard\display-guard.log`

手动执行一次：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File "D:\项目\kards DIY\tools\display\fix-display.ps1"
```

临时暂停守护（玩游戏想自己改分辨率时）：

```powershell
New-Item -ItemType File -Force (Join-Path $env:LOCALAPPDATA 'KardsDisplayGuard\paused')
```

恢复：

```powershell
Remove-Item (Join-Path $env:LOCALAPPDATA 'KardsDisplayGuard\paused')
```

彻底移除：

```powershell
Stop-ScheduledTask -TaskName KardsDisplayGuard
Unregister-ScheduledTask -TaskName KardsDisplayGuard -Confirm:$false
```

## 已验证（2026-10-27）
- 11:04:19 模拟掉到 1024x768：守护 2 秒内恢复 2560x1440@180Hz。
- 11:06:04 手动杀掉守护进程：下一轮计划任务 34 秒内自动拉起（pid=70048）。
- 11:07:06 GameViewer 虚拟显示器 `\\.\DISPLAY9` 被切到 1024x768：守护自动恢复 2560x1440@144。
- 11:07:47 显示拓扑切到 NVIDIA `\\.\DISPLAY1` 1024x768：守护自动恢复 2560x1440@60。
- 11:03:23–11:11:23 每 5 秒采样 96 次：仅 1 次采到 1024x768（切换瞬间），其余均为 2560x1440。
- 当前状态：主显示器 `\\.\DISPLAY5`（Intel / AOC Q27G40E）2560x1440@180Hz，守护单实例运行。

## 未验证 / 已知边界
- 重启后的登录触发未实测（本机重启会影响正在使用的人）；任务已注册且为登录触发，理论上重启后自动生效。
- 守护只处理"主显示器分辨率变小"；若 GameViewer 把主显示器直接移除（无显示器）则不处理。
- 若远程端持续强制 1024x768，会出现"被改小→2 秒内改回"的循环，日志会记录 flapping。
