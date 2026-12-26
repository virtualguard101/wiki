---
date: 2026-12-26 20:12:06
title: Docker
permalink: docker
publish: true
tags:
  - 工具
  - 云原生
  - 容器技术
---

# Docker

> [Docker Docs](https://docs.docker.com/)
>
> [Docker Engine](https://docs.docker.com/engine/)
>
> [Dockerfile reference](https://docs.docker.com/build/concepts/dockerfile/)
>
> [Docker Compose](https://docs.docker.com/compose/)
>
> [Rootless mode](https://docs.docker.com/engine/security/rootless/)

**Docker** 是一个开源的容器化平台, 把应用及其依赖打包成镜像, 再以容器的方式构建, 分发和运行. 它由 dotCloud 在 2013 年开源, 让容器从运维工具走向应用交付; 底层的 namespace, cgroup, OverlayFS 等机制参见[容器技术](容器技术.md#核心原理).

## 安装

### Arch Linux

```bash
sudo pacman -S docker
# 可选: Buildx 与 Compose 插件
sudo pacman -S docker-buildx docker-compose
```

Arch 的 `docker` 包依赖 `containerd` 与 `runc`, 并提供 `docker.service` 和 `docker.socket` 两个 systemd 单元:

```bash
sudo systemctl enable --now docker.service
# 也可以使用 socket 激活: sudo systemctl enable --now docker.socket
docker info
docker run --rm hello-world
```

默认只有 root 和 `docker` 组用户可以访问 Docker 守护进程:

```bash
sudo usermod -aG docker "$USER"
newgrp docker        # 或重新登录
```

!!! warning "docker 组的权限"
    `docker` 组等价于 root: 成员可以通过挂载宿主机目录或运行特权容器控制宿主机. 在不受信任的多用户机器上, 应使用 rootless 模式或通过 sudo 执行 docker 命令.

### Rootless 模式

官方文档见 [Rootless mode](https://docs.docker.com/engine/security/rootless/). 它以普通用户身份运行 `dockerd` 和容器, 二者都位于用户命名空间内:

```bash
dockerd-rootless-setuptool.sh install
```

需要 `newuidmap`/`newgidmap`(Arch 由 `shadow` 提供)以及 `/etc/subuid`, `/etc/subgid` 中至少 65536 个从属 UID/GID. 安装脚本会创建 systemd 用户服务与 rootless context, 执行 `docker info` 后在 Security Options 中能看到 `rootless`.

### 守护进程配置

Docker 守护进程的配置文件为 `/etc/docker/daemon.json`, 默认数据目录为 `/var/lib/docker`, 可通过 `data-root` 修改:

```json
{
  "data-root": "/var/lib/docker",
  "log-driver": "local",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  }
}
```

修改后需 `sudo systemctl restart docker`.

## 架构

Docker 采用客户端-守护进程(client-server)架构:

| 组件 | 职责 |
| --- | --- |
| `docker` CLI | 接收用户命令, 通过 REST API 调用守护进程 |
| `dockerd` | 管理镜像, 容器, 网络, 卷, 并处理 API 请求 |
| `containerd` | 高层运行时, 负责镜像与容器生命周期 |
| `containerd-shim-runc-v2` | 容器 shim, 转发 stdio, 记录退出状态 |
| `runc` | 低层 OCI 运行时, 创建 namespace/cgroups 并启动进程 |
| BuildKit | 镜像构建引擎, `docker build`/`docker buildx` 调用 |

```mermaid
architecture-beta
    group client(cloud)[客户端]
    service cli(server)[docker CLI] in client

    group host(server)[Docker 主机]
    service daemon(server)[dockerd] in host
    service buildkit(server)[BuildKit] in host
    service containerd(server)[containerd] in host
    service shim(server)[shim] in host
    service runc(server)[runc] in host

    group container(cloud)[容器]
    service proc(server)[容器进程] in container

    cli:B --> T:daemon
    daemon:L -- R:buildkit
    daemon:B --> T:containerd
    containerd:B --> T:shim
    shim:B --> T:runc
    runc:B --> T:proc
```

CLI 默认通过 Unix socket `/var/run/docker.sock` 与 `dockerd` 通信, 也可通过 `DOCKER_HOST` 连接远程 Docker 守护进程.

## 核心概念

| 概念 | 说明 |
| --- | --- |
| **镜像**(image) | 只读, 分层的文件系统模板, 包含应用及其依赖 |
| **容器**(container) | 镜像加一层可写层后的运行实例 |
| **仓库**(registry) | 存储与分发镜像的服务, 默认 Docker Hub |
| **Dockerfile** | 描述如何从基础镜像构建镜像的文本文件 |
| **卷**(volume) | 由 Docker 管理的持久化数据 |
| **网络**(network) | 容器之间以及容器与外部通信的虚拟网络 |
| **Compose** | 用 YAML 定义并运行多容器应用 |

镜像名格式为 `[registry/][namespace/]name[:tag]@digest`, 例如:

- `nginx:alpine` 等价于 `docker.io/library/nginx:alpine`.

- `ghcr.io/owner/app:1.2.3` 指定 GitHub Container Registry.

- `nginx@sha256:...` 用 digest 精确固定内容.

镜像构建时每条 Dockerfile 指令生成一层; 已有层可以在不同镜像和容器之间共享. 容器启动时在镜像之上增加可写层, 所有运行期写入都落在这里, 删除容器时该层也会消失. 未指定 tag 时默认使用 `latest`, 生产环境应避免依赖浮动 tag.

## 常用命令

### 镜像

```bash
docker pull nginx:alpine
docker images
docker image ls
docker history nginx:alpine
docker inspect nginx:alpine
docker tag nginx:alpine myrepo/nginx:1.0
docker rmi myrepo/nginx:1.0
docker save -o nginx.tar nginx:alpine
docker load -i nginx.tar
```

`docker build` 从 Dockerfile 构建镜像, 详见[镜像构建](#镜像构建).

### 容器

```bash
# 后台运行 nginx, 把宿主机 8080 映射到容器 80
docker run -d --name web -p 8080:80 nginx:alpine

# 交互式运行一次性容器
docker run --rm -it alpine sh

docker ps            # 运行中的容器
docker ps -a         # 所有容器
docker logs -f web
docker exec -it web sh
docker inspect web
docker stats
docker top web
docker cp web:/etc/nginx/nginx.conf ./nginx.conf
docker stop web
docker rm web
```

`docker run` 常用选项:

| 选项 | 作用 |
| --- | --- |
| `-d` | 后台运行(detach) |
| `--name <name>` | 指定容器名 |
| `-p [host:]port:containerPort[/proto]` | 发布端口 |
| `-v <src>:<dst>[:opts]` | 挂载 volume 或 bind mount |
| `--mount type=...,src=...,dst=...` | 更显式的挂载写法 |
| `-e KEY=VALUE` / `--env-file` | 注入环境变量 |
| `--network <name>` | 指定网络 |
| `--restart <policy>` | 重启策略: `no`, `on-failure`, `always`, `unless-stopped` |
| `--memory 512m` / `--cpus 1.5` | 资源限制 |
| `-u 1000:1000` | 以指定 UID/GID 运行 |
| `--read-only` | 根文件系统只读 |
| `--cap-drop ALL` / `--cap-add ...` | 增加/删除 Linux capabilities |
| `--security-opt no-new-privileges:true` | 禁止提权 |
| `--init` | 注入 init 进程处理信号与僵尸进程 |
| `--rm` | 退出后自动删除容器 |

容器状态可用 `docker ps -a` 查看, 常见状态有 `created`, `running`, `paused`, `exited`, `restarting`, `dead`.

### 系统与清理

```bash
docker version
docker info
docker system df
docker system prune -a            # 清理未使用的容器, 镜像, 网络
docker system prune -a --volumes  # 同时清理未使用的卷 (谨慎)
```

## 镜像构建

### Dockerfile

Dockerfile 的常用指令:

| 指令 | 作用 |
| --- | --- |
| `FROM` | 指定基础镜像, 可用 `AS name` 命名构建阶段 |
| `RUN` | 在构建阶段执行命令, 并生成新层 |
| `COPY` | 从构建上下文复制文件/目录进镜像 |
| `ADD` | 类似 COPY, 但还支持 URL 与自动解压 tar |
| `WORKDIR` | 设置后续指令的工作目录 |
| `ENV` | 设置持久环境变量 |
| `ARG` | 设置构建参数, 通过 `--build-arg` 传入 |
| `EXPOSE` | 声明容器监听的端口(仅元数据) |
| `USER` | 指定后续 `RUN` 与容器运行时使用的用户 |
| `VOLUME` | 声明匿名卷挂载点 |
| `CMD` | 容器默认启动命令, 可被 `docker run` 参数覆盖 |
| `ENTRYPOINT` | 容器入口程序, `CMD` 可作为其默认参数 |
| `HEALTHCHECK` | 定义健康检查命令 |
| `LABEL` | 添加镜像元数据 |

一个使用非 root 用户的 Python 示例:

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
CMD ["python", "app.py"]
```

构建与运行:

```bash
docker build -t myapp:0.1 .
docker run --rm -p 8000:8000 myapp:0.1
```

!!! tip "构建缓存与 .dockerignore"
    Docker 按 Dockerfile 指令顺序复用缓存, 某层变化后其后各层都会失效. 因此应把依赖清单(如 `requirements.txt`, `package.json`)先 COPY 并安装, 再 COPY 频繁变化的源码. 同时用 `.dockerignore` 排除 `.git`, `node_modules`, `__pycache__` 等文件, 既减小构建上下文, 也避免无谓的缓存失效.

### 多阶段构建

多阶段构建在同一个 Dockerfile 中使用多个 `FROM`, 只把需要的产物复制到最终镜像:

```dockerfile
FROM golang:1.24 AS builder
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o /out/app .

FROM scratch
COPY --from=builder /out/app /app
ENTRYPOINT ["/app"]
```

`COPY --from=builder` 可以按阶段名或阶段序号复制产物; `docker build --target builder .` 可以只构建到指定阶段, 便于调试.

### BuildKit 与多平台

Docker 默认使用 BuildKit 作为构建器. 通过 `docker buildx` 可以进行多平台构建:

```bash
docker buildx build \
  --platform linux/amd64,linux/arm64 \
  -t myrepo/app:1.0 \
  --push .
```

## 数据管理

容器可写层会随容器删除而消失, 持久化数据有三种挂载方式:

| 方式 | 存储位置 | 生命周期 | 典型场景 |
| --- | --- | --- | --- |
| **命名卷**(volume) | Docker 管理的目录(默认 `/var/lib/docker/volumes`) | 独立于容器, 直到显式删除 | 数据库数据, 容器间共享持久化数据 |
| **绑定挂载**(bind mount) | 宿主机任意路径 | 由宿主机管理 | 开发时代码热加载, 读取宿主机文件 |
| **tmpfs** | 内存 | 容器停止/重启即消失 | 临时文件, 敏感数据的临时存放 |

```bash
docker volume create dbdata
docker volume ls
docker volume inspect dbdata

docker run -d --name db \
  -v dbdata:/var/lib/postgresql/data \
  postgres:17

docker run --rm -it \
  --mount type=bind,src=$PWD/data,dst=/data \
  alpine ls -la /data

docker run --rm --tmpfs /tmp alpine df -h /tmp
```

`-v` 与 `--mount` 的语义基本一致, 但 `--mount` 参数更显式, 适合脚本与复杂场景. 注意 `-v` 的源路径若不是绝对路径或未以 `.` 开头, 会被当成命名卷而不是 bind mount.

## 网络

Docker 网络驱动:

| 驱动 | 说明 |
| --- | --- |
| `bridge` | 默认驱动, 在宿主机上创建虚拟网桥, 容器通过 veth 接入 |
| `host` | 容器直接共享宿主机网络命名空间, 无隔离 |
| `none` | 不给容器配置网络 |
| `overlay` | 跨多个 Docker 守护进程的网络(常用于 Swarm) |
| `macvlan` / `ipvlan` | 让容器直接接入物理网络, 获得二层/三层身份 |

默认 `bridge` 网络上的容器可以按 IP 互通, 但不能按容器名解析; 自定义 bridge 网络内置 DNS, 容器可以使用容器名或 `--network-alias` 互相访问:

```bash
docker network ls
docker network create appnet

docker run -d --name web --network appnet -p 8080:80 nginx:alpine
docker run --rm --network appnet alpine wget -qO- http://web

docker network inspect appnet
docker network connect appnet web
docker network disconnect appnet web
```

端口发布:

- `-p 8080:80` 把宿主机 8080 转发到容器 80.

- `-p 127.0.0.1:8080:80` 只监听回环地址.

- `-p 8080:80/udp` 指定 UDP.

- `-P` 随机选择宿主机端口, 可用 `docker port web` 查看映射.

在底层, 容器网络通常由 veth pair, Linux bridge 与 iptables/nftables 的 NAT 规则组成; 每个容器的 network namespace 中有独立网卡, 一端在容器内, 一端挂在宿主机的 `docker0` 或自定义网桥上. 如果需要与其他容器共享网络栈, 可以使用 `--network container:<name|id>`.

## Docker Compose

Docker Compose 用 `compose.yaml` 定义一个多容器应用:

```yaml
services:
  web:
    image: nginx:alpine
    ports:
      - "8080:80"
    volumes:
      - ./html:/usr/share/nginx/html:ro
    depends_on:
      - redis

  redis:
    image: redis:alpine
    volumes:
      - redis-data:/data

volumes:
  redis-data:
```

常用命令:

```bash
docker compose up -d          # 创建并后台启动所有服务
docker compose ps             # 查看服务状态
docker compose logs -f web    # 跟踪日志
docker compose exec web sh    # 在运行中的服务里执行命令
docker compose build          # 重新构建镜像
docker compose down           # 停止并删除容器和网络
docker compose down -v        # 同时删除命名卷
```

Compose 适合单机多容器场景; 多机编排与自动扩缩容交给 Kubernetes 等系统. Compose 文件遵循 Compose Specification, `docker compose` 是 Docker CLI 插件(Arch 中由 `docker-compose` 软件包提供).

## 安全实践

- 不要在容器内以 root 运行服务, 在 Dockerfile 中用 `USER` 指定非 root 用户.

- 用 `--cap-drop ALL` 丢弃不必要的能力, 只在需要时 `--cap-add`.

- 使用 `--read-only` 只读根文件系统, 需要写入的目录用 `--tmpfs` 或 volume.

- 使用 `--security-opt no-new-privileges:true` 禁止 setuid 提权.

- 限制资源: `--memory`, `--cpus`, `--pids-limit`.

- 不要把 `/var/run/docker.sock` 挂载到不可信容器; 它等价于宿主机 root 权限.

- 使用可信镜像, 固定 digest, 定期扫描漏洞; 镜像越小攻击面越小.

- 多用户或安全敏感场景使用 rootless 模式或 `userns-remap`.

## 排错

```bash
docker logs --tail 100 web
docker inspect -f '{{json .State}}' web
docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' web
docker exec -it web sh
docker stats --no-stream
```

- 容器启动后立即退出: 查看 `docker logs`, 确认 PID 1 程序是否在前台运行.

- 端口无法访问: 检查 `-p` 映射与 `docker port`, 确认容器内服务监听地址不是仅 `127.0.0.1`.

- 磁盘占用过大: 用 `docker system df` 查看镜像, 容器, 卷与构建缓存占用, 按需清理.
