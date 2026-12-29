# GitHub Actions 定时任务说明

GitHub Actions 采用「公开代码仓库 + 私有运行仓库」的拆分方式：

- 当前公开仓库只存放代码，不保存 Secrets，也不运行每日定时任务，日志不会公开账号数据
- 私有运行仓库（例如 `lynkco-daily-runner`）只放一个 workflow 文件，Secrets 填在私有仓库里
- 私有仓库每次运行自动 `git clone` 公开仓库最新的 `main` 代码，不需要手动同步
- 定时执行日志只在私有仓库中可见，只有自己能看到

另一种方式是 [Windows 定时任务部署](windows.md)，两者建议只选一个，避免同一个 `refreshToken` 并发刷新。

## 一、创建私有运行仓库

1. 在 GitHub 新建一个 **Private** 仓库，例如 `lynkco-daily-runner`
2. 在仓库中添加 `.github/workflows/daily.yml`，内容如下（如果公开仓库改名/换账号，同步修改 clone 地址）：

```yaml
name: Lynkco Daily Runner

on:
  schedule:
    # UTC 02:00 = 北京时间 10:00；实际触发可能延迟几分钟
    - cron: "0 2 * * *"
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
    steps:
      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: "3.11"

      - name: Clone public code
        run: git clone --depth 1 https://github.com/LongSir0419/lynkco-daily.git app

      - name: Run daily task
        working-directory: app
        env:
          LYNKCO_REFRESH_TOKEN: ${{ secrets.LYNKCO_REFRESH_TOKEN }}
          LYNKCO_DEVICE_ID: ${{ secrets.LYNKCO_DEVICE_ID }}
          LYNKCO_DEVICE_TYPE: IOS
          LYNKCO_APP_VERSION: "4.3.3"
          LYNKCO_APP_CODE: ${{ secrets.LYNKCO_APP_CODE }}
          LYNKCO_CA_KEY: ${{ secrets.LYNKCO_CA_KEY }}
          LYNKCO_CA_SECRET: ${{ secrets.LYNKCO_CA_SECRET }}
          LYNKCO_NATIVE_CA_KEY: ${{ secrets.LYNKCO_NATIVE_CA_KEY }}
          LYNKCO_NATIVE_CA_SECRET: ${{ secrets.LYNKCO_NATIVE_CA_SECRET }}
          LYNKCO_LATEST_ARTICLE: "1"
          LYNKCO_LATEST_ARTICLE_LIMIT: "0"
          LYNKCO_NOTIFY: "0"
          LYNKCO_RANDOM_DELAY_MINUTES: "60"
          LYNKCO_SHARE_DELAY_SECONDS: "60"
          LYNKCO_SHARE_DELAY_RANDOM_SECONDS: "120"
          LYNKCO_AUTO_TIMEOUT: "360"
          LYNKCO_HTTP_TIMEOUT: "15"
          LYNKCO_HTTP_RETRIES: "3"
          PYTHONIOENCODING: utf-8
        run: python lynkco_auto.py --scheduled
```

## 二、配置 Secrets

在**私有运行仓库**的 `Settings → Secrets and variables → Actions` 中创建以下 Secret（名称必须完全一致）：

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

## 三、触发方式与执行行为

| 触发方式 | 配置 | 说明 |
| --- | --- | --- |
| 定时触发 | `cron: "0 2 * * *"` | UTC 02:00 = 北京时间 10:00，每天触发一次 |
| 手动触发 | `workflow_dispatch` | 私有仓库页面 → **Actions** → **Lynkco Daily Runner** → **Run workflow** |

注意：GitHub 的 cron 不是精确到秒的调度器，实际开始时间通常会延迟几分钟到十几分钟；再加上脚本内的随机延迟，属于正常现象。

工作流最终运行：

```bash
python lynkco_auto.py --scheduled
```

关键环境变量：

| 变量 | 值 | 作用 |
| --- | --- | --- |
| `LYNKCO_RANDOM_DELAY_MINUTES` | `60` | 启动后在 0~59 分钟内随机等待再执行 |
| `LYNKCO_SHARE_DELAY_SECONDS` | `60` | 签到后分享前的基准等待秒数 |
| `LYNKCO_SHARE_DELAY_RANDOM_SECONDS` | `120` | 额外随机等待 0~119 秒（合计 60~179 秒） |
| `LYNKCO_AUTO_TIMEOUT` | `360` | 单次任务超时秒数 |
| `LYNKCO_LATEST_ARTICLE` | `1` | 自动选择社区最新文章分享 |
| `LYNKCO_LATEST_ARTICLE_LIMIT` | `0` | 直接使用信息流第一篇，速度最快 |
| `LYNKCO_NOTIFY` | `0` | 默认关闭通知，启用方法见下文 |
| `LYNKCO_DEVICE_TYPE` | `IOS` | 与抓包登录使用的设备类型保持一致 |
| `LYNKCO_APP_VERSION` | `4.3.3` | App 版本号 |
| `LYNKCO_HTTP_TIMEOUT` / `LYNKCO_HTTP_RETRIES` | `15` / `3` | 接口超时与重试次数 |

- `permissions: contents: read`：只授予读取权限，不需要写仓库。
- `concurrency`：同一时间只保留一个 `lynkco-daily` 任务，避免重复执行。
- `timeout-minutes: 90`：覆盖随机等待（最长约 59 分钟）+ 分享随机等待（最长约 3 分钟）+ 接口耗时。
- 步骤：
  1. `Set up Python`：安装 Python 3.11
  2. `Clone public code`：拉取公开仓库最新 `main` 代码到 `app/`
  3. `Run daily task`：注入私有仓库 Secrets 后执行 `python lynkco_auto.py --scheduled`

## 四、启用通知（可选）

工作流默认 `LYNKCO_NOTIFY: "0"`。需要推送结果时：

1. 在**私有运行仓库**的 Secrets 中添加对应的通知渠道变量，例如：
   - `LYNKCO_PUSHPLUS_TOKEN`
   - `LYNKCO_SERVERCHAN_SENDKEY`
   - `LYNKCO_BARK_URL`
   - `LYNKCO_NOTIFY_WEBHOOK`
2. 在 `.github/workflows/daily.yml` 的 `Run daily task` 步骤 `env` 中映射对应变量，例如：

```yaml
LYNKCO_PUSHPLUS_TOKEN: ${{ secrets.LYNKCO_PUSHPLUS_TOKEN }}
LYNKCO_NOTIFY: "1"
```

至少配置一个渠道，否则日志会提示通知发送失败，但签到流程本身不受影响。

## 五、查看运行结果与排查

- 查看运行记录：私有运行仓库页面 → **Actions** → **Lynkco Daily Runner**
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
| 提示 `missing LYNKCO_APP_CODE` / `Invalid Signature` | 对应 Secret 未填或值错误，检查私有仓库的 Secrets |
| 提示 `HTTP 403 Unauthorized Consumer` | 原生签名 key/secret 不匹配或接口路径变化，需要重新抓包/更新配置 |
| 提示 token 失效 | 重新登录 App 获取新的 `refreshToken`，更新 `LYNKCO_REFRESH_TOKEN` Secret |
| 定时没有触发 | 检查私有仓库 Actions 是否启用、是否被 GitHub 在 60 天无提交后自动停用、cron 是否被延迟 |
| 本地和 Actions 结果异常 | 不要同时运行本地计划任务和 Actions，避免同一个 `refreshToken` 并发刷新 |
| 拉取代码失败 | 确认公开代码仓库地址和可见性仍为 Public；公开仓库改名后要更新 clone 地址 |

## 六、安全说明

- **公开代码仓库不保存任何 Secrets，也没有每日定时 workflow**，不会产生公开的账号运行日志；公开仓库中只有 `package.yml` 构建 workflow。
- 私有运行仓库的日志只有仓库拥有者/协作者可见，但不要把 Secrets 明文打印出来。
- GitHub Secrets 加密保存，写入后无法读回明文；仓库管理员可通过修改 workflow 读取，只给可信的人写权限。
- 公开仓库更新代码后，私有运行仓库下次执行会自动拉取最新 `main`，不需要手动同步。
- 私有仓库免费账户有 2000 分钟/月 Actions 额度，本任务每天一次约 2~4 分钟，足够使用。
