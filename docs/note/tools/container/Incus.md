---
date: 2026-12-26 21:58:48
title: Incus
permalink: incus
publish: true
tags:
  - 工具
  - 云原生
  - 容器技术
---

# Incus

> [Incus Documentation](https://linuxcontainers.org/incus/docs/main/)
>
> [Incus announcement](https://linuxcontainers.org/incus/announcement/)
>
> [Containers and VMs](https://linuxcontainers.org/incus/docs/main/explanation/containers_and_vms/)
>
> [First steps tutorial](https://linuxcontainers.org/incus/docs/main/tutorial/first_steps/)
>
> [Instances](https://linuxcontainers.org/incus/docs/main/explanation/instances/)
>
> [Storage](https://linuxcontainers.org/incus/docs/main/explanation/storage/)

**Incus** 是一个系统容器(system container)与虚拟机(virtual machine)管理器, 由 Linux Containers 社区维护. 它通过统一的 REST API, CLI 与 Web UI 管理容器和虚拟机, 可运行在单机上, 也可以组成集群扩展到整个数据中心机架. 容器底层的 namespace/cgroup 机制参见[容器技术](容器技术.md#核心原理).

## 历史

Incus 是从 LXD 分叉出来的社区版本:

- LXD 长期由 Linux Containers 项目托管, 由 Canonical 主导. 2023 年 7 月, Canonical 宣布将 LXD 收回公司内部管理.

- 2023 年 8 月, Linux Containers 宣布 **Incus** 项目, 由 LXD 的原维护者团队继续以社区方式开发; Incus 采用 Apache-2.0 许可证, 不要求贡献者签署 CLA.

- 2023 年 10 月, Incus 0.1 发布, 大致对应 LXD 5.18, 并提供 `lxd-to-incus` 迁移工具.

- 2024 年 4 月, Incus 6.0 LTS 发布; 官方文档推荐生产环境使用 7.0 与 6.0 两个 LTS 系列.

Incus 的基本概念, 命令与 API 与 LXD 高度相似, 主要命令为 `incus`(LXD 为 `lxc`).

## 核心概念

| 概念 | 说明 |
| --- | --- |
| **instance**(实例) | 容器或虚拟机的统一抽象, 是配置, 快照, 设备, 迁移的基本单位 |
| **system container** | 基于 LXC, 共享宿主机内核, 运行完整 Linux 发行版 |
| **application container** | 运行 OCI 镜像的单个应用容器, 由 LXC + umoci/skopeo 支持 |
| **virtual machine** | 基于 QEMU 的虚拟机, 拥有独立内核与硬件虚拟化边界 |
| **image**(镜像) | 容器的根文件系统或 VM 磁盘镜像, 来自远程镜像服务器或本地发布 |
| **profile**(配置文件) | 可复用的配置与设备集合, 可叠加到实例上 |
| **project**(项目) | 在实例, 镜像, 配置文件, 网络, 存储之间做租户隔离 |
| **storage pool**(存储池) | 由 dir, btrfs, lvm, zfs, ceph 等驱动提供的存储空间 |
| **network**(网络) | 托管网桥, OVN 或 macvlan/sriov/physical/routed 等网络 |
| **remote**(远程) | 远程镜像服务器或另一个 Incus 服务器 |
| **cluster**(集群) | 多个 Incus 服务器共享分布式数据库, 通过同一入口管理 |

Incus 的整体架构如下: 客户端通过 CLI, Web UI 或 REST API 访问守护进程 `incusd`; `incusd` 负责管理实例(系统容器与虚拟机), 以及存储池与网络.

```mermaid
architecture-beta
    group client(cloud)[客户端]
    service cli(server)[incus CLI] in client
    service web(internet)[Web UI] in client

    group server(server)[Incus 服务器]
    service daemon(server)[incusd] in server
    service storage(disk)[存储池] in server
    service network(internet)[网络] in server

    group instance(cloud)[实例]
    service lxc(server)[LXC 系统容器] in instance
    service qemu(server)[QEMU 虚拟机] in instance

    cli:B --> T:daemon
    web:B --> T:daemon
    daemon:B --> T:lxc
    daemon:B --> T:qemu
    daemon:R -- L:storage
    daemon:L -- R:network
    align row cli web
    align row lxc qemu
```

### 容器与虚拟机

Incus 同时支持系统容器和虚拟机, 两者对比如下:

| 维度 | 系统容器 | 虚拟机 |
| --- | --- | --- |
| 实现 | LXC + namespaces + cgroups | QEMU + 硬件虚拟化 |
| 内核 | 共享宿主机内核 | 每个 VM 有独立内核 |
| 隔离强度 | 进程级软隔离 | 硬件虚拟化强隔离 |
| 运行系统 | 只能运行与宿主内核兼容的 Linux | 可运行不同内核与操作系统 |
| 资源开销 | 低, 适合高密度部署 | 较高, 需要分配 Guest OS 内存与磁盘 |
| 启动速度 | 秒级或更快 | 通常是数秒到数十秒 |
| 硬件直通 | 支持部分设备 | 支持完整 PCI 设备直通 |
| 典型用途 | 轻量云主机, 开发测试, 多服务隔离 | 强隔离, 异构系统, 需要独立内核 |

选择依据:

- 如果应用兼容宿主机内核, 希望更小体积, 更高密度与更快启动, 用**容器**.

- 如果依赖宿主机不支持的内核特性, 需要不同操作系统, 或者需要硬件级安全边界与 PCI 直通, 用**虚拟机**.

- Incus 的**应用容器**则面向 OCI 镜像中的单个应用, 功能比系统容器少; 可以通过添加 `oci-docker` 之类的 OCI remote 启动.

!!! note "系统容器与 Docker 容器的区别"
    [Docker](Docker.md)/[Podman](Podman.md) 的应用容器通常只运行一个主进程, 生命周期跟随镜像版本; Incus 的系统容器里是完整操作系统, 通常运行 systemd 和多个服务, 使用方式更接近一台轻量虚拟机.

## 安装与初始化

### Arch Linux

```bash
sudo pacman -S incus
sudo systemctl enable --now incus.socket    # 或 incus.service
sudo usermod -aG incus-admin "$USER"
newgrp incus-admin
incus version
incus admin init
```

- `incus-admin` 组可以完全控制本地 Incus 守护进程, 通过 Unix socket 访问等价于 root 权限; 只应把可信用户加入该组.

- `incus admin init --minimal` 可以跳过交互, 使用最小默认配置(默认存储池与网桥).

- 非特权容器需要 root 的从属 UID/GID 范围; 官方文档给出的做法是:

```bash
echo "root:1000000:1000000000" | sudo tee -a /etc/subuid /etc/subgid
```

`incus admin init` 会交互式配置:

1. 存储池驱动与大小(如 dir, btrfs, lvm, zfs, ceph; 单机常用 dir/btrfs/lvm/zfs).

2. 网络网桥(默认 `incusbr0`), IPv4/IPv6 子网, NAT 与 DNS 域名.

3. 是否加入集群与是否自动更新镜像.

初始化完成后可以用以下命令确认:

```bash
incus remote list
incus profile show default
incus storage list
incus network list
```

默认 remote `images:` 指向 `https://images.linuxcontainers.org`, 提供各发行版的系统容器与虚拟机镜像.

## 基本操作

### 启动与管理实例

```bash
# 从远程镜像启动一个系统容器
incus launch images:debian/12 first

# 查看, 进入, 停止, 启动, 删除
incus list
incus info first
incus exec first -- bash
incus stop first
incus start first
incus delete first

# 复制与重命名
incus copy first third
incus rename third fourth

# 强制删除运行中的实例
incus delete fourth --force
```

`incus launch` 会创建并启动实例; `incus init`(与 `incus create` 同义)只创建不启动. 实例名在集群或部署内必须唯一.

### 虚拟机

```bash
incus launch images:debian/12 debian-vm --vm
incus list
```

启动虚拟机需要宿主启用 KVM 等硬件虚拟化; Incus 会为 VM 提供内置 agent, 因此同样支持 `incus exec` 与 `incus file` 命令.

### 资源限制与配置

```bash
# 创建时限制 CPU 与内存
incus launch images:debian/12 limited --config limits.cpu=1 --config limits.memory=192MiB

# 查看配置与展开后的配置
incus config show limited
incus config show limited --expanded

# 在线修改资源限制
incus config set limited limits.memory=128MiB

# 扩大 VM 根磁盘
incus config device override debian-vm root size=30GiB
incus restart debian-vm
```

`incus config show --expanded` 会把从 profile 继承来的配置一并展开, 便于排查配置来源.

### 文件操作

```bash
incus file push ./hosts first/etc/hosts
incus file pull first/etc/hosts .
incus file pull first/var/log/syslog - | less
```

`-` 表示标准输入/输出, 可以方便地把容器内文件导出给本地工具处理.

### 快照与备份

```bash
incus snapshot create first clean
incus snapshot list first
incus snapshot restore first clean
incus snapshot delete first clean
```

- `incus snapshot create first clean --stateful` 可以尝试保存运行中容器的进程状态(需要 CRIU 等支持).

- 自动快照:

```bash
incus config set first snapshots.schedule=@daily
incus config set first snapshots.expiry=7d
```

- 导出与导入备份:

```bash
incus export first first-backup.tar.gz
incus import first-backup.tar.gz
```

- 将实例发布为本地镜像:

```bash
incus publish first --alias my-debian
```

### Profile

Profile 是可复用的配置与设备模板; 不指定 profile 时默认应用 `default`. 多个 profile 按顺序叠加, 后面的 profile 覆盖前面的同名配置, 实例自身的配置优先级最高.

```bash
incus profile list
incus profile show default

incus profile create small
incus profile set small limits.cpu=1 limits.memory=512MiB
incus profile device add small root disk path=/ pool=default
incus profile device add small eth0 nic network=incusbr0

incus launch images:debian/12 app --profile default --profile small
incus profile add app small
incus profile remove app small
```

修改 profile 会自动影响所有引用它的实例.

### Project

Project 用于把实例, 镜像, profile, 网络与存储按租户或环境隔离:

```bash
incus project create prod
incus project list
incus project show prod
incus project set prod limits.containers=5
incus project switch prod
incus project switch default
```

- 默认情况下, 新建 project 会隔离 profile(`features.profiles=true`), 不会继承 `default` project 的 `default` profile, 因此需要自行创建 profile 或关闭对应 feature(如 `features.images=false`).

- `restricted=true` 的受限 project 可以阻止用户执行敏感操作, 适合把一台 Incus 服务器共享给多个用户; 也可以结合 `incus` 组与受限 TLS 证书实现多用户隔离.

### 存储

```bash
incus storage list
incus storage show default

# 创建存储池 (dir, btrfs, lvm, zfs, ceph 等)
incus storage create fast zfs

# 自定义卷与挂载
incus storage volume list fast
incus storage volume create fast data
incus config device add first data disk pool=fast source=data path=/mnt/data
```

- 存储池类似磁盘, 卷类似分区; 驱动包括 `dir`, `btrfs`, `lvm`, `lvmcluster`, `zfs`, `ceph`, `cephfs`, `cephobject`, `linstor`, `truenas`.

- 实例根卷随实例创建/删除; `custom` 卷独立存在; `image` 卷用于加速镜像.

- 存储桶(storage bucket)在支持的池上提供 S3 兼容对象存储.

### 网络

```bash
incus network list
incus network show incusbr0

# 创建托管网桥
incus network create mybr --type=bridge

# 把实例接入网络
incus network attach mybr first eth1
incus config device add first eth2 nic network=mybr
```

- 托管网络类型: `bridge`(默认, 可提供 DHCP 与 DNS), `ovn`(私有云逻辑网络, 需要一个 uplink 网络).

- 外部网络类型: `macvlan`, `sriov`, `physical`, `routed`; 它们使用已有接口, Incus 的控制能力有限, 不支持 ACL/forward 等功能.

- 初始化时创建默认网桥 `incusbr0`, 由 `default` profile 的 `eth0` 引用.

### 集群

多个 Incus 服务器可以通过分布式数据库组成集群, 统一管理:

```bash
# 在第一个节点上启用集群
incus cluster enable node1

# 在后续节点上初始化并加入集群 (交互式)
incus admin init

# 查看与管理成员
incus cluster list
incus cluster remove node2
```

- 集群数据库使用 Raft 复制, 生产环境建议至少 3 个数据库投票成员以保证 quorum.

- 启用集群前需要先配置 `core.https_address`, 让节点可以通过网络互相访问(`incus config get core.https_address`).

- 成员间网络延迟建议不超过 10ms, 时间需同步(NTP).

- 支持 `database`, `database-leader`, `database-standby`, `database-client`, `event-hub`, `ovn-chassis` 等角色.

- 集群成员通常需要相同的存储池与网络配置, 成员相关的差异(如存储设备名, 网卡名)可在加入时指定.

### Web UI 与信任管理

```bash
incus webui
incus config trust list
```

`incus webui` 会打开本地 Web 界面; 远程访问与客户端证书通过 `incus config trust` 管理.

## 安全

- 本地 Unix socket(`incus-admin` 组)拥有完全控制权限, 可以向实例挂载宿主机路径, 修改安全配置, 等价于 root 权限; 只把可信用户加入 `incus-admin`.

- 对不受信任的用户, 使用受限 project(`restricted=true`)与受限 TLS 证书, 或使用 `incus` 组的多用户模式自动为用户创建受限 project.

- 系统容器默认以非特权(unprivileged)方式运行, 容器内 root 映射为宿主机普通用户; 确认从属 UID/GID 范围配置正确.

- 更强的隔离需求使用虚拟机; 也可以启用 idmapped mounts, seccomp, AppArmor 等机制.
