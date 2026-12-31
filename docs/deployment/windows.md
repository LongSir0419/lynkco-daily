# Windows 定时任务部署

本文说明如何在 Windows 上通过计划任务自动执行每日签到和分享。另一种方式是 [GitHub Actions 定时任务部署](github-actions.md)，两者建议只选一个，避免同一个 `refreshToken` 并发刷新。

## 前置条件

先完成 [README 的快速开始](../../README.md#快速开始)：

- 已克隆仓库并安装依赖
- 已创建 `.env` 并填写 `LYNKCO_REFRESH_TOKEN`、`LYNKCO_DEVICE_ID` 等
- 已创建 `lynkco_private.py` 并填写 5 个签名配置
- 已用 `python .\lynkco_auto.py --status-only` 验证配置可用

## 方式一：桌面配置面板（推荐）

以管理员身份运行 GUI（创建/修改计划任务需要管理员权限）：

```powershell
python .\lynkco_gui.py
```

需要时可通过 PowerShell 提权启动：

```powershell
Start-Process python -ArgumentList '.\lynkco_gui.py' -Verb RunAs
```

### 1. 设置 Python 路径

在配置页的「Python 路径」填写 conda 环境中 `python.exe` 的完整路径，例如：

```text
C:\Path\To\conda\envs\lynkco-daily\python.exe
```

避免填写只写 `python`，否则计划任务环境可能解析到其他 Python。

### 2. 设置自动化

进入「自动化」页：

- **每日定时执行**：开启后按选定时间创建 Windows 计划任务，默认每天 `10:00`
- **随机分钟执行**：开启后按整点触发，实际执行时间在 0~59 分钟内随机（含秒级随机）；关闭后按指定分钟执行
- **开机登录后执行一次**：登录 Windows 后自动执行一次，用于补偿关机/断电错过的每日任务

开启随机分钟时，计划任务触发时间会写成 `HH:00`，脚本参数追加 `--scheduled`，由脚本按 `.env` 中的 `LYNKCO_RANDOM_DELAY_MINUTES` 随机等待。

修改触发时间或随机分钟开关后，需要关闭再重新打开「每日定时执行」让计划任务生效。

计划任务最终执行的命令类似：

```text
"C:\Path\To\conda\envs\lynkco-daily\python.exe" "C:\Path\To\lynkco-daily\lynkco_auto.py" --scheduled
```

## 方式二：PowerShell 手动创建

管理员 PowerShell 执行：

```powershell
$ProjectDir = "C:\Path\To\lynkco-daily"
$Python = "C:\Path\To\conda\envs\lynkco-daily\python.exe"

$action = New-ScheduledTaskAction `
  -Execute $Python `
  -Argument ('"{0}\lynkco_auto.py" --scheduled' -f $ProjectDir) `
  -WorkingDirectory $ProjectDir
$trigger = New-ScheduledTaskTrigger -Daily -At 10:00
$settings = New-ScheduledTaskSettingsSet `
  -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries

Register-ScheduledTask `
  -TaskName 'LynkcoDaily' `
  -Action $action `
  -Trigger $trigger `
  -Settings $settings `
  -Force
```

更多命令见 [常用命令速查](../commands.md)。

## 验证部署

查询计划任务：

```powershell
schtasks /Query /TN "LynkcoDaily" /V /FO LIST
```

重点看：

- 「要运行的任务」是否指向 conda 环境的 `python.exe` 和 `lynkco_auto.py --scheduled`
- 「起始于」是否为项目目录
- 「计划类型」是否为每天、开始时间是否正确
- 「下次运行时间」和「计划任务状态」

手动触发一次后台运行：

```powershell
schtasks /Run /TN "LynkcoDaily"
```

注意：因为带 `--scheduled`，触发后会随机等待 0~59 分钟才真正执行，期间「模式」显示正在运行是正常的；执行完成后看日志：

```powershell
Get-Content .\logs\$(Get-Date -Format yyyy-MM-dd).log -Tail 80
```

只想立即验证脚本本身（不经过随机等待）：

```powershell
& "C:\Path\To\conda\envs\lynkco-daily\python.exe" .\lynkco_auto.py
```

## 运行条件与注意事项

- **锁屏**：可以正常运行（用户仍处于登录状态）
- **睡眠 / 休眠 / 关机 / 注销**：不会执行，默认也不会自动补跑
- 需要尽量可靠时，可在任务计划程序中开启任务的「唤醒计算机运行此任务」和「如果错过计划开始时间，尽快运行任务」；同时确认电源计划允许唤醒定时器
- 电源管理建议允许电池模式启动，且切换电池时不停止任务
- 如需调整随机分享延迟，在 `.env` 中设置 `LYNKCO_SHARE_DELAY_RANDOM_SECONDS` 和 `LYNKCO_AUTO_TIMEOUT`
- 修改 `.env` 不需要重建计划任务；只有修改触发时间或随机分钟开关才需要重建

## 修改或关闭

- 在管理员 GUI 的「自动化」页关闭「每日定时执行」
- 或管理员 PowerShell 删除任务：

```powershell
schtasks /Delete /TN "LynkcoDaily" /F
```
