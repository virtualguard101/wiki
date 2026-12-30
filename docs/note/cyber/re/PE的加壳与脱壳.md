---
date: 2026-12-30 21:40:50
title: PE的加壳与脱壳
permalink: pe-shell
publish: true
tags:
  - Cyber
  - 逆向工程
---

# PE的加壳与脱壳

> [UPX Documentation](https://github.com/upx/upx/blob/devel/doc/upx-doc.txt) - UPX 命令行、PE 压缩与解压说明
>
> [Scylla | GitHub](https://github.com/NtQuery/Scylla) - x86/x64 PE 导入表重建与 dump 工具
>
> [Detect It Easy | GitHub](https://github.com/horsicq/Detect-It-Easy) - PE 壳、编译器签名与启发式检测工具
>
> [Manual Unpack UPX | Hex-Rays Docs](https://docs.hex-rays.com/add-ons/malware/how-tos/manually-unpack-upx) - 在 IDA 中手动脱 UPX 的流程
>
> [Unpacking with a Debugger | EpochZero](https://learn.epochzero.net/articles/unpacking-debugger) - 调试器脱壳与 ESP 硬件断点方法
>
> [Static UPX Unpacking | malva.re](https://malva.re/upx-static-unpacking/) - UPX 节布局、PackHeader 与静态重建
>
> [ASPack](http://www.aspack.com/aspack.html) - ASPack 官方产品页
>
> [FSG static unpacker | GitHub](https://github.com/mmvest/static_fsg_unpacker) - FSG 1.0 节布局、块表与 aPLib 解压观察
>
> [PECompact | Bitsum](https://bitsum.com/pecompact.htm) / [PECompact v2 internals](https://bitsum.com/pec2av.htm) - PECompact 产品特性与 v2 loader 内部结构
>
> [MPRESS unpacking with Bochs | Hex-Rays](https://hex-rays.com/blog/unpacking-mpressed-pe-dlls-with-the-bochs-plugin) - MPRESS 64 位 DLL 的 IAT/OEP 恢复示例
>
> [Inside the PE file format | Virus Bulletin](https://www.virusbulletin.com/virusbulletin/2006/06/inside-pe-file-format/) - 含 NSPack 节结构示例
>
> [Generic Unpacking of Self-modifying, Aggressive, Packed Binary Programs (arXiv:0905.4581)](https://arxiv.org/abs/0905.4581) - 动态解包框架与反分析壳行为 (文中涉及 tElock)
>
> [Themida | Oreans](https://www.oreans.com/Themida.php) - Themida 官方保护特性
>
> [VMProtect](https://vmpsoft.com/) - VMProtect 官方虚拟化保护说明
>
> [Enigma Protector](https://enigmaprotector.com/en/about.html) - Enigma Protector 官方功能概览
>
> [Unpacking Framework for Packed Malicious Executables | Universidade do Porto](https://repositorio-aberto.up.pt/bitstream/10216/68815/2/25935.pdf) - ASPack 2.12、FSG 2.0 与通用加壳布局示意图 (G. Furtado, 2013, CC BY-NC 4.0)
>
> [Original Entry Point detection based on graph similarity | JAIST (FPS 2023)](http://www.jaist.ac.jp/~mizuhito/papers/conference/FPS23.pdf) - 通用打包/解包过程示意图
>
> [Pinicorn: Towards Automated Dynamic Analysis for Unpacking 32-Bit PE Malware | Electronics 2024](https://www.mdpi.com/2079-9292/13/11/2081) - 加壳程序控制流、Themida/VMProtect 的 OEP 混淆示意图 (CC BY 4.0)
>
> [Attacking virtualization-based obfuscation | DTU 2021](https://github.com/67-6f-64/AntiOreans-CodeDevirtualizer/raw/main/Masters%20Thesis.pdf) - 虚拟机保护架构: VM Trampoline/Entrypoint/Dispatcher
>
> [多段パックされたマルウェアからのコード取得 | MWS 2012](http://www.iwsec.org/mws/2012/presentation/1A1-3-slide.pdf) - UPX 结构与多段加壳结构示意图
>
> [Prevalence and Impact of Low-Entropy Packing Schemes in the Malware Ecosystem | NDSS 2020](https://www.ndss-symposium.org/ndss-paper/prevalence-and-impact-of-low-entropy-packing-schemes-in-the-malware-ecosystem/) - 加壳检测的熵特征与误报研究

!!! abstract
    **加壳** (*packing*) 是把原程序压缩或加密后放入 PE 文件, 并附加一段壳代码 (stub), 把 `AddressOfEntryPoint` 指向壳代码的入口. 运行时壳代码先还原原程序, 再跳到原入口点 (OEP, Original Entry Point) 执行.

    **脱壳** (*unpacking*) 的核心三要素是: **定位 OEP → dump 内存映像 → 修复 IAT**. 理解壳对[PE 文件结构](PE文件概述.md#总体结构)的改动, 尤其是[导入表](PE文件概述.md#导入表)中 INT/ILT 与 IAT 的关系, 是完成这三步的基础.

## 壳的基本原理

### 壳的工作方式

普通压缩壳的目标是减小程序体积并隐藏原始代码.

加壳工具把原程序的节和头部信息压缩/加密后写入新文件, 同时修改磁盘上的 PE 头与节表; 运行时, stub 使用 `VirtualAlloc`/`VirtualProtect` 等 API 准备可写或可执行的内存, 把原程序解压到对应 RVA 的空间, 解析原始导入表并重建 IAT, 恢复寄存器, 最后跳到 OEP.

保护壳 (如 Themida、VMProtect 等) 在此基础上还会加入反调试、反 dump、代码虚拟化等机制, 分析成本更高. 两类壳都只是不同程度地改写 PE 结构并在运行时还原, 脱壳的关键仍是找到 OEP.

| 类型 | 主要目的 | 典型代表 |
|:---|:---|:---|
| 压缩壳 | 减小体积, 降低分发与存储成本 | UPX、ASPack、FSG、PECompact |
| 保护壳 | 防静态分析、反调试、防篡改, 可能虚拟化代码 | Themida、VMProtect、Enigma Protector |

### 壳对 PE 结构的改动

| 部分 | 加壳后的常见表现 |
|:---|:---|
| 入口点 | `AddressOfEntryPoint` 改为壳 stub 的 RVA, 常位于新增节或最后一节 |
| 节表 | 新增或重命名节; UPX 常见 `UPX0`/`UPX1`/`UPX2`, ASPack 常见 `.aspack`/`aspack`, PECompact 常见 `pec2` |
| 节数据 | 原代码与数据被压缩/加密, 熵升高; 解压目标区可能先以 `VirtualSize` 预留而 `SizeOfRawData = 0` (如 `UPX0`) |
| 导入表 | 原导入表被移除或替换为 stub 所需的少量 API (`LoadLibraryA`、`GetProcAddress`、`VirtualProtect`、`ExitProcess` 等); 原 IAT 在运行时重建 |
| 其他 | 可能修改 TLS 回调、剥离或改写[基址重定位](PE文件概述.md#基址重定位)、调整资源与节属性; 原有数字签名失效 |

```mermaid
flowchart LR
    subgraph Disk["磁盘文件 (加壳后)"]
        H["DOS/PE 头<br/>入口点 -> stub"] --> S["壳 stub 节<br/>解压 / 解密 / 修复代码"]
        S --> P["压缩或加密的原程序数据"]
        S --> I["最小导入表<br/>LoadLibraryA / GetProcAddress ..."]
    end
    subgraph Mem["内存映像 (运行到 OEP 时)"]
        O["壳 stub 执行<br/>还原原程序与 IAT"] --> E["OEP<br/>原程序入口"]
        E --> C["原始 .text / .data ..."]
    end
    S -.->|"执行"| O
```

## 常见的壳类型

| 壳 | 类型 | 常见节名/识别 | 入口与跳 OEP 特征 | 脱壳难度 |
|:---|:---|:---|:---|:---|
| UPX | 压缩 | `UPX0`/`UPX1`/`UPX2`, `UPX!` | `PUSHAD`→`POPAD`→`JMP`/`RET`; `upx -d` | 低 |
| ASPack | 压缩+轻度保护 | `.aspack`/`.adata` | `PUSHAD`→ESP 断点→`PUSH; RET` 或条件跳转 | 低到中 |
| FSG | 极小压缩 | 3 个节/头部块表 | 首字节常见 `BB`; 无 `PUSHAD`; 条件跳转/`PUSH OEP; RET` | 中 |
| PECompact | 压缩+保护 | `pec1`/`pec2`/`.rsrc` | `PUSHAD`→`RET 4`; v2 SEH + 动态 loader | 中 |
| tElock | 加密/保护 | 重命名节 + loader 节 | 多层解密、SEH、反调试/CRC | 高 |
| MPRESS | 压缩 | `.MPRESS1`/`.MPRESS2` | 32 位 `PUSHAD`/`POPAD`; 64 位 pop+尾跳 | 低到中 |
| NSPack | 压缩+保护 | `nsp0`/`nsp1` | `PUSHAD; CALL`→`POPAD` 尾跳 | 中 |
| Themida/WinLicense | 保护/虚拟化 | `.themida`/`.boot` 或随机 | VM、反调试、多层保护; 需专门方法 | 高 |
| VMProtect | 保护/虚拟化 | `.vmp0`/`.vmp1` 或随机 | VM 字节码、IAT 保护; dump 只能还原未虚拟化部分 | 高 |
| Enigma Protector | 保护/虚拟化 | `.enigma1`/`.enigma2` | Enigma 节入口; 需恢复数据目录/IAT | 高 |

### UPX

#### 特点与原理

UPX (Ultimate Packer for eXecutables) 是开源压缩壳, 支持 PE、ELF、Mach-O 等格式, 压缩率通常较高 (官方称可减小约 50%~70%), 解压速度快且多为原地解压. 它支持 NRV、LZMA、Zstd、MISA77 等压缩方法, 默认没有复杂的反调试或虚拟机保护, 主要用途是减小体积. 壳由压缩数据与解压 stub 组成, stub 还原原映像并跳回 OEP.

PE 在添加了 UPX 壳后, 节表通常被重排为 `UPX0`/`UPX1`/`UPX2` (保留资源时可能有 `.rsrc`): `UPX0` 是解压目标区, `VirtualSize` 很大而 `SizeOfRawData = 0`; `UPX1` 存放压缩数据与解压 stub, 入口点落在 `UPX1`; `UPX2` 或 `.rsrc` 保存 stub 所需的少量导入和未压缩资源. 文件头附近常有以 `UPX!` 开头的 32 字节 PackHeader, 记录压缩方法、长度等元数据. 原程序的节被合并/压缩, 原导入表被最小导入表替换; 入口指令常见 `PUSHAD` ... `POPAD` 后 `JMP`/`RET` 跳到 OEP.

!["通常パック"即普通加壳, "メモリ展開"即内存展开; 运行时 .text/.data/.rsrc 从 UPX1 解压到 UPX0](assets/pe-shell/upx-layout.png)

#### 脱壳流程

标准 UPX 文件可直接 `upx -t` 检查、`upx -d` 解压; 若文件被二次修改 (节名、魔数、头部损坏或二次加壳), `upx -d` 可能失败, 需手工脱壳或静态重建.

手工流程:

1. 用 PEiD/DIE 取入口 RVA, 在 x32dbg 中按 `入口 VA = 基址 + RVA` 到达 `UPX1` 入口;

2. 确认 `PUSHAD`, 单步后对 ESP 设硬件访问断点, 命中 `POPAD` 后跟踪尾部 `JMP`/`RET` 到 OEP;

3. dump 内存并用 Scylla 修复 IAT.

### ASPack

#### 特点与原理

ASPack 是经典的商业 Win32 可执行文件压缩/打包工具 (常见 2.12 等版本), 以减小 PE 体积为主, 兼有一定的反汇编/反调试保护; 同系列的 ASProtect 在压缩之外提供更强的注册与软件保护. ASPack 使用自有压缩算法与 stub, 运行时 stub 解压原节、处理 `E8`/`E9` 调用跳转过滤与重定位, 并模拟加载器重建 IAT, 最后跳回 OEP.

通常在原节之后附加 `.aspack` (解压 stub/壳代码) 与 `.adata` (壳数据); 部分样本只看到 `.aspack` 或 `aspack` 节.

典型情况下原程序各节保留原来的 RVA 位置, 但磁盘上的节数据被替换为压缩数据, 节属性常被改为可写/可执行. `AddressOfEntryPoint` 被改为 `.aspack` 内 stub 的 RVA; 原始 OEP、导入/重定位等元数据保存在壳数据中, 原导入表被移除, 运行时由 stub 重建.

![ASPack 2.12 打包与解包布局: 原节被压缩, 追加 .aspack stub 与 .adata, 运行时还原原节](assets/pe-shell/aspack-layout.png)

#### 脱壳流程

1. 先用 PEiD/DIE 识别版本与入口 RVA, 按基址算出入口 VA 并到 x32dbg 入口; 入口常见 `PUSHAD`.

2. 单步越过 `PUSHAD` 后对 ESP 设硬件访问断点, 命中 `POPAD`/恢复现场.

3. 跟踪尾跳转到 OEP. 不同版本/样本的尾跳形式可能不同. 到达后确认 `PUSH EBP; MOV EBP, ESP` 等启动代码.

4. dump 并用 Scylla 重建 IAT.

### FSG

#### 特点与原理

FSG (Fast Small Good) 是面向 32 位 Windows 的极小压缩壳, 常见 1.0 版本; 解压 stub 很小, 使用 aPLib 压缩原始节, 几乎没有反调试/虚拟化功能, 重点在极小体积与快速解压. 原程序被压缩成若干裸 aPLib 流, stub 按块表中的目标地址逐块解压到对应 RVA, 再重建导入并跳到 OEP.

常见输出只保留 3 个节 (解压目标空间、压缩数据与解压 stub): 

- 解压目标空间通常 `SizeOfRawData = 0` 或极小、`VirtualSize` 较大, 节表后的头部空隙存放解压块表, 记录目标地址/块信息.

- `AddressOfEntryPoint` 指向 stub (可能在某个节中, 也可能落在节表后的头部映射区), 原节表/导入表被改写或压缩进数据流, 导入信息由 stub 运行时用 `LoadLibraryA`/`GetProcAddress` 重建.

![FSG 2.0 打包与解包布局: Header 后的 collapsed section/stub 与压缩数据, 运行时还原 .text/.data/.rsrc](assets/pe-shell/fsg-layout.png)

图示为 FSG 2.0, 与 FSG 1.0 同属 aPLib 块解压 + stub 重建导入的模型, 但节数量与头部布局细节有差异.

#### 脱壳流程

1. 用 PEiD/DIE 识别 FSG 与入口 RVA; 注意入口首字节常见 `BB` (`MOV EBX, imm32`), 不是 `PUSHAD`, ESP 定律不适用.

2. 在 x32dbg 中到入口后跟踪块表、aPLib 解压与导入重建过程; 可在 `LoadLibraryA`/`GetProcAddress` 或原 `.text` 区域下断点.

3. 在导入处理结束后的条件跳转/尾跳转处进入 OEP;

4. 到达后 dump 并用 Scylla 重建 IAT; 也可采用静态重建脚本, 按块表与 aPLib 流还原各节与导入.

### PECompact

#### 特点与原理

PECompact 是 Bitsum 的商业 PE 压缩/保护工具 (有 1.x/2.x/3.x 版本), 支持 EXE/DLL/OCX/SCR 等, 压缩率较高并支持多种 codec (如 aPLib、BriefLZ、LZMA 等) 与插件式 loader; 部分版本/配置带有 CRC 校验、密码加密、反调试等保护选项. PECompact v2 的加载器分为三段: 入口处的 SEH Entry, 位于节中的 Loader Decoder, 以及运行时解压到 `VirtualAlloc` 内存中的 Primary Loader; Primary Loader 还原宿主模块后返回 OEP.

常见新增 `pec1`/`pec2` 节, v2 可能新增 `.rsrc` (属性 `0xE0000020`) 或为 DLL 新增 `.reloc` 保存重定位/修复表, 并删除若干原节; 入口点可能位于 `pec2`、被覆盖的原入口或 DLL 的 `.rsrc` 节; 原节数据被压缩, 导入表/重定位表可能被替换为 PECompact 自有结构, 运行时会恢复被覆盖的入口字节. 入口处可见 `PUSHAD`/SEH 结构或 `PECompact2`/`PEC2` 标记, 具体布局随版本与插件变化.

![加壳程序的一般控制流: Bootstrap/stub 解包出 OEP 并重建 IAT](assets/pe-shell/packed-control-flow.png)

步骤 1~6 展示 Windows Loader 装载、Bootstrap 执行、解包、IAT 绑定与跳到 OEP 的通用流程; PECompact 等压缩壳遵循同一控制流模型.

#### 脱壳流程

1. 在 x32dbg 中运行到入口后跟踪到 `PUSHAD`.

2. 执行 `PUSHAD` 后记录 ESP, 对栈地址设硬件访问断点; 恢复现场后跟踪 `PUSH 0x401577; RET 4` 跳到 OEP `0x401577`.

3. dump 并用 Scylla 重建 IAT.

4. 对 PECompact v2 的 SEH 入口: 让异常进入 SEH handler 并在 handler 末尾 `xor eax,eax; ret` 后设断点, 跟随 Loader Decoder 进入动态分配内存中的 Primary Loader, 直到它恢复宿主入口后跳转; 不同版本不能只看固定的 `PUSHAD`/`RET 4` 序列.

### tElock

#### 特点与原理

tElock 是较早期的 PE 加密/压缩保护壳 (公开版本约 0.98/0.99, 1.x 多为私有版本), 以较强的反调试、反 dump 与多层加密著称. 它对节进行加密/压缩与重命名, 用 SEH 隐藏控制流, 可能检测硬件断点、扫描 `0xCC`、做 CRC 自校验, 并在解密/压缩还原后重建 IAT 再跳到 OEP; 私有 1.x 版本还加入基于 CRC32 的二次解密等层次.

常见将原各节加密/压缩 (可选是否处理资源) 并重命名, 在末尾追加包含 loader 的节; 入口点改为 loader; 原导入信息被清除或混淆, 运行时通过 `GetProcAddress` 重建 IAT. 还可能故意破坏/伪造节数等头部字段作为 anti-dump 手段, 或使用多层 loader 使静态还原复杂化.

!["多段パッキング"即多层加壳, "メモリ展開"为内存展开](assets/pe-shell/multistage-packing.png)

右侧红框说明压缩代码 + 解包例程 + IAT 重写代码 (依赖具体壳). tElock 的多层解密与反调试正建立在这种多阶段结构上.

#### 脱壳流程

1. 用 DIE/PEiD 识别壳类型并核对实际入口与节表; 注意签名可能误报.

2. 对真实 tElock 样本使用带反反调试能力的调试器 (如 x64dbg + ScyllaHide), 处理 SEH/异常, 必要时绕过硬断点检测与 CRC 校验.

3. 跟踪多层解密/解压循环, 在内存写完成或执行进入原代码节时定位 OEP.

4. dump 并修复头部 (例如 `NumberOfSections`/`SizeOfImage`) 与 IAT, 最后运行验证; 查壳签名只能作为线索.

### MPRESS

#### 特点与原理

MPRESS 是 MATCODE 发布的免费 PE32/PE32+ 压缩壳, 以高压缩率和快速解压著称, 常见于恶意样本与发布程序; 默认没有复杂反调试. 压缩后的 PE 通常只有 `.MPRESS1` (压缩后的原映像) 与 `.MPRESS2` (解压 stub 与入口); stub 会把 `.MPRESS1` 数据搬到节末尾并原地解压, 重建导入后跳到 OEP.

原 `.text`/`.data` 等节被压缩合并为 `.MPRESS1`, 新增的 `.MPRESS2` 存放 stub 且 `AddressOfEntryPoint` 指向其中; 原导入表被替换为 stub 所需的少量 API, 运行时通过 `LoadLibrary`/`GetModuleHandle` 与 `GetProcAddress` 循环重建 IAT; 节熵明显升高. 32 位 stub 常见 `PUSHAD`/`POPAD`, 64 位 MPRESS 不使用 `POPAD` (长模式下不可用), 而通过一组 `pop` 与尾跳转 OEP.

![打包与解包过程: 原始程序 -> 加壳后代码 (Entry Point 移到 Unpacking Stub) -> 运行时还原并跳回 OEP](assets/pe-shell/packing-unpacking-process.png)

图中展示入口点从原程序移到 Unpacking Stub、运行时解包并跳回 OEP 的通用过程; MPRESS 的 `.MPRESS1`/`.MPRESS2` 布局遵循该模式.

#### 脱壳流程

1. 用 DIE/PEiD 或节名 `.MPRESS1`/`.MPRESS2` 识别.

2. 32 位样本可按 ESP 定律: 入口 `PUSHAD` 后对 ESP 设硬件访问断点, 命中 `POPAD` 后单步到尾跳转到 OEP.

3. 64 位样本不使用 `POPAD`, 改为在 `VirtualProtect`/原 `.text` 执行处或尾部跳转序列 (`pop...; jmp OEP`) 下断点; 也可借助 IDA Bochs 插件/模拟执行并在 IAT 重建循环前后记录指针范围.

4. 到 OEP 后 dump, 用 Scylla 或 `uunp` 重建 IAT; 最后验证导入与运行.

### NSPack

#### 特点与原理

NSPack (北斗压缩) 是国产的 PE 压缩/保护壳, 支持 EXE/DLL/OCX/SCR 及不同位数/.NET 程序. 它在压缩之外提供一定混淆与反 dump 能力 (3.x 更明显); 常见结构为 `nsp0` (解压目标区: 原始大小很小而 `VirtualSize` 很大) 与 `nsp1` (压缩数据/stub), 通过压缩块表和导入描述流在运行时还原原映像并重建 IAT.

原节表通常被替换为 `nsp0`/`nsp1` 等节, 入口点移入 `nsp0`/`nsp1` 中的 stub; `nsp0` 的 `VirtualSize` 可远大于 `SizeOfRawData`; 某些样本会构造异常的 `PointerToRawData` (例如小于 `FileAlignment` 的值被加载器向下取整到 0), 在 DOS 头/头部空隙隐藏跳转指令指向真实 stub; 原导入表被替换, 运行时按描述流重建; 3.x 可能加入 `VirtualProtect(PAGE_NOACCESS)` 等反 dump 措施.

![通用加壳/解包布局: 左图打包把原节压缩写入新文件并追加 Stub, 右图运行时由 Stub 还原原节](assets/pe-shell/generic-packing-layout.png)


#### 脱壳流程

1. 用 DIE/PEiD 识别 NSPack 与入口 RVA, 注意校验入口文件偏移与节表原始指针是否异常 (以调试器实际映射地址为准).

2. 常见 32 位样本入口形如 `PUSHAD; CALL ...`, 可按 ESP 定律在 `PUSHAD` 后的栈地址设硬件访问断点, 命中 `POPAD` 后跟踪 `JMP`/`RET` 到 OEP.

3. 3.x 的反 dump/混淆可能需要内存访问断点、脚本或静态脱壳工具 (如 XStaticUnpacker) 辅助.

4. 到 OEP 后 dump, 用 Scylla/ImportREC 重建 IAT 并修复头部, 最后运行验证.

### Themida / WinLicense

#### 特点与原理

Themida (及带授权功能的 WinLicense) 是 Oreans 的商业软件保护系统, 不是单纯压缩壳: 它提供代码虚拟化 (SecureEngine VM)、多态/变形引擎、反调试/反跟踪/反断点/反 API 扫描、CRC 与内存补丁检测、动态加密与压缩等多层保护, 不同保护选项会产生差异很大的文件结构.

通常添加体积很大的 `.themida` 保护节 (含 VM/保护引擎) 与 `.boot` 入口节 (新版本也可能使用随机节名); 入口点被改到 `.boot`/`.themida`; 原 `.text` 等节被加密/压缩, 导入表被最小化、混淆或由保护器重建; 可能新增多个可写可执行节、改写异常目录 (`pdata`), 并在内存中修改节名/头部作为反 dump 手段.

![Themida 的 OEP 混淆控制流: Bootstrap 推入 OEP 地址, OEP 处先跳到 Trampoline, 再由 Trampoline 构造并返回目标地址](assets/pe-shell/themida-oep-flow.png)

图中 OEP 处先 `jmp Trampoline1`, trampoline 再推入 `Trampoline2`/`Target` 地址并 `ret`, 是 Themida 类保护壳隐藏真实入口的方式.

#### 脱壳流程

1. 用带反反调试能力的调试器 (如 x64dbg + ScyllaHide 的 Themida 配置) 处理反调试/异常/CRC 检查.

2. 在保护器把原节解密并准备移交控制权时定位 OEP: 例如观察最后一次 IAT 写入后对原 `.text` 设硬件执行断点, 或跟踪从 `.boot`/`.themida` 跳出的尾跳转.

3. 在 OEP 处 dump, 用 Scylla 修复 IAT/重定位并清理保护节.

4. 虚拟化的函数仍然是 VM 字节码, 需要符号执行/动态跟踪或专门的 devirtualization 工具; 普通 "找 OEP + dump" 只能处理最简单的配置, 结果高度依赖版本与保护选项.

### VMProtect

#### 特点与原理

VMProtect (VMPsoft) 是商业保护器, 核心是把选定的函数编译成自定义虚拟机字节码并执行, 同时提供代码变异、打包压缩、导入保护、反调试与授权功能; 未启用虚拟化时它也可仅作为加壳/压缩工具使用.

常见添加 `.vmp0`/`.vmp1` 节 (新版本可随机化节名): `.vmp0` 多存放 VM handler 与被虚拟化的代码, `.vmp1` 包含解包/保护入口; 在"Pack the Output File"模式下入口点被移入 `.vmp1`; 原节可能被加密/压缩/清空 (`SizeOfRawData = 0`), 原 IAT 被清除或用受保护的导入跳转替换, 代码经变异处理后与原始指令不同.

![VMProtect 的 OEP 混淆控制流: Bootstrap 直接推入 Trampoline/Target 地址, OEP 处为 invalid inst](assets/pe-shell/vmprotect-oep-flow.png)

图中 OEP 处放置无效指令, 实际执行由 Bootstrap/Trampoline 通过 `push`/`ret` 转移到目标代码, 说明只跟踪入口第一条指令不足以还原 OEP.

#### 脱壳流程

1. 先用 DIE/PEiD 或节名/签名识别版本与入口; 用 x64dbg + ScyllaHide 等处理反调试.

2. 跟踪 `.vmp1` 入口到保护器完成解密/导入恢复; OEP 通常出现在执行离开 `.vmp0`/`.vmp1` 或保护器对原 `.text` 执行 `VirtualProtect` 之后, 可对原 `.text` 设内存执行断点或跟踪尾跳转定位.

3. 到 OEP 后 dump, 用 Scylla 重建 IAT, 用工具/脚本清理 `.vmp*` 节并修复头.

4. 只能还原非虚拟化部分: 虚拟化函数需通过动态分析/符号执行或专门 devirtualization 工具处理, 不能期待普通 dump 得到原始指令.

### Enigma Protector

#### 特点与原理

Enigma Protector 是商业的 Windows 软件保护/打包系统, 提供压缩、虚拟化、授权、反调试、反 dump、导入/资源保护等功能; 打包后常见 `.enigma1`/`.enigma2` 两个节 (Enigma Virtual Box 相关文件还可能带 `.fw`), 入口位于 Enigma 节中, 保护器运行时还原原映像并重建导入.

通常在文件末尾追加 `.enigma1`/`.enigma2` 两个节作为最后两个节; 入口点改到其中; 原节被加密/压缩, 导入表被替换/混淆, 原程序的导入、重定位、异常与 TLS 目录信息可能保存在 `.enigma1` 的元数据结构中; 还可能添加 TLS 回调与完整性/反调试检查.

![虚拟化保护的一般执行阶段: VM Trampoline -> VM Entrypoint -> VM Dispatcher](assets/pe-shell/vm-stages.png)

图中原函数入口先经 VM Trampoline 载入操作码, 由 VM Entrypoint 装载 context 与 handlers, 再进入 VM Dispatcher 分发; Enigma Protector 的虚拟化/VM 保护也可按此阶段模型理解.

#### 脱壳流程

1. 使用 ScyllaHide + x64dbg 等处理反调试与异常, 在入口、TLS 回调以及 `VirtualAlloc`/`VirtualProtect` 处下断点, 跟踪解密/还原过程.

2. 当执行离开 `.enigma1`/`.enigma2` 或出现通向原代码的尾跳转时定位 OEP.

3. 到 OEP 后 dump, 根据 `.enigma1` 元数据或专用工具 (如 evbunpack/enigma-unpacker) 恢复被移除的数据目录/节, 再用 Scylla 修复 IAT.

4. 虚拟化函数与完整性校验需要额外处理, 自动化工具的适用范围随版本变化.

## 查壳与特征判断

查壳工具通过入口点字节签名、节名、PE 结构特征或启发式规则给出壳类型与入口信息. 常用工具如下:

| 工具 | 作用 |
|:---|:---|
| PEiD | 经典签名查壳工具, 显示壳名、入口 RVA、入口所在节与首字节 |
| Detect It Easy (DIE) | 跨平台签名与启发式分析工具, 提供图形界面 `die` 与命令行 `diec` |
| CFF Explorer / PE-Bear | 查看节表、入口点、数据目录与导入表 |
| x32dbg / IDA | 动态调试与反汇编, 观察入口指令、内存写入与跳转 |
| Scylla | 记录 OEP/ImageBase、dump 内存映像、重建 IAT |

常见加壳特征包括:

- **节名异常**: 出现 `UPX0`/`UPX1`/`UPX2`、`.aspack`/`aspack`、`pec2` 等; 但节名可以被改名, 不能单独作为判据.

- **入口点异常**: 入口 RVA 落在最后一节、壳节或非 `.text` 的节中.

- **导入表极小**: 只导入 `LoadLibraryA`、`GetProcAddress`、`VirtualProtect`、`ExitProcess` 等 stub 使用的 API; 正常程序通常有较多 CRT 与业务导入.

- **节熵与大小异常**: 压缩数据的熵通常高于 7; `VirtualSize` 远大于 `SizeOfRawData` (如 `UPX0`); 也可能出现可写可执行节.

- **其他**: 加壳前后文件大小变化, 节表数量/名称变化, `.reloc` 被剥离, TLS 回调或 overlay 变化.

```bash
diec sample.exe      # Detect It Easy 命令行查壳
upx -t sample.exe    # 检查标准 UPX 文件
```

查壳工具给出的是签名或启发式结论, 不一定是正确的.

另外, 高熵资源或改名的合法节可能造成误报, 未命中签名也不代表没有加壳; 有研究指出仅靠熵或入口特征检测都有局限. 更可靠的做法是把[节表](PE文件概述.md#节表与节)、导入表和运行时行为结合起来判断.

## 通用脱壳流程

```mermaid
flowchart TD
    A["查壳: 壳类型 / 入口 RVA / 节"] --> B["确定 ImageBase 与实际入口 VA"]
    B --> C["调试器运行到入口 stub"]
    C --> D["跟踪 stub: 找到 OEP"]
    D --> E["在 OEP 处 dump 内存映像"]
    E --> F["重建 IAT 并修复 PE"]
    F --> G["运行 + 查壳 / 导入表验证"]
```

!!! tip
    1. 查壳: 工具签名 + 节表/入口/导入表/熵交叉验证, 不轻信单一结论.

    2. 到入口: 确认 ImageBase 与入口 RVA, 核对入口处首字节.

    3. 找 OEP: 跟踪解压与修复代码; 对 `PUSHAD` 使用栈硬件访问断点; 注意多层壳、条件跳转与伪 OEP.

    4. Dump: 在 OEP 处保存完整内存映像, 不要在解压过程中提前 dump.

    5. 修 IAT: Scylla `Autosearch`/`Get Imports`, 核对范围、名称与原始导入; 记住 `Invalid=0` 不等于修复完整.

    6. 验证: 检查 PE 结构, 运行并测试功能, 保留原始与中间文件.

### 确定基址与入口地址

PE 头中的 `AddressOfEntryPoint` 是 RVA, 运行时入口地址为 `入口 VA = 实际加载基址 + 入口 RVA`, 换算见 [PE 文件概述](PE文件概述.md#地址空间-VA-RVA-与-RAW). 首选基址 `ImageBase` 可由[可选头](PE文件概述.md#可选头)读取; 若启用 ASLR (`DYNAMIC_BASE`), 实际基址可能与 `ImageBase` 不同, 应从调试器的模块列表或 Scylla 底部读取.

以一个 ASPack 样本 `Hash_shell.exe` 为例: PEiD 显示入口 RVA 为 `0x12001`, 所属节为 `aspack`; 调试器中模块基址为 `0x400000`, 因此入口 VA = `0x400000 + 0x12001 = 0x412001`. 查壳得到入口 RVA 后, 在调试器中用 Ctrl+G 跳转或从模块入口运行, 核对入口处的字节 (该样本为 `60 PUSHAD`).

### 追踪 stub 与定位 OEP

壳代码通常按"保存现场 → 解压/解密原程序 → 重建导入 → 恢复现场 → 跳转 OEP"的顺序执行.

常见 32 位壳在入口使用 `PUSHAD` (`0x60`) 保存 8 个通用寄存器, 结束时用 `POPAD` (`0x61`) 恢复, 再通过 `JMP reg` / `JMP [mem]` 或 `PUSH target; RET` 跳到 OEP. `PUSHAD` 会把 8 个寄存器 (32 字节) 压栈, 因此 ESP 减少 `0x20`; 对保存位置设置硬件访问断点, 可以在 `POPAD` 读取该栈时暂停, 这就是常说的 **ESP 定律**. 相关栈操作见 [x86-64 汇编基础中的函数调用与栈](../../lang/asm/x86-64汇编基础.md#函数调用与栈).

以 x32dbg 为例:

1. 用 Ctrl+G 跳到入口 VA, 或在模块入口断点处停下; 确认首条指令为 `PUSHAD`.

2. 用 F7/F8 单步越过 `PUSHAD`, 记录执行前后的 ESP. 例如 `Hash_shell.exe` 在 OllyDbg 中 ESP 从 `0x0012FFC4` 变为 `0x0012FFA4`; 在 x32dbg 中从 `0x001AFF78` 变为 `0x001AFF58`, 差值均为 `0x20`.

3. 在栈窗口对新的 ESP 地址设置**硬件访问断点** (Dword, 访问类型): `POPAD` 会读取这块栈, 恢复现场时触发断点. 硬件断点不修改目标内存, 比软件断点更不容易被壳的完整性检查发现.

4. 按 F9 运行. 命中后核对 ESP 是否恢复 (如回到 `0x001AFF78` / `0x0012FFC4`), 再单步跟踪到恢复现场后的无条件跳转. 例如 `Hash_shell.exe` 在 `0x4123BA` 执行 `PUSH 0x40532C` 后由 `RET` 跳转到 `0x40532C`.

5. 用 F7 进入跳转目标, 检查指令形态. `0x40532C` 处为 `PUSH EBP; MOV EBP, ESP` 等 C 运行库启动代码, 且已经离开壳代码节, 可判为候选 OEP. 其 RVA = `0x40532C - 0x400000 = 0x532C`, 与原程序 `Hash.exe` 的入口 RVA 及入口 32 字节一致, 可进一步佐证.

![OllyDbg 中硬件断点命中后 ESP 恢复](assets/pe-shell/esp-restore.png)

![跳转到候选 OEP 0x0040532C](assets/pe-shell/oep-found.png)

不同壳的 OEP 过渡形式并不相同:

- FSG 1.0 (`2.exe`) 的入口首字节是 `BB` 而不是 `PUSHAD`; 它在导入处理后通过 `0x4050E1` 处的 `JE 0x401090` 跳转, 需要等到 ZF=1 成立时进入 OEP.

- PECompact (`3.exe`、`5.exe`) 在栈恢复后使用 `PUSH 0x401577; RET 4` 形式的跳转.

- ASPack 2.12 (`4.exe`) 在栈恢复后使用条件跳转 `JNE 0x4113BA` (ZF=0).

- UPX (`1.exe`) 在 `0x409F36` 出现跳向 `0x40154F` 的跳转; 标准 UPX 也可以先尝试 `upx -d`.

- 多层壳 (`6.exe`) 入口先 `JMP 0x4F84D5`, 之后才出现 `PUSHAD` 与解压循环; 循环中的 `MOV AL, [ESI]; MOV [EDI], AL` 是复制/解压代码, 循环出口 `JZ` 也不是 OEP, 直到 `POPAD` 之后的 `JMP 0x49A968` 才到达候选 OEP.

判断 OEP 时应同时检查多个证据:

- **指令形态**: 是否为编译器运行库启动代码 (`PUSH EBP; MOV EBP, ESP` 等) 或已知入口代码.

- **地址范围**: 是否跳到原程序代码节 (如 `.text`) 的 RVA 范围, 而不是壳节或解压循环内部.

- **与原文件对照**: 已知原始程序时, 比较入口 RVA 与入口字节 (Hash 样本即用此佐证); 未知时观察代码是否完整、有无明显压缩数据特征.

- **后续行为**: 继续运行能否正常进入程序逻辑; dump 并修复 IAT 后能否运行.

!!! warning "常见误判"
    - `POPAD` 只是恢复现场, 不等于 OEP; 其后的跳转目标才是候选 OEP.

    - `MOV AL, [ESI]; MOV [EDI], AL` 一类循环是解压/复制代码; 循环出口 `JZ` 也不是 OEP.

    - 多层壳可能出现多个 `PUSHAD`. 对较早一次 `PUSHAD` 的栈设访问断点, 可能因中间代码访问同一栈区而提前暂停; 应检查断点地址、类型、启用状态与命中次数, 必要时清理旧栈硬件断点并改用普通断点跟踪.

    - 不要在仍在解压时 dump; 不完整的映像会导致反汇编与 IAT 修复失败.

若入口没有 `PUSHAD`, 或壳使用了其他保护机制, 可以尝试以下替代方法:

- 在 `VirtualAlloc`/`VirtualProtect` 等内存分配与权限修改 API 处下断点, 观察解压目标区域, 再在目标区域设执行断点.

- 在原程序 `.text` 起始地址或已知代码位置设置内存执行断点.

- 在 `LoadLibraryA`/`GetProcAddress` 等导入解析调用处下断点, 结合调用栈回溯 stub 的后续跳转.

- 对多层壳或保护壳重复识别流程; VMProtect/Themida 等保护壳可能虚拟化关键代码, 普通"找 OEP + dump"只能得到壳后的部分, 需要更专门的方法.

### Dump 内存映像

到达 OEP 后, 进程内存中已经包含解压后的原程序代码、数据和解析后的 IAT. 此时使用 Scylla 或调试器插件保存内存映像:

1. 保持进程暂停在 OEP, 记录 OEP VA 与 ImageBase.

2. 在 Scylla 中确认 OEP 与 ImageBase, 先 `Dump` 保存内存映像, 再用 `Fix Dump` 将重建的 IAT 写回 dump 文件; 也可在调试器中先 dump 原始内存, 再交给 Scylla 修复.

3. 注意 dump 的对象是**内存映像**而不是磁盘上的加壳文件: 磁盘文件中的节可能仍是压缩/加密的, 内存中的节才处于还原状态.

若壳破坏了 PE 头或节表, dump 后还需要修复 PE 头与节表; Scylla 的 `PE Rebuild` 可处理部分情况, 其他情况要按 [PE 文件概述](PE文件概述.md#头部结构)手工重建关键字段. 保护壳可能有破坏头、修改页属性等防 dump 措施, 需要结合内存布局与异常目录综合处理.

### 重建 IAT

修复 IAT 是脱壳中最容易出错的一步. 原因可以从[导入表](PE文件概述.md#导入表)的结构看出:

- 磁盘 PE 的 `OriginalFirstThunk` (INT/ILT) 保存函数名称或序号, `FirstThunk` 指向 IAT; 未加载时 IAT 内容与 INT 相同.

- 加载器运行时把解析后的函数地址写入 IAT; dump 出的 IAT 记录的是**当前进程**中函数地址的绝对 VA, 换到另一个进程/基址或写回文件后不再是有效的导入表.

- 壳还可能破坏原导入目录, 把 IAT 分散到不连续位置; 需要按名称或调用关系重建 `IMAGE_IMPORT_DESCRIPTOR`、INT/ILT、Hint/Name 表与 IAT.

Scylla 的常用流程:

1. 在 OEP 处打开 Scylla, 确认 `OEP`、`Imagebase` 与目标进程/模块.

2. 点击 `IAT Autosearch` 搜索 IAT 范围, 再点击 `Get Imports` 解析导入函数; 有效项与无效项需要人工核对, 无效项可能是壳的跳转桩或错误范围.

3. 若结果不全, 根据原始文件导入目录的 `FirstThunk`/IAT 范围或调试器中 `OriginalFirstThunk` 的名称, 修改起始地址与大小后重新解析.

4. 点击 `Dump` 保存 dump, 再用 `Fix Dump` 选择刚保存的文件, 生成修复后的可执行文件.

!!! warning "Invalid=0 不等于修复完整"
    `Hash_shell.exe` 自动高级搜索范围 `0x406008/0x15C` 得到 82 个有效导入; 对照原始 `Hash.exe` 的 IAT 范围 `0x406000/0x174` 才发现漏了 3 个, 改用原范围后得到 85 个. 另外, RVA `0x6054` 处的 `GlobalUnlock` 被 Scylla 误识别为 `GlobalUnWire`, 需要按原文件 `OriginalFirstThunk` 的名称链修正.

    因此必须把 Scylla 输出与原始文件导入表 (若可得)、`LoadLibraryA`/`GetProcAddress` 的动态行为及程序运行结果交叉验证; 只看到 Invalid=0 就结束修复是不够的.

![Scylla 中 IAT 查找与导入修复界面示例](assets/pe-shell/scylla-iat.png)

如果自动搜索结果为空或大量无效, 常见原因是 OEP 选择错误 (仍在壳中执行) 或 IAT 被壳加密/擦除; 此时需要回到 OEP 重新确认, 或通过跟踪 `LoadLibraryA`/`GetProcAddress` 调用手工记录导入项. 对 UPX 等已知格式, 也可以使用针对该格式的静态重建方法或工具辅助.

### 修复与验证

1. 用 PEiD/DIE 重新检查 dump: 应能识别为正常编译器 (MSVC、Delphi 等) 而不是壳; 若仍显示壳, 可能是多层壳或脱壳不完整, 需要对新文件继续分析.

2. 检查 PE 头与数据目录: `AddressOfEntryPoint` 应指向 OEP; 导入表描述符、INT/ILT 与 IAT 范围合理; 检查重定位、TLS、异常目录是否被破坏.

3. 运行修复后的程序并测试其功能, 对照原程序的输出、窗口或行为; 若程序立即崩溃, 常见原因包括 OEP 选错、导入项缺失或错误、重定位/节属性不正确.

4. 保留原始样本、dump 文件、修复中间文件与操作记录 (基址、入口、OEP、IAT 范围、导入数量), 便于回溯和对比.

如果 dump 后程序因基址变化无法加载, 可检查 `DllCharacteristics` 中的 `DYNAMIC_BASE` 与[基址重定位](PE文件概述.md#基址重定位)是否被壳剥离; 必要时在确认无重定位依赖时清除 `DYNAMIC_BASE`, 或恢复重定位表.
