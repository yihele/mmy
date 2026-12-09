# 毛毛雨 · AI 交接说明（精简版）

> 给接手的新 AI / 新电脑看的速查卡。**完整版在仓库根目录 `毛毛雨-安卓原生版-交接.md`**（约 80KB，含 1.0.10 以来每一版的踩坑记录），动手前先读它对应的章节。
> 当前版本 **1.0.43（versionCode 44）**，更新于 2026-12-10。

## 一、这是什么

安卓原生 App，包名 `com.mmy.app`，minSdk 24 / targetSdk 33 / compileSdk 34。
功能：软件库（列表 + 分类 + 搜索 + 详情 + 二维码）、百宝箱（视频解析 / H5 工具容器）、分享海报、自动更新、自绘管理后台。
前身是 AutoJS6 脚本，2026-11 用 Kotlin 重写。**代码编进 APK，只有数据走云端热更。**

## 二、云端是两套，阿里云优先、GitHub 兜底

这是本项目的核心约束，**不许退化成单通道**。

### 阿里云（主）
- 函数 `mmy-data`，cn-hangzhou，Web 函数，Debian10 + Python3.10，vCPU 0.35 / 内存 512MB / 最小实例 0 / 超时 60 秒
- 公网 `https://mmy-data-umxcinybgs.cn-hangzhou.fcapp.run`
- OSS Bucket `mmy-data`（杭州、ZRS、私有、阻止公共访问）
- 读密钥 `f4x7388b3l2mt3md`（写在代码里，只用于读公开数据）
- 写密钥 **不在代码里**，存手机 `/sdcard/毛毛雨/data.key` 和本机 `/home/user/.private/mmy_write_key`
- 源码 `fc/mmy-data/app.py`（本地真值版，含密钥，**不要提交**）；仓库 `fc/app.py` 是脱敏版（读环境变量）

### GitHub（兜底）
- 仓库 `https://github.com/yihele/mmy`，分支 main，公开
- raw `https://raw.githubusercontent.com/yihele/mmy/main/`
- 安装包在 Release，资产名固定 `mmy-latest.apk`

### 读取顺序
`阿里云云函数 → GitHub raw → GitHub API`。写入是双写（先阿里云，成功后写 GitHub）。
**为什么非要两套**：GitHub raw 前面挂 CDN，同一路径约 5 分钟缓存，加时间戳参数也绕不过去。以前"后台删了 6 条软件、重开又变回 10 条""换了图标不生效""发版后没人收到更新弹窗"，全是这个原因。

## 三、两个必踩的网关坑

1. **阿里云网关拦 `.apk` 后缀**。public 下载返回 400 `ApkDownloadForbidden`，PUT 上传大 body 也会被掐。
   所以安装包在 OSS 里必须存成 `apk/latest.bin`，函数下发时带
   `Content-Type: application/octet-stream` + `Content-Disposition: attachment; filename="mmy.apk"`，
   浏览器落盘就是 `mmy.apk`。**网关只看 URL 后缀，不看这两个头。**
2. **网关改写 HEAD 响应**（`Content-Length: 0`、`Content-Disposition` 丢 filename）。
   验证下载必须用 GET，`curl -I` 得出的结论是错的。

## 四、构建与签名

构建环境在云主机（容器重启会清空，要重装）：`JAVA_HOME=/home/user/tools/jdk17`、
`ANDROID_HOME=/home/user/android-sdk`、`GRADLE=/home/user/tools/gradle-8.5/bin/gradle`。
项目根目录一键构建：`cd mmy-app && ./构建.sh`。

签名 SHA-256 必须是 `173fc7478e3f25eb1237f3ae7b7b1c07d73396fb1d743bc8282a11004088a281`，
变了就不能覆盖安装。验收：
`/home/user/android-sdk/build-tools/34.0.0/apksigner verify --print-certs app/build/outputs/apk/release/app-release.apk`
**`mmy.jks` 丢了就永远无法覆盖升级，必须另外备份。**

## 五、发版流程（改代码）

1. `./构建.sh` 通过（不许留 TODO）
2. `app/build.gradle` 改 `versionCode` / `versionName`
3. `md5sum` + `apksigner verify` 核对
4. 传阿里云：`python3 oss_put.py apk/latest.bin <apk路径>`（脚本走 `/sts` 取临时凭证再直传）
5. 传 GitHub：新建 Release（tag `v<版本>`），附件名**必须** `mmy-latest.apk`
6. 改 `version.json`（`code`/`name`/`size`/`url`/`ossUrl`），**OSS 和 GitHub 都要写**
7. 实测两条通道都是 200 且字节数一致
8. 更新交接文档版本号与版本历史，`git commit`

**不用等 40 秒**了。`version.json` 主通道是云函数，写完就是最新。

## 六、部署云函数本身

1. `cd fc/mmy-data && rm -f code.zip && python3 -c "import zipfile;z=zipfile.ZipFile('code.zip','w',zipfile.ZIP_DEFLATED);z.write('app.py','app.py');z.close()"`
   —— zip 根目录直接放 `app.py`，不能套一层目录
2. `cp code.zip /tmp/code.zip && chmod 644 /tmp/code.zip`
   —— **必须先复制到 `/tmp/`**，从 `/home/user/...` 直接上传会报"文件读不了"，表现是「保存并部署」点了没反应
3. 控制台 → 函数计算 FC → `mmy-data` → 代码 → 上传代码 → 上传 ZIP 包 → 保存并部署
4. 验证：`curl "https://mmy-data-umxcinybgs.cn-hangzhou.fcapp.run/<新文件>?k=<读密钥>"`
   返回 `oss 404` = 白名单生效；返回 `not found` = 代码没换上去

## 七、改代码规矩

- 只改要改的地方，不顺手重构、不加没要求的功能
- 改完 `./构建.sh` 必须通过
- 每次发版后更新交接文档
- **密钥不进代码**：写密钥只存本机和手机本地
- **双通道是硬要求**：写入双写、读取阿里云优先 + GitHub 兜底。别再说"分享链接只能填一个"，用户为这句话发过火
- GitHub 侧 Release 资产名只认 `mmy-latest.apk`，别乱改

## 八、费用

最小实例数 0、没开链路追踪/日志服务、OSS 没开版本控制，平时不打不花钱。12 月账单 ¥0.033。
唯一随用户量涨的是 APK 公网出流量 0.5 元/GB（1000 人各更新一次约 1.85 元）。
账户余额约 9.95 元，**5 元余额预警还没设**。

## 九、当下已知遗留

1. 函数执行超时 60 秒，建议改 30 秒，还没改
2. 慢网（<128KB/s）走阿里云可能下不完，理论该回落 GitHub，没真机验证过
3. 函数冷启动约 1 秒（最小实例 0 的代价）
4. 1.0.31～1.0.38 版本历史缺失，补不回来
5. 广告未接（个人主体，穿山甲/优量汇都不收）
6. 豆包账号自动切号没做
7. 统计页历史 14 天只显示本机手动补的数

## 十、本机文件位置

- 源码：`/home/user/Doubao/chats/38451560069878274/mmy-app/`
- GitHub token：`/home/user/.private/gh_token`
- 阿里云写密钥：`/home/user/.private/mmy_write_key`
- 手机端：`/sdcard/毛毛雨/`（`data.key`、`github.token`、`cache/`、`iconcache/` 等）