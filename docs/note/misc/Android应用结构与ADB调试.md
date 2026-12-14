---
date: 2026-12-14 20:01:01
title: Android应用结构与ADB调试
permalink: android-adb
publish: true
tags:
  - 杂项学习
  - Android
---

# Android应用结构与ADB调试

> [Android Debug Bridge](https://developer.android.com/tools/adb)
>
> [Android Studio App Inspection](https://developer.android.com/studio/inspect)
>
> [Android 数据存储](https://developer.android.com/training/data-storage)
>
> [Android 应用基础知识](https://developer.android.com/guide/components/fundamentals)


本文以一个 Java + SQLite 示例应用为线索, 说明 Android 项目各部分的职责, 并演示如何在 Windows + Android Studio 模拟器环境中构建应用, 使用 ADB 检查应用私有数据.

## 项目结构与构建过程

Android 应用由构建配置, 清单, 源码和资源共同组成. Gradle 根据这些输入执行编译与打包任务, 最终生成 APK; Android 系统读取清单中的组件声明, 再创建组件并运行应用逻辑.

| 路径 | 职责 |
| --- | --- |
| `settings.gradle` | 设置项目包含的模块及插件仓库. |
| 根目录 `build.gradle` | 声明项目级插件和共享配置. |
| `gradle/wrapper/` | 固定 Gradle 版本并提供跨平台启动脚本. |
| `local.properties` | 记录本机 Android SDK 路径, 通常不提交到版本控制. |
| `app/build.gradle` | 配置应用 ID, SDK 版本, 构建类型和依赖. |
| `app/src/main/AndroidManifest.xml` | 声明应用组件, 入口, 权限和主题等系统可见信息. |
| `app/src/main/java/` | 存放 Java 源码; Kotlin 项目通常使用 `kotlin/`. |
| `app/src/main/res/` | 存放布局, 字符串, 图片等资源. |
| `app/build/` | 存放构建生成的中间文件和 APK, 不属于源码. |

实际项目也可能使用 `.gradle.kts` 配置文件, 或包含多个应用模块.

`src/main` 是主源码集, `src/debug` 和 `src/release` 可分别提供调试版与发布版的配置. 

APK 构建时, 资源会被编译并生成资源索引, Java/Kotlin 源码会编译为字节码, 随后转换为 DEX 并与清单和资源一起打包.

![Android 项目目录示例](assets/android-adb/project-structure.png)

Android Studio 将项目级与模块级 Gradle 配置, Wrapper 版本和 SDK 路径分别列出. SDK 路径属于本机环境; Wrapper 版本则应由项目固定, 以便不同环境使用一致的 Gradle 版本.

![Android Studio 中的 Gradle 与 SDK 配置](assets/android-adb/gradle-settings.png)

## 组件与应用数据

`AndroidManifest.xml` 声明系统需要识别的组件. `Activity` 承载界面并响应交互, `Service` 处理后台任务, `BroadcastReceiver` 响应广播, `ContentProvider` 按规则共享数据. 示例应用由 `MainActivity` 显示界面, 由 `LabDatabase` 管理 SQLite 数据.

这类职责划分能帮助定位问题: 界面表现检查 Activity 和资源, 数据持久化检查数据库访问代码和存储内容.

Android 为每个应用分配独立 UID, 默认将应用内部文件放在私有目录中, 常见路径为 `/data/user/0/<applicationId>/`. 旧版本或部分工具也会显示 `/data/data/<applicationId>/`. 其他应用不能直接读取这些文件; ADB 的 `run-as` 只允许检查已安装且可调试的应用, 不会获得系统 root 权限.

| 数据类型 | 常见位置 | 示例 |
| --- | --- | --- |
| SharedPreferences | `shared_prefs/` | 少量键值配置, 以 XML 保存. |
| 内部文件 | `files/` 和 `cache/` | 应用专属文本或缓存文件. |
| SQLite / Room | `databases/` | 需要查询的结构化数据. |

## ADB 调试示例

以下调试基于 Windows PowerShell, Android Studio 模拟器和项目自带的 Gradle Wrapper. 在项目根目录运行, 并按实际 SDK 安装位置调整 `$adb`.

```powershell
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
$package = "com.example.reverselab"
$apk = ".\app\build\outputs\apk\debug\app-debug.apk"
```

### 构建并启动应用

先确认模拟器已连接, 再构建并安装 debug APK:

```powershell
& $adb devices -l
.\gradlew.bat :app:assembleDebug
& $adb install -r $apk
& $adb shell monkey -p $package 1
```

`devices -l` 显示当前连接的模拟器或设备. `install -r` 尝试覆盖安装; 若签名不兼容, Android 会拒绝安装. 启动示例应用后, 按界面操作生成一条文本记录, SharedPreferences 配置和 SQLite 记录, 再进行下列检查.

若应用启动后崩溃, 可查看 Android 运行时错误日志:

```powershell
& $adb logcat -d -v time -s AndroidRuntime:E
```

### 检查应用私有目录

```powershell
& $adb shell run-as $package pwd
& $adb shell run-as $package ls -la
& $adb shell run-as $package ls -la files
& $adb shell run-as $package cat files/analysis_note.txt
& $adb shell run-as $package cat shared_prefs/reverse_lab.xml
& $adb shell run-as $package ls -la databases
```

示例应用会在 `files/analysis_note.txt` 写入文本, 在 `shared_prefs/reverse_lab.xml` 保存键值, 并在 `databases/reverse_lab.db` 中维护 `lab_records` 表. 不同应用创建的文件名和目录不同, 应先用 `ls` 查看实际内容.

![使用 ADB run-as 查看应用私有数据](assets/android-adb/adb-private-data.png)

### 使用 Database Inspector 查看 SQLite

在 Android Studio 中打开 **View > Tool Windows > App Inspection > Database Inspector**, 选择运行中的应用进程和数据库, 再查看表结构及记录. 示例数据库中的 `lab_records` 表保存了界面操作生成的记录.

![Database Inspector 中的 SQLite 表与记录](assets/android-adb/database-inspector.png)

数据库处于使用状态时可能同时出现 `-wal` 或 `-shm` 文件, 它们是 SQLite 的工作文件, 不应当作独立数据库. 若需复制数据库后离线检查, 应先使用 Android Studio 工具或应用提供的安全导出方式, 避免在写入过程中只复制主数据库文件.

## 常见问题与数据重置

- `adb devices` 没有设备时, 确认模拟器已启动; 真机还需启用 USB 调试并接受设备上的授权提示.

- `run-as: package not debuggable` 通常表示安装了 release 变体. 安装项目生成的 debug APK 后重试.

- 找不到包或应用时, 检查 `$package` 是否与模块中的 `applicationId` 一致.

- 只有确认数据可以丢弃时, 才执行 `pm clear`; 该命令会清除应用全部本地数据:

    ```powershell
    & $adb shell pm clear $package
    ```

调试时应记录使用的构建变体, 设备和实际观察结果, 区分“文件不存在”和“读取失败”等不同情况. 先确认失败发生在构建, 安装, 启动还是数据访问阶段, 再检查对应组件和日志.
