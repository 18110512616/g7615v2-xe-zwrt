# mdns

把 ZWRT 固件内置 **Mdns**（用户自研的轻量 DDNS / 域名反向代理 / ACME 工具，替代 Lucky）。
上游产物是 GitHub Release 里的裸 ELF，本包只做「下载 + 装到固定路径」，不编译。

## 装了什么

| 路径 | 作用 |
|---|---|
| `/usr/bin/mdns` | 单文件二进制，内嵌 Vue3 管理后台（`go:embed`，设备端不需要 Node） |
| `/etc/init.d/mdns` | procd 服务脚本，读 UCI `mdns.main.{enabled,port,conf}` |
| `/etc/config/mdns` | 默认配置（conffile，升级不覆盖） |
| `/etc/uci-defaults/90-mdns` | 首启播种：`enable` + `restart`（固件预装的包不跑 postinst，靠这个兜底），跑完自动删除 |

## 默认参数

| 项 | 值 | 改法 |
|---|---|---|
| 管理端口 | `8888`（`mdns.main.port`） | LuCI「服务 → Mdns」或 `uci set mdns.main.port` |
| 反代默认监听 | `9999` | Mdns 面板里建反向代理规则 |
| 配置文件 | `/etc/mdns/mdns.json`（目录 0700、文件 0600） | 面板里改，或 `uci set mdns.main.conf` |
| 默认账号 | `666` / `666`（首次务必改） | Mdns 面板 |
| 内存 | 首启 VmRSS ≈ 14.7 MB | init 里带 `GOGC=50 GOMEMLIMIT=48MiB` |

## 端口放行

v0.1.19 起 Mdns 自己维护防火墙：**已启用的反向代理监听端口会自动写入 fw4 wan 放行**（UCI 规则名 `mdns-auto-<端口>`），关规则即撤销，不需要手工 `uci add firewall rule` + `fw4 reload`。
管理端口 8888 不跟这个开关，由面板里的「外网访问」控制。

## 版本

- `PKG_VERSION` 直接跟上游 Release tag（当前 `0.1.19`），`PKG_HASH` 与 Release 的 `SHA256SUMS.txt` 对齐。
- 支持 `aarch64` / `x86_64` / `mipsel` 三个架构，其他架构不提供包（`DEPENDS` 已限定）。

## 升级

改 `Makefile` 里的 `PKG_VERSION` 和 `PKG_HASH`（去 Release 拿对应架构的 hash），重新出包即可。
