# GitHub Actions 定时任务说明

对应工作流文件：`.github/workflows/daily.yml`

另一种方式是 [Windows 定时任务部署](windows.md)，两者建议只选一个，避免同一个 `refreshToken` 并发刷新。

该工作流用于在 GitHub 托管 runner（`ubuntu-latest`）上每天自动执行领克签到和分享任务，不需要本地电脑开机。

## 触发方式

| 触发方式 | 配置 | 说明 |
| --- | --- | --- |
| 定时触发 | `cron: "0 2 * * *"` | UTC 02:00 = 北京时间 10:00，每天触发一次 |
| 手动触发 | `workflow_dispatch` | 仓库页面 → **Actions** → **Lynkco Daily** → **Run workflow** |

注意：GitHub 的 cron 不是精确到秒的调度器，实际开始时间通常会延迟几分钟到十几分钟；再加上脚本内的随机延迟，属于正常现象。

## 工作流结构

```yaml
name: Lynkco Daily

on:
  schedule:
    - cron: "0 2 * * *"   # UTC 02:00 = 北京时间 10:00
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: lynkco-daily
  cancel-in-progress: false

jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 90
```

- `permissions: contents: read`：只读取仓库代码，不授予写权限。
- `concurrency`：同一时间只保留一个 `lynkco-daily` 任务，避免重复执行。
- `timeout-minutes: 240`：可覆盖较大的随机等待上限 + 分享随机等待 + 接口耗时。
- 步骤：
  1. `Checkout`：拉取仓库代码
  2. `Set up Python`：安装 Python 3.11
  3. `Run daily task`：注入环境变量后执行 `python lynkco_auto.py --scheduled`

## 执行行为

工作流最终运行：

```bash
python lynkco_auto.py --scheduled
```

关键环境变量：

| 变量 | 值 | 作用 |
| --- | --- | --- |
| `LYNKCO_RANDOM_DELAY_MINUTES` | `60`（可由仓库 Variable 覆盖） | 启动后在 0~N 分钟内随机等待（含秒级随机，最大 N×60-1 秒）再执行 |
| `LYNKCO_SHARE_DELAY_SECONDS` | `60`（可由仓库 Variable 覆盖） | 签到后分享前的基准等待秒数 |
| `LYNKCO_SHARE_DELAY_RANDOM_SECONDS` | `60`（可由仓库 Variable 覆盖） | 额外随机等待 0~60 秒（合计 60~120 秒） |
| `LYNKCO_AUTO_TIMEOUT` | `360` | 单次任务超时秒数 |
| `LYNKCO_LATEST_ARTICLE` | `1` | 自动选择社区最新文章分享 |
| `LYNKCO_LATEST_ARTICLE_LIMIT` | `0` | 直接使用信息流第一篇，速度最快 |
| `LYNKCO_NOTIFY` | `0` | 默认关闭通知，启用方法见下文 |
| `LYNKCO_DEVICE_TYPE` | `IOS` | 与抓包登录使用的设备类型保持一致 |
| `LYNKCO_APP_VERSION` | `4.3.3` | App 版本号 |
| `LYNKCO_HTTP_TIMEOUT` / `LYNKCO_HTTP_RETRIES` | `15` / `3` | 接口超时与重试次数 |

## 需要配置的 Secrets

在 GitHub 仓库的 `Settings → Secrets and variables → Actions` 中创建以下 Secret（名称必须完全一致）：

| Secret 名称 | 说明 |
| --- | --- |
| `LYNKCO_REFRESH_TOKEN` | 长期登录凭证，取自本地 `.env` |
| `LYNKCO_DEVICE_ID` | 设备 ID，取自本地 `.env` |
| `LYNKCO_APP_CODE` | H5 网关 AppCode |
| `LYNKCO_CA_KEY` | H5 网关签名 key |
| `LYNKCO_CA_SECRET` | H5 网关签名 secret |
| `LYNKCO_NATIVE_CA_KEY` | 4.3.3 原生签名 key |
| `LYNKCO_NATIVE_CA_SECRET` | 4.3.3 原生签名 secret |

后 5 项对应本地 `lynkco_private.py` 的 `SECRETS`，来源和验证方法见 [抓包获取配置与签名密钥说明](../capture-config.md)。不要把真实值写进 workflow 文件或提交到仓库。

## 启用通知（可选）

工作流默认 `LYNKCO_NOTIFY: "0"`。需要推送结果时：

1. 在仓库 Secrets 中添加对应的通知渠道变量，例如：
   - `LYNKCO_PUSHPLUS_TOKEN`
   - `LYNKCO_SERVERCHAN_SENDKEY`
   - `LYNKCO_BARK_URL`
   - `LYNKCO_NOTIFY_WEBHOOK`
   - 邮件（126 邮箱）：`LYNKCO_EMAIL_USERNAME`（完整 126 邮箱地址）、`LYNKCO_EMAIL_PASSWORD`（SMTP 授权码，不是登录密码）、`LYNKCO_EMAIL_TO`（收件人，多个用英文逗号分隔）
2. 在 `.github/workflows/daily.yml` 的 `Run daily task` 步骤 `env` 中映射对应变量，例如：

```yaml
LYNKCO_PUSHPLUS_TOKEN: ${{ secrets.LYNKCO_PUSHPLUS_TOKEN }}
LYNKCO_NOTIFY: "1"
```

邮件渠道映射示例：

```yaml
LYNKCO_EMAIL_USERNAME: ${{ secrets.LYNKCO_EMAIL_USERNAME }}
LYNKCO_EMAIL_PASSWORD: ${{ secrets.LYNKCO_EMAIL_PASSWORD }}
LYNKCO_EMAIL_TO: ${{ secrets.LYNKCO_EMAIL_TO }}
```

至少配置一个渠道，否则日志会提示通知发送失败，但签到流程本身不受影响。

> 延迟上限也可以在 `Settings → Secrets and variables → Actions → Variables` 中新建 Repository variable 覆盖：`LYNKCO_RANDOM_DELAY_MINUTES`、`LYNKCO_SHARE_DELAY_SECONDS`、`LYNKCO_SHARE_DELAY_RANDOM_SECONDS`；不设置时默认分别为 `60`、`60`、`60`。

## 查看运行结果与排查

- 查看运行记录：仓库页面 → **Actions** → **Lynkco Daily**
- 点进某次 Run，查看 `Run daily task` 步骤日志
- 日志成功时应包含 `[sign_in]`、`[sign_summary]`、`[account_summary]`、`[share_report]` 等 JSON 段，以及最终的“签到成功/今日已签到”摘要
- 任务开始后会先打印：

```text
定时任务随机延迟 X 分钟后执行...
```

这表示正在随机等待，不是在卡住。

常见问题：

| 现象 | 可能原因与处理 |
| --- | --- |
| 运行很久一直是 running | 处于 0~59 分钟随机延迟内，等待完成即可 |
| 提示 `missing LYNKCO_APP_CODE` / `Invalid Signature` | 对应 Secret 未填或值错误，检查 Secrets |
| 提示 `HTTP 403 Unauthorized Consumer` | 原生签名 key/secret 不匹配或接口路径变化，需要重新抓包/更新配置 |
| 提示 token 失效 | 重新登录 App 获取新的 `refreshToken`，更新 `LYNKCO_REFRESH_TOKEN` Secret |
| 定时没有触发 | 检查 Actions 是否启用、是否被 GitHub 在 60 天无提交后自动停用、cron 是否被延迟 |
| 本地和 Actions 结果异常 | 不要同时运行本地计划任务和 Actions，避免同一个 `refreshToken` 并发刷新 |

## 安全说明

- 公开仓库的 Actions 日志对所有人可见；日志会包含账号昵称、积分、能量等摘要信息，不要打印原始 token 或密钥。
- GitHub Secrets 加密保存，写入后无法读回明文；但仓库管理员可通过修改 workflow 读取，只给可信的人写权限。
- fork 发起的 PR 默认拿不到 Secrets，但仍建议不要在不信任的 PR 上运行带 Secrets 的 workflow。
- 如果仓库是公开仓库，连续 60 天没有提交时 GitHub 可能自动停用 schedule，需要在 Actions 页面重新启用。
