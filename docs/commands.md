# 常用命令

以下命令以 **Windows PowerShell** 为例。使用前先按本机环境修改顶部的两个变量，其余命令可直接复制执行：

```powershell
$ProjectDir = "C:\Path\To\lynkco-daily"
$Python = "C:\Path\To\conda\envs\lynkco-daily\python.exe"
```

如果已经 `conda activate` 并 `cd` 到项目目录，也可以把 `$Python` 设为 `"python"`。

## 定时任务管理

| 用途 | 命令 | 权限 |
| --- | --- | --- |
| 创建或更新每日任务（推荐） | `Register-ScheduledTask -TaskName 'LynkcoDaily' -Action $action -Trigger $trigger -Settings $settings -Force`（先执行下方完整块） | 管理员 |
| 删除任务 | `schtasks /Delete /TN "LynkcoDaily" /F` | 管理员 |
| 立即触发一次（后台，会随机延迟） | `schtasks /Run /TN "LynkcoDaily"` | 普通 |
| 停止正在运行的任务 | `schtasks /End /TN "LynkcoDaily"` | 普通 / 管理员 |
| 查询任务详情（推荐） | `schtasks /Query /TN "LynkcoDaily" /V /FO LIST` | 普通 |
| 查询简要信息 | `schtasks /Query /TN "LynkcoDaily" /FO LIST` | 普通 |
| 查询所有领克任务 | `schtasks /Query \| findstr /I lynkco` | 普通 |
| 查询开机启动任务 | `schtasks /Query /TN "LynkcoDailyStartup" /V /FO LIST` | 普通 |

创建 / 更新用的完整管理员 PowerShell 块：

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

作用：每天 `10:00` 触发，带 `--scheduled`（按 `.env` 的 `LYNKCO_RANDOM_DELAY_MINUTES` 随机延迟），使用指定 Python，允许电池模式运行。

## 手动运行与排查

```powershell
$ProjectDir = "C:\Path\To\lynkco-daily"
$Python = "C:\Path\To\conda\envs\lynkco-daily\python.exe"

# 进入项目目录
Set-Location $ProjectDir

# 立即完整执行（签到 + 分享）
& $Python "$ProjectDir\lynkco_auto.py"

# 定时任务模式（带随机延迟）
& $Python "$ProjectDir\lynkco_auto.py" --scheduled

# 只查账号状态
& $Python "$ProjectDir\lynkco_auto.py" --status-only

# 看原始 JSON 输出
& $Python "$ProjectDir\lynkco_auto.py" --raw-output

# 后台隐藏运行一次
Start-Process `
  -FilePath $Python `
  -ArgumentList ('"{0}\lynkco_auto.py"' -f $ProjectDir), '--scheduled' `
  -WorkingDirectory $ProjectDir `
  -WindowStyle Hidden
```

查看日志：

```powershell
# 今日日志最后 80 行
Get-Content "$ProjectDir\logs\$(Get-Date -Format yyyy-MM-dd).log" -Tail 80

# 实时跟踪
Get-Content "$ProjectDir\logs\$(Get-Date -Format yyyy-MM-dd).log" -Wait -Tail 40
```

如果使用 conda 环境，也可以直接：

```powershell
conda activate lynkco-daily
cd C:\Path\To\lynkco-daily
python .\lynkco_auto.py --status-only
```

## GitHub Actions 定时任务

采用「公开代码仓库 + 私有运行仓库」方案：私有仓库（例如 `lynkco-daily-runner`）只放 `.github/workflows/daily.yml`，每次运行自动 clone 公开仓库最新代码；Secrets 只填在私有仓库中，执行日志不公开。

- 手动触发：私有运行仓库页面 → **Actions** → **Lynkco Daily Runner** → **Run workflow**
- 默认定时：每天 UTC `02:00`（北京时间 `10:00`）
- 需要配置的 Secrets（私有运行仓库的 `Settings → Secrets and variables → Actions`）：

```text
LYNKCO_REFRESH_TOKEN
LYNKCO_DEVICE_ID
LYNKCO_APP_CODE
LYNKCO_CA_KEY
LYNKCO_CA_SECRET
LYNKCO_NATIVE_CA_KEY
LYNKCO_NATIVE_CA_SECRET
```

详细说明见 [GitHub Actions 定时任务部署](deployment/github-actions.md)。

## 关键配置（`.env`）

| 配置项 | 示例值 | 作用 |
| --- | --- | --- |
| `LYNKCO_SCHEDULE_TIME` | `10:00` | 本地计划任务触发时间 |
| `LYNKCO_RANDOM_DELAY_MINUTES` | `60` | 触发后随机延迟 0–59 分钟；`0` 关闭 |
| `LYNKCO_SHARE_DELAY_SECONDS` | `60` | 签到后分享前的基准等待秒数 |
| `LYNKCO_SHARE_DELAY_RANDOM_SECONDS` | `120` | 额外随机等待 0–119 秒（合计 60–179 秒）；`0` 关闭 |
| `LYNKCO_AUTO_TIMEOUT` | `360` | 单次任务超时秒数 |
| `PYTHON_EXE` | `C:\Path\To\conda\envs\lynkco-daily\python.exe` | GUI 创建计划任务时使用的 Python 路径 |

注意：

- 修改 `.env` 不需要重建本地定时任务；修改触发时间或随机分钟开关才需要重新执行创建命令。
- 本地计划任务和 GitHub Actions 建议只保留一个，避免同一个 `refreshToken` 并发刷新。
