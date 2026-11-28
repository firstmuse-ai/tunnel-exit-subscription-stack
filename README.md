# Tunnel Exit Subscription Stack

> 借一个现成出口，把它变成手机可用的小火箭（Shadowrocket）订阅。
> 本包是对一套**实测跑通过**的打法的去敏、通用化整理：不是某一次部署的流水账，
> 所有地址、端口、UUID、密钥、账号一律为占位符，见 `docs/PLACEHOLDERS.md`。

---

## 1. 这套栈解决什么问题

你手里有一条「出口」——流量从它出去时，目标网站看到的是一个干净的
住宅 / 运营商 IP——但这条出口本身**没有一个手机能连的入口**：

- 它可能只存在于一个浏览器会话里（关窗即消失）；
- 它可能只在一个内网 / 回环端口上（手机够不着）；
- 它可能在一台没有公网入口的机器（盒子 / 沙箱 / PaaS 容器）后面；
- 它可能是一个需要认证的 SOCKS 网关（凭据不能直接给手机）。

本栈做的事，就是在出口和手机之间补齐中间三层：

1. **隧道层** — 用 `ssh -L` / `ssh -R` 把出口「借道」到一台你控制的 VPS；
2. **中转层** — VPS 上跑 xray 中转服务，对内接隧道，对外提供标准入站；
3. **分发层** — nginx 按路径分发 + 订阅链接拼装 + 二维码，手机扫码即用。

核心判据（实测得出，不是理论）：**一条链能不能交付，只看能不能从真实
外部网络、走手机同路径实拨通过**。本机回环测通不算数。

---

## 2. 架构

```mermaid
flowchart LR
    Phone["手机 / Shadowrocket"]
    Nginx["VPS: nginx<br/>公网入口 · 按路径分发"]
    Relay["VPS: xray relay<br/>VLESS+WS 入站<br/>leastPing + observatory"]
    Tunnel{"隧道形态<br/>ssh -L / ssh -R / xray 出站"}
    ExitSrc["出口来源<br/>见 §3 模块 A"]
    Target["目标网站"]

    Phone -->|"wss://<VPS_HOST>:<PUBLIC_PORT><WS_PATH>"| Nginx
    Nginx -->|"proxy_pass 127.0.0.1:<RELAY_PORT>"| Relay
    Relay --> Tunnel
    Tunnel --> ExitSrc
    ExitSrc --> Target
```

四层各自可替换，接口只有三个，换任何一层不动其他层：

| 接口 | 约定 |
|---|---|
| 手机 → VPS | `VLESS + WS + TLS`，地址 `<VPS_HOST>`，路径 `<WS_PATH>`，UUID `<PHONE_UUID>` |
| nginx → relay | `proxy_pass http://127.0.0.1:<RELAY_PORT>`，带 WebSocket Upgrade 头 |
| relay → 出口 | 一个或多个出站：SOCKS / VLESS / 自由组合，tag 前缀统一以便负载均衡选择 |

---

## 3. 可替换模块

### 模块 A — 出口来源（三选一，或混用）

| 来源 | 形态 | 适用 | 实测结论 |
|---|---|---|---|
| A1. 浏览器任务出口 | 平台云浏览器的运营商 / 住宅出口池 | 注册、登录、过 IP 风控的**网页任务本身** | ✅ 借道做网页任务成立；❌ 做订阅判死，见 §8 |
| A2. 自有住宅线 / 网关 | 自有服务器上的认证 SOCKS 网关、家宽盒子、远端节点 | 长期订阅的主力出口 | ✅ 本栈主力形态 |
| A3. 盒子 / 沙箱出口 | 本地 VM 经其出口代理出网 | 临时池节点 | ⚠️ 能跑通，但先查 TLS 是否被中间人拦截，见 §8 |

**A1 的普查方法（实测有效，通用）**：出口在**会话实例创建时派定、同窗口
全程粘住不换；新开窗口 = 新实例 = 重新派线**，且并行窗口可能撞到同一出口。
所以：

1. 每开一个新窗口，先打开 IP 查询页复拨：记录出口 IP、ASN、地理、
   `proxy / hosting / mobile` 三项标志；
2. 同窗口连采两次，确认粘性（不变才可信）；
3. 抽错地理就关窗重开，不要指望同窗口内会轮换；
4. 一个任务必须在**同一个窗口里从头干到尾**，中途换窗口 = 换 IP = 触发风控；
5. 池子不保证纯净：同一池也可能抽到机房线，敏感任务必须逐窗复拨。

**A1 为什么只能借道、不能外移**：链上没有任何一台你控制的机器，出口 IP
只是运营商 NAT 的落点、不是入口——没有地址、端口、凭据可交给手机。
判断一条出口能不能做订阅，先问一句：**出口的隔壁，有没有我方机器能跑
转发器、能往外拉隧道？** 有，才能外移；没有，只能在原地（浏览器会话内）用。

### 模块 B — 隧道形态（三选一）

| 形态 | 命令骨架 | 何时用 |
|---|---|---|
| B1. `ssh -L` 正向 | 本地拉起，把远端回环服务映射到本地端口 | 出口在 VPS 侧（网关 SOCKS 在 VPS 回环），本地程序 / 本地浏览器要用 |
| B2. `ssh -R` 反向 | 盒子主动连 VPS，把盒子本地转发器暴露为 VPS 回环端口 | 出口在盒子侧，盒子无公网入口，手机要经 VPS 进来 |
| B3. xray 出站直连 | VPS relay 的 outbound 直接写远端节点参数 | 出口本身就是一个标准节点（VLESS / SOCKS 等），不需要 SSH |

B1 实测要点：

- VPS 侧网关 SOCKS 往往带认证且只听回环。不要把凭据带到本地：
  先在 VPS 本机建一个**用户级无认证回环中转**（xray：入站
  `127.0.0.1:<FWD_PORT>` 无认证 → 出站带认证 SOCKS 到网关），
  本地只 `ssh -L` 拉这个无认证口。凭据只留在 VPS，配置文件权限 `600`。
- 本地再跑一个 xray：入站 SOCKS `127.0.0.1:<LOCAL_SOCKS_PORT>` →
  出站 SOCKS 到隧道口，给本地浏览器 / 程序一个统一 SOCKS 入口。
- **REALITY 类出站不要在本机直出终止**：若本机出口代理是 TLS 中间人，
  本机直出 REALITY 握手必失败。正解是隧道只把流量送到 VPS，
  **由 VPS 侧 xray 终止 REALITY**（B1/B2 把隧道当纯管道，协议在 VPS 侧落地）。

B2 实测要点：

- 平台可能约 10–15 分钟掐一条长连接。对策不是「断了重连」，是
  **赶在被掐之前换好**：多条隧道成池（建议 ≥3）、主动轮换周期显著小于
  掐断周期、新隧道先验活（204）再退旧隧道（make-before-break）、
  守护循环秒级（不是分钟级巡检）。
- VPS 的 sshd 若开了 `GatewayPorts`，`-R` 会绑到 `0.0.0.0`：
  必须加防火墙规则，只许回环访问隧道口，非回环一律 DROP；
  且注意防火墙规则在 VPS 重启后可能丢失，要写进恢复检查。
- 轮换要错峰：同一轮把全部隧道一起换 = 自造断档。一次只换一条。

### 模块 C — 中转层（VPS 上，四件套）

一次标准中转部署由四件东西组成，缺一不可：

1. **xray relay 配置** — 入站 `VLESS + WS` 只听 `127.0.0.1:<RELAY_PORT>`，
   客户端 UUID 用**手机专用** `<PHONE_UUID>`（与节点自身 UUID 分开，
   撤销手机侧只换这一码）；出站指向模块 A/B 提供的出口。
   模板：`templates/xray-relay.json.template`。
2. **systemd unit** — `Restart=always`，`ExecStart` 指向 xray 与上述配置。
   模板：`templates/relay.service.template`。
3. **nginx location** — 在**已放行公网端口**的站点里新增一条路径
   `<WS_PATH>` 反代到 relay 回环口。只增不改：先备份、插入前断言路径
   不存在、改完 `nginx -t` 再 reload；注意同一配置可能有多份副本被
   同时加载，必须以 `nginx -T` 的实际生效结果为准，全部副本一起改。
   模板：`templates/nginx-location.conf.template`。
4. **端口台账** — 每新增一个回环口 / 路径，先查台账避开已占用与
   **同口双进程**（两个进程同绑一口会导致流量随机落点、偶发超时），
   落成后立刻登记：端口、进程、配置路径、路径对应关系。

多出口负载均衡变体：多个同类出站 tag 用统一前缀，配
`observatory`（探活 URL = generate_204 地址、探活间隔如 10s）+
`routing.balancers`（策略 `leastPing`），入站流量自动走最健康的一条。
模板：`templates/xray-balancer.json.template`。

公网端口约束（实测教训，通用化）：云厂商安全组 / 安全列表实际放行的
公网端口往往只有少数几个，VM 内防火墙放行了、云层照样丢弃。
**新服务不要新开公网端口，借已放行入口（如 nginx 的公网口）加路径。**

### 模块 D — 订阅生成

- 链接拼装：`vless://<PHONE_UUID>@<VPS_HOST>:<PUBLIC_PORT>?encryption=none&security=tls&type=ws&path=<WS_PATH_URLENCODED>#<EXIT_LABEL>`
  脚本骨架：`scripts/make_subscription.py`（含二维码生成，依赖 `qrcode`）。
- 交付前校验：二维码解码结果必须与链接文本逐字一致；
  链接必须**从生成文件原样复制**，不许手敲、不许凭记忆拼。
- 多人分享变体：在分发层（如 PaaS 前置应用）给每人发**独立 UUID**，
  接收者只看到分发层地址，看不到 VPS 地址与节点真实地址；
  撤销 = 从入站客户端列表删该 UUID 后重部署，其余人无感；
  可加按 UUID 统计的月流量上限（达限自动摘除、月初重置），
  此变体为可选增强，不属于最小链路。

---

## 4. 前置条件

- 一台你控制的 VPS：有 SSH、有 systemd、有 nginx、装有 xray，
  且至少有一个公网已放行端口可供 nginx 分发；
- 一个出口来源（模块 A 任一）；
- 本地 / 盒子侧能发起 SSH（`ssh -L` / `ssh -R`），SSH 配置里为 VPS
  准备好别名 `<VPS_SSH_ALIAS>`，host key 策略建议 `accept-new`（TOFU，
  适用于地址稳定的自有 VPS，防止 known_hosts 丢失后卡死）；
- 验活工具：`curl`、一个临时 xray 客户端配置、IP 归属查询服务各一。

凭据纪律：所有真实值只进 `.env` / `.secrets`（权限 `600`），不进配置
模板、不进 git、不进聊天与日志。模板里永远只有占位符。

---

## 5. 部署步骤（最小可跑通链路：A2 + B3 + C + D）

1. **定参数**：复制 `templates/env.example` 为 `.env`，填入
   `<VPS_HOST>`、`<PUBLIC_PORT>`、`<WS_PATH>`、`<RELAY_PORT>`、
   `<PHONE_UUID>`（用 `xray uuid` 现生成）、`<EXIT_LABEL>`，
   以及出口出站所需参数。查端口台账确认 `<RELAY_PORT>` 未被占用。
2. **装 relay**：按 `templates/xray-relay.json.template` 渲染出
   relay 配置放到 VPS，配 `templates/relay.service.template`，
   `systemctl daemon-reload && systemctl enable --now <RELAY_NAME>`，
   确认服务 active 且回环口在监听。
3. **加 nginx 路径**：按 §3 模块 C 第 3 条的只增不改流程，
   把 `<WS_PATH>` 反代到 `127.0.0.1:<RELAY_PORT>`，`nginx -t` 后 reload，
   用 `nginx -T` 确认生效份数正确。
4. **（按需）接隧道**：出口不在 VPS 本地时，按模块 B 选 B1 或 B2
   把出口接进 relay 的出站；B2 需同时部署隧道守护（见
   `scripts/rotate_tunnels.py` 骨架）与回环防火墙规则。
5. **验活**：跑 `scripts/verify_exit.sh`，按 §6 标准全过才算建成。
6. **出订阅**：跑 `scripts/make_subscription.py` 生成链接与二维码，
   解码校验一致后交付；把端口、路径、服务名登记进台账。

---

## 6. 验活标准（交付门禁，全部必过）

从**真实外部网络**（例如经一个独立出口代理做 CONNECT，或另一台机器），
用临时 xray 客户端走**手机同路径**（同样的域名、端口、路径、UUID）实拨：

1. `generate_204` 连续 **3 次返回 204**；
2. 出口 IP 归属核对：IP 与预期出口一致，ASN 属目标运营商 / ISP，
   `hosting=false`、 `proxy=false`（移动线 `mobile=true` 可接受）；
3. 抽查 2–3 个真实站点可达（HTTPS 200），且**证书链正常**
   （见 §8 的 TLS 中间人判死项）；
4. 杀掉任意一条隧道 / 一个出站，重复第 1 条，用户侧应无感或秒级恢复；
5. 手机实测为最终确认，服务端自测通过不等于交付完成。

验活脚本骨架：`scripts/verify_exit.sh`（204×3 + 出口归属查询）。

---

## 7. 浏览器借道工作流（A1 专用，不产订阅）

当任务本身就是网页操作（注册 / 登录 / 过人机验证）且被机房 IP 风控时：

1. 开浏览器任务时指定住宅出口环境（模块 A1），开窗先复拨验出口；
2. 抽到机房线或错误地理 → 关窗重开，直到抽中目标；
3. 在同一窗口内完成整个任务，不要中途换窗口；
4. 若目标站点的人机验证在云浏览器里被确定性判 bot（多轮全败且与
   出口成色无关，判的是浏览器会话本身），不要继续磨：
   切**本地有头浏览器 + 自有住宅隧道**路线——本地有头 Chromium
   （虚拟显示 + 自动化特征关闭）经 `ssh -L` 走自有住宅线出站，
   实测可过同类验证；提交类按钮要用可信点击，验证跳转可能很慢
   （轮询至少给 90–120 秒），以服务端结果（如验证信到达）为准，
   不要以页面停在「验证中」判失败。

---

## 8. 判死清单（实测判死，不要重试）

| # | 做法 | 判死原因（实测） |
|---|---|---|
| D1 | 把浏览器任务出口（A1）做成订阅 / Space / 手机节点 | 链上无我方机器，出口只是 NAT 落点、非入口，无端点可交付 |
| D2 | 用出口代理是 TLS 中间人的盒子做通用节点 | 经它出的 HTTPS 证书被换成自签链，手机报「不安全」；结构病，工程不可治。交付前必须验真实站点证书链 |
| D3 | 在本机（经 TLS 中间人出口）直出终止 REALITY | 握手必失败；改由 VPS 侧 xray 终止，隧道只当管道 |
| D4 | xray `http` 出站经 CONNECT-only 出口代理走明文 HTTP | 出口代理不转发明文 HTTP 代理请求，80 端口会挂死；全量走 CONNECT 隧道（自研 CONNECT-only SOCKS 转发器，见 `scripts/egress_socks.py` 骨架） |
| D5 | 新开公网端口对外服务 | 云层安全组未放行的端口，VM 内放行也不可达；借已放行入口加路径 |
| D6 | 只测本机回环就宣布交付 | 回环通 ≠ 公网通；必须外部网络 + 手机同路径实拨 |
| D7 | 两个中转进程同绑一个回环口 | 流量随机落点，UUID 不匹配被丢弃，表现为偶发超时；靠台账 + 落成前查占用避免 |
| D8 | 在被确定性判 bot 的浏览器环境里磨人机验证 | 与出口成色无关，判的是会话本身；换本地有头 + 自有住宅隧道路线 |
| D9 | 公开代理池当长期订阅上游 | 寿命以分钟计、协议还可能不合（见 §9）；只可作带自动轮换的临时地理线，不作交付主力 |
| D10 | 隧道断了才修、分钟级巡检 | 用户侧出现分钟级断档；必须成池 + 主动轮换 + 秒级守护 |

---

## 9. 故障排查

| 症状 | 先查 | 常见根因 |
|---|---|---|
| 手机连不上、服务端自测却通 | 是否走了外部网络 + 手机同路径验活 | 只测了回环（D6）；nginx 路径没在全部副本生效；云层端口未放行（D5） |
| 偶发超时、时通时断 | 台账里该回环口是否双进程 | 同口双绑（D7）；隧道被平台掐断且无轮换（D10） |
| generate_204 通、网页打不开 / 报不安全 | 真实站点证书链 | 出口 TLS 中间人（D2）；或出站只支持 CONNECT 却走了明文 HTTP（D4） |
| 204 通、出口 IP 不对 | relay 出站指向、隧道映射方向 | `-L` / `-R` 方向写反；负载均衡选到了别的出站 |
| SOCKS4 上游接不进 xray | 上游协议 | xray 只会 SOCKS5：中间加一层 SOCKS5→SOCKS4 桥进程，relay 出站改走桥 |
| 上游频繁死亡（池类来源） | 上游存活周期 | 池上游寿命短：加轮换器——定时自检（归属 + HTTPS 可达），死了自动重扫换新，手机侧链接保持不变 |
| 隧道口在公网上能连 | VPS `ss` 看绑定地址 | `GatewayPorts` 使 `-R` 绑 `0.0.0.0`：补回环 DROP 规则并纳入重启后检查 |
| nginx 改了没生效 | `nginx -T` 输出 | 多份 sites-enabled 副本都被加载，只改了一份 |
| 人机验证在云浏览器多轮全败 | 是否换过出口仍全败 | 会话本身被判 bot（D8），换路线，不要磨 |

---

## 10. 目录结构

```
tunnel-exit-subscription-stack/
├── README.md                  # 本文件：架构、模块、门禁、判死清单
├── docs/
│   └── PLACEHOLDERS.md        # 占位符对照说明（只写类别，不写真值）
├── templates/
│   ├── env.example            # 全部参数的占位符清单
│   ├── xray-relay.json.template      # 单出口中转（入站 VLESS+WS → 出站）
│   ├── xray-balancer.json.template   # 多出口负载均衡（observatory + leastPing）
│   ├── xray-local-socks-chain.json.template  # 本地链：SOCKS 入 → 隧道口出
│   ├── relay.service.template        # systemd unit
│   └── nginx-location.conf.template  # nginx 路径分发
└── scripts/
    ├── verify_exit.sh         # 验活：generate_204×3 + 出口归属查询
    ├── make_subscription.py   # 订阅链接拼装 + 二维码 + 解码自检提示
    ├── rotate_tunnels.py      # ssh -R 隧道池守护骨架（make-before-break）
    └── egress_socks.py        # CONNECT-only 出口转发器骨架
```

## 11. 安全与去敏说明

- 本包不含任何真实 IP、域名、UUID、端口分配、账号或密钥；
  全部以占位符表示，替换表见 `docs/PLACEHOLDERS.md`。
- 真实部署时，真实值只落在部署机的 `.env` / `.secrets`（`600`），
  不回写进本包。本包可安全地公开分享、入仓、二次分发。
- 分享订阅即分享出口：多人分享用独立 UUID 以便单独撤销；
  不要把自用主力码直接给他人——外泄时自用码要一起轮换。
