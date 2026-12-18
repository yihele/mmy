# 毛毛雨比价 · AI 交接说明

> 独立 App，包名 `com.mmy.price`，从毛毛雨（`com.mmy.app`）1.1.0 剥离出来的。
> 当前版本 **1.0.0（versionCode 1）**，2026-12-19。
> 剥离前的历史、踩坑证据、每一次真机 dump 的结论都在 `../mmy-app/毛毛雨-安卓原生版-交接.md` §17 和 `../mmy-app/AI交接说明.md` 第十一节——**动手前至少把本文读完，改判定逻辑前再去读那两处**。

## 一、它干什么

在抖音商城（`com.ss.android.ugc.livelite`）按你给的关键词逐个搜索，
读每张商品卡上的**店铺名**和**价格**，卡里出现你填的「参照物」且价格 ≤ 目标价，就停下来响铃震动。

界面上要填五个东西：关键词（逗号/空格分隔）、参照物（店铺名，必填）、目标价、搜索后等待秒数、每次间隔秒数。
点「开始」→ 悬浮球浮出来 → 人手动切到抖音商城 → 点球上的「开始」→ 脚本自己一轮一轮跑。

## 二、构建与发版

```bash
cd mmy-price && ./构建.sh
```

构建脚本里三行路径（换机器只改这三行）：
`JAVA_HOME=/home/user/tools/jdk17`、`ANDROID_HOME=/home/user/android-sdk`、`GRADLE=/home/user/tools/gradle-8.5/bin/gradle`。

签名复用 `mmy.jks`（从毛毛雨工程复制过来的），证书 SHA-256 与毛毛雨相同：
`173fc7478e3f25eb1237f3ae7b7b1c07d73396fb1d743bc8282a11004088a281`。
包名不同，所以是两个独立 App，可以同时装。

发版：

1. 改 `app/build.gradle` 的 `versionCode` / `versionName`
2. `./构建.sh` 通过
3. 验签 + `shasum -a 256`
4. 新建 GitHub Release，tag 形如 `v-price-<版本>`，**资产名必须 `mmy-price-latest.apk`**
5. **裸二进制上传**：`Content-Type: application/octet-stream` + `curl --data-binary @apk`，用 multipart 会把边界字节写进包

```bash
TOKEN=$(cat /home/user/.private/mmy_gh_token)
curl -s -X POST -H "Authorization: token $TOKEN" -H "Content-Type: application/octet-stream" \
  --data-binary @app/build/outputs/apk/release/app-release.apk \
  "https://uploads.github.com/repos/yihele/mmy/releases/<release_id>/assets?name=mmy-price-latest.apk"
```

**这一版还没有自动更新**（没接 `Update.kt` / `Net.kt`）。要加的话，另建 `version_price.json`，
别和毛毛雨的 `version.json` 混用——那个的 `code` 是毛毛雨自己的号。

## 三、代码结构（7 个文件，都在 `app/src/main/java/com/mmy/price/`）

| 文件 | 干什么 |
|---|---|
| `PriceWatchActivity.kt` | 唯一界面（代码构建，无 layout）。参数输入、权限检查、开始/停止、日志回显。**它也是 launcher** |
| `PriceWatchService.kt` | 无障碍服务。`rootFor()` 挑窗口、`walk()` 遍历节点、`tapAt()` 用 `dispatchGesture` 点坐标、`shotSync()` 截图、`dump()` 导出控件树 |
| `PriceWatchEngine.kt` | 核心引擎，约 900 行。`prepare()` 存参数 / `begin()` 起线程 / `oneWord()` 搜一个词 / `applySort()` 排序 / `evaluate()` 读一屏 / `ring()` 响铃 |
| `PriceWatchBall.kt` | 悬浮球（56dp 圆）+ 半透明黑日志面板（176dp 宽，8 行日志，只有「停止」按钮） |
| `Ocr.kt` | ML Kit 中文 OCR 封装。`boxes()` 返回带外框的行，`minYuan()` 取最低价 |
| `Panel.kt` | 界面构建小工具（`dp`/`text`/`card`），从毛毛雨原样复制 |
| `U.kt` | 只有 `toast`/`copy`/`copyQuiet`/`nowStamp` 四个方法 + `Log2` |

### 一轮的时序（`oneWord()`）

```
写关键词进搜索框 → 点搜索 → 等 waitSec
→ 点排序（先找「价格」格，没有就 综合 → 下拉 → 价格升序）
→ 点完排序再等 waitSec
→ evaluate()：等卡片节点出现（最多 12 秒）→ 摘悬浮窗 → 截图 → OCR
→ 按卡片矩形把认出的行分回各卡 → 每卡 matchAnchor 找参照物 → 有参照物的卡才读价
→ 取最低价，≤ 目标价就 ring() 并停；否则进下一个词
→ 一轮结束歇 ROUND_GAP_MS（20 秒）
```

## 四、几条硬规矩（用户逐条口述定的，别凭直觉改）

1. **认参照物、读价格、找排序栏，全部只用 OCR，不走节点。**
   真机 dump 交叉验证过 5 次：价格行是三个空节点（无 text 无 desc，全页 `¥` 出现 0 次）；
   店名在整棵树里搜「旗舰店」「官方正品」**0 命中**，`contentDescription` 全页只有 9 条中文。
   不要再回头试节点。

2. **所有控件 id 定位代码全删**。抖音商城是 AndResGuard 混淆产物（`mnb`、`mn1` 这种），
   不传 keepmapping 每次重排，**跨版本必然失效**。现在只按类型（全页唯一 `EditText`）和文字定位。

3. **OCR 必须用中文模型** `com.google.mlkit:text-recognition-chinese:16.0.1`。
   用过拉丁模型，真机四张卡认出来的全是商品图上的 `itutn` 水印，「爱图腾官方旗舰店」一个汉字都认不出。
   类名是 `ChineseTextRecognizerOptions.Builder().build()`，**没有 `DEFAULT_OPTIONS`**。

4. **参照物是最朴素的 `contains`，不做任何推断。**
   曾经试过「以旗舰开头即命中」「从参照物剥品牌词」，两次都被用户否掉——
   那等于把可换店的参照物字段写死成「旗舰」。**填什么就找什么**，建议用户填短一点（如「旗舰」）。

5. **排序三步（点综合 → 认价格升序 → 点价格升序）不摘悬浮窗**，只有读价格时才 `cleanShot`。
   原因：菜单在屏幕上部（y≈300~600），球在 y700~900、面板 y815~1330，根本不遮挡；
   而摘悬浮窗会让系统重新布局，下拉可能跟着收起。

6. **每次点击后等 3 秒**。1.2 秒时下拉还在展开动画里，截到的是旧画面。

7. **只看第一屏，不滑动。** 结果列表是 `RecyclerView`，一屏 6 个子项（4 完整 + 2 半截）。

8. **悬浮窗必须一直打印运行状态**，不能闷头跑。用户明确要求过。

## 五、已验证做不通的（别再试）

- 拉丁 OCR 模型认中文 → 只出拉丁水印
- 无障碍节点读店名 → dump 里 0 命中
- 无障碍节点读价格 → 5 份 dump 交叉验证，价格行是空节点
- 节点定位排序栏 → 树里有「综合」但过滤后返回 null
- `import ...text.chinese.TextRecognizerOptions` → 不存在，编译报 `Unresolved reference`
- 抖音 Web 搜索接口 → 需 `a_bogus` 签名
- 在 `matchAnchor` 里做品牌词推断 / 行首徽章特判 → 两次被否

## 六、还没验证的

1. **1.0.69 的放大 OCR 在真机上识别率提升多少**，没有数据。
   1.0.69 加了三件事：排序截图裁上部 4%~44% 放大 2.5 倍、`pickLabel`/`pickAscending` 剔非汉字、价格升序重试 4 次。
   失败时会打一行 `排序：没认到「价格」格，看到：…`，看那行判断是「没认出字」还是「认出来但没对上」。
2. **点一次「价格」tab 是升序还是降序不确定**，当前点完不校验方向直接读屏。点成降序会读到最贵的。
3. **参照物命中率**：1.0.63 换中文模型后有没有真的认出「爱图腾官方旗舰店」，没有日志证据。
   00:17 那份日志四张卡只有 1 张命中，00:35 那份变成「参照4 低38」四张全中，原因没弄清。
4. **剥离后这个包在真机上能不能正常起来**，没有跑过。

## 七、已知设计遗留

- `waitSec` 在 `oneWord()` 里用了**两次**（搜完等一次、点完排序再等一次），填 20 就是一个词约 145 秒。
  用户确认过这个语义是对的，但提过「每步都等 20 秒浪费」。改轮询（盯第一张卡标题变化）的方案没落地。
- 面板上「状态：运行」是 `setState()` 写死的，`PriceWatchEngine.onStatus` 只在 Activity 存活时赋值，
  `onDestroy()` 置 null——所以 Activity 一退到后台，Engine 的 `status()` 到不了面板。**这个一直没修**。
- 卡片分界靠 `cardBoxes()` 走节点（`RecyclerView` 子节点矩形）。这是**拿位置不拿内容**，
  没有违反「不用节点判内容」，但用户没表态是否也要弃用。
- 「抓界面」探针（`dumpAsync`）代码还在，但**面板上没有按钮了**，改动面板时被删掉。
  要恢复就在面板「停止」上面加一排按钮。

## 八、本机文件位置

- 源码：`/home/user/Doubao/chats/38451560069878274/mmy-price/`
- 签名：`mmy-price/mmy.jks`（与毛毛雨同一份）
- GitHub token：`/home/user/.private/mmy_gh_token`（作用域 `repo`）
- 仓库：`https://github.com/yihele/mmy`，比价的 release tag 前缀 `v-price-`
- 产物 APK：`app/build/outputs/apk/release/app-release.apk`
- 手机端运行时日志：`filesDir/比价运行日志.txt`，界面上点状态文字可一键复制最后 60 行
