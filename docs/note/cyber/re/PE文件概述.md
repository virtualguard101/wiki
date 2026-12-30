---
date: 2026-12-30 19:28:06
title: PE文件概述
permalink: pe-file
publish: true
tags:
  - Cyber
  - 逆向工程
  - 操作系统
---

# PE文件概述

> [PE Format - Win32 apps | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format) - 官方 PE/COFF 格式规范
>
> [Portable Executable (PE) File Format | abhisek/reverse-engineering-and-malware-analysis](https://github.com/abhisek/reverse-engineering-and-malware-analysis/blob/master/gitbook/chapters/pe/pe_file_format.md)
>
> [A dive into the PE file format | 0xRick's Blog](https://0xrick.github.io/win-internals/pe1/) - 分篇介绍 DOS 头、NT 头、节、导入与重定位
>
> [PE Format Explained: DOS Header, NT Headers and Sections | Deep Hacking](https://blog.deephacking.tech/en/posts/anatomy-of-the-portable-executable-format/)
>
> [Inside Windows: An In-Depth Look into the Win32 Portable Executable File Format | Microsoft Learn](https://learn.microsoft.com/en-us/previous-versions/bb985992(v=msdn.10)) - Matt Pietrek 对 PE 结构的系统讲解
>
> [Portable Executable | Wikipedia](https://en.wikipedia.org/wiki/Portable_Executable) - 历史、变体与文件扩展名概览

!!! abstract
    **PE** (*Portable Executable*) 是 Windows 可执行文件、DLL、驱动等使用的文件格式, 由 COFF 扩展而来. 它既描述节中的数据如何映射到进程地址空间, 也通过数据目录描述导入、导出、重定位、TLS 与证书等信息.

    - **头部记录 RVA**, 不是绝对地址; 运行时 `VA = 实际加载基址 + RVA`.

    - **磁盘与内存使用两套对齐**; 同一数据在文件偏移与内存地址之间要按节换算.

    - **加载器按数据目录工作**; 导入表、重定位表、TLS 表等决定程序如何被装入和初始化.

PE 与 Linux 上的 [ELF 文件](../../os/可执行文件.md#ELF文件的基本结构) 解决同一类问题, 但结构与加载规则不同: ELF 用程序头表描述运行时映射, PE 则用节表和可选头中的数据目录描述.

如果已经了解 ELF 的[链接](../../os/可执行文件.md#链接-符号与重定位)与[ELF 的装入与启动](../../os/可执行文件.md#ELF的装入与启动), 可以对照两者的映射索引、动态符号解析与地址重定位.

## 由来与定位

PE 源自 COFF (Common Object File Format). Microsoft 在 Windows NT 3.1 中引入 PE 取代 16 位的 NE 格式, 随后 Windows 95 等 Win32 系统也采用它. 64 位 Windows 使用 PE32+ 变体, 主要把 `ImageBase`、栈和堆大小等字段扩展为 64 位, 并去掉 PE32 的 `BaseOfData` 字段.

同一套 PE 格式被用于 `.exe`、`.dll`、`.sys`、`.ocx`、`.cpl`、`.efi` 等文件. EXE 与 DLL 的格式完全相同, 差别只在 COFF 文件头 `Characteristics` 的 `IMAGE_FILE_DLL` (`0x2000`) 位. 编译生成的 `.obj` 则是 COFF 目标文件, 通常不含可选头.

PE 的节区命名与 [x86-64 汇编基础中的常见节区](../../lang/asm/x86-64汇编基础.md#常见节区) 有类似含义, 但 PE 加载器真正依赖的是节表属性与数据目录, 不是节名.

## 总体结构

PE 文件不是从一个固定大小的头部开始的平面结构, 而是由字段逐级指出的定位链:

`MZ @ 0x00` → `e_lfanew @ 0x3C` → `PE\0\0` → COFF 文件头 → 可选头 → { 数据目录, 节表 } → 各节数据.

磁盘上的典型布局如下 (地址为文件偏移):

```text
┌────────────────────────────────────────────┐
│ DOS Header (64 B)                          │  e_magic = "MZ"; e_lfanew @ 0x3C
├────────────────────────────────────────────┤
│ DOS Stub (Optional)                        │
├────────────────────────────────────────────┤  ← e_lfanew 指向 PE 签名
│ PE Signature "PE\0\0" (4B)                 │
│ COFF File Header (20B)                     │  机器类型、节数、可选头长度等
│ Optional Header (SizeOfOptionalHeader)     │  含 DataDirectory[]
│ Section Table (40 B × NumberOfSections)    │  每节 40 B
├────────────────────────────────────────────┤  ← 通常为 SizeOfHeaders
│ .text   .rdata   .data ...                 │  各节按 FileAlignment (常见 0x200) 对齐
└────────────────────────────────────────────┘
```

加载后的内存映像以加载基址 (`ImageBase` 或实际基址, 即 `HMODULE`) 为原点, 头部映射在最前面, 各节按 `SectionAlignment` (常见 `0x1000`) 放在页对齐的 RVA 上. 例如一个典型的 32 位映像:

```text
基址 + 0x0000   Headers (DOS/PE 头、节表等; 文件偏移与 RVA 相同)
基址 + 0x1000   .text   (RVA 0x1000)
基址 + 0x22000  .rdata  (RVA 0x22000)
基址 + 0x24000  .data   (RVA 0x24000)
基址 + 0x2A000  .idata  (RVA 0x2A000)
...
```

这些地址只是示例, 实际值由节表决定. 加载器也不是把整个文件原样映射进内存, 而是读取头部后按节表映射需要的部分; 证书表、调试信息或文件末尾的附加数据可能不被映射. 同一份头部与节数据在磁盘和内存中的结构一致, 只是地址与偏移因对齐而不同.

## 地址空间: VA, RVA 与 RAW

PE 中同时存在三种地址坐标:

| 名称 | 定义 | 主要出现位置 |
|:---|:---|:---|
| VA (Virtual Address) | 进程地址空间中的绝对地址, 运行时 `VA = 实际加载基址 + RVA` | 内存与调试器 |
| RVA (Relative Virtual Address) | 相对映像基址的偏移; 头、节表、数据目录中记录的多为 RVA | PE 头与表 |
| RAW (File Offset) | 数据在磁盘文件中的字节偏移 | 文件与静态分析工具 |

节内地址的换算公式为:

$$
RAW = RVA - VirtualAddress + PointerToRawData
$$

头部区域从文件偏移 0 开始映射到映像起点, 因此**头部区的文件偏移与 RVA 相同** (`RAW = RVA`); dump 模块基址即可直接看到 `MZ`、PE 头和节表. 只有进入节数据后, 才需要按所属节换算.

两套对齐造成了两个偏移:

| 概念 | 字段 | 常见值 | 含义 |
|:---|:---|:---|:---|
| 文件对齐 | `FileAlignment` | `0x200` (512 B) | 节在磁盘上的起始偏移与 `SizeOfRawData` 按它对齐 |
| 内存对齐 | `SectionAlignment` | `0x1000` (4 KB) | 节装入后的 RVA 按它对齐, 通常为页大小 |

`VirtualSize` 是节在内存中的大小, `SizeOfRawData` 是它在文件中的大小; 前者大于后者时 (例如 `.bss` 或未初始化尾部), 加载器会把差额补零. `SizeOfHeaders` 按 `FileAlignment` 对齐, `SizeOfImage` 按 `SectionAlignment` 对齐.

!!! tip "ASLR 与加载基址"
    `ImageBase` 只是首选基址. 当 `DllCharacteristics` 含 `DYNAMIC_BASE` (`0x0040`) 或首选地址被占用时, 加载器会把映像装到别处, 并按 `.reloc` 修正地址. 此时调试器中的基址每次都可能变化, 不能硬编码 `0x400000`; 可用 `实际基址 = 入口点 VA - AddressOfEntryPoint RVA` 反推, 或从调试器的模块列表读取.

## 头部结构

### DOS 头与 DOS stub

PE 文件开头固定为 64 字节的 `IMAGE_DOS_HEADER` (`0x00`~`0x3F`), 其中与 PE 加载有关的主要只有两个字段:

| 偏移 | 字段 | 大小 | 含义 |
|:---|:---|:---|:---|
| `0x00` | `e_magic` | 2 | 固定为 `0x5A4D`, 即 ASCII `MZ` (`IMAGE_DOS_SIGNATURE`) |
| `0x3C` | `e_lfanew` | 4 | 指向 PE 签名 (NT 头) 的文件偏移 |

其余字段是 MS-DOS 兼容遗留. `e_lfanew` 之后、PE 签名之前通常是一段 DOS stub 程序, 在 DOS 下运行时打印 `This program cannot be run in DOS mode.`; 也可以没有 stub (`e_lfanew = 0x40`), 或替换为自定义 stub.

部分 Microsoft 工具链生成的文件在 DOS stub 与 PE 签名之间还有 **Rich header**, 记录编译器版本、构建编号等元数据, 以异或方式编码并以 `Rich` 标识. 它不属于 PE 规范要求, 去掉也不影响加载, 但常用于判断编译工具链.

### PE 签名与 COFF 文件头

`e_lfanew` 处是 4 字节 PE 签名 `PE\0\0` (`0x00004550`), 紧接着是 20 字节的 `IMAGE_FILE_HEADER`:

| 偏移 | 字段 | 大小 | 含义 |
|:---|:---|:---|:---|
| `+0x00` | `Machine` | 2 | 目标架构; `0x014C` = I386, `0x8664` = AMD64, `0xAA64` = ARM64, `0x01C4` = ARMNT |
| `+0x02` | `NumberOfSections` | 2 | 节表中的节数; Windows 加载器上限 96 |
| `+0x04` | `TimeDateStamp` | 4 | 链接时间戳 (Unix 秒); `0` 或 `0xFFFFFFFF` 表示无意义时间 |
| `+0x08` | `PointerToSymbolTable` | 4 | COFF 符号表偏移; 映像中通常为 0 |
| `+0x0C` | `NumberOfSymbols` | 4 | 符号数; 映像中通常为 0 |
| `+0x10` | `SizeOfOptionalHeader` | 2 | 可选头长度; PE32 常见 `0xE0`, PE32+ 常见 `0xF0` |
| `+0x12` | `Characteristics` | 2 | 文件属性位 |

常见 `Characteristics` 位: `IMAGE_FILE_RELOCS_STRIPPED` (`0x0001`, 重定位被剥离)、`IMAGE_FILE_EXECUTABLE_IMAGE` (`0x0002`)、`IMAGE_FILE_LARGE_ADDRESS_AWARE` (`0x0020`)、`IMAGE_FILE_32BIT_MACHINE` (`0x0100`)、`IMAGE_FILE_SYSTEM` (`0x1000`)、`IMAGE_FILE_DLL` (`0x2000`).

可选头从 `e_lfanew + 0x18` (签名 4 B + 文件头 20 B) 开始. 节表紧跟在可选头之后, 起点为 `可选头起点 + SizeOfOptionalHeader`; 因此不能用固定的文件偏移去读节表.

### 可选头

"可选"只对 COFF 目标文件而言: `.obj` 可以没有可选头, 但 EXE/DLL 映像必须有. 可选头开头 2 字节 `Magic` 区分格式: `0x010B` = PE32, `0x020B` = PE32+, `0x0107` = ROM; 加载器依据 `Magic` 而不是 `Machine` 区分 32/64 位.

PE32 与 PE32+ 的布局差异如下 (偏移相对可选头起点):

| 区域 | PE32 偏移 | PE32+ 偏移 | 说明 |
|:---|:---|:---|:---|
| Standard fields | `0x00` | `0x00` | PE32 含 `BaseOfData`, 共 28 B; PE32+ 无该字段, 共 24 B |
| Windows-specific | `0x1C` | `0x18` | 含 `ImageBase`、对齐、栈/堆等; PE32 为 68 B, PE32+ 为 88 B |
| DataDirectory | `0x60` | `0x70` | 默认 16 项 × 8 B |

关键字段如下:

| 字段 | PE32 偏移 | PE32+ 偏移 | 作用 |
|:---|:---|:---|:---|
| `AddressOfEntryPoint` | `0x10` | `0x10` | 入口点 RVA; EXE 通常指向 CRT 启动代码而不是 `main` |
| `BaseOfCode` | `0x14` | `0x14` | 代码节起始 RVA |
| `BaseOfData` | `0x18` | - | 数据节起始 RVA, 仅 PE32 |
| `ImageBase` | `0x1C` | `0x18` | 首选加载基址, 64 KB 对齐; 常见 32 位 EXE 为 `0x400000` |
| `SectionAlignment` | `0x20` | `0x20` | 内存节对齐, 默认页大小 |
| `FileAlignment` | `0x24` | `0x24` | 文件节对齐, 512 B ~ 64 KB 的 2 的幂 |
| `SizeOfImage` | `0x38` | `0x38` | 加载后映像总大小, 按 `SectionAlignment` 对齐 |
| `SizeOfHeaders` | `0x3C` | `0x3C` | 所有头部总大小, 按 `FileAlignment` 对齐 |
| `Subsystem` | `0x44` | `0x44` | 子系统; `2` = WINDOWS_GUI, `3` = WINDOWS_CUI, `1` = NATIVE |
| `DllCharacteristics` | `0x46` | `0x46` | `DYNAMIC_BASE` (`0x0040`, ASLR)、`NX_COMPAT` (`0x0100`)、`HIGH_ENTROPY_VA` (`0x0020`) 等 |
| `NumberOfRvaAndSizes` | `0x5C` | `0x6C` | 数据目录项数, 通常为 16 |
| `DataDirectory` | `0x60` | `0x70` | 数据目录数组起点 |

其余字段如 `SizeOfCode`、`SizeOfInitializedData`、`SizeOfStackReserve/Commit`、`SizeOfHeapReserve/Commit`、`CheckSum` 主要供链接器与加载器参考. `DllCharacteristics` 虽然名字含 DLL, 同样适用于 EXE. `ImageBase` 的默认值取决于链接器与目标架构: 32 位 EXE 常见 `0x400000`, DLL 常见 `0x10000000`, 64 位工具链可能使用其他值, 应以字段实际内容为准.

!!! note "入口点不等于 main"
    编译器/链接器生成的入口点通常是运行库启动代码 (例如 MSVC 的 `mainCRTStartup`/`WinMainCRTStartup`, 或 MinGW 的运行库入口). 它完成运行库初始化后再调用 `main`/`WinMain`. 这与 ELF 的 `_start` 再调用 `main` 相似, 见 [ELF 的装入与启动](../../os/可执行文件.md#ELF的装入与启动). 逆向时若从 `AddressOfEntryPoint` 直接找业务逻辑, 往往先进入 CRT 初始化代码.

### 数据目录

可选头末尾的 `DataDirectory` 是长度可变的 `IMAGE_DATA_DIRECTORY` 数组, 每项 8 字节: `DWORD VirtualAddress` (RVA) 与 `DWORD Size`. 实际项数由 `NumberOfRvaAndSizes` 给出, 常见为 16; 读取前应用 `SizeOfOptionalHeader` 校验数组不越界. 两项均为 0 表示未使用.

| 索引 | 名称 | 常见位置与用途 |
|:---|:---|:---|
| 0 | Export | 导出表, 常见于 `.edata` |
| 1 | Import | 导入表, 常见于 `.idata` |
| 2 | Resource | 资源目录, 常见于 `.rsrc` |
| 3 | Exception | 异常处理表, 常见于 `.pdata` (x64) |
| 4 | Certificate (Security) | 证书表; 首字段是**文件偏移**而非 RVA, 且不映射到内存 |
| 5 | Base Relocation | 基址重定位表, 常见于 `.reloc` |
| 6 | Debug | 调试目录, 可含 PDB 路径等 |
| 7 | Architecture | 保留, 应为 0 |
| 8 | Global Ptr | 全局指针 RVA, Size 为 0 |
| 9 | TLS | 线程局部存储目录 |
| 10 | Load Config | 加载配置 (安全 Cookie、CFG 等) |
| 11 | Bound Import | 绑定导入目录 |
| 12 | IAT | 导入地址表 |
| 13 | Delay Import | 延迟导入描述符 |
| 14 | CLR Runtime Header | .NET/CLR 运行时头部 (COM descriptor) |
| 15 | Reserved | 保留, 应为 0 |

数据目录项只是 RVA 与大小, 不保证指向某个节的开头, 也不保证所在节名与"常见位置"一致: 链接器可能合并节, 或把导入元数据放进 `.rdata`. 分析时应按 RVA 区间与目录类型解析, 不要只看节名.

## 节表与节

节表位于可选头之后, 每项为 40 字节的 `IMAGE_SECTION_HEADER`, 共 `NumberOfSections` 项:

| 偏移 | 字段 | 大小 | 含义 |
|:---|:---|:---|:---|
| `+0x00` | `Name` | 8 | 节名, 以 0 填充; 映像中不支持超过 8 字符的名字 |
| `+0x08` | `VirtualSize` | 4 | 节在内存中的实际大小 |
| `+0x0C` | `VirtualAddress` | 4 | 节的起始 RVA |
| `+0x10` | `SizeOfRawData` | 4 | 节在文件中的大小, 按 `FileAlignment` 对齐 |
| `+0x14` | `PointerToRawData` | 4 | 节在文件中的偏移, 按 `FileAlignment` 对齐; 未初始化节可为 0 |
| `+0x18` | `PointerToRelocations` | 4 | COFF 重定位表偏移; 映像中为 0 |
| `+0x1C` | `PointerToLinenumbers` | 4 | 行号表偏移; 映像中为 0 |
| `+0x20` | `NumberOfRelocations` | 2 | COFF 重定位项数; 映像中为 0 |
| `+0x22` | `NumberOfLinenumbers` | 2 | 行号数; 映像中为 0 |
| `+0x24` | `Characteristics` | 4 | 节属性 (内容类型与内存权限) |

`Characteristics` 中常用的位:

| 类别 | 标志 | 值 |
|:---|:---|:---|
| 内容 | `IMAGE_SCN_CNT_CODE` | `0x00000020` |
| 内容 | `IMAGE_SCN_CNT_INITIALIZED_DATA` | `0x00000040` |
| 内容 | `IMAGE_SCN_CNT_UNINITIALIZED_DATA` | `0x00000080` |
| 权限 | `IMAGE_SCN_MEM_EXECUTE` | `0x20000000` |
| 权限 | `IMAGE_SCN_MEM_READ` | `0x40000000` |
| 权限 | `IMAGE_SCN_MEM_WRITE` | `0x80000000` |
| 权限 | `IMAGE_SCN_MEM_DISCARDABLE` | `0x02000000` |

常见节及其典型属性:

| 节名 | 内容 | 典型 `Characteristics` |
|:---|:---|:---|
| `.text` | 可执行代码 | `0x60000020` (CODE + EXECUTE + READ) |
| `.rdata` | 只读初始化数据、常量、调试目录等 | `0x40000040` (INITIALIZED_DATA + READ) |
| `.data` | 已初始化的可读写全局/静态变量 | `0xC0000040` (INITIALIZED_DATA + READ + WRITE) |
| `.bss` | 未初始化数据, 不占文件空间 | `0xC0000080` (UNINITIALIZED_DATA + READ + WRITE) |
| `.idata` | 导入描述符、名称表与 IAT | `0xC0000040` (部分链接器会并入其他节) |
| `.edata` | 导出表 | `0x40000040` |
| `.reloc` | 基址重定位 | `0x42000040` (INITIALIZED_DATA + READ + DISCARDABLE) |
| `.rsrc` | 图标、字符串、清单等资源 | `0x40000040` |
| `.tls` | 线程局部存储 | `0xC0000040` |
| `.pdata` / `.xdata` | 异常展开信息 (x64 常见) | `0x40000040` |

节名只是链接器与工具约定, 加载器不依赖节名; 链接器可以用 `/MERGE` 合并节, 也可把导入数据放进只读节 (加载时临时修改页权限再写入 IAT). 因此节名适合帮助理解, 不能作为唯一定位依据.

## 关键数据结构

### 导入表

数据目录[1] 指向导入目录表, 它由若干 20 字节的 `IMAGE_IMPORT_DESCRIPTOR` 组成, 每个描述符对应一个 DLL, 最后以一个全 0 描述符结束:

| 偏移 | 字段 | 含义 |
|:---|:---|:---|
| `+0x00` | `OriginalFirstThunk` | 导入名称表 (INT/ILT) 的 RVA; 每项描述一个导入函数 |
| `+0x04` | `TimeDateStamp` | 未绑定时为 0; 绑定后记录目标 DLL 时间戳 |
| `+0x08` | `ForwarderChain` | 转发链索引, 通常为 0 |
| `+0x0C` | `Name` | DLL 名称字符串 (以 0 结尾) 的 RVA |
| `+0x10` | `FirstThunk` | IAT (导入地址表) 的 RVA |

`OriginalFirstThunk` 指向的 INT (Import Name Table, 也称 ILT/Import Lookup Table) 是一个以 0 结尾的 32/64 位数组 (PE32/PE32+):

- 若最高位为 1 (`0x80000000` / `0x8000000000000000`), 表示按序号导入, 低 16 位是序号.

- 若最高位为 0, 其余位是 `IMAGE_IMPORT_BY_NAME` 的 RVA: 前 2 字节为 `Hint` (目标 DLL 导出名称表的索引提示), 随后是以 0 结尾的函数名字符串.

- 最后一项为 0, 表示该 DLL 的导入列表结束.

```mermaid
flowchart LR
    DD["DataDirectory[1]"] --> IDT["IMAGE_IMPORT_DESCRIPTOR 数组<br/>每项 20 B, 全 0 结束"]
    IDT --> NAME["Name RVA<br/>DLL 名称字符串"]
    IDT --> OFT["OriginalFirstThunk RVA<br/>INT / ILT"]
    IDT --> FT["FirstThunk RVA<br/>IAT"]
    OFT --> HN["IMAGE_IMPORT_BY_NAME<br/>Hint + 函数名"]
    FT --> RES["加载器写入<br/>真实函数地址"]
```

加载时, 加载器遍历描述符, 加载对应 DLL (若尚未加载), 在其导出表中按名称或序号查找函数, 然后把真实地址写入 `FirstThunk` 指向的 IAT 槽位. 因此:

- **磁盘上的 IAT** 与 INT 内容相同 (未绑定时).

- **加载后的 IAT** 已是解析后的函数地址; `OriginalFirstThunk` 指向的名称表通常保持不变.

- 代码通常通过 `call dword ptr [IAT 槽]` (例如 `__declspec(dllimport)`) 或跳转到 `jmp [IAT 槽]` 的桩来调用导入函数; 所有对同一 API 的调用共用 IAT 中的同一个槽位.

绑定导入 (`TimeDateStamp` 非 0、目录[11]) 会在链接/绑定阶段预先写入地址, 加载器会校验并在不匹配时重新解析; 延迟导入 (目录[13]) 则在函数首次调用时才解析对应 DLL. 手工修改导入表时, 若保留旧的绑定导入信息, 可能导致加载失败, 通常需要清空 Bound Import 目录.

### 导出表

数据目录[0] 指向 `IMAGE_EXPORT_DIRECTORY` (40 B), 它描述 DLL 向其他模块公开的函数或数据:

| 偏移 | 字段 | 含义 |
|:---|:---|:---|
| `+0x00` | `Characteristics` | 导出标志, 保留, 必须为 0 |
| `+0x04` | `TimeDateStamp` | 导出数据时间戳 |
| `+0x08` | `MajorVersion` / `MinorVersion` | 版本号 (各 2 B) |
| `+0x0C` | `Name` | DLL 名称字符串 RVA |
| `+0x10` | `Base` | 序号基数, 通常为 1 |
| `+0x14` | `NumberOfFunctions` | 导出地址表项数 |
| `+0x18` | `NumberOfNames` | 名称指针表与序号表项数 |
| `+0x1C` | `AddressOfFunctions` | 导出地址表 (EAT) RVA |
| `+0x20` | `AddressOfNames` | 名称指针表 RVA |
| `+0x24` | `AddressOfNameOrdinals` | 16 位序号表 RVA |

导出地址表中的每项是一个导出函数的 RVA; 如果该 RVA 落在导出目录范围内, 则它是转发字符串 (例如 `NTDLL.RtlAllocateHeap`), 表示实际实现位于另一个 DLL. 按名称查找时, 加载器先在按字典序排序的名称指针表中查找字符串, 用其位置取出序号表中的无偏序号, 再用该序号索引导出地址表得到 RVA; 按序号查找则可直接索引. 普通 EXE 通常没有导出表 (对应数据目录项为 0), DLL 一般有导出表, 但两者格式完全相同.

### 基址重定位

链接器生成映像时, 会把许多绝对地址按首选 `ImageBase` 编码进指令和数据. 如果加载器最终把映像装到别的地址, 就需要按 `.reloc` (数据目录[5]) 修正这些位置:

- 差值 `delta = 实际加载基址 - 首选 ImageBase`.

- 重定位表按 4 KB 页分块, 每块以 8 字节头 `IMAGE_BASE_RELOCATION` 开始: `Page RVA` + `Block Size`, 随后是若干个 2 字节项.

- 每项的 `Type` 占高 4 位, `Offset` 占低 12 位; 目标位置 RVA 为 `Page RVA + Offset`, 修正方式由类型决定. 常见类型: `IMAGE_REL_BASED_HIGHLOW` (`3`, 32 位字段加 `delta`)、`IMAGE_REL_BASED_DIR64` (`10`, 64 位字段加 `delta`)、`IMAGE_REL_BASED_ABSOLUTE` (`0`, 对齐填充, 跳过).

- 若实际基址等于首选基址, `delta = 0`, 加载器无需修改; 若重定位被剥离 (`IMAGE_FILE_RELOCS_STRIPPED`) 且首选基址不可用, 映像可能无法加载.

`DllCharacteristics` 中的 `DYNAMIC_BASE` 让系统可以随机选择基址 (ASLR), 这会触发重定位; `HIGH_ENTROPY_VA` 进一步扩大 64 位地址随机范围.

### TLS 目录

数据目录[9] 指向 `IMAGE_TLS_DIRECTORY`, 用于静态线程局部存储. 其字段包括 TLS 模板起止地址、TLS 索引存放地址、回调函数数组地址、零填充大小与对齐特征; 注意这些字段记录的是 **VA** (不是 RVA), 因此在 `.reloc` 中有对应重定位项.

回调数组以 0 结尾, 回调函数原型与 `DllMain` 相同 `(DllHandle, Reason, Reserved)`. 加载器在跳转到 `AddressOfEntryPoint` 之前, 会以 `DLL_PROCESS_ATTACH` 调用 TLS 回调; 之后新线程创建/退出时还会以 `DLL_THREAD_ATTACH` / `DLL_THREAD_DETACH` 调用. 因此 TLS 回调是入口点之前可能执行的代码, 在加壳程序与恶意代码分析中值得优先检查.

### 安全目录与签名

数据目录[4] (Certificate/Security) 是一个特例: 它的第一个字段不是 RVA, 而是指向文件末尾 **Attribute Certificate Table** 的文件偏移, 并且该表不会被映射到进程内存. 表中可存放 Authenticode 签名数据, 类型常见为 `WIN_CERT_TYPE_PKCS_SIGNED_DATA` (`0x0002`). 验证 Authenticode 签名时会对 PE 映像计算哈希, 跳过 `CheckSum`、证书表目录项及证书表本身.

数字签名的原理 (完整性、真实性、信任链) 参见[数字签名](../数字签名.md#数字签名). 对逆向分析而言, 若 `DataDirectory[4]` 为 0, 说明文件没有附加证书表; 有证书表也不代表代码一定安全, 它只说明签名时的文件内容与签名者身份.

## 加载与执行流程

Windows 加载器 (位于 `ntdll` 的用户态加载部分) 装入 PE 映像的大致流程如下:

```mermaid
flowchart TD
    A["CreateProcess / LoadLibrary"] --> B["读取并校验头部<br/>MZ / PE 签名 / Machine / Magic"]
    B --> C["保留地址空间<br/>选择加载基址 (ImageBase / ASLR / 占用)"]
    C --> D["按节表映射头部与各节<br/>设置页权限; 未初始化部分补零"]
    D --> E{"实际基址 == 首选基址?"}
    E -->|"否"| F["应用 .reloc 基址重定位"]
    E -->|"是"| G["跳过重定位"]
    F --> H["解析导入表<br/>加载依赖 DLL, 写 IAT"]
    G --> H
    H --> I["处理 TLS: 分配 TLS 数据并调用回调"]
    I --> J["跳转到 AddressOfEntryPoint"]
    J --> K["EXE: CRT 启动 -> main; DLL: DllMain"]
    K --> L["进程退出 / 返回"]
```

!!! warning "几个容易混淆的点"
    - 加载器按节映射, 不是把文件原样映射; 节在文件中的偏移 (按 `FileAlignment`) 与内存中的 RVA (按 `SectionAlignment`) 可以不同.

    - 映像在内存中以加载基址为起点, 该基址也就是 `HMODULE`. 知道文件结构后, 在调试器里按 RVA 查找同样有效.

    - 导入解析是递归的: 一个 DLL 自身也可能导入其他 DLL, 加载器会一并加载并解析.

    - 入口点通常先进入运行库启动代码, 而不是直接进入 `main`; 可类比[ELF 的装入与启动](../../os/可执行文件.md#ELF的装入与启动)中对 `_start` 与 `main` 的区分.

    - TLS 回调在入口点之前执行, 因此"从入口点开始执行"并不覆盖所有初始化代码.

## PE32 样本实例

下面以实验中用 x32dbg 查看的 32 位样本 `pro99.exe` 为例, 对照上面的字段. 该样本 `DllCharacteristics = 0` (未启用 ASLR), 实际加载基址等于首选 `ImageBase = 0x400000`.

![x32dbg 内存视图: DOS 头、PE 签名与可选头](assets/pe-file/header-dump.png)

从 `0x400000` 起可以看到 `4D 5A` (`MZ`), `0x3C` 处 `e_lfanew = 0x40`; `0x400040` 处是 `50 45 00 00` (`PE\0\0`), 其后依次是文件头与可选头:

| 字段 | 值 | 说明 |
|:---|:---|:---|
| `Machine` / `NumberOfSections` | `0x014C` / `4` | Intel 386, 4 个节 |
| `SizeOfOptionalHeader` | `0xE0` | PE32 可选头 224 B |
| `Characteristics` | `0x010E` | 可执行 + 32 位机器等 |
| `Magic` | `0x010B` | PE32 |
| `AddressOfEntryPoint` | `0x10C0` | 入口 RVA |
| `ImageBase` | `0x400000` | 首选基址 |
| `SectionAlignment` / `FileAlignment` | `0x1000` / `0x200` | 内存/文件对齐 |
| `SizeOfImage` / `SizeOfHeaders` | `0x2A7EC` / `0x200` | 映像总大小 / 头部大小 |
| `Subsystem` / `DllCharacteristics` | `2` / `0` | GUI 子系统, 无 ASLR 标志 |
| `DataDirectory[1]` (Import) | RVA `0x2A000`, Size `0x3C` | 3 个描述符 (2 有效 + 1 全 0) |
| `DataDirectory[12]` (IAT) | RVA `0x2A18C`, Size `0x150` | 导入地址表 |
| `DataDirectory[0]` (Export) | RVA `0`, Size `0` | 无导出表 |

节表从 `0x400058 + 0xE0 = 0x400138` 开始, 4 项各 40 字节:

| 节 | `VirtualSize` | `VirtualAddress` | `PointerToRawData` | `Characteristics` |
|:---|:---|:---|:---|:---|
| `.text` | `0x21000` | `0x1000` | `0x200` | `0x60000020` (R+X) |
| `.rdata` | `0x2000` | `0x22000` | `0x10C00` | `0x40000040` (R) |
| `.data` | `0x6000` | `0x24000` | `0x11C00` | `0xC0000040` (RW) |
| `.idata` | `0x7EC` | `0x2A000` | `0x15000` | `0xC0000040` (RW) |

样本的 `SizeOfRawData`、`SizeOfImage` 等字段未严格满足常规对齐约定 (例如 `SizeOfImage = 0x2A7EC` 不是 `0x1000` 的整数倍), 这里保留原报告读数供对照; 读取真实文件时应按规范与实际字节内容核对.

![x32dbg 内存布局: 模块基址、头部与各节](assets/pe-file/memory-map.png)

内存布局窗口中, `0x400000` 是 PE 头 (1 页), `.text` 从 `0x401000` 开始占 `0x21000` 字节, `.rdata` 在 `0x422000`, `.data` 在 `0x424000`, `.idata` 在 `0x42A000`; 各节按 `0x1000` 页对齐, 与节表的 RVA 一致.

![x32dbg 内存视图: 导入表描述符与名称/IAT](assets/pe-file/import-table.png)

导入表位于 `.idata` 的 `0x42A000`, 前 0x3C 字节是 3 个 `IMAGE_IMPORT_DESCRIPTOR` (最后一项全零), 导入的 DLL 为 `USER32.dll` 与 `KERNEL32.dll`. 结合节表可做地址三态换算:

| 对象 | VA | RVA | 所属节 | RAW 计算 | RAW |
|:---|:---|:---|:---|:---|:---|
| 入口点 | `0x4010C0` | `0x10C0` | `.text` (`VA=0x1000`, `RAW=0x200`) | `0x10C0 - 0x1000 + 0x200` | `0x2C0` |
| 导入表 | `0x42A000` | `0x2A000` | `.idata` (`VA=0x2A000`, `RAW=0x15000`) | `0x2A000 - 0x2A000 + 0x15000` | `0x15000` |
| IAT | `0x42A18C` | `0x2A18C` | `.idata` | `0x2A18C - 0x2A000 + 0x15000` | `0x1518C` |
| `MessageBoxA` 字符串 | `0x42A2DE` | `0x2A2DE` | `.idata` | `0x2A2DE - 0x2A000 + 0x15000` | `0x152DE` |

常用观察工具:

| 工具 | 用途 |
|:---|:---|
| `objdump -p` / `llvm-readobj` | Linux/跨平台命令行查看 PE 头、节表、数据目录与导入表 |
| `pefile` (Python) | 脚本化解析 PE 结构与数据目录 |
| PE-Bear / CFF Explorer / PEview | Windows 图形化查看与编辑 PE 头、节与目录 |
| x32dbg / IDA | 动态调试与反汇编, 在内存窗口按 VA 查看结构 |
| PEiD / Detect It Easy | 识别加壳与编译器特征 |
| Scylla | 脱壳后的 dump 与导入表修复 |

```bash
file app.exe
objdump -p app.exe
llvm-readobj --file-headers --sections --coff-imports app.exe
```

工具输出只是辅助; 遇到加壳或手工构造的文件时, 字段可能被修改, 需结合十六进制视图与动态调试确认.

## 与 ELF 的对照

PE 与 [ELF](../../os/可执行文件.md#ELF文件的基本结构) 解决的是同一类问题: 描述代码/数据布局、映射到进程地址空间、链接外部符号并确定入口. 结构上的对应关系如下:

| 维度 | PE | ELF |
|:---|:---|:---|
| 识别 | `MZ` + `e_lfanew` 指向 `PE\0\0` | 文件开头 `\x7fELF` |
| 头部 | DOS 头 + COFF 文件头 + 可选头 + 节表 | ELF 头 + 程序头表 + 节区头表 |
| 运行时映射索引 | 节表 + 可选头中的数据目录 | 程序头表中的 `PT_LOAD` 段 |
| 地址 | RVA 相对加载基址, `VA = 基址 + RVA` | 虚拟地址 `vaddr`; PIE 加载时加 load bias |
| 动态符号解析 | 导入表/导出表, INT/ILT 与 IAT | `.dynsym`/`.dynstr`, `.rela.dyn`/`.rela.plt`, PLT/GOT |
| 重定位 | `.reloc` 基址重定位 (按页块) | `.rela.dyn`/`.rela.plt` (符号与相对重定位) |
| 入口 | `AddressOfEntryPoint` → CRT → `main` | `e_entry` → `_start` → `__libc_start_main` → `main` |
| 防止固定基址 | `DYNAMIC_BASE` + `.reloc` | PIE (`ET_DYN`) + 重定位 |
| 常见产物 | `.exe`, `.dll`, `.sys`, `.efi` | 可执行文件, `.so`, `.o`, core |

两者都把"文件中的偏移"与"运行时的地址"分开, 只是 PE 以节表组织的 RVA 为主, ELF 以程序头表组织的段映射为主. ELF 的节区划分与链接过程见[可执行文件](../../os/可执行文件.md#ELF文件的基本结构).
