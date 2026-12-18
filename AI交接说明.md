# 毛毛雨 · AI 交接说明（精简版）

> 给接手的新 AI / 新电脑看的速查卡。**完整版在仓库根目录 `毛毛雨-安卓原生版-交接.md`**（约 90KB，含 1.0.10 以来每一版的踩坑记录），动手前先读它对应的章节。
> 当前版本 **1.1.0（versionCode 71）**，更新于 2026-12-19。
> **1.1.0 起「商城比价」已整块剥离成独立 App**：包名 `com.mmy.price`，源码在 `../mmy-price/`，自带 `AI交接说明.md`。
> 本文第十一节和完整版 §17 保留了比价的全部设计依据与踩坑记录——那些结论现在仍然有效，只是代码不在这个工程里了。

## 一、这是什么

安卓原生 App，包名 `com.mmy.app`，minSdk 24 / targetSdk 33 / compileSdk 34。
功能：软件库（列表 + 分类 + 搜索 + 详情 + 二维码）、百宝箱（视频解析 / H5 工具容器）、分享海报、自动更新、自绘管理后台。
前身是 AutoJS6 脚本，2026-11 用 Kotlin 重写。**代码编进 APK，只有数据走云端热更。**

**1.1.0（2026-12-19）起比价功能剥离**，本包从 23.5MB 回到 **3.80MB**，用途单一：
装软件、下东西、跑 H5 工具。要按价格搜抖音商城商品，去装 `毛毛雨比价`（`com.mmy.price`）。

## 二、云端是两套，GitHub 为主、阿里云只留下载（1.0.44 起反转，1.0.45 彻底断开）

**1.0.43 及以前是「阿里云优先、GitHub 兜底」，1.0.44 反过来，1.0.45 把兜底也删了。**
原因是阿里云函数计算按**自然小时最低消费 0.01 元**：只要某个小时内有任意一次调用，这个小时就收 0.01 元。
原来一次冷启动要打 5～6 趟函数（apps.csv / cates.json / contact.json / version.json / 分享探测），
用户一天开几小时就扣几毛，一个月约 2 元。全部改成读 GitHub raw 后，启动 0 元。

### GitHub（主，免费）
- 仓库 `https://github.com/yihele/mmy`，分支 main，公开
- raw `https://raw.githubusercontent.com/yihele/mmy/main/`
- 安装包在 Release，资产名固定 `mmy-latest.apk`
- **读**：apps.csv / cates.json / contact.json / version.json / 图标 / 二维码 全走 raw
- **写**：后台保存也走 GitHub API，token 存手机 `/sdcard/毛毛雨/github.token`

### 阿里云（只保留两件事）
- 函数 `mmy-data`，cn-hangzhou，Web 函数，Debian10 + Python3.10，vCPU 0.35 / 内存 512MB / 最小实例 0 / 超时 60 秒
- 公网 `https://mmy-data-umxcinybgs.cn-hangzhou.fcapp.run`
- OSS Bucket `mmy-data`（杭州、ZRS、私有、阻止公共访问）
- **只做两件事**：① 下发安装包 `apk/latest.bin`（3.8MB，国内 0.8 秒，GitHub 慢）② 提供分享链接
- 读密钥 `f4x7388b3l2mt3md`（写在代码里，只用于读公开数据）
- 写密钥 **不在代码里**，存手机 `/sdcard/毛毛雨/data.key` 和本机 `/home/user/.private/mmy_write_key`
- 源码 `fc/mmy-data/app.py`（本地真值版，含密钥，**不要提交**）；仓库 `fc/app.py` 是脱敏版（读环境变量）

### 读取顺序（1.0.45 起）
`GitHub raw → GitHub API`。**云函数兜底已整段删除**，读数据不会再碰到阿里云。
写入：有 token 就直接写 GitHub（`Net.putData` 内部 GitHub 优先），没 token 或写失败才回落函数。

**为什么函数还留着**：安装包从 GitHub 下 3.8MB 太慢，国内走函数 0.9 秒；分享链接也指向函数。
**代价**：GitHub raw 前面挂 CDN，同一路径约 5 分钟缓存，所以后台改完数据，别的机器最多 5 分钟后才看到。
raw 和 GitHub API 都拿不到时（匿名限额 60 次/小时可能被共享 IP 打满），下拉刷新会提示「网速慢，先用本地缓存」，保持旧数据。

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
5. 传 GitHub：新建 Release（tag `v<版本>`），附件名**必须** `mmy-latest.apk`。
   **必须裸二进制上传**：`Content-Type: application/octet-stream` + `curl --data-binary @apk`，
   用 multipart 会把边界字节写进 APK，装上去校验失败
6. 改 `version.json`（`code`/`name`/`size`/`url`/`ossUrl`/`mirrors`/`note`），**OSS 和 GitHub 都要写**。
   **`ossUrl` 漏了国内更新就失败**，`mirrors` 四项原样留着
7. 实测两条通道都是 200 且字节数一致（**必须用 GET，网关会改写 HEAD 响应**）
8. 更新交接文档版本号与版本历史，`git commit`

**1.0.44 起 `version.json` 主通道是 GitHub raw，发完版别指望立刻弹窗**，raw 的 CDN 约 5 分钟才刷新；
用户重开 App 或手动点版本号都会重新读一次。函数只在这个地址读不到时兜底。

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
- **云端分工是硬要求（1.0.45 起）**：读全走 GitHub raw → GitHub API，函数兜底已删，函数只保留「下发安装包」和「分享链接」两件事。
  别再把读取顺序改回阿里云优先——那会让每次打开软件都产生一次计费小时段
- 分享链接固定给 `SHARE_LINKS_DEFAULT[0]`（函数地址），**启动时不许再发 HEAD 探测**，一次探测就是一次函数调用
- GitHub 侧 Release 资产名只认 `mmy-latest.apk`，别乱改

## 八、费用

**计费规则（2026-12 实测）**：函数计算 CU 计费，0.00011 元/CU，**单小时内只要有调用，不足 0.01 元按 0.01 元收**，
按自然小时切段。所以钱不看调用次数，看「一天有几个不同的小时被碰过」。
一天 24 小时最多 24×0.01 = 0.24 元，一个月封顶 7.2 元。

1.0.43 时一天 6 个小时段 ≈ 0.06 元/天、约 2 元/月。
**1.0.44 起用户日常使用 0 次函数调用**，只剩：后台保存数据、用户点「立即更新」下包、分享出去别人下包，
这几件事各占 1 个小时段。估一个月 2～3 毛钱。

老规则「每月 100 万次调用免费」**2024-08-27 已作废**；现在是 15 万 CU/月×3 个月的试用额度，
但账号已不是函数计算新用户，**领不到**（免费试用中心显示"不符合试用规则"）。
资源包 115 元/100 万 CU 折算比按量还贵，别买。账户余额约 9.95 元，**5 元余额预警还没设**。

## 九、当下已知遗留

1. 函数执行超时 60 秒，建议改 30 秒，还没改
2. 慢网（<128KB/s）走阿里云可能下不完，理论该回落 GitHub，没真机验证过
3. 函数冷启动约 1 秒（最小实例 0 的代价）
4. 1.0.31～1.0.38 版本历史缺失，补不回来
5. 广告未接（个人主体，穿山甲/优量汇都不收）
6. 豆包账号自动切号没做
7. 统计页历史 14 天只显示本机手动补的数
8. ~~比价的 OCR 整条链路还没在真机上跑通过一次~~ → **已挪到比价工程**，见 `../mmy-price/AI交接说明.md` 的「还没验证的」
9. ~~「价格」按钮点一次是升序还是降序~~ → 同样挪到比价工程，那边仍是未解
10. 1.1.0 剥离后，毛毛雨本体没有任何 native so，`lib/` 目录为空，包体 3.80MB 全是 dex + 资源 + H5

## 十、本机文件位置

- 源码：`/home/user/Doubao/chats/38451560069878274/mmy-app/`
- GitHub token（1.0.44 新建，作用域只有 `repo`，无有效期）：`/home/user/.private/mmy_gh_token`
- 阿里云写密钥：`/home/user/.private/mmy_write_key`
- 手机端：`/sdcard/毛毛雨/`（`data.key`、`github.token`、`cache/`、`iconcache/` 等）
- **手机里的 `github.token` 必须填上面那个 token**，不然后台保存会回落函数（照样能存，但要花钱）

## 十、打卡明细归档（2026-12-10 接入，免费）

ntfy 免费版消息**只留 12 小时**（官方默认 `cache-duration: 12h`，内存缓存，重启即清）。
所以加了 GitHub Actions 每小时抓一次，存进仓库永久保存。**App 代码不动，不发版。**

```
App 打卡 → ntfy（12 小时）→ Actions 每小时第 7 分钟抓 → dau/ 永久归档
```

- `.github/workflows/dau-archive.yml` —— 定时任务，公开仓库 Actions 不收费
- `scripts/dau_archive.py` —— 抓取、按 ntfy 消息 id 去重、按设备号算真实人数
- `dau/<日期>.txt` —— 一天一个，`12-10 19:31 | vivo V2047A | 1.0.45 | fgdmq1`，**和 11-10～12-08 历史文件格式一致**
- `dau/day/<日期>.json` —— `count`（去重人数）/ `raw`（原始条数）
- `dau/latest.json` —— 最近一天概览

**改工作流文件必须用带 `workflow` scope 的 token**，只有 `repo` 权限会返回 404。
`dau/<日期>.txt` 已存在且行数更多时不覆盖，保护历史。
2026-12-09 和 12-10 早上的明细在接入前就过期了，补不回来。

## 十一、商城比价（1.0.56 起；1.1.0 已剥离到独立 App）

**这一节现在只作历史依据读**：代码已经搬到 `../mmy-price/`，新工程有自己的 `AI交接说明.md`。
下面这些结论仍然成立，改比价时仍然要守。

百宝箱九宫格的一格，`type=native` + `action=PriceWatch`。**全 Kotlin + 无障碍服务，不是 AutoJS 外挂。**
细节和证据在完整版 **§17**，这里只留动手前必须知道的五条。

**1. 价格和店名都是画布自绘的，无障碍节点读不到。**
- 价格：5 份真机 dump 验证过，那一段是三个空节点（无 text 无 desc），全页 `¥` 出现 0 次
- 店名：2026-12-16 22:58 那份 dump 里，「旗舰店」「官方正品」在整棵树里出现 **0 次**；
  中文 `contentDescription` 全页只有 9 条，带「爱图腾」的只有商品标题那一条

所以「认参照物 + 读价格」只能截图 + OCR。**不要再回头试节点。**

**OCR 必须用中文模型。** 1.0.62 及以前用的是 `text-recognition`（拉丁），只认字母和数字——
真机日志里四张卡认出来的全是 `itutn`（商品图上的拉丁水印），「爱图腾官方旗舰店」六个汉字一个都认不出来，
所以参照物永远 `参照0`。1.0.63 换 `text-recognition-chinese:16.0.1`（bundled，包内 `Hani_ctc` 汉字模型 891KB，
不依赖 GMS），包体只涨 653KB。类名是 `com.google.mlkit.vision.text.chinese.ChineseTextRecognizerOptions`，
用 `Builder().build()`，没有 `DEFAULT_OPTIONS`。

**2. 判定靠参照物（店铺名），不是靠标题关键词。**
用户搜「爱图腾新款电动喷壶」，按价格升序后第一屏是 `¥19.9 爱图腾洗车液车身水`、`¥19.9 三代奶泡型`，
都不是他要的那款货，所以他问"你怎么确定我要搜的是哪个产品"。
最后定的是：**卡里必须出现「参照物」（如 `爱图腾官方旗舰店`）才读价**，没有就不读、不算命中。
参照物必填，可填多个；**必须填完整店名，只填品牌会被商品图上印的 `itutn` 字样误判**。

**3. 只看第一屏，不滑动。**
用户原话"不需要滑动，直接就找前几个"。第一屏 6 个子项（4 完整 + 2 半截）。
没到目标价才点排序，排序后**再读第一屏一次**，不往下翻。

**4. 排序有两种筛选栏，都得认。**
- `综合｜销量｜价格⇅` → 点「价格」一次（点完回读 `↑/↓`，点成降序补一次）
- `综合▾｜销量` → 先点「综合」，再点下拉里的「价格升序」（下拉三项：综合 / 价格升序 / 价格降序）

**5. 悬浮窗就是一个半透明黑的小日志窗。**
用户明确要求过：脚本不能闷头跑，读不到价他也得立刻看见；嫌按钮多，砍到只剩「停止」。
1.0.62 的形态：底色 `#D9000000`（85% 黑）、宽 176dp、日志 8 行（单行、省略号、8sp 等宽），
状态行黄 `#FFD666`、采集行蓝 `#66B2FF`，球上直接显示当前最低价，读不到显示「空」。
开始/暂停点球，展开/收起长按球。完整日志写 `filesDir/比价运行日志.txt`。

**截图前必须把球和面板摘掉。**
`takeScreenshot` 是全屏合成，`TYPE_APPLICATION_OVERLAY` 的窗口也会被拍进去。
真机日志里出现过「卡4 无参照物『23:24:...』」——认到的就是面板上的时间戳，
而面板压住的那块正好是价格和店名，等于自己把要读的地方盖了。
1.0.63 起 `evaluate()` 里是：`detachForShot()`（摘球+面板、记住位置和展开状态）→ 截图 → OCR → `reattachAfterShot()` 原样装回。

**6. 定位绝不用控件 id。**
抖音商城的资源名是 AndResGuard 混淆产物（`mnb`、`mn1` 这种三字母）。官方文档写明默认按哈希生成，
不传 `keepmapping` 就每次重排，**同一控件在不同版本里名字会变**——跟机型无关，跟版本强相关。
所以只按控件类型和文字定位：全页唯一 `EditText` 当搜索框，文字「搜索」当搜索按钮。
1.0.62 已把 `findByIdSuffix()` 和全部 `:id/xxx` 硬编码删干净。

**7. 同一个包名可能挂多个窗口，取错就拿到空壳。**
真机 dump（2026-12-16 22:58）里 `com.ss.android.ugc.livelite` 有两个窗口：
`[0,80,2,2400]`（宽 2 像素的空壳，里面只有 3 层空 FrameLayout）和 `[0,0,1080,2400]`（真界面）。
`rootFor()` 早先按「第一个包名匹配的窗口」返回，命中的是空壳，三级查找全空，报「找不到搜索框」。
现在按尺寸过滤：宽 ≥60% 屏宽、高 ≥40% 屏高，取面积最大的那个。

**一个编译坑**：`TextRecognizerOptions` 在 `com.google.mlkit.vision.text.latin` 包下，
写成 `com.google.mlkit.vision.text.TextRecognizerOptions` 编不过。
包体因 native so 从 3.8MB 涨到 23.8MB，靠 `abiFilters 'arm64-v8a','armeabi-v7a'` 砍 x86。

## 十二、剥离比价（1.1.0，2026-12-19）

### 12.1 为什么要剥

包体 23.5MB，用户第一反应是「太肥」。拆开看，19MB 根本不是毛毛雨的代码：

| 内容 | 压缩后 | 说明 |
|---|---|---|
| `lib/arm64-v8a/libmlkit_google_ocr_pipeline.so` | 10.55 MB | ML Kit OCR 引擎，**Stored 不压缩** |
| `lib/armeabi-v7a/libmlkit_google_ocr_pipeline.so` | 6.47 MB | 同上，32 位版 |
| `assets/mlkit-google-ocr-models/` | 1.95 MB | gocr 汉字模型 + 布局/语种模型 |
| **OCR 合计** | **18.98 MB** | |
| 其余（dex + 资源 + H5） | 4.5 MB | 毛毛雨本体 |

那两个 `.so` 是 **Stored（不压缩）**——Android 要直接 mmap，所以压缩率是 0，这 17MB 一分都省不掉。

**结论**：比价功能自己的代码 + 提示音才一百多 KB，真正吃包体的是 Google 的 OCR 引擎。
要瘦只能把带 OCR 的那部分整体挪走。

### 12.2 怎么剥的

新工程 `../mmy-price/`（包名 `com.mmy.price`），只搬真正需要的：

- 代码：`PriceWatchService.kt`、`PriceWatchEngine.kt`、`PriceWatchBall.kt`、`PriceWatchActivity.kt`、`Ocr.kt`、`Panel.kt`
- 资源：`res/xml/price_watch_service.xml`、`res/xml/file_paths.xml`、`res/raw/tishi.wav`、五个 mipmap
- 依赖：`appcompat` + `cardview` + `core-ktx` + `mlkit:text-recognition-chinese`
- `U.kt` 新写：原 `Utils.kt` 只用到 `copy`/`copyQuiet`/`toast`/`nowStamp` 四个方法，
  搬整个 Utils 会连带下载、统计、设备号一堆无关逻辑，所以只抄这四个 + 一个 `Log2`

毛毛雨这边删：上面五个 `.kt`、ML Kit 依赖、`res/raw/tishi.wav`、
`AndroidManifest` 里的 `PriceWatchActivity` 和 `PriceWatchService` 声明、`ToolboxActivity` 里 `"PriceWatch"` 分支和 `pricewatch` 那条 `Tool`。

**`Panel.kt` 不删**——毛毛雨自己的详情页、编辑页、统计页都在用它。

### 12.3 结果

- 毛毛雨 1.1.0：**3,802,382 字节 = 3.80 MB**，`lib/` 目录为空，`.so` 0 个
- 毛毛雨比价 1.0.0：16,639,115 字节 = 15.87 MB（只打 `arm64-v8a`，省掉 6.47MB 的 32 位 so）

### 12.4 拆分时的四个坑

1. **`Panel` / `U` / `Log2` 是跨工程的公共件**。比价 5 个文件里用到了 `Panel.dp/text/card`、`U.copy/copyQuiet/toast/nowStamp`、`Log2.w`，
   新工程必须把这些补齐，否则一片 `Unresolved reference`。
2. **FileProvider authority 写死在代码里**：`PriceWatchActivity.shareFile()` 里原样写着 `com.mmy.app.fileprovider`，
   换包名必须同步改代码 + manifest 的 `android:authorities`，只改一处运行时会抛 `IllegalArgumentException`。
3. **SharedPreferences 不通**：换了 `applicationId`，用户原来填的关键词、参照物、目标价全部读不到，要在新 App 里重填。
4. **无障碍服务要重新授权**：系统设置里按「服务名」列出，剥出去之后是一条独立条目，需要用户手动再开一次；
   不会因为毛毛雨已经授权过就自动生效。

### 12.5 1.0.64～1.0.69 的变更（补记，之前没写进文档）

| 版本 | 改了什么 |
|---|---|
| 1.0.64 / 65 | 排序栏节点定位改 OCR（`findSortBar` 返回 null，真机 dump 里「价格」0 命中）；点击改 `tapAt` 走 `dispatchGesture` |
| 1.0.65 / 66 | `matchAnchor` 从「以旗舰开头」退回最朴素 `contains`；`brandOf()`/`BRAND_SUFFIXES` 删除 |
| 1.0.66 / 67 | 排序三步改为「不摘悬浮窗」（`rawShot`），只有读价才 `cleanShot` |
| 1.0.67 / 68 | 排序先找「价格」格，找不到才走综合下拉；参照物恢复朴素匹配 |
| 1.0.68 / 69 | 提示音改成包内 `res/raw/tishi.wav`（C5-E5-G5-C6 琶音）+ `MediaPlayer` + `USAGE_ALARM` + `isLooping` |
| 1.0.69 / 70 | 排序截图裁上部（4%~44%）放大 2.5 倍再 OCR；`pickLabel`/`pickAscending` 先剔非汉字；价格升序重试 2→4 次；认不到时打全量日志 |
| 1.1.0 / 71 | 比价剥离，见上 |

**1.0.68 的响铃为什么之前只有震动没有声**，四个问题叠加，写下来免得后人再踩：
① `Ringtone.play()` 走 `STREAM_RING`，静音模式音量为 0（震动不走音量）；
② 取 `TYPE_NOTIFICATION` 多数机型只有一声「叮」不是音乐；
③ `Ringtone` 正在播时再 `play()` 是空操作，`for (i in 0 until RING_TIMES)` 实际只响第一次；
④ 所有异常被空 `catch {}` 吞掉，失败完全不可见。
