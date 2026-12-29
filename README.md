# lynkco-daily

领克 App 每日签到与分享自动化脚本。脚本会使用你自己的 `refreshToken` 和设备信息刷新登录态，然后执行签到、自动选择社区文章、完成分享上报，并把结果推送到你配置的通知渠道。

作者：LongSir0419

## 适合谁用

- 想每天自动签到、自动完成分享任务的个人用户。
- 想在 Windows 上通过计划任务、桌面配置面板或 GitHub Actions 管理定时执行的用户。
- 能自己准备 `refreshToken`、设备信息和签名配置的用户。

本项目不是领克官方项目。使用前请先阅读 [免责声明](DISCLAIMER.md)。

本脚本仅供学习交流使用，请勿用于商业用途。使用本脚本所造成的一切后果，与作者无关。请遵守相关法律法规，不得用于非法用途。

## 文档

| 文档 | 内容 |
| --- | --- |
| [抓包获取配置与签名密钥说明](docs/capture-config.md) | iOS / Android 使用 Stream 抓包（含 Fiddler 备选）、`.env` 字段对照、`lynkco_private.py` 5 个签名密钥的来源与验证方法、GitHub Actions Secrets 配置 |
| [常用命令速查](docs/commands.md) | Windows 计划任务创建/查询/启停/删除、手动运行与排查、日志查看、后台运行、GitHub Actions 手动触发和关键 `.env` 配置 |
| [GitHub Actions 定时任务说明](docs/github-actions.md) | `.github/workflows/daily.yml` 的触发方式、执行流程、环境变量、Secrets 配置、通知启用和排查说明 |

## 功能

- 自动刷新 `access token`
- 每日签到（适配 App 4.3.3 原生签名接口）
- 自动获取社区文章并执行分享任务
- 读取连续签到天数、补签卡、积分、能量体
- 支持 PushPlus、Server 酱、Bark、通用 Webhook
- 支持桌面配置面板，配置、运行、定时开关都可以本地填写
- 支持 Windows 计划任务、随机分钟触发、开机登录后执行
- 支持签到后分享前随机等待
- 支持 GitHub Actions 每日定时执行（`workflow_dispatch` 可手动触发）
- GitHub Actions 可构建 Windows `.exe`

## 安全提醒

`refreshToken` 和签名密钥等同于长期登录凭证，泄露后别人可能复用你的登录状态。请不要把下面这些内容上传到 GitHub、Issue、截图、日志或群聊：

- `.env`
- `lynkco_private.py`
- `lynkco_token.json`
- `lynkco_device.json`
- GitHub Actions Secrets 的明文值
- 手机号、验证码
- `token` / `refreshToken`
- `deviceId` / `hardwareDeviceId`
- 抓包原文

这些文件已经配置在 `.gitignore` 中。上传前建议自己再扫一遍：

```bash
git status --short
```

如果 `refreshToken` 已经泄露，请立即修改账号密码、退出已登录设备，并重新获取新的 `refreshToken`。

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/LongSir0419/lynkco-daily.git
cd lynkco-daily
```

### 2. 准备 Python

需要 Python 3.8 或更高版本，推荐使用独立的 conda 环境：

```bash
conda activate lynkco-daily
python --version
```

安装依赖：

```bash
pip install -r requirements.txt
```

日常签到和分享脚本只使用 Python 标准库。桌面配置面板使用 `customtkinter` 和 `Pillow`。

### 3. 准备配置文件

复制环境配置：

```powershell
Copy-Item .env.example .env
```

复制签名配置模板：

```powershell
Copy-Item lynkco_private.example.py lynkco_private.py
```

在 `lynkco_private.py` 的 `SECRETS` 中填写：

```python
SECRETS = {
    "LYNKCO_APP_CODE": "",
    "LYNKCO_CA_KEY": "",
    "LYNKCO_CA_SECRET": "",
    "LYNKCO_NATIVE_CA_KEY": "",
    "LYNKCO_NATIVE_CA_SECRET": "",
}
```

这些签名配置也可以通过同名环境变量提供，不要提交到 Git。

在 `.env` 中至少填写：

```env
LYNKCO_REFRESH_TOKEN=
LYNKCO_DEVICE_ID=
LYNKCO_DEVICE_TYPE=IOS
LYNKCO_APP_VERSION=4.3.3
```

`deviceId` 请保持和当前 App 登录设备一致，这样更不容易触发账号被其他设备挤下线。

推荐直接打开桌面配置面板填写：

```powershell
python .\lynkco_gui.py
```

不会获取字段的用户可参考：[抓包获取配置与签名密钥说明](docs/capture-config.md)。

### 4. 测试账号状态

```powershell
python .\lynkco_auto.py --status-only
```

看到连续签到、补签卡、积分、能量体等字段后，再执行每日任务：

```powershell
python .\lynkco_auto.py
```

默认执行内容是：

```bash
python lynkco_daily.py --latest-article
```

桌面配置面板里的“运行日志”默认显示和推送一致的用户文案，原始接口输出会保存到 `logs/YYYY-MM-DD.log`，排错时再查看。

## 常用命令

更多 Windows 计划任务、手动运行和排查命令见 [常用命令速查](docs/commands.md)。

查看脚本会选择哪篇文章：

```bash
python lynkco_daily.py --latest-article-only
```

签到并分享最新文章：

```bash
python lynkco_daily.py --latest-article
```

只签到，不分享：

```bash
python lynkco_daily.py --skip-share
```

只刷新 token：

```bash
python lynkco_daily.py --refresh-only
```

手动指定文章 ID：

```bash
python lynkco_daily.py --business-no 文章ID --first 文章
```

定时任务模式（按配置随机延迟后执行）：

```bash
python lynkco_auto.py --scheduled
```

把参数透传给自动化入口：

```bash
python lynkco_auto.py -- --latest-article --skip-share
```

## 配置说明

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `LYNKCO_REFRESH_TOKEN` | 是 | 长期登录凭证 |
| `LYNKCO_TOKEN` | 否 | access token，不用手填 |
| `LYNKCO_DEVICE_ID` | 是 | App 登录设备的 deviceId，保持和当前登录设备一致 |
| `LYNKCO_DEVICE_TYPE` | 是 | `IOS` 或 `ANDROID` |
| `LYNKCO_APP_VERSION` | 否 | 例如 `4.3.3` |
| `LYNKCO_ACCOUNT_NAME` | 否 | 推送里显示的名称；留空则使用接口返回名称 |
| `LYNKCO_LATEST_ARTICLE` | 否 | 默认 `1`，自动选文章 |
| `LYNKCO_LATEST_ARTICLE_LIMIT` | 否 | 默认 `0`，速度最快；填 `1/3/5` 会额外校验发布时间 |
| `LYNKCO_SHARE_DELAY_SECONDS` | 否 | 签到完成后等待再分享的基准秒数，默认 `60` |
| `LYNKCO_SHARE_DELAY_RANDOM_SECONDS` | 否 | 分享前额外随机等待秒数；填 `120` 时实际等待 `60~179` 秒，`0` 关闭 |
| `LYNKCO_SCHEDULE_TIME` | 否 | 图形界面安装定时任务时使用，默认 `10:00` |
| `LYNKCO_RANDOM_DELAY_MINUTES` | 否 | 定时任务随机延迟分钟数；`60` 表示整点触发后在 0~59 分钟内随机执行，`0` 关闭 |
| `LYNKCO_AUTO_TIMEOUT` | 否 | 单次任务超时秒数，默认 `180`；开启随机分享延迟时建议调到 `360` |
| `PYTHON_EXE` | 否 | 图形界面创建计划任务时使用的 Python 路径，建议填 conda 环境的完整路径 |

签名配置（建议放在 `lynkco_private.py`）：

| 变量 | 说明 |
| --- | --- |
| `LYNKCO_APP_CODE` | 网关 AppCode |
| `LYNKCO_CA_KEY` / `LYNKCO_CA_SECRET` | 读接口和刷新接口使用的 H5 网关签名密钥 |
| `LYNKCO_NATIVE_CA_KEY` / `LYNKCO_NATIVE_CA_SECRET` | 4.3.3 签到等写接口使用的 App 原生签名密钥 |

## 通知

推荐直接打开桌面配置面板，在“通知配置”页填写。填完以后点“测试通知”，不用等定时任务执行。

命令行测试通知：

```bash
python lynkco_auto.py --notify-test
```

开启通知：

```env
LYNKCO_NOTIFY=1
LYNKCO_NOTIFY_ON_SUCCESS=1
LYNKCO_NOTIFY_TITLE=领克每日任务
```

至少填写一个渠道，任选一个即可：

```env
# PushPlus：只填 token，不填完整 URL
LYNKCO_PUSHPLUS_TOKEN=

# Server 酱 Turbo：只填 SendKey
LYNKCO_SERVERCHAN_SENDKEY=

# Bark：填完整前缀，例如 https://api.day.app/你的Key
LYNKCO_BARK_URL=

# 自建 Webhook：接收 POST JSON，字段为 title/content/status
LYNKCO_NOTIFY_WEBHOOK=
```

推送内容示例：

```text
领克每日任务成功

你好，车友昵称

今天的领克任务已完成。

签到：今日已签到
分享：成功（预计 +5 积分）

连续签到：2 天
补签卡：1 张
当前积分：1888
当前能量体：1888
分享文章：6月榜单丨比阳光更耀眼的，是Co客社区的精彩
耗时：3.8s

今日一言：
「真正重要的东西，总是没有的人比拥有的人清楚。」
出处：银魂

作者：LongSir0419
```

一言默认使用：

```env
LYNKCO_HITOKOTO_URL=https://v1.hitokoto.cn/?encode=json&charset=utf-8
```

关闭一言：

```env
LYNKCO_HITOKOTO=0
```

## Windows 定时

打开桌面配置面板：

```powershell
python .\lynkco_gui.py
```

在“自动化”页按需设置：

- **每日定时执行**：每天按选定时间触发；Windows 使用计划任务，默认 `10:00`
- **随机分钟执行**：开启后按整点触发，实际执行时间在 0~59 分钟内随机；关闭后按指定分钟执行
- **开机登录后执行一次**：登录系统后自动跑一次，用于补偿电脑关机错过的每日任务
- **Python 路径**：建议填写 conda 环境中 `python.exe` 的完整路径，避免计划任务解析到其他 Python

创建或修改计划任务需要以管理员身份运行 GUI。计划任务会执行：

```text
"<Python 路径>" "<项目目录>\lynkco_auto.py" --scheduled
```

查询当前计划任务：

```powershell
schtasks /Query /TN "LynkcoDaily" /V /FO LIST
```

查看日志：

```powershell
Get-Content .\logs\$(Get-Date -Format yyyy-MM-dd).log -Tail 80
```

电脑锁屏时计划任务可以正常运行；睡眠、休眠、关机或注销时不会执行。

## GitHub Actions 定时

仓库内置了工作流 `.github/workflows/daily.yml`（详细说明见 [GitHub Actions 定时任务说明](docs/github-actions.md)）：

- 定时触发：每天 UTC `02:00`（北京时间 `10:00`），对应 cron `0 2 * * *`
- 手动触发：Actions 页面选择 **Lynkco Daily** → `Run workflow`
- 执行命令：`python lynkco_auto.py --scheduled`
- 随机等待：触发后 0~59 分钟随机执行；签到后分享前再随机等待 60~179 秒
- 任务超时：单次执行 `LYNKCO_AUTO_TIMEOUT=360`，job 超时 90 分钟
- 并发控制：同一时间只保留一个 `lynkco-daily` 任务

### 配置 Secrets

在仓库 `Settings → Secrets and variables → Actions` 中新增以下 Secret（名称必须一致）：

| Secret 名称 | 说明 |
| --- | --- |
| `LYNKCO_REFRESH_TOKEN` | 长期登录凭证，取自本地 `.env` |
| `LYNKCO_DEVICE_ID` | 设备 ID，取自本地 `.env` |
| `LYNKCO_APP_CODE` | H5 网关 AppCode |
| `LYNKCO_CA_KEY` | H5 网关签名 key |
| `LYNKCO_CA_SECRET` | H5 网关签名 secret |
| `LYNKCO_NATIVE_CA_KEY` | 4.3.3 原生签名 key |
| `LYNKCO_NATIVE_CA_SECRET` | 4.3.3 原生签名 secret |

后 5 项对应本地 `lynkco_private.py` 的 `SECRETS`，详见 [抓包获取配置与签名密钥说明](docs/capture-config.md)。工作流会把这些 Secrets 注入为环境变量，runner 上不需要 `.env` 和 `lynkco_private.py`。

### 启用通知（可选）

工作流默认 `LYNKCO_NOTIFY: "0"`。需要推送通知时：

1. 在 Secrets 中添加对应渠道的变量（例如 `LYNKCO_PUSHPLUS_TOKEN`、`LYNKCO_SERVERCHAN_SENDKEY`、`LYNKCO_BARK_URL`、`LYNKCO_NOTIFY_WEBHOOK`）。
2. 在 `.github/workflows/daily.yml` 的 `Run daily task` 步骤里把对应变量映射到 `env`，并将 `LYNKCO_NOTIFY` 改为 `"1"`。

### 注意事项

- 公开仓库的 Actions 运行日志对所有人可见，日志里会显示账号昵称、积分等信息；不要输出原始 token 或密钥。
- GitHub cron 可能延迟几分钟到十几分钟触发，叠加随机延迟属于正常现象。
- 公开仓库连续 60 天无提交时，GitHub 可能自动停用 schedule 触发器，需要到 Actions 页面重新启用。
- 如果同时使用本地 Windows 定时任务，请只保留一个，避免两边用同一个 `refreshToken` 同时刷新。

## License

MIT
