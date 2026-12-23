# G7615V2-XE ZWRT 固件

面向 **ZTE ZXHN G7615V2-XE（电信版）** 的 OpenWrt/ZWRT 固件云编译仓库。

上游只提供通用板型 `zte_g7615v2`（注释写的是联通版），电信 XE 虽然 `vid`、分区表、U-Boot 都对得上，但**首刷时缺一个可写内存版**——原版 initramfs 的 DTB 把 u-boot 分区标成 `read-only`，在里面写不进 `env_B`。本仓库就是把「编译 + 可写内存版 + 校验」串成一条自动化流水线。

- 版本：**v1.0.9**
- 上游：`fxfall/ZWRT` 的 `next` 分支（每次构建实时拉取并记录 commit SHA）

## 产物

| 文件 | 用途 |
|---|---|
| `*-squashfs-sysupgrade.bin` | 正式固件，内存版里 `sysupgrade -n` 写入 |
| `*-initramfs.itb` | 原版内存引导（只读保护保持原样） |
| `*-initramfs-mod.itb` | **电信版首刷必用**：放开内存版分区只读，能写 `env_B` |
| `*-initramfs-mod.dtb` | 补丁后的 DTB，供核对 |
| `SHA256SUMS.txt` | 全产物校验和 |

固件内置：**dae 2.1.1（eBPF 透明代理 + 面板）**、**Lucky 3.5.0**、fwupdate、ttyd、DiskMan、openssh-sftp-server。
不内置：PassWall（及其 xray/sing-box 隐式内核）、网络唤醒 WOL、UPnP、动态 DNS DDNS —— 见下方「为什么只有 dae」与 v1.0.6 记录。

## 用法

1. 仓库 Actions → **Build G7615V2-XE ZWRT** → Run workflow（手动触发会强制编译，不管上游有没有变化）
2. 只有一个开关 `publish_release`：是否发 GitHub Release（默认 true）
3. 首次约 60~90 分钟，后续靠 ccache 约 15~25 分钟
4. 产物在 Release 与 Actions Artifacts（保留 30 天）

命令行同等操作：

```bash
gh workflow run build.yml -f publish_release=true
```

### 自动跟随上游

workflow 已开启 GitHub Actions 定时任务，每 **1 小时**检查一次 `fxfall/ZWRT@next` HEAD：

- 把上游最新 commit 与**最新 Release tag 里的上游短 SHA** 对比；
- 上游有新提交：自动跑完整构建并发布 Release；
- 没有新提交：只跑 `check` job（几秒钟），跳过编译，不产生新 Release；
- `concurrency` 设为 `cancel-in-progress: false`：同一时间只跑一个构建，新调度排队，不会把正在进行的首刷/增量构建杀掉；
- 手动 `Run workflow` 不受对比逻辑限制，始终强制编译；
- GitHub 的 `schedule` 可能有几分钟到几十分钟的调度延迟，属平台正常行为。

## 刷机

面向玩家的完整图文级步骤（准备清单、三服务、备份、生成 env、写 env_A/env_B、验收、回退、排障、FAQ）见 **[docs/FLASH-XE.md](docs/FLASH-XE.md)**。三条不能省的：

1. **先备份整片 256 MiB**，没备份完不动手
2. 首刷必须用 `-mod.itb` 引导内存版，否则写不进 env
3. `flash_erase` 只碰 `0x280000` 一个块，且它吃的是**字节偏移**不是块号

电信版真机实测记录与 `env_A`/`env_B` 生成工具：<https://github.com/mrhan2011/G7615v2>

## 内置插件：Lucky

自建包在 `packages/lucky/`，由 workflow 的 **Vendor in-tree packages** 步骤复制进上游源码树参与编译。

| 项 | 值 |
|---|---|
| 版本 | **3.5.0**（上游 `gdy666/lucky` 最新正式版，按 `PKG_HASH` 锁定） |
| 二进制 | 官方 release 的 `lucky_3.5.0_Linux_arm64.tar.gz` 内的 aarch64 **静态**文件，不做本地交叉编译 |
| 安装位置 | `/usr/share/lucky/lucky` |
| 面板 | 默认监听 `:16601`，浏览器直接访问 `http://<光猫IP>:16601` |
| 服务 | procd 托管，`/etc/init.d/lucky`；开关与配置目录走 `/etc/config/lucky` |
| 配置 | Lucky 自身在 `/etc/lucky/` 维护，本包不覆盖已有配置 |

常用命令：

```sh
/etc/init.d/lucky status
uci set lucky.main.enabled=0 && uci commit lucky && /etc/init.d/lucky stop   # 关掉
```

要点：`ulimit -n` 在启动时抬到 999999（官方 systemd 用 `LimitNOFILE=999999`，反代场景句柄需求大），异常退出由 procd 自动拉起。

> 说明：上游 `gdy666/lucky` 的 tag 只到 **v3.5.0**，没有 3.8.x。若你记得的是别的项目版本号，告诉我具体来源，我按那个锁。

## 内置 dae（透明代理）

固件**内置 dae 2.1.1**。用的是 ZWRT 源码树里自带的那个包（`package/network/services/dae`，ImmortalWrt 维护版，注释里记着它替换掉了 1.0.0 的 DNS 连接泄漏：旧版缓存 DNS 转发器只有一个 conn 字段，并发查询会把前一个连接顶掉且永不关闭）。它跟你原来那套 daed 是同一个 eBPF 内核。

包体全部在构建期从源码编出来，**不下载任何外部 apk**：

| 包 | 作用 |
|---|---|
| `dae` | 主程序（Go 编译 + clang 生成 eBPF 程序） |
| `dae-geoip` / `dae-geosite` | 把 `geoip.dat` / `geosite.dat` 指到 v2ray 数据包 |
| `luci-app-dae` | 面板，依赖自动带上前三个，配一条就够 |

`dae.config` 默认 **`enabled=0`**，刷完不会自动拉起空配置；需要先进面板配好订阅/节点再启用。

### 为什么只有 dae，不再放 PassWall

PassWall 的 `INCLUDE_*` 子选项在 `Config.in` 里对 aarch64 **默认 `y`**，只写 `CONFIG_PACKAGE_luci-app-passwall=y` 会连带把 `xray-core`、`sing-box`、`smartdns`、`geoview`、`v2ray-plugin`、`simple-obfs` 全部编进固件：

| 隐式带入 | apk 体积 | 解包后约 |
|---|---|---|
| `xray-core` 26.11.9 | 10.46 MB | ~30 MB |
| `sing-box` 1.13.21 | 14.89 MB | ~35 MB |
| `smartdns` / `geoview` / `v2ray-plugin` / `simple-obfs` | 合计 ~1 MB | 数 MB |

也就是说默认会多出 **60 MB 量级**的未压缩体积，两套代理内核与 dae 功能完全重叠；更麻烦的是 PassWall 走 nft/iptables redirect/tproxy，dae 走 eBPF `clsact`，两者同时接管同一张网卡会互相抢规则，实际只能启用一个，所以留着纯属占空间。

A53 双核 + 512 MB 内存的平台，代理交给 eBPF 的 dae 最省 CPU，PassWall 整套在 v1.0.6 移除。网络唤醒 wol、UPnP、动态 DNS 同步移除：唤醒不靠固件，端口映射与 DDNS 交给主路由 / Lucky 承担。

## 内核侧要求（已全部满足）

上游注释写得很明确：`dae` 需要 `KERNEL_DEBUG_INFO_BTF` 和 `KERNEL_BPF_EVENTS`。前者 v1.0.3 显式打开，后者在 OpenWrt 里 `default y if KERNEL_DEBUG_INFO_BTF`，会自己跟上。

| 能力 | 7615 现状 |
|---|---|
| `DEBUG_INFO_BTF` | v1.0.3 开了 `DEBUG_INFO_BTF=y` + `DEBUG_INFO_REDUCED=n` |
| `BPF_EVENTS` / `KPROBES` | `KERNEL_BPF_EVENTS` 随 BTF 自动 `y`；config-7.3 里 `CONFIG_BPF_EVENTS=y` |
| `BPF_SYSCALL` / `BPF_JIT` / `JIT_DEFAULT_ON` / `CGROUP_BPF` | config-7.3 本来 `y` |
| `NET_SCH_INGRESS` / `NET_CLS_BPF` / `NET_ACT_BPF` / `NET_CLS_ACT` | `m` / `m` / `m` / `y`，对应 `kmod-sched-core`、`kmod-sched-bpf` |
| `VETH` / `XDP_SOCKETS_DIAG` | `m`，对应 `kmod-veth`、`kmod-xdp-sockets-diag` |

自检（刷完固件后）：

```sh
ls -l /sys/kernel/btf/vmlinux        # dae 的 BTF 硬门禁
logread | grep -i dae
uci show dae                          # 默认 enabled=0
/etc/init.d/dae status
```

启用后确认 eBPF 是否真的挂上了：

```sh
tc filter show dev <网卡> ingress
bpftool prog list 2>/dev/null | grep -i dae   # 若装了 bpftool
```

代价：dae 编译要 `golang/host` + `bpf-headers`（clang/llvm），**首次构建时间明显拉长**，之后靠 ccache 恢复。

## 关于 `-mod.itb`

`scripts/fit_patch.py` 做的事：

1. 解析 FIT 结构块，定位 `/images/fdt-1` 及其 `data`
2. 在 DTB 字符串块里把唯一的 `read-only\0` **等长**替换成 `read-onlX\0`（长度不变，FIT 结构不用重排）
3. 按原算法重算 `fdt-1` 的 `hash-1`（crc32）与 `hash-2`（sha1），原地写回
4. 校验 `kernel-1` / `initrd-1` / `fdt-1` 全部 hash 通过后才落盘

约束与自检：

- 只改**内存版**；flash 里正式系统的 DTB 保持只读，更安全
- `read-only` 出现次数必须恰好 1，否则直接失败退出（上游 DTB 改结构时不会静默产出坏包）
- `--check <file.itb>` 可单独校验任意 FIT 的所有子镜像 hash

本脚本产出与上述实测仓库的 `-mod.itb` **逐字节一致**（同一原版镜像，md5 均为 `1d72d1d78712921dd7709f7314fad510`）。

## 与上游、其他项目的关系

| 项目 | 定位 | 与本仓库差异 |
|---|---|---|
| `fxfall/ZWRT` | 上游源码（★700+，ZX279133/ZX279132） | 提供板型与内核，本仓库只做编译与补丁 |
| `zlr1/zwrt-g7615v2` | 同类云编译 | 集成 iStore 与 FTTR V2 SerDes 测试补丁；本项目不集成，保持纯上游基线 |
| `XL89757/ZWRT-AutoBuild` | 每 24h 自动构建（含 G7615V2） | 内置 OpenClash + PassWall2 + 主题，也不产出 `-mod.itb` |
| `Heroicus/ZWRT-G100S-17N3`（FerroOS） | G100 系列纯 Rust 固件 | 板型完全不同，**不能**用于 G7615V2 |

## 不做什么

- 不集成 iStore（feed vendor 步骤容易在 defconfig 阶段被静默裁掉，换稳定性）
- 不集成 NaiLink/daed：改用源码树自带的 dae 2.1.1，构建期编译，既不用下载外部 apk，也不需要 NaiLink 那套按固件 identity 匹配的备用 BTF
- 不打 FTTR V2 SerDes 测试补丁（`#275`/`#323` 是下联从猫的实验性改动，未稳定前不进基线）
- 不改 DTS、不改内核、不动 PON 校准路径——电信 XE 与联通版共用同一板型定义，实测可引导
- 不碰原厂 `parameter tags` / `wlan` / `usercfg`（光与无线校准在这三块里）

## 版本记录

### v1.0.9

- 开启自动跟随上游：workflow 增加 `schedule`（每小时整点）；新增 `check` job，用
  `git ls-remote` 读取 `fxfall/ZWRT@next` HEAD，并与最新 Release tag 中的上游短 SHA 比对，
  有新提交才自动构建并发布 Release，无变化时只跑校验、跳过编译
- 手动 `workflow_dispatch` 保持原有强制编译行为
- `concurrency` 的 `cancel-in-progress` 由 `true` 改为 `false`：构建排队不打断，
  避免上游连续提交或首刷 60~90 分钟期间被新调度取消

### v1.0.8

- 新增 `scripts/make_env.py`：跨平台（Windows / Linux / macOS，纯标准库）从自己的原厂 env 备份生成
  `env_A_tftp_initramfs.bin`（TFTP 引导内存版）与 `env_B_flash_boot.bin`（flash 终态启动）；
  支持整片备份自动截 `0x280000` 处 128 KiB、`--offset`、`--serverip`、`--ipaddr`、`--show`，
  写前校验源 CRC32、保留键序、只改必要键、写后自检；实测输出与原实测仓库的同名 env 文件 md5 一致
- 重写 `docs/FLASH-XE.md` 为面向玩家的详细刷机指南：准备清单（本仓库 Release + 第三方工具来源）、
  PC 网络与三个临时服务、六阶段步骤与每步判据、刷后验收与 Lucky/dae 初始设置、日常升级、回退、
  红线清单、分层故障排查、抢救物资、FAQ、端口/文件/分区速查表

### v1.0.7

- 修复 `package/lucky` 构建失败（run #3 唯一报错点，`dae` 2.1.1 与 `luci-app-dae` 已在这一轮编译通过）：
  上游 `lucky_3.5.0_Linux_arm64.tar.gz` 根下直接是 `lucky` 二进制，没有 `lucky-3.5.0/` 顶层目录；
  OpenWrt 默认 `PKG_UNPACK` 解到 `$(PKG_BUILD_DIR)/..`，文件散落导致
  `install: cannot stat '.../lucky-3.5.0/lucky'`
- `packages/lucky/Makefile` 增加 `Build/Prepare`：`tar -xzf $(DL_DIR)/$(PKG_SOURCE) -C $(PKG_BUILD_DIR)`，
  `PKG_RELEASE` 1 → 2

### v1.0.6

- **移除 PassWall 整套**：config 删掉 `luci-app-passwall`、`_INCLUDE_Hysteria`、中文包与两条
  Shadowsocks-Rust 排除项；workflow 删掉 `with_passwall` 输入、feeds 里的 passwall 存在性探测、
  `Apply .config` 里的 sed 开关、passwall 正向断言、Release 说明里的 PassWall 行
- **移除网络唤醒、UPnP、动态 DNS**：`luci-app-wol` + `luci-i18n-wol-zh-cn`、`luci-app-upnp` +
  `luci-i18n-upnp-zh-cn`、`luci-app-ddns` + `ddns-scripts-cloudflare` + `luci-i18n-ddns-zh-cn`
- 新增**反向断言**：上述包若变回 `=y` 直接报错（`luci-app-passwall` / `_INCLUDE_Hysteria` /
  `luci-app-wol` / `luci-app-upnp` / `luci-app-ddns` / `ddns-scripts-cloudflare`）
- manifest 阶段再查一遍是否仍有残留：`luci-app-passwall` / `luci-app-wol` / `etherwake` /
  `luci-app-upnp` / `miniupnpd` / `luci-app-ddns` / `ddns-scripts-cloudflare`
  （`miniupnpd` 用 `^名([ -])` 匹配，兼容 manifest 里的 `miniupnpd-nftables` 后缀写法）
- manifest 正向检查换成 `luci-app-dae`、`luci-app-ttyd`（替下原来盯 passwall 的那条）
- 至此代理只有一套：dae（eBPF），省掉 xray ~30 MB + sing-box ~35 MB 的隐式内核

### v1.0.5

- 撤掉 v1.0.4 的 NaiLink 内置方案：删除 workflow 的 apk 下载步骤与 **Apply repository overlay**、
  删除 `files/etc/uci-defaults/99-nailink-preinstall`
- 改为内置 ZWRT 源码树自带的 **dae 2.1.1**：`CONFIG_PACKAGE_dae` / `dae-geoip` / `dae-geosite` / `luci-app-dae`
  （面板依赖自动带全前三个），构建期 Go + clang 编译，零外部下载
- 补齐 dae 的内核依赖：`ca-bundle`、`kmod-sched-core`、`kmod-sched-bpf`、`kmod-veth`、
  `kmod-xdp-sockets-diag`、`v2ray-geoip`、`v2ray-geosite`
- workflow 断言换成 `dae` / `dae-geoip` / `luci-app-dae` / `kmod-sched-bpf` / `v2ray-geoip`
- dae 默认 `enabled=0`，不随固件自启

### v1.0.4（已由 v1.0.5 撤销，记录保留）

- 内置 NaiLink 0.6.97：workflow 下载 `daed-router-0.6.97-aarch64_cortex-a53.apk` 与
  `luci-app-daed-router-0.6.97.apk`（固定 sha256 校验），放进 rootfs `files/usr/share/nailink/`
- 新增 `files/etc/uci-defaults/99-nailink-preinstall`：首启离线 `apk add`，apk 留在 squashfs 便于重装；
  失败写日志并返回非 0，下次开机自动重试
- 预装 daed 全部运行依赖（`kmod-sched-core`/`-bpf`/`kmod-veth`/`v2ray-geoip`/`v2ray-geosite` 等），
  保证首启安装不联网
- workflow 断言补 `kmod-sched-bpf`、`v2ray-geoip`、`v2ray-geosite`
- workflow 新增 **Apply repository overlay** 步骤，把仓库根 `files/` 并进上游源码树

### v1.0.3

- 内核打开 BTF：`CONFIG_KERNEL_DEBUG_INFO_BTF=y` + `CONFIG_KERNEL_DEBUG_INFO_REDUCED=n`
  （后者对非白名单 target 默认 `y`，不显式关掉会把 BTF 挡住），产物多出 `/sys/kernel/btf/vmlinux`，
  满足 daed / NaiLink 的 eBPF CO-RE 前置
- workflow 断言加 `CONFIG_KERNEL_DEBUG_INFO_BTF`，配置没生效时构建早期就失败
- 当时未内置 NaiLink，需单独装 `aarch64_cortex-a53` apk（v1.0.4 已改为内置）

### v1.0.2

- 新增 `packages/lucky/` 自建包：Lucky 3.5.0 aarch64 静态二进制 + procd 启动脚本 + UCI 默认配置
- workflow 新增 **Vendor in-tree packages** 步骤（复制 `packages/*` 进上游源码树并清 `tmp/` 强制重扫），断言加 `CONFIG_PACKAGE_lucky`
- config 增加 `CONFIG_PACKAGE_lucky=y`
- NaiLink/daed 按用户要求**暂不集成**，原因记入「不做什么」

### v1.0.1

- 修复 run #1 失败：缺 `scripts/feeds update -a` / `feeds install -a`，导致 defconfig 报
  `has a dependency on 'luci', which does not exist`，全部 `luci-app-*` 被静默裁成 `n`。
  现已在 clone 之后、config 之前补上 feeds 安装，并对 `feeds/luci` 与 `luci-app-passwall` 做存在性断言

### v1.0.0

- 建立仓库：`configs/g7615v2-xe.config`（PassWall + Hysteria2、fwupdate、ttyd、UPnP、WOL、DDNS-Cloudflare、DiskMan、openssh-sftp-server）
- `scripts/fit_patch.py`：FIT/DTB 只读中和 + hash 重算 + 双子镜像校验，输出与原实测 `-mod.itb` 逐字节一致
- `.github/workflows/build.yml`：上游 `next` 拉取 → ccache → config 断言 → 编译 → 三种产物 + `SHA256SUMS` → Release
- `docs/FLASH-XE.md`：电信版刷机顺序、生效判据、红线表、原厂/ZWRT 分区对照

## 免责

仅限自有设备。刷机涉及引导层写入，一条红线写错就是不可逆事故。本仓库不含任何厂商闭源组件，与中兴通讯、中兴微电子及运营商无关联。
