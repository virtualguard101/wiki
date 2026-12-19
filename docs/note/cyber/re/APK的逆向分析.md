---
date: 2026-12-19 16:51:49
title: APK的逆向分析
permalink: apk-re
publish: true
tags:
  - Cyber
  - 逆向工程
---

# APK的逆向分析

> [APKTool](https://apktool.org/)
>
> [dex2jar releases](https://github.com/pxb1988/dex2jar/releases)
>
> [JD-GUI releases](https://github.com/java-decompiler/jd-gui/releases)
>
> [Android permissions overview](https://developer.android.com/guide/topics/permissions/overview)
>
> [Android app manifest](https://developer.android.com/guide/topics/manifest/manifest-intro)

APK(Android Package)本质上是 ZIP 容器, 内部包含二进制清单 `AndroidManifest.xml`、DEX(Dalvik Executable)字节码 `classes*.dex`、资源表 `resources.arsc`、`res/` 与 `META-INF/` 等. 应用的主要 Java/Kotlin 逻辑会被编译为 DEX 字节码, 静态分析的基本流程是:

> 解码清单与资源 → 解压定位全部 DEX → 将 DEX 转为 JAR → 使用 Java 反编译器阅读近似源码

!!! warning "分析边界"
    仅分析自己编写、自己拥有或已获明确授权的 APK. 静态分析结果是理解程序的线索, 不等同于运行时行为的完整证明.

## 工具准备

| 工具 | 作用 |
|------|------|
| APKTool | 解码二进制 `AndroidManifest.xml` 与资源, 并生成 smali 代码 |
| dex2jar | 将 DEX 字节码转换为 JAR |
| JD-GUI | 打开 JAR, 浏览反编译出的 Java 近似源码 |
| JDK | 为 APKTool、dex2jar 与 JD-GUI 提供 Java 运行环境 |

JDK、APKTool 与 `unzip` 可通过系统包管理器安装; dex2jar 与 JD-GUI 从项目官方 Release 下载并解压到用户目录. 记录工具版本并校验下载文件, 不要运行来源不明的 APK. 检查环境:

```bash
java -version
apktool --version
d2j-dex2jar.sh --help   # 若已将 dex-tools 目录加入 PATH, 也可直接使用 d2j
```

本文示例使用的版本为 JDK 17、APKTool 3.0.3、dex2jar 2.4 与 JD-GUI 1.6.6. 不同版本的工具参数与输出可能有差异, 遇到差异时以 `--help` 与官方文档为准. Windows 下 dex2jar 的启动脚本为 `d2j-dex2jar.bat`, 流程相同.

在独立工作目录中操作并保留原始 APK 不变, 先记录文件指纹:

```bash
sha256sum app-debug.apk   # 将 app-debug.apk 替换为待分析文件
```

Windows PowerShell 中对应的命令是 `Get-FileHash -Algorithm SHA256`.

## 使用 APKTool 解码 Manifest 与资源

APK 中的 `AndroidManifest.xml` 通常是编译后的二进制 XML, 无法用文本编辑器直接阅读. 使用 APKTool 解码:

```bash
apktool d -f app-debug.apk -o decode
```

![APKTool 解码 APK](assets/apk-re/apktool-decode.png)

输出目录的常见内容如下:

- `AndroidManifest.xml`: 解码后的可读清单.

- `res/`: 解码后的资源文件.

- `smali/`、`smali_classes2/` 等: 由各个 DEX 反汇编得到的 smali 代码, 可用于回查字节码.

- `original/`、`apktool.yml`、`unknown/`: 原始文件与工具元数据.

查看解码后的清单:

```bash
cat decode/AndroidManifest.xml
```

![解码后的 AndroidManifest.xml](assets/apk-re/decode-manifest.png)

以上示例应用 `com.example.reverselab` 的清单信息包括:

- `package="com.example.reverselab"`: 应用包名.

- `application` 设置了 `allowBackup="false"`、`debuggable="true"` 等属性. `debuggable="true"` 与文件名 `app-debug.apk` 对应, 表明这是调试构建.

- 只声明了一个 Activity `com.example.reverselab.MainActivity`, 且 `android:exported="true"`, 带有 `MAIN`/`LAUNCHER` intent-filter, 是应用的启动入口.

- 截图中未出现 `<uses-permission>` 声明.

阅读清单时建议记录:

- `package`: 应用包名.

- `<uses-permission>` / `<uses-permission-sdk-23>`: 应用声明的权限.

- `<activity>`、`<service>`、`<receiver>`、`<provider>`: 四类主要组件及其 `android:exported`、`permission`、`intent-filter`.

- `application` 上的 `label`、`icon`、`allowBackup`、`debuggable` 等应用级属性.

### 权限与功能需求的比较

先把权限按能力分类, 再对照应用真实功能判断:

| 权限类型 | 常见用途 | 核对问题 |
|----------|----------|----------|
| 网络访问 | 访问远程服务 | 功能是否确实需要联网? 是否存在明确的请求或同步需求? |
| 相机/麦克风 | 拍照、录音、视频 | 是否有对应的用户可见功能? 是否在使用时请求? |
| 位置 | 导航、附近服务、地理标记 | 精确位置是否必要? 能否只用粗略位置或仅前台访问? |
| 联系人/通话记录等个人数据 | 联系人选择、通信辅助 | 是否与核心功能直接相关? 是否有清晰告知和替代方案? |
| 存储/媒体 | 选择或分享文件、照片、视频 | 能否改用系统文件选择器或媒体选择器, 避免广泛访问? |

注意以下边界:

1. Manifest 中**声明**权限, 不代表运行时已经**获准**. 运行时权限、特殊访问权限和签名级权限有不同的授予机制.

2. 声明权限只能说明应用请求了该能力, 静态清单本身不能证明权限在运行时实际被使用.

3. 某些权限可能由依赖库或 Manifest 合并引入, 需要追查来源和调用路径, 不能仅凭权限名下结论.

4. 判断时应结合 `targetSdkVersion`、组件导出状态、代码调用和实际功能, 并把结论标为"观察"或"推断".

同理, `android:exported="true"` 表示组件可被其他应用访问; 入口 Activity 导出是正常需求, 其他导出组件则需要进一步检查调用权限与输入校验.

## 解压 APK 并定位 DEX

APKTool 已生成 smali, 若要进行 Java 反编译, 还需要原始 DEX 文件. 将 APK 解压到工作副本目录:

```bash
unzip -q app-debug.apk -d unpkg
ls -lh unpkg   # 截图中的 ll 是 ls -l 的别名
```

![解压 APK 并查看内容](assets/apk-re/unzip-apk.png)

示例中可以看到:

- 共有 `classes.dex`、`classes2.dex`、`classes3.dex`、`classes4.dex` 四个 DEX 文件. 大型应用常使用 multidex, 代码可能分散在多个 DEX/JAR 中, 不要只分析 `classes.dex` 就误以为覆盖了整个应用.

- `AndroidManifest.xml` 和 `resources.arsc` 是二进制格式, 需由 APKTool 解码.

- `res/` 存放资源, `META-INF/` 存放签名等元数据, 还可能有 `kotlin/` 等第三方或运行时目录.

若系统 `unzip` 因扩展名限制而拒绝解压, 可改用 `7z x` 或 Java 的 `jar xf` 解压到空目录.

## 使用 dex2jar 转换 DEX

进入解压目录, 用通配符一次转换全部 DEX:

```bash
cd unpkg
d2j classes*
```

![dex2jar 批量转换 DEX](assets/apk-re/d2j.png)

每个 DEX 会生成一个同名 JAR, 例如 `classes.dex` → `classes-dex2jar.jar`, `classes2.dex` → `classes2-dex2jar.jar`. 转换后确认所有 `classes*.dex` 都有对应的 JAR. 如果当前版本的参数或输出命名不同, 以 `d2j-dex2jar.sh --help` 为准; 转换失败时记录具体 DEX 文件、工具版本和错误信息. 新 DEX 格式、混淆或保护机制都可能导致转换不完整.

## 使用 JD-GUI 阅读反编译代码

JD-GUI 打开的是 JAR, 不是 APK 或 DEX:

```bash
jd-gui classes-dex2jar.jar
```

也可以在 JD-GUI 界面中选择 **File → Open File** 载入 JAR; 多 DEX 应用会为每个 JAR 打开一个标签页. 截图通过 **Open Type** 对话框搜索 `main`, 定位到 `MainActivity - com.example.reverselab`:

![在 JD-GUI 中定位 MainActivity](assets/apk-re/nav-mainactivity.png)

从反编译结果可以沿调用关系读出应用逻辑:

- `onCreate` 中设置界面布局, 获取 SharedPreferences(`reverse_lab`), 创建 `LabDatabase`, 绑定 `id_key_input`、`id_status`、`id_package_name` 等控件, 并为验证、保存、读取三个按钮注册点击监听器. 监听器在反编译结果中显示为 `MainActivity$$ExternalSyntheticLambda0/1/2`, 是编译器为 lambda 生成的合成类.

- `verifyDemoKey` 将输入框文本 `trim()` 后与硬编码字符串 `"lab2026"` 比较, 并设置成功或失败提示. 这说明客户端中的硬编码校验值可以通过静态分析直接读出, 不能作为可信的安全边界.

- `saveLocalData` 将 SharedPreferences 中的 `demo_count` 加一, 更新 `last_saved_at`, 通过 `openFileOutput("analysis_note.txt", 0)` 写入应用私有目录文件, 然后调用 `LabDatabase.insertRecord` 写入一条记录.

- `LabDatabase` 继承 `SQLiteOpenHelper`, 数据库名为 `reverse_lab.db`, 表 `lab_records` 包含 `_id`、`title`、`detail`、`created_at` 四列; `insertRecord` 使用 `ContentValues` 插入数据, `getLatestRecord` 按 `_id DESC` 查询最新一条并把 `title` 与 `detail` 拼接返回.

![在 JD-GUI 中查看 LabDatabase](assets/apk-re/nav-database.png)

在该示例中, `MainActivity` 的界面事件最终落到 SharedPreferences、应用私有文件和 SQLite 数据库, 这些数据流与存储结构都可以通过静态分析还原. 浏览反编译结果时可按以下顺序进行:

1. 查看包和类清单, 从 Manifest 定位入口 Activity、Application 类和其他组件.

2. 从组件的生命周期回调和事件处理方法追踪调用关系.

3. 关注权限相关 API、文件/数据库访问、网络客户端、加密与配置读取.

4. 对关键结论回查 APKTool 解码的 Manifest、资源和 smali 代码, 确认反编译结构与字节码依据一致.

5. 记录相关类/方法、分析范围、观察到的事实和仍未知的问题.

## 结果记录与工具边界

可以用表格整理分析结果:

| 项目 | 记录 |
|------|------|
| APK 文件与 SHA-256 | |
| 工具版本 | APKTool / dex2jar / JD-GUI / Java |
| 包名与应用版本 | |
| Manifest 权限声明 | |
| 组件及导出状态 | |
| 权限与功能的对应关系 | 观察、推断及依据 |
| DEX 文件数量及转换结果 | |
| 关键类/方法 | |
| 未覆盖范围 | |

注意反编译得到的是**近似源码**, 不是原始源码. 局部变量名、注释、格式和部分控制结构可能丢失, 混淆会降低可读性, 反射、动态加载、JNI/native 库和运行时下载的代码也不一定能从 JAR 中还原.

APKTool、dex2jar 与 JD-GUI 的结果应相互印证, 必要时再使用更底层的 DEX/字节码分析工具. 静态分析也不等于已经观察到应用的实际运行行为.
