---
date: 2026-12-30 23:30:19
title: DLL注入
permalink: dll-inject
publish: true
tags:
  - Cyber
  - 逆向工程
---

# DLL注入

> [DllMain entry point | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/dlls/dllmain)
>
> [Dynamic-Link Library Best Practices | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-best-practices)
>
> [LoadLibraryW | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw)
>
> [CreateRemoteThread | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createremotethread)
>
> [VirtualAllocEx | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex)
>
> [WriteProcessMemory | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-writeprocessmemory)
>
> [QueueUserAPC | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-queueuserapc)
>
> [SetWindowsHookExW | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowshookexw)
>
> [Ten Process Injection Techniques: A Technical Survey | Elastic](https://www.elastic.co/blog/ten-process-injection-techniques-technical-survey-common-and-trending-process) - 进程注入技术综述与示意图
>
> [Can You Run My Code? A Close Look at Process Injection in Windows Malware | ACM AsiaCCS 2025](https://www.diag.uniroma1.it/delia/papers/asiaccs25.pdf) - Windows 进程注入的操作原语与分类
>
> [Covert Malware Launching and Data Encoding | Los Alamos National Laboratory](https://www.osti.gov/servlets/purl/1457292) - 含 DLL 注入概念示意图 (引自 Practical Malware Analysis, Ch. 12)
>
> [Reverse Engineering for Beginners | Dennis Yurichev](https://beginners.re/) - 第 68 章含 PE 导入表/INT/IAT 结构示意图

!!! abstract
    **DLL 注入** (*DLL injection*) 是让目标进程在自身地址空间中加载并执行一个 DLL 的技术. DLL 一旦被 Windows 加载器装入, 它的导出函数、`DllMain` 初始化代码以及 TLS 回调就在目标进程的上下文和权限下执行.

    从实现层次看, 常见方式可分为两类:

    - **运行时注入**: 通过 Windows API 让正在运行的进程加载 DLL, 典型路径是 `CreateRemoteThread` + `LoadLibrary`; 也包括 APC、消息钩子和线程控制等变体.

    - **静态导入注入**: 修改目标 PE 文件的导入表, 让加载器在进程启动时加载指定 DLL, 例如在导入表中追加描述符, 或改写导入目录.

    理解 DLL 注入的基础是 [PE 文件的装载流程](PE文件概述.md#加载与执行流程): 加载器映射映像、解析[导入表](PE文件概述.md#导入表)并填充 IAT、执行 [TLS 回调](PE文件概述.md#TLS-目录), 最后进入程序入口点; DLL 的 `DllMain` 也是在加载阶段被调用的.

## 基本概念与术语

| 术语 | 含义 |
|:---|:---|
| DLL | Windows 动态链接库, 本质上是 PE 映像; 可以由加载器在进程启动时静态导入, 也可以由 `LoadLibrary` 在运行时加载 |
| [导出表](PE文件概述.md#导出表) | DLL 向其他模块公开的函数或数据; `GetProcAddress` 按名称或序号查找其地址 |
| [导入表](PE文件概述.md#导入表) | PE 中描述需要从其他 DLL 获取的函数; 加载器解析它并填充 IAT |
| IAT | 导入地址表; 调用导入函数时通过 IAT 槽位跳转到真实函数地址 |
| `DllMain` | DLL 的可选入口函数; 加载器在进程/线程附加或分离时调用它 |
| 进程地址空间 | 每个进程拥有独立的虚拟地址空间; 注入就是把 DLL 映射到目标进程的地址空间中 |

### DLL 的加载过程

`LoadLibrary` / `LoadLibraryEx` 把 DLL 映像映射到当前进程, 解析其依赖与导入, 处理 TLS, 然后调用 DLL 的 `DllMain(DLL_PROCESS_ATTACH)`. 模块在同一个进程中通常只映射一份, 由引用计数管理; `FreeLibrary` 减少引用计数.

`DllMain` 的 `fdwReason` 主要包括:

- `DLL_PROCESS_ATTACH`: 进程启动或 `LoadLibrary` 把 DLL 装入进程时调用.

- `DLL_THREAD_ATTACH` / `DLL_THREAD_DETACH`: 进程内线程创建/退出时调用, 除非用 `DisableThreadLibraryCalls` 关闭.

- `DLL_PROCESS_DETACH`: 进程退出或 `FreeLibrary` 卸载 DLL 时调用.

加载器在调用 `DllMain` 时持有**加载器锁** (*loader lock*), 因此 `DllMain` 中不宜执行复杂操作, 例如加载其他 DLL、创建线程、等待线程或执行可能阻塞的同步. Microsoft 的 [Dynamic-Link Library Best Practices](https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-best-practices) 建议把初始化工作放到 DLL 导出的显式初始化函数中, 或通过队列/事件推迟到加载器锁之外执行. 若 `DLL_PROCESS_ATTACH` 返回 `FALSE`, `LoadLibrary` 会失败并卸载该 DLL.

DLL 的加载顺序还包括 [TLS 回调](PE文件概述.md#TLS-目录): 静态 TLS 回调通常在 `DllMain` 之前执行, 因而也属于注入后可能首先运行的代码.

![DLL 注入概念示意: 启动器恶意代码位于目标进程之外, 注入后 Malicious DLL 在目标进程地址空间内运行并继承其网络与 I/O 访问能力](assets/dll-inject/dll-injection-concept.png)

上图展示了注入的直观目的: DLL 在另一个进程的上下文中运行, 从而使用该进程可访问的资源.

需要注意进程隔离带来的前提: 注入程序通常需要具有对目标进程的访问权限 (运行完整性级别、会话、权限和受保护进程策略共同决定); 32 位与 64 位进程的地址空间和模块位数不同, 跨位数注入需要专门机制, 不是简单调用一次 `CreateRemoteThread` 就能完成.

## 运行时注入

Windows 进程注入通常围绕三个操作原语展开: 在目标进程中取得或分配可访问的内存区域、向该区域写入数据, 以及让目标进程调度执行这段数据或加载逻辑. 常见注入技术只是把这几个原语映射到不同的 API 组合上.

| 原语 | 常见 API 或机制 | 用途 |
|:---|:---|:---|
| 获取目标进程 | `CreateToolhelp32Snapshot`、`EnumProcesses`、`OpenProcess` | 获取 PID 与进程句柄 |
| 分配远端内存 | `VirtualAllocEx`、`VirtualAlloc2` | 存放 DLL 路径或代码 |
| 写入数据 | `WriteProcessMemory` | 写入路径字符串或其他数据 |
| 触发执行 | `CreateRemoteThread`、`QueueUserAPC`、`SetWindowsHookEx`、`SetThreadContext` | 让目标执行 `LoadLibrary` 或注入代码 |

### 远程线程注入

远程线程注入是经典的 DLL 注入方式, 核心是让目标进程创建一个线程, 并让该线程以 `LoadLibrary` 为起点执行, 参数为存放在目标进程内存中的 DLL 路径.

一般步骤:

1. 枚举目标进程并调用 `OpenProcess` 获取句柄. 根据注入方式申请必要权限, 常见包括 `PROCESS_CREATE_THREAD`、`PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE`, 以及必要时读取进程信息的权限. 访问被拒绝通常与权限或完整性级别有关, 而不是 API 名称问题.

2. 调用 `VirtualAllocEx` 在目标进程中分配内存, 再用 `WriteProcessMemory` 写入 DLL 路径字符串 (包括结尾的 0). 字符串编码应与后续使用的 `LoadLibraryA` 或 `LoadLibraryW` 一致; 仅存放路径数据时, 分配内存无需可执行权限, 但必须允许写入与读取.

3. 取得 `LoadLibraryW` (或 `LoadLibraryA`) 的函数地址作为远程线程入口. 常见写法是在本进程通过 `GetModuleHandleW(L"kernel32.dll")` 和 `GetProcAddress` 取得地址, 再传给 `CreateRemoteThread`.

4. 调用 `CreateRemoteThread`:

    ```c
    hThread = CreateRemoteThread(
        hProcess, NULL, 0,
        (LPTHREAD_START_ROUTINE)pLoadLibraryW,
        remotePath, 0, NULL);
    ```

    目标线程执行 `LoadLibraryW(remotePath)`, 加载器把 DLL 映射进目标进程, 解析依赖并调用 `DllMain(DLL_PROCESS_ATTACH)`. `WaitForSingleObject` 可等待线程结束, 线程退出码通常可用于判断加载结果.

5. 等待加载完成后清理远端缓冲区和句柄 (`VirtualFreeEx`、`CloseHandle`). 若在 `LoadLibrary` 尚未返回前就释放路径字符串, 可能导致加载失败.

6. `NtCreateThreadEx`、`RtlCreateUserThread` 等底层接口可完成类似操作; 不同接口的初始线程状态、参数传递和监控行为有所差异.

!!! info "关于系统模块基址的假设"
    传统 32 位 Windows 中, 同一启动会话内系统 DLL 常映射到各进程相同的基址, 因此可在注入进程中取得 `LoadLibrary` 地址后直接交给目标进程; 但这不是跨版本的绝对保证. 在 64 位、ASLR、跨位数或加固环境中, 应核实模块映射关系, 不能把某个固定地址当作通用事实.

![经典 DLL 注入示意: 注入进程在目标进程中分配内存并创建远程线程, 线程执行加载操作, 将磁盘上的 DLL 映射到目标进程](assets/dll-inject/classic-dll-injection.png)

图中 Malware Process 在目标进程内存中安排数据与线程, 使线程从磁盘把 Malware DLL 装入目标进程.

### APC 注入

**APC** (*Asynchronous Procedure Call*, 异步过程调用) 是 Windows 线程的一种异步回调机制. 每个线程有 APC 队列; `QueueUserAPC` 可以把一个用户态回调加入指定线程的队列, 当该线程进入**可提醒状态** (*alertable wait*) 时, 系统会在该线程上执行队列中的回调函数.

APC 注入的基本思路是:

1. 像远程线程注入一样, 在目标进程内分配并写入 DLL 路径字符串.

2. 通过线程快照 (`CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD)` + `Thread32First` / `Thread32Next`) 找到属于目标进程的线程.

3. 调用 `QueueUserAPC` 把一个回调地址 (常以 `LoadLibraryW` 为目标) 和远端路径参数排入目标线程的 APC 队列.

4. 当目标线程调用 `SleepEx`、`WaitForSingleObjectEx`、`WaitForMultipleObjectsEx`、`MsgWaitForMultipleObjectsEx` 等函数进入可提醒等待时, 回调被执行, 从而加载 DLL.

APC 注入的关键限制在于线程必须进入可提醒状态; 如果目标线程一直不进入可提醒等待, 回调就不会执行. 因此需要选择合适的线程, 或结合其他方式 (如挂起/恢复线程) 促使回调触发. **Early Bird** 变体则是在进程或线程尚未开始正常执行时, 把 APC 排到初始线程再恢复执行.

### 消息钩子注入

Windows 的钩子机制允许程序在系统消息或事件处理链中插入回调函数. `SetWindowsHookEx` 可安装一个钩子过程, 并指定包含该钩子过程代码的 DLL 模块句柄.

当钩子被触发时, 系统会把包含钩子过程的 DLL 映射到需要执行钩子过程的进程地址空间, 并在对应线程的上下文中调用钩子函数. 因此, 如果钩子过程位于一个自定义 DLL 中, 该 DLL 就会在挂载钩子的进程中加载并执行.

使用钩子注入需要注意:

- 钩子类型与作用范围 (线程级/全局) 会影响 DLL 被映射到哪些进程.

- 目标进程需要处理相应消息或进入钩子事件路径; 没有消息循环的控制台程序不一定适合消息钩子注入.

- 32 位与 64 位钩子 DLL 必须与目标进程位数匹配, 且全局钩子受会话、完整性级别和系统策略限制.

- 使用完毕后应通过 `UnhookWindowsHookEx` 移除钩子; 钩子过程内部通常需要调用 `CallNextHookEx` 继续传递事件.

### 其他相关方式

- **AppInit_DLLs**: 通过注册表配置让系统在加载 `user32.dll` 的进程中间接加载指定的 DLL. 现代 Windows 默认限制该机制 (例如安全启动和策略控制), 属于加载器配置而非运行时线程注入.

- **Reflective DLL Injection / 手动映射**: DLL 自带一个加载器 (通常导出为 `ReflectiveLoader`), 在目标进程内存中自行解析 PE 头、映射节、处理重定位和导入表, 并调用 `DllMain`. 它不依赖 `LoadLibrary` 按文件路径加载, 实现更复杂, 常用于需要避免在磁盘上留下轨迹的场景.

- **线程执行劫持**: 通过挂起目标线程、修改其上下文 (`GetThreadContext` / `SetThreadContext`) 或修改入口点, 把执行流重定向到注入代码; 该思路也常见于进程镂空 (Process Hollowing) 等技术.

## 静态导入注入: 修改 PE 导入表

静态导入注入不要求目标进程已经运行, 而是修改 PE 文件的导入目录, 让 Windows 加载器在进程启动时自动加载新增的 DLL 并解析其导出函数. 因为加载器处理导入表发生在程序入口点运行之前, 新增 DLL 的 `DllMain` 会在目标进程早期执行, 效果类似"启动时注入", 且改动持久保存在文件中.

### 导入表结构回顾

PE 可选头的[数据目录](PE文件概述.md#数据目录)第 1 项 (`DataDirectory[1]`) 指向导入目录表. 它由若干个 20 字节的 `IMAGE_IMPORT_DESCRIPTOR` 组成, 以全 0 描述符结束:

| 字段 | 含义 |
|:---|:---|
| `OriginalFirstThunk` | 导入名称表 (INT/ILT) 的 RVA; 每项记录导入函数的名称或序号 |
| `TimeDateStamp` | 未绑定时通常为 0; 绑定导入时记录目标 DLL 的时间戳 |
| `ForwarderChain` | 转发链索引; 未绑定时通常为 0 |
| `Name` | DLL 名称字符串的 RVA |
| `FirstThunk` | 导入地址表 (IAT) 的 RVA |

INT/ILT 是一个以 0 结尾的 32/64 位数组 (对应 PE32/PE32+): 最高位为 1 表示按序号导入, 最高位为 0 表示指向 `IMAGE_IMPORT_BY_NAME` (前 2 字节为 `Hint`, 随后是函数名字符串).

IAT 在磁盘上的初始内容与 INT 相同; 加载器遍历 INT, 在目标 DLL 的导出表中查找函数, 然后把解析后的地址写入 IAT 槽位. 调用方通过 `call/jmp` 访问 IAT 槽位; 加载完成后 IAT 中保存的是函数的实际地址.

![PE 导入表结构示意: IMAGE_IMPORT_DESCRIPTOR 数组、INT/ILT、Hint/Name 表、IAT 以及代码通过 IAT 调用导入函数的关系](assets/dll-inject/pe-import-structure.jpg)

### 追加导入的一般步骤

手动增加一个导入 DLL 和函数时, 核心是让 PE 中同时存在完整的描述符数组、INT、Hint/Name 表、IAT、DLL 名称字符串, 并让数据目录正确指向它. 常见步骤如下:

1. **找到可用的映射空间**.

    新结构必须位于一个有效且可被加载器映射的 RVA 区域, 并拥有对应的文件内容. 可以利用现有节中 `VirtualSize` 与对齐后大小之间的尾部空隙, 也可以在同一节尾部追加数据并扩大节大小, 或新增一个节. 需要同时考虑 RVA 与文件偏移的换算关系, 以及新空间是否覆盖了已有数据.

2. **构造新的导入描述符**.

    新描述符的 `OriginalFirstThunk` 指向新 ILT, `Name` 指向 DLL 名称字符串, `FirstThunk` 指向新 IAT; `TimeDateStamp` 与 `ForwarderChain` 在未绑定场景下通常置 0. 描述符数组必须保持连续, 并以一个新的 20 字节全 0 描述符结束.

3. **构造 ILT、IAT、Hint/Name 与 DLL 名称**.

    ILT 和 IAT 在磁盘上保持相同的 thunk 布局; 按名称导入时, 每个 thunk 指向一个 `IMAGE_IMPORT_BY_NAME` (2 字节 `Hint` + 以 0 结尾的函数名), 列表以 0 结束. DLL 名称字符串也需要以 0 结尾. 所有 RVA 都要与所选位置一致, 并注意 2 字节对齐.

4. **更新数据目录与节属性**.

    若搬移了导入表, 需要把 `DataDirectory[1]` 的 `VirtualAddress` 和 `Size` 改为新表的位置与大小. 若新 IAT 位于只读或仅可执行节中, 加载器无法写入解析后的地址, 应为所在节增加可写属性 (`IMAGE_SCN_MEM_WRITE`, 即 `0x80000000`); 更稳妥的做法是把 IAT 放在本来就允许读写的节中. 若新增了节, 还要同步更新节表、`NumberOfSections`、`SizeOfImage` 等头部字段.

5. **处理绑定导入与校验信息**. 

    若 PE 中存在绑定导入目录 (`DataDirectory[11]`), 其中可能保存了按旧导入表计算的地址或时间戳; 修改导入表后应清空该目录项 (RVA 与 Size 置 0), 避免加载器沿用失效的绑定信息. 修改 PE 会改变文件内容, 已有的[数字签名](../数字签名.md#数字签名)会失效.

6. **保存并用 PE 查看器检查**.

    检查 `DataDirectory[1]` 是否指向新表、描述符链是否以全 0 结束、INT/IAT/Hint/Name/DLL 名称之间的 RVA 引用是否一致, 以及所在节的权限和范围是否正确.

!!! note "静态导入修改的效果边界"
    仅把函数加入导入表, 只会让加载器在启动时加载对应 DLL 并填充 IAT 槽位; 目标程序原有的代码并不会自动调用该函数. 若需要观察或触发新增函数, 通常依靠 DLL 的 `DllMain(DLL_PROCESS_ATTACH)` 初始化行为, 或另行修改调用代码/导出测试函数; 这不是导入表本身能自动完成的.

### 常见错误与排查

| 现象或错误 | 常见原因 | 排查方向 |
|:---|:---|:---|
| 目标程序无法启动, 或加载时报告找不到模块/入口 | 新增模块未找到、导入项解析失败、DLL 位数不匹配 | 检查 DLL 路径搜索顺序、依赖项与 32/64 位一致性 |
| 导入表中看不到新增 DLL | `DataDirectory[1]` 未更新, 或大小/地址错误 | 用 PE 查看器核对目录项、描述符 RVA 与大小 |
| 加载器写入 IAT 时访问失败 | IAT 所在节没有写权限 | 检查节 `Characteristics` 的 `MEM_WRITE` 位与页保护 |
| 修改后程序加载失败但静态检查看似正常 | 旧绑定导入信息未清理, 或描述符缺少结束项 | 清空 Bound Import 目录; 逐项检查描述符数组的零结尾 |
| 数据被破坏或程序运行异常 | 新结构覆盖了原有数据, 或 RVA 超出映射范围 | 对照节表与文件偏移确认空闲区; 检查 `SizeOfImage` 覆盖范围 |
| 修改前能运行, 修改后校验失败 | 数字签名/完整性校验失效 | 确认是否为测试副本; 签名文件需要重新签名 |

可用工具包括 CFF Explorer、PE-Bear、PEview、PE Reviewer 等 PE 查看/编辑工具, 以及十六进制编辑器; 图形工具可以自动重建导入表, 手工编辑则更适合理解加载器如何解释各个字段.

## 验证与调试

注入是否成功, 需要从多个层面验证:

1. **模块层面**: 用 Process Explorer、任务管理器 (或 `tasklist /m`)、`CreateToolhelp32Snapshot(TH32CS_SNAPMODULE)`、`EnumProcessModules` 或调试器模块窗口检查目标进程是否加载了目标 DLL, 以及模块路径与基址是否正确.

2. **代码层面**: 在调试器中查看 DLL 的 `DllMain` 是否被调用、`DllMain` 返回值是否为 `TRUE`, 以及 DLL 的导出函数是否可被调用. 对于线程注入, 也可以观察远程线程是否结束及退出码是否符合预期.

3. **加载时序**: `LoadLibrary` 调用会先映射 DLL、解析其依赖、执行 TLS 回调, 再调用 `DllMain(DLL_PROCESS_ATTACH)`; 挂起/单步调试时应按此顺序理解断点停下的位置.

4. **权限与进程选择**: 确认注入程序与目标进程的位数、会话和完整性级别是否允许访问. 受保护进程、跨会话进程、更高完整性级别进程通常会拒绝普通注入操作; 这类限制属于系统安全模型的一部分, 不是调用次序问题.

5. **静态导入修改**: 除运行后检查模块列表外, 还应先用 PE 查看器确认导入目录与 IAT 结构, 再在调试器中确认加载器是否在入口点前解析了新增导入.

!!! warning "不要在 DllMain 里做复杂初始化"
    `DllMain` 运行在加载器锁之下, 随意调用 `LoadLibrary`、`FreeLibrary`、创建并等待线程或执行阻塞操作可能导致死锁.
    
    需要初始化线程、加载其他模块或执行耗时任务时, 应使用 DLL 导出的显式初始化函数, 或把工作排到加载器锁之外的线程/回调中.

## DLL注入实例

下面三个实例来自同一组实验素材, 每一步都给出所需源码、操作数据、截图与验证结果, 可以脱离原始资料独立阅读和复现. 文中的文件名、地址、偏移与字节值都只对应这些样本; 换成其他文件时必须重新用 PE 查看器和十六进制视图确认.

###  CreateRemoteThread 远程线程注入

#### 注入源码

`MyDLL/Source1.cpp`:

```cpp
#include "stdafx.h"
#include<Windows.h>
void DoSomethings()
{
    MessageBoxW(NULL, L"do some things", L"T", MB_OK);
}

BOOL APIENTRY DllMain(HMODULE hModule,
    DWORD  ul_reason_for_call,
    LPVOID lpReserved
)
{
    switch (ul_reason_for_call)
    {
    case DLL_PROCESS_ATTACH:
    {
        DoSomethings();
    }break;
    case DLL_THREAD_ATTACH:
    case DLL_THREAD_DETACH:
    case DLL_PROCESS_DETACH:
        break;
    }
    return TRUE;
}
```

`src/ConsoleApplication4.cpp`:

```cpp
#include "stdafx.h"
#include <windows.h>
#include <TlHelp32.h>
#pragma warning (disable:4996)

bool AdjustProcessTokenPrivilege()
{
    LUID luidTmp;//locally unique identifier
    HANDLE hToken;
    TOKEN_PRIVILEGES tkp;
    //OpenProcessToken打开与进程相关联的访问令牌
    //GetCurrentProcess获取当前进程的一个句柄
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, &hToken))
        return false;

    if (!LookupPrivilegeValue(NULL, SE_DEBUG_NAME, &luidTmp))
    {
        CloseHandle(hToken);
        return FALSE;
    }
    tkp.PrivilegeCount = 1;
    tkp.Privileges[0].Luid = luidTmp;
    tkp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED;

    if (!AdjustTokenPrivileges(hToken, FALSE, &tkp, sizeof(tkp), NULL, NULL))
    {
        CloseHandle(hToken);
        return FALSE;
    }
    return true;
}

HANDLE GetProcessHandle(LPCWSTR lpName) {
    HANDLE hSnapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (INVALID_HANDLE_VALUE == hSnapshot) {
        return NULL;
    }
    PROCESSENTRY32 pe = { sizeof(pe) };
    BOOL fOK;
    for (fOK = Process32First(hSnapshot, &pe); fOK; fOK = Process32Next(hSnapshot, &pe)) {
        if (!_tcscmp(pe.szExeFile, lpName)) {
            CloseHandle(hSnapshot);
            return OpenProcess(PROCESS_ALL_ACCESS | PROCESS_VM_READ | PROCESS_VM_WRITE,
                               FALSE, pe.th32ProcessID);
        }
    }
    return NULL;
}

int _tmain(int argc, _TCHAR* argv[])
{
    AdjustProcessTokenPrivilege();
    //路径
    LPWSTR szBuf = TEXT("MyDLL.dll");//LPWSTR一个指向unicode编码字符串的32位指针

    //遍历进程
    HANDLE handle = GetProcessHandle(L"test.exe");

    //线程参数地址
    LPVOID lpAdd = VirtualAllocEx(handle, NULL, wcslen(szBuf) + 10,
                                  MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    int a = GetLastError();
    if (NULL == lpAdd) {
        return 1;
    }

    //写入远程进程
    BOOL bRet = WriteProcessMemory(handle, lpAdd, szBuf, wcslen(szBuf) + 10, NULL);
    if (!bRet) {
        return 2;
    }

    //创建远程线程
    HANDLE hThreadHandle = CreateRemoteThread(
        handle,
        NULL,
        0,
        (LPTHREAD_START_ROUTINE)LoadLibrary,
        lpAdd,
        0,
        NULL);

    return 0;
}
```

- 注入器先通过 `OpenProcessToken`、`LookupPrivilegeValue(SE_DEBUG_NAME)` 与 `AdjustTokenPrivileges` 启用调试权限, 再用 `CreateToolhelp32Snapshot` / `Process32First` / `Process32Next` 按进程名 `test.exe` 查找 PID, 并调用 `OpenProcess` 取得句柄.

- `VirtualAllocEx` 在目标进程分配内存, `WriteProcessMemory` 写入宽字符路径 `MyDLL.dll`; `CreateRemoteThread` 的入口设为 `LoadLibrary`, 参数为远端路径地址.

- 用 `wcslen(szBuf) + 10` 作为 `WriteProcessMemory` 的字节数, 并在 Unicode 工程中让 `LoadLibrary` 展开为宽字符版本; 更通用的实现应按 `(wcslen(szBuf) + 1) * sizeof(wchar_t)` 计算包含结尾 0 的字节数, 并显式匹配 `LoadLibraryW`/`LoadLibraryA` 与字符串编码.

#### 操作步骤与截图

1. 首先准备好实验源码及注入目标:

    ![](assets/dll-inject/inject-01-files.png)

2. 运行 `test.exe`, 目标进程打开标题为"线程"的窗口 (其中文本框中显示 `1000`, 并有"开始"按钮); 保持这个窗口运行:

    ![](assets/dll-inject/inject-02-target.png)

3. 直接运行 `src/Debug/ConsoleApplication4.exe` 时, 系统弹出 `ConsoleApplication4.exe - 系统错误` 对话框:

    ![旧版 ConsoleApplication4.exe 提示找不到 ucrtbased.dll](assets/dll-inject/inject-03-old-error.png)

    这说明旧的调试版本依赖的运行时库在当前环境中不可用, 算环境问题, 与实验内容无关, 用 Visual Studio 打开工程并重新编译即可解决.

4. 用 Visual Studio 打开 `ConsoleApplication4.sln`, 在顶部菜单选择"生成" -> "重新生成解决方案" (截图中还可见 `ConsoleApplication4.cpp` 中 `VirtualAllocEx`、`WriteProcessMemory`、`CreateRemoteThread` 的代码):

    ![](assets/dll-inject/inject-04-vs-rebuild.png)

5. 保持 `test.exe` 运行, 运行重新编译生成的 `ConsoleApplication4.exe`. 目标进程弹出标题为 `T`、内容为 `do some things` 的提示框; 该弹窗是 `MyDLL.dll` 的 `DllMain(DLL_PROCESS_ATTACH)` 调用 `DoSomethings()` 产生的:

    ![](assets/dll-inject/popup-do-some-things.png)

6. 打开 Process Explorer, 用 Find -> Find Handle or DLL 搜索 `MyDLL`. 结果中进程为 `test.exe`, 类型为 `DLL`, 名称指向实验目录中的 `MyDLL.dll` (截图经过处理, 隐去了路径前缀):

    ![](assets/dll-inject/inject-05-procexp.png)

### CFF Explorer 修改导入表

#### 被导入 DLL 源码

`Win32Project1/Win32Project1/dllmain.cpp` 导出了 `dummy` 函数, 并在 `DLL_PROCESS_ATTACH` 时调用 `DoSomethings()`:

```cpp
#include "stdafx.h"
#include <urlmon.h>
#include <tchar.h>
#include <windows.h>

#pragma comment(lib, "Ws2_32.lib")
#pragma comment(lib, "urlmon.lib")

#ifdef __cplusplus
extern "C" {
#endif
    __declspec(dllexport) void dummy() {
        return;
    }
#ifdef __cplusplus
}
#endif

void DoSomethings()
{
    MessageBoxW(NULL, L"do some things", L"T", MB_OK);
}

BOOL APIENTRY DllMain(HMODULE hModule,
                       DWORD  ul_reason_for_call,
                       LPVOID lpReserved)
{
    switch (ul_reason_for_call)
    {
    case DLL_PROCESS_ATTACH:
    {
        DoSomethings();
    }
    case DLL_THREAD_ATTACH:
    case DLL_THREAD_DETACH:
    case DLL_PROCESS_DETACH:
        break;
    }
    return TRUE;
}
```

#### 操作步骤与截图

1. 保持 `test.exe` 运行. 实验目录中有 `Win32Project1.dll`、`CFF Explorer_8.0_hh.exe` 与 `test.exe`:

    ![](assets/dll-inject/cff-01-files.png)

2. 用 CFF Explorer 打开 `test.exe`, 在左侧树中选择"导入添加" (Import Adder). 点击"添加"选择 `Win32Project1.dll`, 在下方的导出函数列表中可以看到 `00000001 - dummy`; 勾选"重建与 OFTs":

    ![](assets/dll-inject/cff-02-import-adder.png)

3. 点击"重建导入表"按钮, CFF Explorer 弹出提示"正确重建导入表":

    ![](assets/dll-inject/cff-03-rebuild-confirm.png)

4. 保存修改后的文件, 文件名为 `test_p_import.exe`:

    ![](assets/dll-inject/cff-04-save-as.png)

5. 运行 `test_p_import.exe`, 出现标题为 `T`、内容为 `do some things` 的提示框:

    ![](assets/dll-inject/popup-do-some-things.png)

6. 用 Process Explorer 搜索 `Win32Project1.dll`, 可以看到 `test_p_import.exe` 加载了该 DLL (截图中的路径前缀已隐去):

    ![](assets/dll-inject/cff-05-procexp.png)

- CFF Explorer 修改的是目标文件的导入表, 使 Windows 加载器在 `test_p_import.exe` 启动时自动加载 `Win32Project1.dll` 并解析其导出表.

- 该路径使用的 DLL 是 `Win32Project1.dll`; 与实例 3 手工修改使用的 `MyDll.dll` 不同, 但都通过 `DllMain(DLL_PROCESS_ATTACH)` 弹出同样的 `do some things` 提示框来提供可观察的加载证据.

- 与实例 1 的远程线程注入相比, 本方法修改了磁盘上的 PE 文件, 注入效果从程序启动开始生效, 且进程退出后仍然保留在文件中.

### 手工修改 PE 导入表

本实例将 `NOTEPAD.EXE` 复制为 `NOTEPAD_patch.EXE`, 手工向导入表中加入 `MyDll.dll` 与函数 `dummy`.

被导入的 `MyDll.dll` 使用与实例 2 相同的源码逻辑 (`MyDll/MyDll.cpp`: `__declspec(dllexport) void dummy()` 与 `DLL_PROCESS_ATTACH` 弹窗).

#### 样本中的地址换算

本样本的 `.text` 节中, RVA 与文件偏移的差值为 `0xC00`, 即:

```text
RAW = RVA - 0xC00   (对 .text 节内的地址)
```

例如, 原导入表 RVA `0x7604` 对应文件偏移 `0x6A04`; 新结构 RVA `0x8750` 对应文件偏移 `0x7B50`, `0x8760` -> `0x7B60`, `0x8770` -> `0x7B70`, `0x8780` -> `0x7B80`. `.rsrc` 节尾空闲区 RVA `0x12F20` 对应文件偏移 `0x10320`.

#### 备份并查看原始导入表

将 `NOTEPAD.EXE` 复制为 `NOTEPAD_patch.EXE` 后, 用 PEview 打开原文件, 在左侧展开 `SECTION .text` -> `IMPORT Directory Table` 与 `IMPORT Address Table`. 右键窗口中的红色标注显示了导入目录表与导入地址表的位置:

![PEview 中 NOTEPAD.EXE 的导入目录表](assets/dll-inject/manual-01-peview-import.png)

原始导入表信息:

| 项目 | 值 |
|:---|:---|
| `DataDirectory[1]` (Import) | RVA `0x7604`, Size `0xC8` (200 B) |
| 文件偏移范围 | `0x6A04`–`0x6ACB` |
| 有效描述符 | 9 个, 每项 20 字节 (从 `0x6A04` 到 `0x6AB7`) |
| 结束描述符 | `0x6AB8` 起 20 字节全 0 |
| 原始导入的 DLL | comdlg32、SHELL32、WINSPOOL.DRV、COMCTL32、msvcrt、ADVAPI32、KERNEL32、GDI32、USER32 |

每个描述符的前 4 字节为 `OriginalFirstThunk`, 随后依次是 `TimeDateStamp`、`ForwarderChain`、DLL 名称 RVA 和 IAT RVA (`FirstThunk`). 表中 `TimeDateStamp` 与 `ForwarderChain` 均为 `FFFFFFFF`.

#### 选中并复制原始 200 字节导入表

在 C32Asm 中打开 `NOTEPAD.EXE` 并切换到十六进制视图 (工具栏的 `HEX` 标签), 使用 `Ctrl+G` 跳转到 `6A04`. 使用"定义选择块"把起点设为 `6A04`、终点设为 `6ACB`:

![C32Asm 中选择导入表 6A04 到 6ACB](assets/dll-inject/manual-02-select-import.png)

确认后选中区域覆盖 200 字节 (底部状态栏显示 `200 字节`):

![C32Asm 中选中的 200 字节导入表](assets/dll-inject/manual-02b-selected-bytes.png)

复制这段二进制数据. 由于 C32Asm 在编辑过程中频繁闪退, 后续粘贴改在 VS Code 的十六进制编辑器中完成.

#### 在原表后寻找空闲空间

原导入表末尾紧跟着其他数据, 没有 20 字节的空地直接追加描述符. 观察 `.rsrc` 节:

| 项目 | 值 |
|:---|:---|
| `.rsrc` 的 `VirtualSize` / `SizeOfRawData` | `0x7F20` / `0x8000` |
| 尾部未使用的字节数 | `0x8000 - 0x7F20 = 0xE0` (224 B) |
| 文件空闲区 | `0x10320`–`0x103FF` |
| 对应 RVA | `0x12F20` |

在 VS Code 十六进制编辑器中跳转到 `0x10320`, 这些位置当前填满 `XPADDING` 模式:

![NOTEPAD_patch.EXE 在文件 0x10320 处的 XPADDING 空闲区](assets/dll-inject/manual-03-rsrc-padding.png)

新导入表需要: 原 9 个描述符 (180 B) + 新描述符 (20 B) + 新结束描述符 (20 B) = 220 B (`0xDC`), 可以放进这 224 字节的空闲区.

#### 把原导入表搬到 `.rsrc` 节尾

在 VS Code 十六进制编辑器中打开 `NOTEPAD_patch.EXE`, 跳转到 `0x6A04`, 选中 `0xC8` (200) 字节并复制; 再跳转到 `0x10320`, 使用粘贴对话框, 选择"粘贴为: Hex"和"粘贴模式: 替换", 点击"替换 200 字节":

![在 0x10320 处以 Hex 模式替换 200 字节](assets/dll-inject/manual-04-paste.png)

粘贴完成后, `0x10320` 起的 200 字节 (至 `0x103E7`) 与原导入表完全相同; 其中 `0x103D4` 是搬移后的原空描述符 (20 个 0):

![0x10320 处搬移后的导入表内容](assets/dll-inject/manual-04-copied-table.png)

#### 写入新描述符与新结束描述符

1. 把 `0x103D4` 起的 20 字节改写为 `MyDll.dll` 的 `IMAGE_IMPORT_DESCRIPTOR`:

    | 字段 | 值 | 小端字节 |
    |:---|:---|:---|
    | `OriginalFirstThunk` | `0x00008750` | `50 87 00 00` |
    | `TimeDateStamp` | `0xFFFFFFFF` | `FF FF FF FF` |
    | `ForwarderChain` | `0xFFFFFFFF` | `FF FF FF FF` |
    | `Name` | `0x00008760` | `60 87 00 00` |
    | `FirstThunk` | `0x00008770` | `70 87 00 00` |

    完整的 20 字节为:

    ```text
    50 87 00 00  FF FF FF FF  FF FF FF FF  60 87 00 00  70 87 00 00
    ```

    ![在 0x103D4 写入新的 MyDll.dll 导入描述符](assets/dll-inject/manual-05-new-descriptor.png)

2. 在 `0x103E8`–`0x103FB` 写入 20 个 `00`, 作为新的结束描述符 (覆盖原来的 `XPADDING` 开头):

    ![在 0x103E8 写入 20 字节全 0 的新结束描述符](assets/dll-inject/manual-06-terminator.png)

    此时新导入表位于 `0x10320`–`0x103FB`, 共 220 字节 (`0xDC`). 注意: 原表里描述符中的 `TimeDateStamp`/`ForwarderChain` 是 `FFFFFFFF`, 复制过去后保持不变.

#### 写入 INT、DLL 名称、IAT 与 Hint/Name 结构

把辅助结构放在 `.text` 节内的空闲位置. 按 `RAW = RVA - 0xC00` 换算, 文件偏移为 `RVA - 0xC00`:

| 结构 | RVA | 文件偏移 | 写入的字节 (十六进制) | 说明 |
|:---|:---|:---|:---|:---|
| INT (ILT) | `0x8750` | `0x7B50` | `80 87 00 00 00 00 00 00` | 第一项指向 RVA `0x8780`; 第二项为 0, 结束 |
| DLL 名称字符串 | `0x8760` | `0x7B60` | `4D 79 44 6C 6C 2E 64 6C 6C 00` | ASCII: `MyDll.dll\0` |
| IAT | `0x8770` | `0x7B70` | `80 87 00 00 00 00 00 00` | 初值与 INT 相同; 加载时被加载器改写 |
| `IMAGE_IMPORT_BY_NAME` | `0x8780` | `0x7B80` | `00 00 64 75 6D 6D 79 00` | `Hint = 0x0000`, ASCII: `dummy\0` |

各结构写入后的十六进制视图:

- INT (文件偏移 `0x7B50`):

    ![在 0x7B50 写入 INT 列表](assets/dll-inject/manual-07-int.png)

- DLL 名称 (文件偏移 `0x7B60`):

    ![在 0x7B60 写入 MyDll.dll 字符串](assets/dll-inject/manual-08-dll-name.png)

- IAT (文件偏移 `0x7B70`):

    ![在 0x7B70 写入 IAT 初值](assets/dll-inject/manual-09-iat.png)

- Hint/Name (文件偏移 `0x7B80`):

    ![在 0x7B80 写入 Hint=0 与 dummy 字符串](assets/dll-inject/manual-10-hint-name.png)

这些 RVA 在本样本中位于 `.text` 的未使用区域; 复现其他文件时, 必须先用 PE 查看器核对节表范围、内存映射与已有数据, 确认所选位置为空闲且落在可映射区间内.

#### 修改数据目录、节属性与绑定导入目录

1. 修改 `DataDirectory[1]` (Import) 目录项, 使其指向搬移后的新表. 该目录项位于文件偏移 `0x160`, 8 字节由原来的 RVA `0x7604`、Size `0xC8` 改为 RVA `0x12F20`、Size `0xDC`:

    ```text
    修改前: 04 76 00 00  C8 00 00 00   (RVA 0x7604, Size 0xC8)
    修改后: 20 2F 01 00  DC 00 00 00   (RVA 0x12F20, Size 0xDC)
    ```

    ![在文件偏移 0x160 处把 DataDirectory[1] 改为 RVA 0x12F20、Size 0xDC](assets/dll-inject/manual-11-datadir.png)

2. 给 `.text` 增加写权限. IAT 位于 RVA `0x8770` (在 `.text` 节内), 加载器解析 `dummy` 后要把真实函数地址写入该 IAT 槽位, 因此需要 `.text` 可写. 在节表 `.text` 项的 `Characteristics` 字段 (文件偏移 `0x1FC`) 把 `0x60000020` 改为 `0xE0000020`:

    ```text
    修改前: 20 00 00 60   (0x60000020 = CODE | EXECUTE | READ)
    修改后: 20 00 00 E0   (0xE0000020 = 原属性 + MEM_WRITE 0x80000000)
    ```

    ![在文件偏移 0x1FC 处给 .text 增加 MEM_WRITE 属性](assets/dll-inject/manual-12-characteristics.png)

3. 清空绑定导入目录 (`DataDirectory[11]`). 其原值为 RVA `0x250`、Size `0xD0`, 位于文件偏移 `0x1B0`, 将 8 字节改为全 0, 避免加载器沿用旧绑定信息导致加载失败:

    ![在文件偏移 0x1B0 处把绑定导入目录项清零](assets/dll-inject/manual-13-bound-import.png)

#### 保存并验证

保存 `NOTEPAD_patch.EXE` 后运行它, 出现标题为 `T`、内容为 `do some things` 的提示框:

![运行修改后的 NOTEPAD_patch.EXE 出现提示框](assets/dll-inject/popup-do-some-things.png)

用 CFF Explorer 或 PE 查看器打开 `NOTEPAD_patch.EXE`, 在"导入目录"中可以看到新增的 `MyDll.dll` 项:

![CFF Explorer 中 NOTEPAD_patch.EXE 的导入目录新增 MyDll.dll](assets/dll-inject/manual-14-import-table.png)

需要区分: 被导入的 `dummy` 函数本身没有被目标程序调用, 弹窗来自 `MyDll.dll` 的 `DllMain(DLL_PROCESS_ATTACH)` 中调用的 `DoSomethings()`; 导入表的作用是让加载器在启动时加载 DLL 并解析 `dummy`, 从而触发 `DllMain`.

### 三种方法的结果对比

| 方法 | 关键操作 | 持久性/作用时机 | 实验验证 |
|:---|:---|:---|:---|
| CreateRemoteThread + LoadLibrary | 启用调试权限, 枚举进程, `VirtualAllocEx` + `WriteProcessMemory` + `CreateRemoteThread` | 运行时注入, 进程退出即消失 | `test.exe` 出现 `do some things` 弹窗; Process Explorer 显示 `MyDLL.dll` |
| CFF Explorer 改导入表 | 导入添加 `Win32Project1.dll`/`dummy`, 重建导入表, 另存为 `test_p_import.exe` | 修改文件, 启动时由加载器导入 | 弹窗出现; Process Explorer 显示 `Win32Project1.dll` |
| 手工改 PE 导入表 | 搬移导入表到 `.rsrc` 尾部, 写描述符/INT/IAT/Hint-Name, 改 `DataDirectory[1]`/`.text` 属性/绑定导入 | 修改文件, 启动时由加载器导入 | `NOTEPAD_patch.EXE` 弹窗; 导入目录可见 `MyDll.dll` |
