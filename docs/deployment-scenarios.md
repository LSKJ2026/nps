# NPS 常用场景配置与使用

本文覆盖本项目的 Mac 内网穿透、Mac 网络出口、独立 VPS 出口，以及常见 TCP、UDP、Web 转发。所有命令在项目根目录执行，除非注明 Windows、Mac 或其他路径。

## 1. 场景选择与当前参数

| 需求 | 选择 | 流量路径 | Mac 关机后 |
| --- | --- | --- | --- |
| Windows 通过海外服务器访问公网 | 独立 VPS 出口 | Windows Clash → NPS → VPS NPC → 公网 | 应继续可用，需完成离线验收 |
| Windows 使用 Mac 所在网络或访问 Mac 内网 | Mac SOCKS5 | Windows Clash → NPS → Mac NPC → 目标 | 不可用 |
| 远程连接 Mac SSH、开发服务等 | TCP 隧道 | 远程客户端 → NPS TCP 端口 → Mac NPC → 内网服务 | 不可用 |
| 访问内网 UDP 服务 | UDP 隧道 | 远程客户端 → NPS UDP 端口 → Mac NPC → UDP 服务 | 不可用 |
| 通过域名访问内网网站 | 域名代理 | 浏览器 → VPS HTTP(S) 入口 → NPC → Web 服务 | NPC 在 Mac 时不可用 |

NPS 管理客户端和隧道、处理代理入口；NPC 连接网桥，并从自己所在网络访问目标；Clash 选择 SOCKS5 节点、执行分流。**代理出口由 NPC 的位置决定。**

| 参数 | 本项目值 | 状态/含义 |
| --- | --- | --- |
| VPS 公网地址 | `47.251.105.194` | 用户提供，Windows 连接使用 |
| NPS 版本 | `0.26.10` | 源码值；线上版本需确认 |
| TCP 网桥 | `0.0.0.0:9347` | 仓库 `conf/nps.conf` 值，NPC 连接入口 |
| 管理后台 | `0.0.0.0:9573` | 仓库值，不是代理端口；实际访问可能经过反向代理 |
| Mac 客户端 | ID `1` | 现有绑定，必须保留 |
| Mac SOCKS5 | TCP `10808` | 现有绑定，不能挪给 VPS NPC |
| VPS 客户端 | 备注 `vps-egress`，ID 待分配 | 后台独立创建，不能填 ID 1 |
| VPS SOCKS5 | TCP `10809` | 计划值，尚未确认线上占用 |
| Web 域名代理入口 | 当前未启用 | `http_proxy_port`、`https_proxy_port` 为空 |

下文中的 `<...>` 和 `REPLACE_...` 均为必须替换的占位符，不能原样执行。不得把真实密钥和密码提交到 Git。网桥端口、后台端口、SOCKS5 端口不能互换。

## 2. 所有部署前的检查

在 VPS 核对：

```sh
git status --short
docker compose ls
docker ps
sudo ss -lntup
```

核对运行中的 NPS 版本、Compose project 名、配置挂载源和实际网桥类型/地址/端口。不要把含凭据的完整配置或 `docker inspect` 输出粘贴到共享日志。

当前项目入口：

- `docker-compose-nps.yml`：Linux VPS NPS，host 网络，读写挂载 `./conf`。
- `docker-compose-npc.yml`：现有 NPC，挂载 `./conf`，读取现有 `conf/npc.conf`。不把它直接拿到 VPS 上当作新出口部署，否则可能复用 Mac 身份。
- `docker-compose-vps-egress.yml`：独立 VPS NPC，host 网络，只读挂载独立模板，配置由环境变量注入。

服务器上的 `conf/clients.json`、`tasks.json`、`hosts.json`、`nps.conf` 等是实际部署数据，不可用仓库副本覆盖。拉取更新前在仓库外建立仅管理员可读的备份，并保留服务器本地修改；遇到冲突不要执行 `git reset --hard`。运行中的持久化数据应使用一致的备份方式，必要时安排维护窗口。

本项目目前没有自动创建后台客户端/隧道的部署入口。首次安装需要后台配置；后续更新独立 NPC 才可主要通过 Compose 完成。不能只提交和拉取就宣称部署成功。

## 3. 场景 A：独立 VPS 出口，Mac 关机仍可使用

### 3.1 后台创建独立身份和隧道

先检查 `sudo ss -lntp 'sport = :10809'`，并在后台检查所有已启用和已停用隧道的端口。如果被占用，选择其他空闲端口，同时更新本文端口表、README、Clash 示例、后台隧道、防火墙规则和验证命令；不能占用 10808、9347 或 9573。

新增客户端：

| 后台字段 | 填写 |
| --- | --- |
| 备注 | `vps-egress` |
| ID | 自动分配，记录实际值，不使用 1 |
| 状态 | 启用 |
| 唯一验证密钥 | 独立随机私有 vkey，保存在服务器私有 `.env` |
| Basic 认证用户名 | 自定义独立用户名，例如 `vpsuser`（示例） |
| Basic 认证密码 | 独立强密码，必须非空 |
| 允许客户端通过配置文件连接 | 是 |

随后新增 SOCKS 代理隧道：模式选 SOCKS，客户端 ID 填上述新 ID，备注 `vps-egress-socks5`，服务端端口 `10809`，启用。不填 Mac 目标地址，不修改原 Mac 隧道。

如果有监听地址字段，应绑定实际存在且可达的本机网卡地址。云公网 IP 可能由 NAT 提供，不一定能直接用于本机 bind。监听所有网卡时必须通过防火墙和安全组限制来源。

### 3.2 安全注入并启动新 NPC

```sh
cp deploy/vps-egress/.env.example deploy/vps-egress/.env
chmod 600 deploy/vps-egress/.env
```

用编辑器填写 `.env`，内容结构如下（vkey 必须替换，不在命令行传密钥）：

```dotenv
VPS_NPS_BRIDGE_ADDR=127.0.0.1:9347
VPS_NPC_VKEY=REPLACE_WITH_NEW_PRIVATE_CLIENT_VKEY
```

此回环地址只适用于本项目 Linux host 网络且 NPS 监听地址可接受回环连接的情况。如果线上网桥端口不同，用实际值。如果双方改为独立 bridge 容器，需先配置共享网络，再改用 NPS 服务名及容器内部网桥端口；不同容器不能直接互用 `127.0.0.1`。

本版本环境和配置解析对 `=` 有限制，vkey 使用无 `=`、无换行的随机字母数字字符串。Basic 账号密码在后台及 Clash 本地配置中设置，不写入此 NPC 模板。

```sh
docker compose --env-file deploy/vps-egress/.env -f docker-compose-vps-egress.yml config --quiet
docker compose --env-file deploy/vps-egress/.env -f docker-compose-vps-egress.yml up -d --build npc-vps-egress
docker compose --env-file deploy/vps-egress/.env -f docker-compose-vps-egress.yml ps
```

无需重启已有 NPS 或 Mac NPC。新服务配置自动重连及 `unless-stopped`，还需确保 VPS Docker 服务随系统启动。手动停止的容器须手动恢复。环境文件已被 Git 和 Docker 构建上下文忽略，但 Docker 管理员仍有权限读取容器环境。

仅全新服务器、没有既有 NPS 时，先部署并配置 NPS，然后添加新 NPC。合并入口为：

```sh
docker compose --env-file deploy/vps-egress/.env -f docker-compose-nps.yml -f docker-compose-vps-egress.yml up -d --build
```

不要在已有 NPS 服务器上换 project 名启动第二个 NPS。全新部署需先准备自己的 NPS 管理凭据和配置，不能直接沿用仓库历史凭据。

### 3.3 只开放所需来源

云安全组和主机防火墙仅新增 TCP 10809，来源为受信 Windows 公网 IP `/32`；IPv6 使用对应 `/128`。保留已有 SSH 和业务规则，不增加全网规则，不公开未认证 SOCKS。

若服务器已经使用 UFW，可添加规则（替换占位符后执行）：

```sh
sudo ufw allow from <WINDOWS_PUBLIC_IP> to any port 10809 proto tcp
```

不要为此直接启用、重置 UFW 或清空其他规则。新 SOCKS5 端口由 NPS 监听，新增 NPC 不需要 Docker `ports` 映射。SOCKS5 本身不加密；如需保护公网传输内容，应经受信 VPN/加密通道访问。

### 3.4 Windows Clash Verge 配置

可复制 [完整独立配置](../deploy/vps-egress/clash.example.yaml)，替换用户名和密码，保存为 `.yaml`，在 Clash Verge 的订阅页作为本地文件导入并启用。到代理页选择 `VPS-egress`，开启系统代理。

已有订阅只需合并下列节点至原有 `proxies` 数组：

```yaml
proxies:
  - name: VPS-egress
    type: socks5
    server: 47.251.105.194
    port: 10809
    username: "REPLACE_WITH_VPS_BASIC_USERNAME"
    password: "REPLACE_WITH_VPS_BASIC_PASSWORD"
    udp: false
```

在目标代理组原有 `proxies` 列表中增加 `- VPS-egress`，不要重复定义顶层键或删除其他节点。节点的 `name` 是自定义显示名，组内引用必须相同；`username`/`password` 必须与后台 Basic 认证一致，不是 vkey 或管理后台账号。

订阅更新可能覆盖直接修改，使用当前客户端支持的持久合并/脚本功能保存自定义项。完整独立示例的 `MATCH` 会将全部流量交给新组；已有订阅则仍按原有规则分流。这里仅配置并验证 TCP，`udp: false`。

## 4. 场景 B：保留 Mac 内网访问与 Mac 网络出口

路径：Windows Clash → `47.251.105.194:10808` → NPS → ID 1 的 Mac NPC → 内网或公网目标。

不创建重复客户端、不改绑现有 10808，不改写现有 `conf/npc.conf`。保持 Mac NPC 在线并运行在能访问目标内网的网络中。若沿用现有 Compose 部署，必须在原部署主机、原目录和 project 名下操作；原生运行的 Mac NPC 则使用原有启动/服务方式，不要额外启动同一身份的第二个 NPC。

Clash 可与 VPS 节点并存：

```yaml
# 合并到现有 proxies 数组；认证填写 ID 1 的实际 Basic 凭据。
proxies:
  - name: Mac-network
    type: socks5
    server: 47.251.105.194
    port: 10808
    username: "REPLACE_WITH_MAC_BASIC_USERNAME"
    password: "REPLACE_WITH_MAC_BASIC_PASSWORD"
    udp: false
```

向目标组增加 `Mac-network`，需要 Mac 内网时选择它，需要 VPS 公网出口时选择 `VPS-egress`。直接访问内网 IP 可避免本地 DNS 把内网域名解析错误；依赖内网 DNS 的应用仍需单独检查解析路径。

如果给 ID 1 新增或修改 Basic 认证，要同步更新使用该客户端的 SOCKS5、Web、HTTP 代理访问凭据。该操作不改变 NPC 连接使用的 vkey，但可能使原来免密的代理访问需要认证。Mac 休眠、关机或 NPC 断线都会影响此场景。

## 5. 场景 C：TCP 内网穿透（SSH、开发服务）

以下值均是示例，不会由本次文档自动创建：

| 后台字段 | 示例 |
| --- | --- |
| 模式 | TCP 隧道 |
| 客户端 ID | `1`，目标在 Mac 网络时 |
| 备注 | `mac-ssh-example` |
| 服务端端口 | `10022`，先确认未占用 |
| 目标 | `127.0.0.1:22`，仅适用于 NPC 直接运行在 Mac 且 SSH 服务开启 |

连接示例：`ssh -p 10022 <MAC_USERNAME>@47.251.105.194`。防火墙和安全组只允许受信来源访问新增 TCP 端口；SSH 使用自身的密钥认证。Basic 账号密码不保护普通 TCP 隧道。

若 NPC 位于 Docker 容器，目标 `127.0.0.1` 指向容器自身，必须改成容器能够访问的 Mac 主机或内网服务地址。Mac Docker Desktop 可在确认可达后使用 `host.docker.internal`。不要误认为公网 10022 就是 Mac 本地 10022。

其他开发服务同理，把目标改为 NPC 能访问的 `<LAN_HOST>:<SERVICE_PORT>`，并使用独立未占用入口。先在 NPC 所在网络测试目标，再从外部测试穿透。

## 6. 场景 D：UDP 内网转发

示例：把 VPS UDP `10535` 转发到内网 DNS `192.168.1.53:53`，客户端 ID 选择能够访问该 DNS 的 NPC。上述地址和端口仅为示例。

在后台新增 UDP 隧道，填写独立备注、服务端端口和真实内网目标。只向受信来源开放对应 **UDP** 端口，测试时使用真正的 UDP 应用；DNS 示例可使用 `dig @47.251.105.194 -p 10535 <INTERNAL_NAME>`。目标服务的 ACL 也要允许 NPC 来源。

此功能与 Clash SOCKS5 示例的 UDP 支持无关，不能因为配置了 UDP 隧道就把 SOCKS 节点标记为 UDP 可用。不要把内网 DNS 作为不受限的公网解析器发布。

## 7. 场景 E：域名访问内网 Web

当前仓库 NPS 的 HTTP/HTTPS 域名代理端口均为空，**此场景当前未启用**。要使用时先确认 VPS 上现有 Nginx、Caddy 或其他服务的端口占用和 TLS 部署，不能直接抢占 80/443。

后台域名配置示例：客户端 ID `1`（Web 在 Mac 网络时），域名 `app.example.com`，目标 `<LAN_WEB_HOST>:<WEB_PORT>`。域名 DNS 指向实际 VPS 公网地址；这些域名和目标均是示例，需要替换。

若由现有反向代理处理公网 HTTPS，应将流量转到单独规划的 NPS HTTP 监听地址/端口，并保留正确 Host；若由 NPS 直接接收 HTTPS，需按项目文档配置对应证书和监听端口。修改前备份实际 nps.conf，安排 NPS 重启窗口，因为重启会影响已有穿透。

不要把管理端口 9573、网桥 9347 或 SOCKS 10809 当作网站代理入口。敏感网站需启用实际身份认证；使用客户端 Basic 认证时，需考虑同客户端其他 Web/HTTP/SOCKS 服务受到的影响。详细配置参考 [服务端配置](server_config.md) 和 [扩展配置](nps_extend.md)。

## 8. 真实代理与出口验收

VPS 场景在服务器执行：

```sh
python3 deploy/vps-egress/verify-egress.py --server 127.0.0.1 --port 10809
```

需要 Python 3、curl 和正常 HTTPS/DNS。按提示输入新客户端 Basic 凭据；密码不会进入命令参数。脚本比较禁用代理的服务器出口 IP 和经 SOCKS5 查询的出口 IP，同时尝试错误密码，拒绝未认证使用。错误密码请求失败若恰逢网络故障，应恢复网络后复测。

从受信 Windows 再启用 VPS 节点访问公网 IP 查询服务，对照服务器结果。公网 NAT 回环或受信来源限制可能让 VPS 使用自己的公网地址测试失败，因此脚本先走回环；Windows 外部路径仍必须独立测试。单纯 `Test-NetConnection` 或端口探测成功不算代理可用。

安排短暂 Mac 业务中断窗口：停止 Mac NPC，确认后台 ID 1 离线而 `vps-egress` 在线，重复服务器脚本与 Windows 测试。应继续得到 VPS 出口；完成后恢复 Mac NPC，检查原内网穿透。多出口 VPS 如两次 IP 不同，应核实真实路由/NAT 后验收。

可填写以下记录，不要保存密码或 vkey：

| 检查 | 结果（待填写） |
| --- | --- |
| 线上版本和实际网桥 | 未验证 |
| 新 SOCKS 端口未被占用 | 未验证 |
| 新 NPC 在线、NPS 监听新端口 | 未验证 |
| 正确认证后真实 HTTPS 请求成功 | 未验证 |
| 错误认证请求被拒绝 | 未验证 |
| 服务器直连出口 / 代理出口 | 未验证 |
| Windows 公网访问与出口对照 | 未验证 |
| Mac 离线后新节点仍可用 | 未验证 |
| Mac 恢复后原隧道正常 | 未验证 |

截至本次配置工作，仅完成仓库配置校验；服务器 SSH 握手超时，未完成上述线上检查。不能把本地静态检查当作部署完成。

## 9. 更新、故障和回滚

首次部署完成且服务器 `.env` 已保留后，后续更新独立服务：先备份服务器配置、检查 Git 修改并安全拉取，再执行场景 A 的 `config --quiet` 与 `up -d --build npc-vps-egress`。不要上传本地 `.env`，不要覆盖服务器 `conf/`。

| 症状 | 优先检查 |
| --- | --- |
| 新 NPC 离线 | 实际网桥、TCP 类型、NPS 版本、私有 vkey、允许配置文件连接、容器网络 |
| 能连接端口但代理失败 | Basic 凭据、新隧道绑定 ID、NPC DNS 和目标公网连通性 |
| 仅 Windows 不通 | 来源公网 IP 是否变化、安全组、主机防火墙、Clash 规则和节点选择 |
| Mac 关机后新节点也断开 | 是否误用了 10808、客户端 ID 1 或旧 Clash 节点 |
| TCP 隧道失败 | NPC 是否能访问目标、容器 localhost 含义、目标服务是否监听 |
| UDP 超时 | 是否放行 UDP 而非 TCP、目标应用 ACL、真实应用请求是否正确 |

只回滚新增 VPS 出口：

```sh
docker compose --env-file deploy/vps-egress/.env -f docker-compose-vps-egress.yml stop npc-vps-egress
```

后台停用新增隧道和 `vps-egress` 客户端，删除新端口的来源放行规则，从 Clash 删除新增节点及组内引用。保留原 NPS、Mac NPC、ID 1 和 10808。不要对合并项目运行 `down`，不要删除共享 conf。

回滚其他示例场景时，仅删除相应新增隧道和规则；如果修改过网站监听配置，应按备份恢复并在维护窗口重启 NPS。
