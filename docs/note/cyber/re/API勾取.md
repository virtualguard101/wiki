---
date: 2026-12-31 00:15:06
title: API勾取
permalink: api-hooking
publish: true
tags:
  - Cyber
  - 逆向工程
---

# API勾取

> [DebugActiveProcess | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/debugapi/nf-debugapi-debugactiveprocess)
>
> [WaitForDebugEvent | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/debugapi/nf-debugapi-waitfordebugevent)
>
> [GetThreadContext | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadcontext)
>
> [SetThreadContext | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadcontext)
>
> [ContinueDebugEvent | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/debugapi/nf-debugapi-continuedebugevent)
>
> [Overview of Interception | Microsoft Detours Wiki](https://github.com/microsoft/Detours/wiki/OverviewInterception) - 内联拦截与 trampoline 结构说明
>
> [Detours: Binary Interception of Win32 Functions | USENIX NT 1999](https://www.usenix.org/legacy/publications/library/proceedings/usenix-nt99/full_papers/hunt/hunt.pdf) - Detours 原始论文与拦截控制流图
>
> [Rootkit Book Chapter | Sparks, Embleton, Zou (UCF)](http://www.cs.ucf.edu/~czou/research/Rootkit-BookChapter.pdf) - IAT 钩取与内联钩取示意图

!!! abstract
    **API 钩取** (*API hooking*) 是在函数调用路径上插入钩子代码, 使调用先经过钩子, 再由钩子决定是否、如何调用原函数的技术. 钩子可以只记录调用, 也可以检查或修改参数、返回值, 甚至完全替换原函数的行为.

    常见的用户态实现方式有:

    - **IAT 钩取**: 修改进程内存中导入地址表的函数指针.

    - **内联钩取** (*inline hook*): 修改目标函数入口的机器指令, 跳转到钩子函数, 并通过 trampoline 保留原函数功能.

    - **断点钩取**: 在目标函数入口写入 `0xCC` (INT3), 由调试器捕获断点异常后处理.

    这些方法都在运行时修改内存中的代码或指针, 通常不修改磁盘上的文件; 与其相关的 DLL 加载、导入表和线程上下文可参见 [DLL注入](DLL注入.md)、[PE 文件概述中的导入表](PE文件概述.md#导入表)与 [x86-64 汇编基础中的函数调用与栈](../../lang/asm/x86-64汇编基础.md#函数调用与栈).

## 基本概念与术语

| 术语 | 含义 |
|:---|:---|
| 目标函数 / 原函数 | 被钩取的那个函数或 API |
| 钩子函数 / detour | 拦截后先执行的函数; 它可以处理参数、调用原函数或直接返回 |
| trampoline (跳板) | 在内联钩取中保存被覆盖的原指令, 执行后再跳回原函数剩余部分的代码块 |
| IAT | 导入地址表; 进程内保存导入函数真实地址的指针数组 |
| INT3 / `0xCC` | x86 断点指令, 执行时触发断点异常 `#BP` |
| 调试事件 | 调试器通过 `WaitForDebugEvent` 收到的进程/线程/异常事件 |
| 线程上下文 | 包括 `EIP`/`RIP`、`ESP`/`RSP`、通用寄存器与标志位等线程状态 |
| 调用约定 | 参数与返回值的传递方式; x86 常见 `stdcall` 将参数压栈, x64 的前 4 个参数使用寄存器 |

理解 API 钩取的关键是看清一次调用的完整路径: 调用者发出 `call`, 控制转移到目标函数入口; 如果能在"寻找目标地址"或"目标函数入口"这两处之一加入自己的跳转, 就能截获这次调用.

## 钩取的基本机制

![](assets/api-hooking/detours-invocation.png)

上图展示的是一个 Detours 控制流示意: 无拦截时 Source Function 调用 Target Function; 拦截后调用先进入 Detour Function, 可选择经 Trampoline 调用 Target Function, 返回时再经过 Detour 回到 Source Function.

图中的编号说明:

1. 无拦截时, 调用直接到达目标函数, 执行完直接返回.

2. 有拦截时, 调用先进入钩子函数 (detour).

3. 钩子可以选择调用 trampoline; trampoline 执行被搬移的原函数开头指令, 再进入目标函数剩余部分.

4. 目标函数执行完返回 trampoline, 再回到钩子.

5. 钩子完成后续处理并返回调用者.

这种"钩子 + 可选调用原函数"的模型是 Detours、IAT 钩取和多数用户态 API 钩取框架共同的基础. 下面分别说明几种实现方式.

### IAT 钩取

Windows 加载 PE 时, 加载器解析[导入表](PE文件概述.md#导入表), 把每个导入函数的真实地址写入进程内的 IAT 槽位. 调用方编译出的导入调用通常通过 `call dword ptr [IAT 槽]` 或对应的跳转桩间接跳转, 因此所有经过这个 IAT 槽的调用都会先解引用槽位中的地址.

IAT 钩取的做法是:

1. 取得钩子函数在目标进程内的地址 (通常需要先把包含钩子的 DLL 注入目标进程, 或直接把钩子代码写入目标进程可执行内存).

2. 把目标 IAT 槽从指向原函数改为指向钩子函数; 钩子可以把原来的函数地址保存在变量中, 需要时再转调原函数.

3. 恢复时把 IAT 槽写回原地址.

![](assets/api-hooking/iat-hook.png)

上图 A 为正常路径, IAT 中的 OpenFile 项指向 KERNEL32.DLL 的 OpenFile 代码; 下图 B 为被改写后的路径, IAT 项指向注入的代码, 再由注入代码决定是否调用原函数.

图中 A 与 B 的区别只有 IAT 槽中的指针:

- A (正常路径): 应用代码执行 `call [0x00402000]`, IAT 表项中的 `0x7F000000` 指向 `KERNEL32.DLL` 中的 `OpenFile`.

- B (被钩取): IAT 表项被改为 `0x78000000`, 指向注入的 `Malicious Code`; 应用代码的调用指令没有变化, 但实际执行流已经进入注入代码.

IAT 钩取的特点是只修改指针, 不修改目标函数本身的指令. 它的局限也很明确:

- 只对通过该 IAT 槽发起的调用有效; 如果程序直接调用函数地址, 或通过 `GetProcAddress` 自己保存函数指针, 就不会经过这个槽位.

- 需要能修改目标进程的 IAT 所在内存页; 若该页是只读的, 需要临时调用 `VirtualProtect` 等 API 修改页保护.

- 钩子的作用范围是单个模块中的单个 IAT 槽; 多个模块需要分别钩取.

### 内联钩取与 Trampoline

内联钩取直接修改目标函数入口的机器码. 因为 x86/x64 指令长度可变, 写入一条跳转指令时不能覆盖半条指令, 通常需要:

1. 反汇编目标函数入口的若干条完整指令, 直到覆盖的字节数足够容纳一条跳转指令 (x86 上 `E9 rel32` 为 5 字节; x64 上的跳转可能需要更多字节).

2. 把被覆盖的原指令复制到独立分配的 trampoline 内存中, 并在 trampoline 末尾追加跳回目标函数剩余部分 (`TargetFunction + N`) 的跳转. 复制时还要修正相对寻址指令, 否则指令搬到新地址后目标会出错.

3. 把目标函数入口改为跳转到钩子函数; 钩子调用 trampoline 就等于调用未受拦截的原函数.

4. 修改代码页保护为可写, 写入后恢复保护, 并刷新指令缓存 (Windows 上为 `FlushInstructionCache`). 修改多线程进程时还需要暂停其他线程或使用事务式更新, 避免其他线程执行到只改了一半的指令.

![](assets/api-hooking/detours-trampoline.png)

左侧为挂钩前, TargetFunction 开头是 push ebp; mov ebp,esp 等指令, Trampoline 是一条跳回 TargetFunction 的跳转; 右侧为挂钩后, TargetFunction 入口被 jmp DetourFunction 覆盖, 原来的前几条指令被搬入 Trampoline, 末尾跳到 TargetFunction+5.

[Microsoft Detours 的原始论文](https://www.usenix.org/legacy/publications/library/proceedings/usenix-nt99/full_papers/hunt/hunt.pdf)和官方文档把这种机制概括为: 在目标函数开头写入无条件跳转, 把被移走的开头指令保存到 trampoline, 并让 trampoline 跳回原函数的剩余部分. 

与 IAT 钩取相比, 内联钩取能拦截所有调用目标函数的位置 (包括直接调用和通过函数指针的调用), 但实现复杂度和稳定性风险更高, 尤其是遇到短函数、相对跳转指令、热补丁 (hotpatch) 区域、多线程竞争和并发还原时.

### 断点钩取 (INT3 / 调试异常)

断点钩取利用 CPU 的软件断点指令 `INT3`, 其机器码为单字节 `0xCC`. 在目标函数入口写入 `0xCC` 后, 任何执行到该入口的线程都会触发断点异常 `#BP` (`EXCEPTION_BREAKPOINT`).

配合 Windows 调试 API, 处理流程通常是:

1. 调试器用 `DebugActiveProcess(pid)` 附加目标进程, 并调用 `WaitForDebugEvent` 等待调试事件.

2. 第一次收到 `CREATE_PROCESS_DEBUG_EVENT` 时, 通过 `GetProcAddress(GetModuleHandleA("kernel32.dll"), "WriteFile")` 等接口取得目标函数地址.

3. 用 `ReadProcessMemory` 备份入口的第一个字节, 再用 `WriteProcessMemory` 写入 `0xCC`.

4. 目标进程调用目标函数时, 调试器收到 `EXCEPTION_BREAKPOINT`; 检查异常地址是否等于目标函数入口, 以免把其他断点/异常误当成自己的钩子.

5. 恢复入口的原字节; 通过 `GetThreadContext` 读取线程上下文与调用栈, 按调用约定取得目标函数的参数, 可以在此时读取或修改参数指向的数据.

6. 将上下文中的 `EIP` 复位到目标函数入口 (执行 `INT3` 后 `EIP` 已指向下一条指令), 通过 `SetThreadContext` 写回, 再调用 `ContinueDebugEvent` 让目标线程重新执行原始第一条指令.

7. 若需要拦截下一次调用, 在放行后重新写入 `0xCC`. 每次调用都会经历一次"断点异常 → 处理 → 恢复 → 继续 → 再下断点"的过程.

断点钩取只需要改写一个字节, 不需要像内联钩取那样反汇编和搬移指令; 但它的开销较大, 且依赖调试器附加到目标进程 (受权限、调试保护、线程并发等限制). 在实验和调试中, 这种机制也解释了调试器软件断点的基本原理. 具体 API 与调用约定细节可参考 [Microsoft Learn 的调试 API 文档](https://learn.microsoft.com/en-us/windows/win32/api/debugapi/nf-debugapi-debugactiveprocess)与[汇编中的函数调用与栈](../../lang/asm/x86-64汇编基础.md#函数调用与栈).

### 其他常见钩取位置

| 方式 | 修改对象 | 主要作用范围 | 备注 |
|:---|:---|:---|:---|
| IAT 钩取 | 进程内导入地址表槽位 | 经过该 IAT 槽的调用 | 需要先有代码或 DLL 进入目标进程 |
| 内联钩取 | 目标函数入口机器码 | 所有调用目标函数的代码 | 需要 trampoline、指令修复与缓存刷新 |
| INT3 断点钩取 | 目标函数首字节 (`0xCC`) | 被调试进程中的调用 | 由调试器捕获异常, 开销较大 |
| EAT 钩取 | DLL 导出地址表 | 通过该 DLL 导出地址查找得到的调用 | 影响 `GetProcAddress` 等解析路径 |
| 代理 DLL / 转发 | DLL 文件或导出转发 | 加载该 DLL 的进程 | 属于加载/模块替换层面 |
| 内核钩取 | SSDT、内核函数等 | 全系统调用路径 | 需要内核态权限, 不在用户态 API 钩取范围内 |

## 实现时的常见要点

- **调用约定**: 钩子必须了解目标函数的参数如何传递. x86 `stdcall` 调用中, 返回地址在 `[ESP]`, 第一个参数在 `[ESP+4]`, 后续参数依次向上; x64 Microsoft 调用约定使用 `RCX`、`RDX`、`R8`、`R9` 传递前 4 个参数, 并在栈上保留影子空间. 直接套用 32 位栈偏移到 64 位进程会读错参数.

- **内存保护与指令缓存**: 修改代码页前通常要用 `VirtualProtect` 将页面设为可写, 修改完成后恢复原保护; 修改可执行代码后应调用 `FlushInstructionCache`. 修改 IAT 时也应注意所在页是否可写.

- **线程安全**: 内联修改涉及多条指令, 若其他线程正在执行目标函数开头, 可能出现半修改状态; 实际库会挂起其他线程或使用事务机制. 断点钩取虽然只改 1 字节, 但多线程同时进入目标函数也会带来竞争, 需要处理异常顺序与恢复时机.

- **原函数调用与重入**: 钩子如果需要调用原函数, 应使用 trampoline 或保存的原函数指针; 如果钩子内部再次调用同一个被钩取的 API, 要避免无限递归.

- **地址与位数**: 不要硬编码模块基址或函数地址; 运行时应通过模块句柄和导出解析获取地址. 32 位与 64 位进程的指针宽度、调用约定和系统 DLL 映射关系不同.

## 实例: 用调试器在 WriteFile 入口设置断点

下面的实例目标是 32 位记事本 `NOTEPAD.EXE`: 调试器在 `kernel32!WriteFile` 入口写入 `0xCC`, 每次保存文件时读取 `WriteFile` 的参数缓冲区, 将其中的小写字母按 `a→b, ..., z→a` 位移后写回, 然后恢复原字节并继续执行原 `WriteFile`. 记事本界面不会提示任何异常, 但最终写入 `F1.txt` 的内容已发生变化.

### 源码要点

`WriteFD/WriteFD.cpp` 中负责设置断点的函数:

```cpp
LPVOID pWriteFile = NULL;
HANDLE hProcess, hThread;
BYTE INT3 = 0xCC;
BYTE OriginalByte = 0;

BOOL OnCreateProcessDebugEvent(LPDEBUG_EVENT pde) {
    // 32 位进程中 kernel32.dll 基址相同, 本地取得的 WriteFile 地址在目标进程中也可用
    pWriteFile = GetProcAddress(GetModuleHandleA("kernel32.dll"), "WriteFile");
    hProcess = ((CREATE_PROCESS_DEBUG_INFO)pde->u.CreateProcessInfo).hProcess;
    hThread  = ((CREATE_PROCESS_DEBUG_INFO)pde->u.CreateProcessInfo).hThread;

    // 先备份入口首字节, 再写入 0xCC 设置 INT3 断点
    ReadProcessMemory(hProcess, pWriteFile, &OriginalByte, sizeof(BYTE), NULL);
    WriteProcessMemory(hProcess, pWriteFile, &INT3, sizeof(BYTE), NULL);
    return TRUE;
}
```

异常处理函数的核心逻辑:

```cpp
BOOL OnExceptionDebugEvent(LPDEBUG_EVENT pde) {
    CONTEXT ctx;
    PBYTE buf = NULL;
    DWORD nBytesToWrite, dataAddr, i;
    PEXCEPTION_RECORD per = &pde->u.Exception.ExceptionRecord;

    if (EXCEPTION_BREAKPOINT == per->ExceptionCode &&
        pWriteFile == per->ExceptionAddress) {
        // 1. 恢复原字节, 读取断点线程上下文
        WriteProcessMemory(hProcess, pWriteFile, &OriginalByte, sizeof(BYTE), NULL);
        ctx.ContextFlags = CONTEXT_CONTROL;
        GetThreadContext(hThread, &ctx);

        // 2. 按 x86 stdcall 栈布局取第 2、3 个参数:
        //    [ESP+0x8] = lpBuffer, [ESP+0xC] = nBytesToWrite
        ReadProcessMemory(hProcess, (LPVOID)(ctx.Esp + 0x8), &dataAddr, sizeof(DWORD), NULL);
        ReadProcessMemory(hProcess, (LPVOID)(ctx.Esp + 0xC), &nBytesToWrite, sizeof(DWORD), NULL);

        // 3. 读取缓冲区, 把 a-z 后移一位 (z 回绕到 a), 再写回目标进程
        buf = (PBYTE)malloc(nBytesToWrite + 1);
        memset(buf, 0, nBytesToWrite + 1);
        ReadProcessMemory(hProcess, (LPVOID)dataAddr, buf, nBytesToWrite, NULL);
        for (i = 0; i < nBytesToWrite; i++) {
            if (0x61 <= buf[i] && buf[i] <= 0x7A)
                buf[i] = 0x61 + (buf[i] - 0x61 + 1) % 0x1A;
        }
        WriteProcessMemory(hProcess, (LPVOID)dataAddr, buf, nBytesToWrite, NULL);
        free(buf);

        // 4. EIP 已越过 INT3, 拨回 WriteFile 入口并继续执行
        ctx.Eip = (DWORD)pWriteFile;
        SetThreadContext(hThread, &ctx);
        ContinueDebugEvent(pde->dwProcessId, pde->dwThreadId, DBG_CONTINUE);
        Sleep(0);

        // 5. 重新写入 0xCC, 准备拦截下一次 WriteFile 调用
        WriteProcessMemory(hProcess, pWriteFile, &INT3, sizeof(BYTE), NULL);
        return TRUE;
    }
    return FALSE;
}
```

主循环通过 `DebugActiveProcess(pid)` 附加进程, 再用 `WaitForDebugEvent` 处理事件:

```cpp
dwPID = atoi(argv[1]);
if (!DebugActiveProcess(dwPID))
    return 1;
while (WaitForDebugEvent(&de, INFINITE)) {
    if (CREATE_PROCESS_DEBUG_EVENT == de.dwDebugEventCode)
        OnCreateProcessDebugEvent(&de);
    else if (EXCEPTION_DEBUG_EVENT == de.dwDebugEventCode) {
        if (OnExceptionDebugEvent(&de))
            continue;
    }
    else if (EXIT_PROCESS_DEBUG_EVENT == de.dwDebugEventCode)
        break;
    ContinueDebugEvent(de.dwProcessId, de.dwThreadId, DBG_CONTINUE);
}
```

进入 `WriteFile` 时的 x86 `stdcall` 栈布局 (`WriteFile` 使用 WINAPI, 即 `stdcall`):

| 栈位置 | 内容 |
|:---|:---|
| `[ESP+0x00]` | 返回地址 |
| `[ESP+0x04]` | arg1: `hFile` |
| `[ESP+0x08]` | arg2: `lpBuffer` (待写入数据地址) |
| `[ESP+0x0C]` | arg3: `nBytesToWrite` (数据长度) |
| `[ESP+0x10]` | arg4: `lpOverlapped` |

stdcall 参数从右向左压栈, 因此第一个参数离返回地址最近; 被调函数负责清理栈.

### 操作步骤

1. 准备好实验材料, 目录中有 `WriteFD` 源码目录、`NOTEPAD.EXE` 与编译好的 `WriteFD.exe`:

    ![](assets/api-hooking/api-01-files.png)

2. 打开 32 位记事本 `NOTEPAD.EXE`, 保持一个空白窗口:

    ![](assets/api-hooking/api-02-notepad.png)

3. 在 Process Explorer 中查看记事本的进程 ID. 下图红框标出了 PID `9024`:

    ![](assets/api-hooking/api-03-pid.png)

4. 打开管理员命令提示符, 进入实验目录并运行 `WriteFD.exe 9024` (截图经过处理, 个人路径前缀已隐去):

    ![](assets/api-hooking/api-04-run.png)

    此时 `WriteFD.exe` 通过 `DebugActiveProcess` 附加到记事本并进入 `WaitForDebugEvent` 循环, 在 `kernel32!WriteFile` 入口写入 `0xCC`.

5. 在记事本中输入包含小写字母的文本, 通过"另存为"保存为 `F1.txt` (截图中的保存类型为文本文档, 编码为 ANSI), 然后关闭记事本:

    ![](assets/api-hooking/api-05-save.png)

    保存动作会调用 `WriteFile`; `WriteFD.exe` 捕获断点异常, 修改待写入的缓冲区后再恢复原 `WriteFile` 执行.

6. 打开 `F1.txt` 查看保存结果. 可以看到文件中的小写字母已经按 `a→b, ..., z→a` 的规则整体后移一位 (例如若原文本为 `abcxyz`, 写入文件后为 `bcdyza`), 其余字符保持不变:

    ![](assets/api-hooking/api-06-result.png)

### 执行时序总结

```mermaid
sequenceDiagram
    participant W as WriteFD.exe (调试器)
    participant N as notepad.exe (目标进程)
    participant K as kernel32!WriteFile

    W->>N: DebugActiveProcess(PID)
    N-->>W: CREATE_PROCESS_DEBUG_EVENT
    W->>K: GetProcAddress 取得 WriteFile 地址
    W->>K: ReadProcessMemory 备份首字节
    W->>K: WriteProcessMemory 写入 0xCC
    Note over K: WriteFile 入口被设为 INT3 断点

    N->>K: 保存 F1.txt, 调用 WriteFile
    K-->>W: EXCEPTION_BREAKPOINT (异常地址 == pWriteFile)
    W->>K: 恢复原字节
    W->>N: GetThreadContext, 读取 ESP
    W->>N: ReadProcessMemory 读取 [ESP+8] 与 [ESP+C]
    W->>N: ReadProcessMemory 读取 lpBuffer 指向的缓冲区
    Note over W: a-z 后移一位 (z→a), 其余字符不变
    W->>N: WriteProcessMemory 写回缓冲区
    W->>N: ctx.Eip = pWriteFile, SetThreadContext
    W->>N: ContinueDebugEvent, Sleep(0) 后重新写入 0xCC
    N->>K: 继续执行原始 WriteFile
    K-->>N: 返回写盘结果 (写入内容已修改)
```

### 局限与注意点

- 该实验依赖 32 位环境与 x86 `stdcall` 参数栈布局; 在 64 位进程中, 目录、基址共享和参数传递方式都会改变, 不能直接套用 `[ESP+8]`/`[ESP+C]` 的偏移.

- `0xCC` 钩取需要调试器附加目标进程; 调试权限、进程保护、反调试策略和多线程并发都会影响其工作.

- 每次拦截都需要恢复原字节、复位 `EIP`、放行并重新写入断点; 若漏掉任一步, 会出现重复异常、死循环或原函数无法执行.

- 该钩取只影响经过 `WriteFile` 的写入操作; 其他 API (如 `WriteFileEx`、内存映射写入等) 不受影响.
