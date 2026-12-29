### 定时任务管理

| 用途 | 命令 | 权限 |
|---|---|---|
| 创建或更新每日任务（推荐） | `Register-ScheduledTask -TaskName 'LynkcoDaily' -Action $action -Trigger $trigger -Settings $settings -Force`（前面先定义 `$action/$trigger/$settings`，见下方完整块） | 管理员 |
| 删除任务 | `schtasks /Delete /TN "LynkcoDaily" /F` | 管理员 |
| 立即触发一次（后台，会随机延迟） | `schtasks /Run /TN "LynkcoDaily"` | 普通 |
| 停止正在运行的任务 | `schtasks /End /TN "LynkcoDaily"` | 普通/管理员 |
| 查询任务详情（推荐） | `schtasks /Query /TN "LynkcoDaily" /V /FO LIST` | 普通 |
| 查询简要信息 | `schtasks /Query /TN "LynkcoDaily" /FO LIST` | 普通 |
| 查询所有领克任务 | `schtasks /Query \| findstr /I lynkco` | 普通 |
| 查询开机启动任务 | `schtasks /Query /TN "LynkcoDailyStartup" /V /FO LIST` | 普通 |

创建/更新用的完整管理员 PowerShell 块：

```powershell
$action = New-ScheduledTaskAction -Execute 'D:\servers\anaconda\envs\lynkco-daily\python.exe' -Argument '"D:\PROJECT\Py\lynkco-daily\lynkco_auto.py" --scheduled' -WorkingDirectory 'D:\PROJECT\Py\lynkco-daily'
$trigger = New-ScheduledTaskTrigger -Daily -At 10:00
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'LynkcoDaily' -Action $action -Trigger $trigger -Settings $settings -Force
```

### 手动运行与排查

| 用途 | 命令 |
|---|---|
| 激活 conda 环境 | `conda activate lynkco-daily` |
| 进入项目目录 | `cd D:\PROJECT\Py\lynkco-daily` |
| 立即完整执行（签到+分享） | `& "D:\servers\anaconda\envs\lynkco-daily\python.exe" .\lynkco_auto.py` |
| 定时任务模式（带随机延迟） | `& "D:\servers\anaconda\envs\lynkco-daily\python.exe" .\lynkco_auto.py --scheduled` |
| 只查账号状态 | `& "D:\servers\anaconda\envs\lynkco-daily\python.exe" .\lynkco_auto.py --status-only` |
| 看原始 JSON 输出 | `& "D:\servers\anaconda\envs\lynkco-daily\python.exe" .\lynkco_auto.py --raw-output` |
| 后台隐藏运行一次 | `Start-Process -FilePath "D:\servers\anaconda\envs\lynkco-daily\python.exe" -ArgumentList '"D:\PROJECT\Py\lynkco-daily\lynkco_auto.py"','--scheduled' -WorkingDirectory "D:\PROJECT\Py\lynkco-daily" -WindowStyle Hidden` |
| 查看今日日志 | `Get-Content .\logs\$(Get-Date -Format yyyy-MM-dd).log -Tail 80` |
| 实时跟踪日志 | `Get-Content .\logs\$(Get-Date -Format yyyy-MM-dd).log -Wait -Tail 40` |

### 关键配置（`.env`）

| 配置项 | 当前值 | 作用 |
|---|---|---|
| `LYNKCO_SCHEDULE_TIME` | `10:00` | 计划任务触发时间 |
| `LYNKCO_RANDOM_DELAY_MINUTES` | `60` | 触发后随机延迟 0–59 分钟 |
| `LYNKCO_SHARE_DELAY_SECONDS` | `60` | 签到后分享前的基准等待秒数 |
| `LYNKCO_SHARE_DELAY_RANDOM_SECONDS` | `120` | 额外随机等待 0–119 秒（合计 60–179 秒） |
| `LYNKCO_AUTO_TIMEOUT` | `360` | 单次任务超时秒数 |
| `PYTHON_EXE` | `D:\servers\anaconda\envs\lynkco-daily\python.exe` | GUI 重建定时任务时使用的 Python 完整路径 |

注意：改 `.env` 不需要重建定时任务；改触发时间/随机分钟开关才需要重新执行创建命令。