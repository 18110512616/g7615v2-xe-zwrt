# wg-server

把 ZWRT 固件一键配成 **WireGuard 服务端**（手机/笔记本连回家）。纯脚本包，不含二进制；内核模块与工具由 `configs/g7615v2-xe.config` 第 9 节选中。

## 装了什么

| 路径 | 作用 |
|---|---|
| `/etc/uci-defaults/90-wg-server` | 首启播种：生成服务端密钥、建 `wg0`、加 fw4 zone/转发/放行。跑完自动删除（rcS 行为） |
| `/usr/sbin/wg-client` | 加客户端：分配地址、写 peer、出 `.conf` 与二维码 |

## 默认参数

| 项 | 值 | 改法 |
|---|---|---|
| 接口 | `network.wg0`，`proto=wireguard`，`auto=1` | LuCI「网络 → 接口」 |
| 地址 | `192.168.9.1/24` | `uci set network.wg0.addresses=...` |
| 端口 | UDP `51820` | `network.wg0.listen_port` + `firewall.wg_listen.dest_port` |
| MTU | `1420` | `network.wg0.mtu` |
| 密钥 | `/etc/wireguard/server.key`（0600）/ `server.pub`（0644） | 删了重跑脚本会重生成 |

播种时可用 `WG_ADDRESS`、`WG_LISTEN_PORT` 环境变量覆盖默认值。

## 防火墙

`firewall.wg`（zone：`input/output/forward=ACCEPT`、`masq=1`、`mtu_fix=1`）
+ `firewall.wg_wan_forward`（`wg → wan`）
+ `firewall.lan_wg_forward`（`lan → wg`）
+ `firewall.wg_listen`（`src=wan proto=udp dest_port=51820 ACCEPT family=any`）

## 加客户端

```sh
wg-client phone home.example.com   # 名字 + 域名/公网IP（省略则读 /etc/wireguard/endpoint）
wg-client -l                       # 列出已配客户端
```

产物 `/etc/wireguard/clients/phone.conf`，`AllowedIPs=0.0.0.0/0, ::/0`（全局走回家）；只想访问内网就改成 `192.168.1.0/24, 192.168.9.0/24`。

## 注意

- 出口是 PPPoE，公网 IP 会变：用 Mdns 做 DDNS，把域名填进 `wg-client` 第二参数。
- 播种幂等：`/etc/wireguard/.seeded` 存在则跳过；检测到任何既有 `proto='wireguard'` 接口也跳过，不覆盖手工配置。
  想重来：`rm /etc/wireguard/.seeded && sh /etc/uci-defaults/90-wg-server`。
- 不要用 `network restart` / `ifup -a`（会重拨 PPPoE）；改完 `ifup wg0` + `/etc/init.d/firewall reload` 即可。
- 客户端流量默认从 `wan` 直出，**不**自动接管进 PassWall。
- `qrencode` 是可选项：缺了就打印纯文本配置，功能不受影响。