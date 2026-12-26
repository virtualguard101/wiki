---
date: 2026-12-26 20:38:37
title: Podman
permalink: podman
publish: true
tags:
  - 工具
  - 云原生
  - 容器工具
---

# Podman

> [Podman Documentation](https://podman.io/docs)
>
> [podman(1) manual](https://docs.podman.io/en/latest/markdown/podman.1.html)
>
> [Rootless Podman tutorial](https://github.com/containers/podman/blob/main/docs/tutorials/rootless_tutorial.md)
>
> [Basic networking guide](https://github.com/containers/podman/blob/main/docs/tutorials/basic_networking.md)
>
> [Podman Quadlet (podman-systemd.unit)](https://docs.podman.io/en/latest/markdown/podman-systemd.unit.5.html)

**Podman**(Pod Manager) 是一个无守护进程(daemonless), 原生支持 rootless 的 OCI 容器引擎. 它与 Docker 的 CLI 高度兼容, 多数命令可以直接把 `docker` 换成 `podman`; 同时原生支持 Pod, Kubernetes YAML, systemd/Quadlet, 以及与 Buildah, Skopeo 的协作. 底层隔离原理参见[容器技术](容器技术.md#核心原理).

## 与 Docker 的区别

| 维度 | Docker | Podman |
| --- | --- | --- |
| 进程模型 | 常驻守护进程 `dockerd` | 无守护进程, 每次命令直接 fork/exec |
| root 权限 | 守护进程以 root 运行; rootless 需额外配置 | 原生 rootless, 普通用户即可运行容器 |
| 容器监控 | dockerd 管理 | 每个容器由 `conmon` 监控 |
| 存储 | `/var/lib/docker` | rootful `/var/lib/containers/storage`, rootless `~/.local/share/containers/storage` |
| Pod | 无原生 Pod, 用 Compose/K8s | 原生 Pod, 与 Kubernetes Pod 语义一致 |
| systemd | 需额外集成 | Quadlet 原生把容器声明为 systemd 服务 |
| 镜像构建 | BuildKit | Buildah 后端, 兼容 Dockerfile/Containerfile |
| 桌面/远端 | Docker Desktop, `docker context` | Podman Desktop, `podman --remote`, `podman machine` |

Podman 最早由 Red Hat 在 2017 年以 `kpod` 起步, 2018 年更名为 Podman, 2019 年发布 1.0. 它并不是 Docker 的"重写", 而是基于 libpod 库与 OCI 标准独立实现的容器引擎.

## 架构

Podman 没有常驻守护进程, 用户执行一次 `podman` 命令, CLI 直接创建容器并启动一个 `conmon` 进程, 由 conmon 负责监控容器:

- `podman` CLI: 解析命令, 准备镜像, rootfs, OCI 配置与 cgroups.

- `conmon`: 每个容器一个监控进程, 负责转发 stdio, 把日志写入文件或 journald, 记录容器退出码; 它是"容器能拥有的最小守护进程", 即使 CLI 退出, 容器仍由 conmon 看护.

- OCI 运行时: 常见实现为 `crun` 或 `runc`, 通过 `--runtime` 选择; 负责创建 namespace, cgroups 并 exec 容器进程.

- 存储: 使用 containers/storage 管理镜像与容器层; Podman, Buildah, Skopeo, CRI-O 共享镜像存储格式.

- 网络: rootful 默认使用 netavark + bridge 网络(配 aardvark-dns); rootless 默认使用 pasta 建立用户态网络栈.

```mermaid
architecture-beta
    group client(cloud)[CLI]
    service cli(server)[podman CLI] in client

    group host(server)[主机运行时]
    service conmon(server)[conmon] in host
    service runtime(server)[crun/runc] in host
    service storage(disk)[containers/storage] in host
    service network(internet)[netavark/pasta] in host

    group container(cloud)[容器]
    service proc(server)[容器进程] in container

    cli:B --> T:conmon
    conmon:B --> T:runtime
    runtime:B --> T:proc
    cli:R -- L:storage
    cli:L -- R:network
```

## 安装

### Arch Linux

```bash
sudo pacman -S podman
podman --version
podman info
```

`podman` 包会安装 `conmon`, `passt`, `catatonit` 以及一个 `oci-runtime` 提供者(runc). 如果需要更多工具:

```bash
sudo pacman -S buildah skopeo          # 构建与镜像搬运
sudo pacman -S podman-compose          # Compose 支持
sudo pacman -S podman-docker           # 提供 docker 命令兼容脚本
sudo pacman -S crun                    # 可选的更轻量 OCI 运行时
```

### Rootless 配置

rootless 依赖用户命名空间与从属 UID/GID 映射:

```bash
grep "$USER" /etc/subuid /etc/subgid
# 若没有输出, 添加映射 (范围为示例值)
sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 "$USER"
newgrp
podman system migrate
podman info
```

需要 `newuidmap`/`newgidmap`(Arch 由 `shadow` 提供)和至少 65536 个从属 ID. 修改 subuid/subgid 后建议停止已有容器, 结束 pause 进程并执行 `podman system migrate`. 确认 rootless 是否生效:

```bash
podman info --format '{{.Host.Security.Rootless}}'
```

## 常用命令

Podman 的命令与 Docker 基本一一对应:

| 操作 | 命令示例 |
| --- | --- |
| 拉取镜像 | `podman pull docker.io/library/nginx:alpine` |
| 列出镜像 | `podman images` |
| 查看镜像详情 | `podman inspect nginx:alpine` |
| 运行容器 | `podman run -d --name web -p 8080:80 docker.io/library/nginx:alpine` |
| 交互式临时容器 | `podman run --rm -it docker.io/library/alpine sh` |
| 查看容器 | `podman ps -a` |
| 查看日志 | `podman logs -f web` |
| 进入容器 | `podman exec -it web sh` |
| 停止/启动/删除 | `podman stop web` / `podman start web` / `podman rm web` |
| 资源占用 | `podman stats`, `podman top web` |
| 在容器内执行命令 | `podman exec web nginx -v` |
| 系统信息与清理 | `podman info`, `podman system df`, `podman system prune -a` |

常用选项与 Docker 类似: `-d`, `-p`, `-v`, `--mount`, `-e`, `--name`, `--rm`, `--network`, `--restart`, `--memory`, `--cpus`, `--read-only`, `--cap-drop`, `--init`, `--userns`. 由于 Podman 没有守护进程, 重启策略 `--restart` 在 systemd 场景下通常交给 Quadlet 的 `Restart=` 管理.

### 容器内 PID 1

与 Docker 相同, 容器中的 PID 1 需要处理信号并回收孤儿进程. 如果主进程不适合承担 init 职责, 可以使用 `--init`:

```bash
podman run --rm --init -it docker.io/library/alpine sh
```

## Pod

Podman 原生支持 **Pod**(容器组): 同一 Pod 内的容器共享部分命名空间, 默认共享 `ipc`, `net`, `uts`, 与 Kubernetes Pod 的默认行为一致. Pod 通常会有一个轻量的 infra container(pause 容器), 负责持有共享命名空间.

```bash
# 创建 Pod 并发布端口 (端口只能在 Pod 级别发布)
podman pod create --name webpod -p 8080:80

# 向 Pod 中添加容器
podman run -d --pod webpod --name nginx docker.io/library/nginx:alpine
podman run -d --pod webpod --name helper docker.io/library/alpine sleep 3600

podman pod ps
podman pod inspect webpod
podman pod stop webpod
podman pod rm -f webpod
```

`podman pod create` 的常用选项:

| 选项 | 作用 |
| --- | --- |
| `--share ipc,net,uts` | 指定共享的命名空间; 支持 `cgroup`, `ipc`, `net`, `pid`, `uts`; 加 `+` 追加到默认值, 空值表示不共享 |
| `--infra=true/false` | 是否创建 infra container, 默认 true |
| `--infra-image` / `--infra-command` | 自定义 infra container 的镜像与命令 |
| `--network` | 指定 Pod 使用的网络 |
| `--publish` / `-p` | 在 Pod 级别发布端口, 创建后不能修改 |

### 与 Kubernetes YAML 互通

Podman 可以把已有 Pod/容器导出为 Kubernetes YAML, 也可以直接运行 Kubernetes YAML:

```bash
podman kube generate webpod > webpod.yaml
podman kube play webpod.yaml
podman kube down webpod.yaml
```

这适合把本地调试好的单机多容器应用迁移到 Kubernetes, 或者在没有集群时直接以 Pod 形式运行 K8s YAML.

## 网络

### Rootful 网络

rootful Podman 默认使用 netavark 与默认 bridge 网络 `podman`:

- 默认网络 `podman` 为兼容 Docker, 不提供容器名 DNS 解析.

- 自定义 bridge 网络默认启用 aardvark-dns, 支持容器名解析:

```bash
podman network ls
podman network create appnet
podman run -d --name web --network appnet -p 8080:80 docker.io/library/nginx:alpine
podman run --rm --network appnet docker.io/library/alpine wget -qO- http://web
podman network inspect appnet
```

- 防火墙重载可能清除 netavark 的转发规则, 可用 `podman network reload` 恢复.

### Rootless 网络

rootless 默认使用 pasta(passt 提供)在容器的 network namespace 中创建 TAP 设备并提供用户态 TCP/IP 栈:

- 容器之间默认相互隔离, 没有共享的虚拟网桥; 可通过宿主机端口映射或共享 Pod 网络命名空间互通.

- 也可以通过 `--network pasta` 指定 pasta, 或使用自定义的 netavark bridge 网络.

- 发布宿主机端口默认需要大于等于 1024; 如需绑定特权端口, 需要 root 或 `CAP_NET_BIND_SERVICE`, 或调整 `net.ipv4.ip_unprivileged_port_start`.

```bash
podman run -d --name web -p 8080:80 docker.io/library/nginx:alpine
curl http://localhost:8080
```

### 端口发布

```bash
podman run -d -p 8080:80 docker.io/library/nginx:alpine
podman run -d -p 127.0.0.1:8080:80 docker.io/library/nginx:alpine
podman port web
```

## Quadlet 与 systemd

没有守护进程意味着 Podman 不负责开机自启; 在 systemd 系统上, 官方推荐用 **Quadlet** 以声明式方式把容器交给 systemd 管理. Quadlet 文件是 `.container`, `.pod`, `.network`, `.volume`, `.image`, `.build`, `.kube` 等格式的单元文件, 由 systemd generator 在启动或 `daemon-reload` 时转换为普通的 `.service` 单元.

文件位置:

| 范围 | 目录 |
| --- | --- |
| rootful 系统级 | `/etc/containers/systemd/`, `/usr/share/containers/systemd/` |
| rootless 用户级 | `~/.config/containers/systemd/`, `/etc/containers/systemd/users/$UID/` |

一个 rootless 示例 `~/.config/containers/systemd/web.container`:

```ini
[Unit]
Description=Example nginx service

[Container]
Image=docker.io/library/nginx:alpine
PublishPort=8080:80

[Install]
WantedBy=default.target
```

加载并启动:

```bash
systemctl --user daemon-reload
systemctl --user start web.service
systemctl --user status web.service
journalctl --user -u web.service -f
```

- Quadlet 生成的是临时单元, 不能对生成后的服务执行 `systemctl enable`; 需要开机自启时在 Quadlet 文件中写 `[Install] WantedBy=default.target`.

- rootless 用户服务要在未登录时也随系统启动, 需要 `loginctl enable-linger "$USER"`.

- 检查生成的单元: `/usr/lib/systemd/system-generators/podman-system-generator --user --dryrun`; `systemd-analyze --user --generators=true verify web.service`.

- rootful 场景对应 `sudo systemctl daemon-reload` 与 `sudo systemctl start web.service`.

!!! note "旧方案"
    `podman generate systemd` 已被标记为 deprecated, 官方推荐使用 Quadlet. 旧的 `podman generate systemd` 生成单元文件的方式仅用于兼容旧环境.

## 镜像构建与镜像管理

Podman 的镜像构建复用 Buildah 的 Go API, 兼容 Dockerfile 与 Containerfile:

```bash
podman build -t myapp:1.0 .
podman build -f Containerfile -t myapp:1.0 .
```

- `Containerfile` 与 `Dockerfile` 语法基本一致; Podman 默认也会查找 `Containerfile` 再查找 `Dockerfile`.

- 构建同样支持多阶段构建, 缓存与 `.containerignore`(也兼容 `.dockerignore`).

- Buildah 提供更底层的构建能力:

```bash
buildah build -t myapp:1.0 .
buildah from docker.io/library/alpine:latest
buildah run <container> -- apk add curl
buildah commit <container> myapp:curl
```

- Skopeo 用于不启动容器地检查与搬运镜像:

```bash
skopeo inspect docker://docker.io/library/nginx:alpine
skopeo copy docker://docker.io/library/nginx:alpine oci:./nginx:latest
skopeo sync --src docker --dest dir docker.io/library/alpine ./mirror
```

- Compose:

```bash
podman compose up -d
podman compose down
```

`podman compose` 是一个薄封装, 会调用 `docker-compose` 或 `podman-compose` 等外部 provider; 也可在 `containers.conf` 的 `[engine] compose_providers` 中显式指定.

## Rootless 注意事项

- 存储位置: rootless 镜像位于 `${XDG_DATA_HOME:-$HOME/.local/share}/containers/storage`, 运行时数据位于 `${XDG_RUNTIME_DIR}/containers`.

- 配置文件: 用户级配置在 `~/.config/containers/`, 包括 `containers.conf`, `registries.conf`, `storage.conf`, `policy.json`; 系统级在 `/etc/containers/`.

- 绑定挂载权限: rootless 下容器内 UID 与宿主机 UID 经过映射, 挂载宿主机目录时可能遇到权限拒绝; 可用 `--userns=keep-id` 把当前用户映射到容器内同一 UID, 或用 `podman unshare ls -ldn <path>` 检查目录属主.

- 端口: 默认不能绑定低于 1024 的端口, 可用 `CAP_NET_BIND_SERVICE` 或调整 `net.ipv4.ip_unprivileged_port_start`.

- 存储驱动: rootless 下使用 OverlayFS 需要 Linux 5.12.9 以上; 旧内核可使用 `fuse-overlayfs`.

- 检查与重置: `podman info`, `podman system df`; `podman system reset` 会删除所有镜像, 容器, 卷与网络, 属于破坏性操作.
