
# NPS

## 常用场景配置说明

完整步骤见 [NPS 常用场景配置与使用](docs/deployment-scenarios.md)，涵盖：

- Windows Clash 使用独立 VPS 出口（Mac 关机仍可用）。
- 保留 Mac SOCKS5 出口及内网访问。
- TCP、UDP 内网穿透和域名 Web 代理。
- 首次部署、后续更新、真实出口验证、排障和回滚。

首次部署仍需创建后台客户端/隧道、注入私有密钥并限制来源；拉取代码不会自动完成这些操作。
文档区分仓库实际值、待验证计划值和示例，保留 Mac ID 1 / 10808。

## 本项目部署：独立 VPS SOCKS5 出口

本节优先于下方上游通用默认端口说明。代码版本 `lib/version/version.go` 为
0.26.10；线上二进制版本、运行配置仍须在服务器核实。本仓库的实际入口是
`docker-compose-nps.yml`（NPS，Linux host 网络）和
`docker-compose-npc.yml`（原 NPC）。`conf/npc.conf` 属于现有 Mac 客户端，保持不动。
新增 `docker-compose-vps-egress.yml` 是独立 VPS NPC 服务，可与 NPS 一起启动。

| 用途 | 地址/端口 | 客户端绑定 |
| --- | --- | --- |
| NPS 管理后台 | 仓库配置 `0.0.0.0:9573` | 管理入口，不是代理或网桥 |
| NPS TCP 网桥 | 仓库配置 `0.0.0.0:9347` | NPC 连接入口，不是 SOCKS5 |
| 原 Mac SOCKS5 | `47.251.105.194:10808`（用户提供） | ID 1，保持不变；Mac 离线则此节点不可用 |
| 新 VPS SOCKS5 | `47.251.105.194:10809`（计划，待服务器查占用） | 新独立客户端，备注 `vps-egress`，ID 由后台分配，绝不能使用 ID 1 |

流量路径：Windows Clash Verge → VPS NPS SOCKS5:10809 → VPS NPC → 公网。
NPS 负责入口、认证和转发；NPC 在其所在网络连接目标；Clash 选择节点和分流。
新 NPC 与 NPS 均在 VPS，所以出口是 VPS，与 Mac 开关机无关。
原 Mac NPC 和原有隧道继续用于 Mac 内网穿透，出口仍是 Mac 网络。

### 服务器检查和后台准备（部署前必做）

本次仅确认了仓库值，SSH 22 端口在授权重试后握手超时，未取得服务器有效 SSH 会话，不能声称线上端口空闲或已部署。
服务器上先确认 `docker compose ls`、`docker ps`、NPS 实际挂载路径、运行版本、
`ss -lntp` 及实际 nps.conf 的 bridge_type/bridge_ip/bridge_port/web_port。
不要输出完整配置、`docker inspect` 环境变量或含密钥的 Compose 渲染结果到共享日志。
仓库 JSON 状态文件不代表线上数据库；不要用本地 `conf` 覆盖线上已有客户端和隧道。

先执行 `sudo ss -lntp 'sport = :10809'`，并在后台检查包括已停用隧道在内的端口占用。
10809 可用才使用；否则选另一个未占用且不等于 10808、9347、9573 的端口，
同时修改本 README、后台新隧道、`deploy/vps-egress/clash.example.yaml` 的 port，
以及验证脚本调用的 `--port`、防火墙和云安全组规则。新增 NPC 服务本身不监听 SOCKS5，
端口由 NPS 后台隧道定义，不需要给 NPC 容器发布该端口。

在 NPS 后台执行以下操作（没有配置后台 API 凭据，因此不自动改数据库）：

1. 新增客户端：备注 `vps-egress`，启用，独立生成唯一验证密钥；记下新 ID。
   Basic 用户名和密码必须同时非空，使用独立强认证信息；不要复用 ID 1 的密钥或密码。
   允许客户端通过配置文件连接：是（本服务使用 `-config`）；不要启用公共 vkey。
2. 新增 SOCKS 代理隧道：客户端 ID 为刚创建的新 ID，备注 `vps-egress-socks5`，
   服务端端口 `10809`，启用。若可填写服务端监听 IP，使用 VPS 上实际存在的可达网卡地址；
   云公网 IP 若为 NAT 地址，不要直接绑定不存在的公网网卡地址。空值通常监听所有接口，
   必须先限制来源。SOCKS 隧道不填 Mac 目标地址，不修改原 10808。
3. 防火墙和云安全组只增加新端口 TCP 的受信 Windows 公网 IP `/32`（IPv6 则 `/128`）规则，
   保留其他端口现有策略。不要允许 `0.0.0.0/0`，不要额外公开本机网桥。
   例如已启用 UFW 的服务器：`sudo ufw allow from <WINDOWS_PUBLIC_IP> to any port 10809 proto tcp`。
   不要为此直接启用或重置 UFW，以免影响 SSH 和已有业务。
   VPS 本机回环测试应可达，使用公网地址测试还须考虑云 NAT 回环和来源规则。

SOCKS5 的账号密码不提供链路加密。公网明文 SOCKS 只适用于明确接受此条件的环境；
需要加密时应通过现有 VPN/加密通道访问，仍保留认证和来源限制。

### 安装与启动

在实际 VPS 部署目录使用本仓库新增文件；已有 NPS 不必重建或重启。
需要 Docker Engine 和 Compose，VPS 为 Linux；host 网络共享主机网络，因此新 NPC
连接 `127.0.0.1:9347`。这是根据当前 NPS host 网络及监听 `0.0.0.0` 得出的地址，
不是容器间任意使用 localhost。若线上实际为 bridge 网络，先调整网络为双方共享的网络，
用 NPS 服务名和实际容器网桥端口连接，不能照抄此 host 网络定义。

```sh
cp deploy/vps-egress/.env.example deploy/vps-egress/.env
chmod 600 deploy/vps-egress/.env
# 用编辑器填写新客户端的私有 vkey，并核对网桥地址。不要把密钥放在命令参数或聊天里。
docker compose --env-file deploy/vps-egress/.env -f docker-compose-vps-egress.yml config --quiet
docker compose --env-file deploy/vps-egress/.env -f docker-compose-vps-egress.yml up -d --build npc-vps-egress
```

`.env` 已忽略；NPC 使用代码已有的 Go template 环境变量注入，不把真实密钥写入配置模板。
本版本解析环境变量和配置值时使用 `Split("=")`，vkey 请采用无 `=`、无换行的随机字母数字字符串。
Basic 凭据只在后台及用户本地 Clash 文件设置，不进入此 NPC 环境文件。
Docker 管理权限可读取容器环境，应限制服务器访问。新增服务仅挂载独立 npc.conf，
不会读取或覆盖 `conf/npc.conf`；自动重连开启，容器重启策略为 `unless-stopped`。
确保 Docker 服务随系统启动；手动 stop 的容器需再次 up/start。
代码同时移除了 NPC 认证失败及启动提示中的密钥/密码输出。

首次安装整个项目（没有既有 NPS 时）可合并启动：

```sh
docker compose --env-file deploy/vps-egress/.env -f docker-compose-nps.yml -f docker-compose-vps-egress.yml up -d --build
```

先部署 NPS 并完成后台客户端配置，再启用 NPC；NPS 未就绪时 NPC 会自动重试。
现有服务器请保持原 Compose project 名称和实际 NPS conf 挂载路径；不要因此启动第二个 NPS。
仓库历史 `conf` 包含敏感部署数据，新部署请自行注入独立管理凭据，勿公开复制；本变更不改动其值。

### Windows Clash Verge

参考 `deploy/vps-egress/clash.example.yaml`。其中服务器 IP 为用户提供的实际地址；
10809 为待确认计划端口，username/password 是必须替换的示例占位符。
将 `proxies` 下的 `VPS-egress` 对象加入现有配置的 `proxies` 数组，
再在所需 `proxy-groups` 的 `proxies` 数组增加 `- VPS-egress`，然后在该组选择它。
不要在同一 YAML 重复添加顶层 `proxies` 键，不要覆盖已有订阅规则；
如使用订阅，使用客户端支持的持久合并/脚本功能，避免更新订阅丢失自定义节点。
文件也可作为独立本地配置导入，其 MATCH 规则会把全部流量交给新组。
`udp: false` 表示本方案只验证 TCP/HTTPS，不承诺 UDP。

### 验证与验收

1. 后台确认新客户端在线，ID 1 与 10808 绑定未改变；在 VPS 上用
   `docker compose --env-file deploy/vps-egress/.env -f docker-compose-vps-egress.yml ps`
   检查新服务，`sudo ss -lntp 'sport = :10809'` 确认由 NPS 监听。
2. 在 VPS 上运行 `python3 deploy/vps-egress/verify-egress.py --server 127.0.0.1 --port 10809`。
   脚本交互读取账号密码，通过 curl 标准输入传递认证，实际经 SOCKS5 发起 HTTPS 请求，
   并与禁用代理后的服务器公网出口 IP 比较；不能仅以端口可连接判定成功。
   多出口服务器若 IP 不同，需核实路由/NAT 后再验收，不要忽略差异。
   脚本还检查错误密码被拒绝；若此时网络恰好故障，应复测认证。
3. 在受信 Windows 上选择节点、开启系统代理，用浏览器查询公网 IP，与步骤 2 的服务器出口比较。
   也可使用 curl.exe 的 SOCKS5 功能进行实际 HTTPS 测试，密码不要写入终端历史。
4. 临时停止 Mac NPC 或关闭 Mac，后台确认 ID 1 已离线，而 `vps-egress` 仍在线；
   重复 VPS 脚本和 Windows 测试，记录 IP、时间、客户端在线状态。完成后恢复 Mac NPC，
   核实原穿透服务恢复。此项会中断 Mac 业务，安排合适窗口执行。

本次仓库修改不等于线上验收：NPC 在线、远端端口占用/监听、真实代理访问、出口 IP 对比、
Mac 离线独立运行均待具备服务器访问条件后执行。
本地已通过独立/合并 Compose 配置校验、环境变量必填检查、验证脚本语法检查和 git diff --check。
本机 Docker daemon 不可用，Go 可执行文件架构不匹配（exec format error），未能构建镜像或运行 Go 测试。

### 常见故障与回滚

- NPC 离线：核对运行中的 NPS 版本、TCP 网桥实际端口/监听地址、私有 vkey、允许配置文件连接。
  9573 是本仓库管理端口，10809 是 SOCKS 入口，均不能用于 NPC server_addr。
- 能连端口但网页失败：核对新客户端 Basic 认证、隧道 ID、NPC DNS/公网连通性；禁止删除认证来排障。
- 只有 Windows 失败：核对受信来源公网 IP 变化、云安全组、本机防火墙、Clash 代理组选择和规则。
- 出口仍是 Mac：检查是否仍选中 10808 或新隧道错误绑定 ID 1。
- 公网地址在 VPS 本机不可达：先用 127.0.0.1 验证；Windows 外部访问仍需独立测试。

回滚只停止新增服务：

```sh
docker compose --env-file deploy/vps-egress/.env -f docker-compose-vps-egress.yml stop npc-vps-egress
```

后台仅停用/删除新 SOCKS 隧道和新客户端，删除对应新防火墙/安全组规则；
Clash 移除 VPS-egress 节点及组内引用或切回原订阅。保留 NPS、ID 1、10808 和 Mac NPC；
不要执行合并 Compose 的 `down`，也不要删除共享 conf 数据。无需 git 提交或推送。

![](https://img.shields.io/github/stars/ehang-io/nps.svg)   ![](https://img.shields.io/github/forks/ehang-io/nps.svg)
[![Gitter](https://badges.gitter.im/cnlh-nps/community.svg)](https://gitter.im/cnlh-nps/community?utm_source=badge&utm_medium=badge&utm_campaign=pr-badge)
![Release](https://github.com/ehang-io/nps/workflows/Release/badge.svg)
![GitHub All Releases](https://img.shields.io/github/downloads/ehang-io/nps/total)

[README](https://github.com/ehang-io/nps/blob/master/README.md)|[中文文档](https://github.com/ehang-io/nps/blob/master/README_zh.md)

NPS is a lightweight, high-performance, powerful **intranet penetration** proxy server, with a powerful web management terminal.


![image](https://github.com/ehang-io/nps/blob/master/image/web.png?raw=true)

## Feature

- Comprehensive protocol support, compatible with almost all commonly used protocols, such as tcp, udp, http(s), socks5, p2p, http proxy ...
- Full platform compatibility (linux, windows, macos, Synology, etc.), support installation as a system service simply.
- Comprehensive control, both client and server control are allowed.
- Https integration, support to convert backend proxy and web services to https, and support multiple certificates.
- Just simple configuration on web ui can complete most requirements.
- Complete information display, such as traffic, system information, real-time bandwidth, client version, etc.
- Powerful extension functions, everything is available (cache, compression, encryption, traffic limit, bandwidth limit, port reuse, etc.)
- Domain name resolution has functions such as custom headers, 404 page configuration, host modification, site protection, URL routing, and pan-resolution.
- Multi-user and user registration support on server.

**Didn't find the feature you want? It doesn't matter, click [Enter the document](https://ehang-io.github.io/nps/) to find it!**

## Quick start

### Installation

> [releases](https://github.com/ehang-io/nps/releases)

Download the corresponding system version, the server and client are separate.

### Server start

After downloading the server compressed package, unzip it, and then enter the unzipped folder.

- execute installation command

For linux、darwin ```sudo ./nps install```

For windows, run cmd as administrator and enter the installation directory ```nps.exe install```

- default ports

The default configuration file of nps use 80，443，8080，8024 ports

80 and 443 ports for host mode default ports

8080 for web management access port

8024 for net bridge port, to communicate between server and client

- start up

For linux、darwin ```sudo nps start```

For windows, run cmd as administrator and enter the program directory ```nps.exe start```

```After installation, the windows configuration file is located at C:\Program Files\nps, linux or darwin is located at /etc/nps```

**If you don't find it started successfully, you can check the log (Windows log files are located in the current running directory, linux and darwin are located in /var/log/nps.log).**

- Access server IP:web service port (default is 8080).
- Login with username and password (default is admin/123, must be modified when officially used).
- Create a client.

### Client connection
- Click the + sign in front of the client in web management and copy the startup command.
- Execute the startup command, Linux can be executed directly, Windows will replace ./npc with npc.exe and execute it with cmd.


If you need to register to the system service, you can check [Register to the system service](https://ehang-io.github.io/nps/#/use?id=注册到系统服务)

### Configuration
- After the client connects, configure the corresponding penetration service in the web.
- For more advanced usage, see [Complete Documentation](https://ehang-io.github.io/nps/)

## Contribution
- If you encounter a bug, you can submit it to the dev branch directly.
- If you encounter a problem, you can feedback through the issue.
- The project is under development, and there is still a lot of room for improvement. If you can contribute code, please submit PR to the dev branch.
- If there is feedback on new features, you can feedback via issues or qq group.
