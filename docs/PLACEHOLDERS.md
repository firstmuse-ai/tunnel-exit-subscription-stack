# 占位符对照说明

只写类别与生成方式，不写任何真实值。部署时把真实值填入部署机的
`.env`（权限 600），不要回写进本包。

| 占位符 | 类别 | 怎么得到 |
|---|---|---|
| `<VPS_HOST>` | VPS 公网入口域名或地址 | 你自己的 VPS 入口，手机连它 |
| `<VPS_SSH_ALIAS>` | 本地 SSH 配置里给 VPS 的别名 | `~/.ssh/config` 里自定 |
| `<PUBLIC_PORT>` | nginx 对公网放行的端口 | 用云层已放行的现成入口，不要新开 |
| `<RELAY_PORT>` | VPS 回环上的 relay 监听口 | 查端口台账挑一个未占用回环口 |
| `<FWD_PORT>` | VPS 回环上的无认证转发口（B1 用） | 同上，与 relay 口错开 |
| `<LOCAL_SOCKS_PORT>` | 本地 xray 的 SOCKS 入口 | 本地未占用口即可 |
| `<TUNNEL_PORT_n>` | 每条 ssh -R 隧道在 VPS 回环上的落点口 | 一条隧道一个口，成组登记进台账 |
| `<EGRESS_SOCKS_PORT>` | 盒子侧出口转发器的本地 SOCKS 口 | 本地未占用口即可 |
| `<WS_PATH>` | nginx / WS 的路径名 | 自定一个不易猜的路径，如 `/<random-word>` |
| `<PHONE_UUID>` | 手机侧专用 VLESS UUID | `xray uuid` 现生成，与节点码分开 |
| `<NODE_UUID>` | 出口节点自身的 UUID（如有） | 出口提供方给出，只存 .secrets |
| `<EXIT_LABEL>` | 订阅里显示的节点名 | 自定，如 `exit-<country>-<line>` |
| `<EXIT_HOST>` / `<EXIT_PORT>` | 出口节点的地址与端口（B3 用） | 出口提供方给出 |
| `<EXIT_SNI>` | REALITY / TLS 出站的 SNI | 出口提供方给出，必须与其服务端一致 |
| `<EXIT_PUBLIC_KEY>` | REALITY 出站公钥 | 出口提供方给出 |
| `<GATEWAY_SOCKS_HOST>` / `<GATEWAY_SOCKS_PORT>` | VPS 上网关 SOCKS 的回环地址与口 | 网关部署时定，只听回环 |
| `<GATEWAY_USER>` / `<GATEWAY_PASS>` | 网关 SOCKS 认证 | 只存 VPS 侧 .secrets，不下发本地 |
| `<RELAY_NAME>` | systemd 服务名 / 配置目录名 | 自定，如 `my-relay` |
| `<VERIFY_PROXY>` | 验活用的独立外部出口（可选） | 任意一个与被测链路无关的出口代理 |
