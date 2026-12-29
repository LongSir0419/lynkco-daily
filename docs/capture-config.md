# 抓包获取配置与签名密钥说明

本文用于说明如何抓取自己账号运行脚本所需的配置字段，以及签名配置（`lynkco_private.py` 中的 5 项）的来源和验证方式。不要抓取、保存或传播他人账号数据，也不要把真实密钥写入文档或提交到仓库。

## 一、手机抓包（iOS / Android 推荐使用 Stream）

### 1. 安装 Stream

在手机应用商店搜索「抓包」（Stream）并安装，iOS 和 Android 都可以使用。该 App 支持 HTTPS 抓包，并在记录详情里查看和导出请求与响应内容。

### 2. 安装并信任证书

首次打开 Stream 时按 App 内引导安装证书和 VPN 配置。

**iOS：**

1. 在 Stream 内点击「安装证书」/「HTTPS 证书」，按提示下载描述文件。
2. 打开 iPhone `设置`，在顶部或 `通用 → VPN 与设备管理` 中安装该描述文件。
3. 进入 `设置 → 通用 → 关于本机 → 证书信任设置`，打开 Stream 证书的「完全信任」开关。
4. 回到 Stream，按引导安装 VPN 描述文件并允许添加 VPN 配置。

**Android：**

1. 在 Stream 内点击「安装证书」，按提示下载证书文件。
2. 打开系统 `设置`，搜索「证书」或进入 `安全 → 加密与凭据 → 安装证书 → CA 证书`，选择 Stream 下载的证书并安装。
3. 部分 Android 版本/机型路径为 `设置 → 安全 → 更多安全设置 → 加密与凭据 → 安装证书`。
4. 回到 Stream，允许其创建 VPN 连接并开始抓包。

如果证书未安装或未信任，只能看到 CONNECT 隧道，看不到 HTTPS 明文。Android 7 以上部分 App 默认只信任系统证书，如果抓不到领克 App 的明文，需要按 Stream 的引导处理证书信任问题（部分机型需要 root 或使用支持抓包的环境），不要抓取他人数据。

### 3. 开始抓包

1. 打开 Stream，进入抓包页面，点击「开始抓包」。
2. 确认 VPN 已连接（状态栏出现 VPN 图标）。
3. 切换到领克 App，进行要抓取的操作：
   - 抓登录：退出账号 → 用验证码重新登录
   - 抓签到：进入签到页面或点击签到
4. 操作完成后回到 Stream，点击「停止抓包」。

### 4. 筛选请求

在 Stream 的记录列表里按域名或路径搜索：

```text
app-services.lynkco.com.cn
app-api-gw-toc.lynkco.com
```

登录接口搜索：

```text
/auth/login/mobileCodeLogin
```

签到接口搜索：

```text
/up/api/v1/user/sign
```

点击对应记录进入详情：

- 查看 **请求 URL**：找 `deviceId`、`deviceType`、`appVersion`
- 查看 **请求头（Headers）**：找 `X-Ca-Key`、`X-Ca-Signature-*` 等
- 查看 **请求体（Body）**：确认接口参数
- 查看 **响应（Response）**：找 `refreshToken`、`token` 等字段

### 5. 记录字段对应关系

#### `.env`

| 抓包来源 | 对应字段 |
| --- | --- |
| 登录请求 URL 参数 `deviceId` | `LYNKCO_DEVICE_ID` |
| 登录请求 URL 参数 `deviceType` | `LYNKCO_DEVICE_TYPE` |
| 登录请求 URL 参数 `appVersion` | `LYNKCO_APP_VERSION` |
| 登录响应 `data.centerTokenDto.refreshToken` | `LYNKCO_REFRESH_TOKEN` |

填入 `.env`：

```env
LYNKCO_DEVICE_ID=登录接口 URL 里的 deviceId
LYNKCO_DEVICE_TYPE=IOS 或 ANDROID
LYNKCO_APP_VERSION=登录接口 URL 里的 appVersion
LYNKCO_REFRESH_TOKEN=bearer...
```

可选昵称：

```env
LYNKCO_ACCOUNT_NAME=
```

不填时脚本会尽量从接口返回中读取。

#### 签到接口（用于确认原生签名）

当前 App 4.3.3 的签到写接口为：

```text
POST /up/api/v1/user/sign/upgrade/secured
Host: app-api-gw-toc.lynkco.com
```

部分版本路径为 `/up/api/v1/user/sign/upgrade`。在 Stream 里找到这条 `POST` 记录，重点看请求头：

```text
X-Ca-Key: ...
X-Ca-Nonce: ...
X-Ca-Signature-Method: HmacSHA256
X-Ca-Timestamp: ...
X-Ca-Version: 1
X-Ca-Signature-Headers: X-Ca-Key,X-Ca-Nonce,X-Ca-Signature-Method,X-Ca-Timestamp,X-Ca-Version,token
X-Ca-Signature: ...
token: bearer...
Date: ...
```

其中 `X-Ca-Key` 是 App 原生签名使用的 key（对应 `LYNKCO_NATIVE_CA_KEY`），可能随 App 版本轮换，以当前抓包为准。

### 6. 抓包结束后的清理

1. 在 Stream 中点击「停止抓包」。
2. 在手机 `设置 → VPN` 中关闭或删除 Stream 的 VPN 配置。
3. 如果不再使用抓包工具，可移除 Stream 的描述文件/证书并关闭证书信任。
4. 不要把抓包记录、截图、token、设备 ID 或签名配置发到群里或公开仓库。

## 二、电脑 Fiddler 抓包（备选）

不会使用 Stream 时，也可以用电脑 Fiddler 代理抓包：

1. 打开 Fiddler → `Tools → Options → HTTPS`，勾选 `Capture HTTPS CONNECTs`、`Decrypt HTTPS traffic` 并信任根证书。
2. `Tools → Options → Connections` 勾选 `Allow remote computers to connect`，确认端口默认 `8888`，重启 Fiddler。
3. 用 `ipconfig` 查看电脑局域网 IP，在手机 Wi-Fi 中配置手动 HTTP 代理为 `电脑IP:8888`。
4. 用手机浏览器访问 `http://电脑IP:8888` 下载并安装 Fiddler 证书；iOS 到 `设置 → 通用 → 关于本机 → 证书信任设置` 开启完全信任，Android 到系统证书设置中安装并信任 CA 证书。
5. 抓包完成后关闭手机代理和 Fiddler HTTPS 解密。

## 三、`lynkco_private.py` 中的 5 个签名配置怎么来

先复制模板：

```powershell
Copy-Item lynkco_private.example.py lynkco_private.py
```

模板结构：

```python
SECRETS = {
    "LYNKCO_APP_CODE": "",
    "LYNKCO_CA_KEY": "",
    "LYNKCO_CA_SECRET": "",
    "LYNKCO_NATIVE_CA_KEY": "",
    "LYNKCO_NATIVE_CA_SECRET": "",
}
```

这 5 项不是全部能从一次 HTTP 抓包中直接拿到，来源和验证方式如下。

### 1. `LYNKCO_APP_CODE`、`LYNKCO_CA_KEY`、`LYNKCO_CA_SECRET`

这组是 H5 / 旧版网关签名配置，用于刷新 token、读取账号状态、读取任务和积分等只读接口：

- `LYNKCO_CA_KEY`：旧版请求头里的 `X-Ca-Key`（和原生 `X-Ca-Key` 不是同一个消费者，权限互补）。
- `LYNKCO_APP_CODE`：旧版网关请求头 `Authorization: APPCODE ...` 中的值，或旧配置文件中带的 AppCode。
- `LYNKCO_CA_SECRET`：HmacSHA256 签名密钥，**不会出现在普通请求头或响应里**，无法从 `X-Ca-Signature` 反推。

获取方式（按推荐顺序）：

1. 如果之前用过旧配置或旧发布包，从旧的 `lynkco_private.py` / CI Secrets 读取。
2. 旧发布包（例如项目历史 Release 的 Windows 便携版）是用 PyInstaller 打包的，内置了 `lynkco_private` 模块：
   - 解压发布包里的 `LynkcoDaily.exe`，找到末尾的 PyInstaller cookie（`MEI\014\013\012\013\016`）；
   - 解析 CArchive 目录，取出 `PYZ.pyz`，解压后找到 `lynkco_private` 模块的代码对象；
   - 读取 `SECRETS` 字典的常量即可得到这 3 个值（只读取常量，不需要执行 exe）。
3. 确认 `LYNKCO_CA_KEY` 和 `LYNKCO_CA_SECRET` 是否匹配：用它们按规范计算一个只读接口的签名并请求，返回 200 即可；换错 key 会得到 `Invalid Signature`。

### 2. `LYNKCO_NATIVE_CA_KEY`

来自签到抓包请求头里的 `X-Ca-Key`。App 不同版本可能轮换该 key，以当前抓包为准。

### 3. `LYNKCO_NATIVE_CA_SECRET`

同样**不会出现在请求头或响应里**，无法从 `X-Ca-Signature` 反推。来源：

- App 原生库 `libkeyvault.so` 中固定槽位（XOR 混淆）静态存放，可由社区工具从官方 APK 中提取；
- 或从已有的私有配置 / 他人分享的适配配置中获得。

验证方式：用抓包中的请求头、`Date`、空 body 等按下面的规范拼接待签名串，用候选 secret 做 HMAC-SHA256 并 Base64，结果与抓包里的 `X-Ca-Signature` 完全一致即正确：

```text
POST
application/json
(空 Content-MD5)
application/json; charset=UTF-8
Date 头原值
X-Ca-Key:{nativeKey}
X-Ca-Nonce:{nonce}
X-Ca-Signature-Method:HmacSHA256
X-Ca-Timestamp:{timestamp}
X-Ca-Version:1
token:{accessToken}
/up/api/v1/user/sign/upgrade/secured
```

各段以 `\n` 连接。只读接口使用另一套 H5 签名（旧 key），不要把两套 key/secret 混用。

### 4. 在 GitHub Actions 中使用

如果使用 GitHub Actions 定时任务（私有运行仓库中的 `.github/workflows/daily.yml`），不需要把 `.env` 和 `lynkco_private.py` 提交到仓库，而是在私有运行仓库的 `Settings → Secrets and variables → Actions` 中配置同名 Secret：

```text
LYNKCO_REFRESH_TOKEN
LYNKCO_DEVICE_ID
LYNKCO_APP_CODE
LYNKCO_CA_KEY
LYNKCO_CA_SECRET
LYNKCO_NATIVE_CA_KEY
LYNKCO_NATIVE_CA_SECRET
```

工作流会把 Secrets 注入为环境变量运行，runner 每次都是全新环境。

## 四、验证配置

先检查账号状态：

```powershell
python .\lynkco_auto.py --status-only
```

再运行每日任务：

```powershell
python .\lynkco_auto.py
```

看到连续签到、补签卡、积分、能量体等摘要后，说明基础配置和签名可用。
