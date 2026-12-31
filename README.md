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
| [Windows 定时任务部署](docs/deployment/windows.md) | Windows 计划任务 / 桌面面板部署：Python 路径、随机分钟、开机执行、验证与运行条件 |
| [GitHub Actions 定时任务部署](docs/deployment/github-actions.md) | `.github/workflows/daily.yml` 的触发方式、执行流程、环境变量、Secrets 配置、通知启用和排查说明 |

## 目录结构

```text
lynkco-daily/
├── lynkco_auto.py              # 自动化入口（通知、日志、随机延迟）
├── lynkco_daily.py             # 签到、分享、账号状态核心逻辑
├── lynkco_gui.py               # Windows 桌面配置面板
├── docs/
│   ├── capture-config.md       # iOS / Android Stream 抓包与签名配置说明
│   ├── commands.md             # 常用命令速查
│   └── deployment/
│       ├── windows.md          # Windows 定时任务部署
│       └── github-actions.md   # GitHub Actions 定时任务部署
└── .github/workflows/
    ├── daily.yml               # 每日定时任务 workflow
    └── package.yml             # Windows 安装包构建 workflow
```

## 功能

- 自动刷新 `access token`
- 每日签到（适配 App 4.3.3 原生签名接口）
- 自动获取社区文章并执行分享任务
- 读取连续签到天数、补签卡、积分、能量体
- 支持 PushPlus、Server 酱、Bark、通用 Webhook
- 支持 SMTP 邮件通知（默认适配 126 邮箱）
- 支持桌面配置面板，配置、运行、定时开关都可以本地填写
- 支持 Windows 计划任务、随机分钟触发、开机登录后执行
- 支持签到后分享前随机等待
- 支持 GitHub Actions 每日定时执行（`workflow_dispatch` 可手动触发）
- GitHub Actions 可构建 Windows `.exe`

## 界面预览

> 以下截图为演示数据，已使用占位账号、占位 token 和示例数值，不包含真实隐私信息。

![概览](docs/images/ui-overview.png)

| 账号配置 | 通知配置 |
| --- | --- |
| ![账号配置](docs/images/ui-account.png) | ![通知配置](docs/images/ui-notify.png) |

| 定时部署 | 运行日志 |
| --- | --- |
| ![定时部署](docs/images/ui-automation.png) | ![运行日志](docs/images/ui-logs.png) |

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

推荐使用 Python 3.11（与 GitHub Actions 运行环境一致），可以用 conda 创建独立环境：

```bash
conda create -n lynkco-daily python=3.11 -y
conda activate lynkco-daily
python --version
```

安装依赖：

```bash
pip install -r requirements.txt
```

日常签到和分享脚本只使用 Python 标准库。桌面配置面板使用 `customtkinter` 和 `Pillow`。

如果只打算使用 GitHub Actions 部署，可以跳过本地 `.env` / `lynkco_private.py` 配置，直接查看 [GitHub Actions 定时任务部署](docs/deployment/github-actions.md)。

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
| `LYNKCO_SHARE_DELAY_RANDOM_SECONDS` | 否 | 分享前额外随机等待秒数；填 `60` 时实际等待 `60~120` 秒，`0` 关闭 |
| `LYNKCO_SCHEDULE_TIME` | 否 | 图形界面安装定时任务时使用，默认 `10:00` |
| `LYNKCO_RANDOM_DELAY_MINUTES` | 否 | 定时任务随机延迟上限（分钟）；写 `N` 表示触发后在 0~N 分钟内随机（含秒级随机，最大 N×60-1 秒），`0` 关闭；默认示例 `60`，可在 GUI 的「定时部署」或 GitHub 仓库 Variables 中修改 |
| `LYNKCO_AUTO_TIMEOUT` | 否 | 单次任务超时秒数，代码默认 `180`；开启随机分享延迟时建议设为 `360`（示例配置为 `360`） |
| `LYNKCO_HTTP_TIMEOUT` / `LYNKCO_HTTP_RETRIES` | 否 | 接口超时秒数 / 重试次数，默认 `15` / `3` |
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

邮件通知（以 126 邮箱为例，密码填 126 邮箱设置里生成的 **SMTP 授权码**，不是登录密码）：

```env
LYNKCO_EMAIL_HOST=smtp.126.com
LYNKCO_EMAIL_PORT=465
LYNKCO_EMAIL_SSL=1
LYNKCO_EMAIL_USERNAME=你的账号@126.com
LYNKCO_EMAIL_PASSWORD=SMTP授权码
LYNKCO_EMAIL_FROM=
LYNKCO_EMAIL_TO=收件人邮箱
```

`LYNKCO_EMAIL_FROM` 留空时使用发件账号；`LYNKCO_EMAIL_TO` 多个收件人用英文逗号分隔，留空则发给自己。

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

## 部署

项目提供两种定时部署方式，按需二选一，不要同时启用（同一个 `refreshToken` 并发刷新可能异常）：

| 部署方式 | 适用场景 | 说明 |
| --- | --- | --- |
| [Windows 定时任务](docs/deployment/windows.md) | 电脑白天通常开机 | 使用 Windows 计划任务 + 桌面配置面板，支持随机分钟、开机登录后执行 |
| [GitHub Actions 定时任务](docs/deployment/github-actions.md) | 不想依赖本机开机状态 | 云端 runner 每天 UTC 02:00（北京时间 10:00）执行，需要配置 7 个 Secrets |

### Windows 定时任务

管理员身份运行桌面配置面板：

```powershell
python .\lynkco_gui.py
```

在「自动化」页设置：

- 每日定时执行：默认每天 `10:00`
- 随机分钟执行：整点触发后在 0~59 分钟内随机执行（含秒级随机）
- 开机登录后执行一次：补偿关机错过的任务
- Python 路径：填写 conda 环境下 `python.exe` 的完整路径

完整步骤、PowerShell 创建命令、验证与排查见 [Windows 定时任务部署](docs/deployment/windows.md)。

### GitHub Actions 定时任务

工作流位于 `.github/workflows/daily.yml`，需要在仓库 `Settings → Secrets and variables → Actions` 配置：

```text
LYNKCO_REFRESH_TOKEN
LYNKCO_DEVICE_ID
LYNKCO_APP_CODE
LYNKCO_CA_KEY
LYNKCO_CA_SECRET
LYNKCO_NATIVE_CA_KEY
LYNKCO_NATIVE_CA_SECRET
```

配置完成后到 `Actions → Lynkco Daily → Run workflow` 手动验证一次。完整说明、环境变量、通知启用和排查见 [GitHub Actions 定时任务部署](docs/deployment/github-actions.md)。

## License

MIT
